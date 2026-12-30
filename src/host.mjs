import {configure,capabilities,efforts,tokens} from './options.mjs'
import fs from 'node:fs'
import path from 'node:path'
import net from 'node:net'
import {createInterface} from 'node:readline'
import {randomUUID} from 'node:crypto'
import {EventEmitter} from 'node:events'
import {DeepSeek} from './dsh.mjs'
import {Desktop,followDesktop,cancelDesktop,inspectDesktop} from './dsh-desktop.mjs'
import {CodeBuddy} from './codebuddy.mjs'
import {root,currentHost,dir,initHost,idle,nonce,check,checkSettings,markPending,settings,
  needsCurrentSettings,loadHistory,version} from './config.mjs'
import {routes,prepare} from './routing.mjs'
import {askOnce} from './dialog.mjs'
import {evidence,replyFields,replyLimit} from '../plugins/agent-baton-dsh/receipt.mjs'
import {finish,resultPage} from './results.mjs'

const {pipe}=currentHost
let sign
const key=(harness,id)=>JSON.stringify([harness,id])
const projects=new Map(),runs=new Map(),active=new Map(),busy=new Set()
const events=new EventEmitter()
events.setMaxListeners(0)
const journal=path.join(dir,'runs.json')
const rechecks=new Map()
function canRecover(run){
  return run.backend==='desktop'&&run.state==='interrupted'&&run.reason!=='desktop_interrupted'
}
function status(){
  let current=true
  try{checkSettings()}catch{current=false}
  const list=[...runs.values()]
  return {running:true,node:process.version,executable:process.execPath,current,version,
    active:active.size,approvals:list.filter(r=>r.state==='needs_input'||r.phase==='awaiting_approval').length,
    reconnecting:list.filter(r=>r.phase==='reconnecting').length,recoverable:list.filter(canRecover).length}
}
function save(){
  fs.writeFileSync(journal+'.tmp',JSON.stringify([...runs.values()]),{mode:0o600})
  fs.renameSync(journal+'.tmp',journal)
}
function update(run,state,fields={}){
  if(!['running','needs_input'].includes(state))fields=finish(run,fields)
  if((state==='needs_input')!==(run.state==='needs_input')){
    markPending(run.run_id,state==='needs_input')
  }
  if(state!=='needs_input'){
    delete run.pending_count
    delete run.action
    delete run.approval_ui
  }
  projects.get(key(run.harness,run.cwd))?.then(app=>{
    if(!app.log)return
    app.log([state,'run_id='+run.run_id,'model='+run.model].join(' '))
    if(state==='needs_input'){
      app.log('待审批 '+fields.pending_count+' 项')
      for(const line of fields.action.split('\n'))app.log(line)
    }
  },()=>{})
  Object.assign(run,fields,{state,updated:new Date().toISOString()})
  if(run.started&&!['running','needs_input'].includes(state)){
    run.duration_ms=Math.max(0,Date.parse(run.updated)-Date.parse(run.started))
  }else delete run.duration_ms
  save()
  events.emit('change')
}
function needsInput(run){
  const task=active.get(run.run_id)
  const p=task.pending[0]
  const dialog=!task.manual&&p.options.some(o=>o.kind==='allow_once')
  const script=path.join(root,'approve.cmd').replaceAll("'","''")
  update(run,'needs_input',{pending_count:task.pending.length,approval_ui:dialog?'dialog':'console',
    action:dialog?'请查看 Agent Baton 审批弹窗。':"请通知用户在 PowerShell 中亲自逐项审批，处理后继续 baton_wait。\n& '"+script+"' "+run.run_id})
  if(!dialog||task.dialog||p.sending)return
  const ctrl=task.dialog=new AbortController()
  const {run_id,harness,model}=run
  void askOnce({harness,model,run_id,...p.detail},ctrl.signal).catch(()=>null).then(async allow=>{
    if(ctrl.signal.aborted)return
    task.dialog=null
    if(allow!==null){
      try{return await dispatch('decide',{run_id,id:p.id,allow})}
      catch{if(!active.has(run_id)||task.pending[0]!==p)return}
    }
    // A closed or unavailable dialog must never grant permission.
    task.manual=true
    needsInput(run)
  })
}
async function project(cwd,harness){
  if(harness==='codebuddy')check()
  const id=key(harness,cwd)
  const job=projects.get(id)
  if(job && (await job).dead && projects.get(id)===job)projects.delete(id)
  if(!projects.has(id)){
    const dsh=settings.dsh
    if(harness==='dsh'&&!['acp','desktop'].includes(dsh?.backend??'acp'))throw Error('无效的 DSH 后端')
    const app=harness==='codebuddy'?new CodeBuddy(cwd):dsh?.backend==='desktop'
      ?new Desktop(cwd,{...dsh.desktop,enabled:dsh.enabled}):new DeepSeek(cwd)
    projects.set(id,app.start().catch(e=>{app.stop();projects.delete(id);throw e}))
  }
  return projects.get(id)
}
function get(id){
  const run=runs.get(id)
  if(!run)throw Error('Unknown run_id')
  return run
}
// Never re-submit. An interrupted native turn can be reattached only after
// the bridge proves that this request belongs to this exact session.
async function recheck(run){
  if(!canRecover(run))return
  if(rechecks.has(run.run_id))return rechecks.get(run.run_id)
  const lock=key(run.harness,run.session_id)
  if(busy.has(lock))return
  const job=(async()=>{
    let result
    try{result=await inspectDesktop(run)}catch{return}
    if(!canRecover(run)||busy.has(lock))return
    if(result?.state==='interrupted'&&result.reason==='desktop_interrupted'){
      update(run,'interrupted',{...result,error:'桌面历史确认本轮已中断，未重新发送。'})
      return
    }
    if(!['running','turn_ended','cancelled','incomplete'].includes(result?.state))return
    update(run,result.state,{reason:undefined,error:undefined,phase:undefined,...result,recovered:true})
    if(result.state==='running')void executeDesktop(run)
  })()
  rechecks.set(run.run_id,job)
  try{await job}finally{rechecks.delete(run.run_id)}
}
function wait(ids,ms,signal,progress){
  if(!Array.isArray(ids)||!ids.length||ids.length>100)throw Error('Invalid run_ids')
  const list=ids.map(get)
  return new Promise(resolve=>{
    const finish=value=>{
      clearTimeout(timer)
      signal.removeEventListener('abort',abort)
      events.off('change',inspect)
      resolve(value)
    }
    const abort=()=>finish({state:'detached'})
    const checking=new Set(list.filter(canRecover))
    const inspect=()=>{
      const run=list.find(r=>!checking.has(r)&&r.state!=='running'&&!waitingForDialog(r))
      if(run)finish(run)
    }
    const timer=setTimeout(()=>finish({state:'wait_timeout',run_ids:ids,
      progress:progress?list.map(r=>({run_id:r.run_id,phase:checking.has(r)?'rechecking':r.approval_ui==='dialog'?'awaiting_dialog':r.phase||'running',
        tools_started:active.get(r.run_id)?.tools||r.tools_started||0,
        pending_count:r.pending_count||(['awaiting_approval','awaiting_user'].includes(r.phase)?1:0)})):undefined
    }),Math.min(3600000,Math.max(1,Number(ms)||240000)))
    signal.addEventListener('abort',abort,{once:true})
    events.on('change',inspect)
    if(signal.aborted)return abort()
    for(const run of checking){
      const done=()=>{checking.delete(run);inspect()}
      void recheck(run).then(done,done)
    }
    inspect()
  })
}
async function executeDesktop(run,message){
  const lock=key(run.harness,run.session_id)
  busy.add(lock)
  const admitted=Promise.withResolvers()
  active.set(run.run_id,{pending:[],admitted:admitted.promise})
  if(message===undefined)admitted.resolve()
  try{
    const result=await followDesktop(run,message,fields=>{
      update(run,'running',fields)
      admitted.resolve()
    })
    update(run,result.state,{...result,phase:undefined})
  }catch(e){update(run,'interrupted',{phase:undefined,reason:'desktop_unconfirmed',error:e.message})}
  finally{
    admitted.resolve()
    active.delete(run.run_id)
    busy.delete(lock)
  }
}
async function execute(run,conn,message,app,shouldOpen){
  let text='',clipped=false
  function show(){
    if(!shouldOpen||process.platform!=='win32')return
    shouldOpen=false
    app.open()
  }
  const failed=new Set(),observed=evidence()
  const receipt=()=>({...replyFields(text,true,clipped),...observed.fields(),tools_started:task.tools,
    actual_model:null,failed_tools:failed.size})
  const {sessionId}=conn
  const task={conn,tools:0,pending:[],manual:process.platform!=='win32'||(app.options.approvalDialog??settings.approvalDialog)===false}
  active.set(run.run_id,task)
  try{
    const result=await conn.rpc('session/prompt',{sessionId,prompt:[{type:'text',text:message}]},async (m,control)=>{
      if(m.id!=null||['tool_call','agent_message_chunk'].includes(m.params?.update?.sessionUpdate))show()
      if(m.id!=null){
        if(m.method!=='session/request_permission'){
          await control({id:m.id,error:{code:-32601,message:'Unsupported request'}})
          return
        }
        // Leave the permission decision to an interactive local operator.
        const t=m.params.toolCall
        task.pending.push({id:m.id,options:m.params.options??[],detail:{cwd:run.cwd,session_id:sessionId,title:t?.title,input:t?.rawInput}})
        needsInput(run)
        return
      }
      const u=m.params?.update
      if(u?.sessionUpdate==='tool_call')task.tools++
      if(u?.sessionUpdate==='agent_message_chunk'&&u.content?.type==='text'){
        text+=u.content.text
        if(text.length>replyLimit*2){clipped=true;text=text.slice(-replyLimit*2)}
      }
      if(u?.status==='failed')failed.add(u.toolCallId)
      if(u?.sessionUpdate==='tool_call'||u?.sessionUpdate==='tool_call_update'){
        if(u.rawInput)observed.tool(u.toolCallId,u.title,u.rawInput)
        observed.result(u.toolCallId,u.status,u.rawOutput)
        for(const item of u.content||[])if(item.type==='diff')observed.diff(item.path)
      }
    })
    show()
    const reason=result?.stopReason
    update(run,reason==='cancelled'?'cancelled':reason==='end_turn'?'turn_ended':'incomplete',
      {reason,...receipt()})
  }catch(e){
    const lost=['EPIPE','ECONNRESET','ECONNREFUSED','ETIMEDOUT'].includes(e.code??e.cause?.code)||
      /断开|stream ended|terminated|fetch failed/i.test(e.message)
    update(run,'interrupted',{...receipt(),reason:lost?'connection_lost':'adapter_interrupted',error:e.message,
      next:'未确认执行结果。请先核对助手原会话和实际文件，勿自动重发。'})
  }
  finally{task.dialog?.abort();active.delete(run.run_id);busy.delete(key(run.harness,sessionId))}
}
async function dispatch(name,a,signal,requestId){
  switch(name){
    case 'status':return a.tasks?{...status(),tasks:[...active].map(([run_id,t])=>({
      run_id,tools:t.tools??get(run_id).tools_started??0
    }))}:status()
    case 'recover':{
      const targets=[...runs.values()].filter(canRecover).slice(-10)
      await Promise.all(targets.map(recheck))
      return {checked:targets.length,recovered:targets.filter(r=>r.recovered&&!canRecover(r)).length,active:active.size}
    }
    case 'models':
    case 'send':{
      checkSettings()
      if(name==='send'&&(typeof a.message!=='string'||!a.message.trim()))throw Error('Missing message')
      if(!path.isAbsolute(a.cwd))throw Error('Use an absolute project directory')
      const cwd=fs.realpathSync.native(a.cwd)
      if(!fs.statSync(cwd).isDirectory())throw Error('Not a directory')
      if(a.session_id!==undefined && (typeof a.session_id!=='string'||!/^[a-zA-Z0-9_-]{1,128}$/.test(a.session_id)))throw Error('Invalid session id')
      const previous=a.session_id&&[...runs.values()].reverse().find(r=>r.session_id===a.session_id&&r.cwd===cwd)
      if(a.model!==undefined&&(typeof a.model!=='string'||!a.model.trim()))throw Error('Invalid model')
      if(a.effort!==undefined&&!efforts.includes(a.effort))throw Error('Invalid effort')
      if(a.context_window!==undefined&&!['default','highest','lowest'].includes(a.context_window)&&
        (!['string','number'].includes(typeof a.context_window)||!tokens(a.context_window)))throw Error('Invalid context_window')
      const order=routes(a,settings,previous?.harness)
      if(previous?.harness==='dsh'&&(previous.backend??'acp')!==(settings.dsh?.backend??'acp'))
        throw Error('请使用原 DeepSeek 后端续聊')
      const lock=key(order[0],a.session_id)
      if(a.session_id && busy.has(lock))throw Error('Session busy')
      if(a.session_id)busy.add(lock)
      try{
        const selected=await prepare(order,h=>project(cwd,h),{
          session_id:a.session_id,model:a.model?.trim(),list:name==='models'
        },settings.routing,signal)
        signal.throwIfAborted()
        if(selected.issue){busy.delete(lock);return selected.issue}
        const {harness,app,conn,skipped}=selected
        const cfg=app.options
        const backend=harness==='dsh'?(app.desktop?'desktop':'acp'):undefined
        if(name==='models'){
          busy.delete(lock)
          return {harness,backend,skipped,session_id:conn.sessionId,current:conn.current,default_model:cfg.defaultModel||null,
            unavailable_providers:conn.unavailable,
            capabilities:a.details?capabilities(conn):undefined,
            models:a.details?conn.models:conn.models.map(({id,name,provider,providerName})=>({id,name,provider,providerName}))}
        }
        const defaults=a.session_id
          ?(previous?.model===conn.current?previous.preferences??{}:{})
          :{effort:cfg.defaultEffort,context_window:cfg.defaultContextWindow}
        const preferences={effort:a.effort??defaults.effort??'default',
          context_window:a.context_window??defaults.context_window??'default'}
        const issue=await configure(conn,preferences)
        signal.throwIfAborted()
        if(issue){busy.delete(lock);return {...issue,harness,skipped}}
        const {effort,context_window}=capabilities(conn)
        checkSettings()
        if(app.desktop){
          await conn.open()
          signal.throwIfAborted()
          checkSettings()
        }
        const run_id=requestId??randomUUID()
        if(!/^[a-f0-9-]{36}$/.test(run_id)||runs.has(run_id))throw Error('无效或重复的请求编号，请先核对任务历史。')
        const run={harness,backend,skipped,effort,context_window,preferences,run_id,session_id:conn.sessionId,model:conn.current,
          requested_model:a.model??null,cwd,started:new Date().toISOString(),
          ...(harness==='codebuddy'?app.webInfo():{})}
        runs.set(run.run_id,run)
        update(run,'running')
        if(app.desktop)void executeDesktop(run,a.message)
        else{
          busy.add(key(harness,conn.sessionId))
          void execute(run,conn,a.message,app,cfg.openWeb!==false&&!a.session_id)
        }
        return {...run,next:'仅确认已受理。立即调用 baton_wait 等待此 run_id，超时继续等待。遇到 needs_input 立即告知用户。'}
      }catch(e){busy.delete(lock);throw e}
    }
    case 'wait':return wait(a.run_ids,a.timeout_ms,signal,a.progress)
    case 'result':return resultPage(get(a.run_id),a)
    case 'history':{
      const cwd=a.cwd&&fs.existsSync(a.cwd)?fs.realpathSync.native(a.cwd):a.cwd
      if(a.native_sessions){
        checkSettings()
        if(a.harness!=='dsh'||settings.dsh?.backend!=='desktop'||!path.isAbsolute(a.cwd??''))
          throw Error('原生会话查询需要 DSH 桌面模式、harness=dsh 和绝对项目目录。')
        return (await project(cwd,'dsh')).sessions()
      }
      const matching=[...runs.values()].reverse().filter(x=>(!cwd||x.cwd===cwd)&&(!a.harness||x.harness===a.harness))
      return matching.filter((x,i)=>i<20||active.has(x.run_id)).map(({summary,reply_digest,tests,changed_files,reported_diffs,...x})=>waitingForDialog(x)
          ?{...x,state:'awaiting_dialog',action:'本机弹窗由用户处理。保持 baton_wait，勿结束对话。'}:x)
    }
    case 'open':{
      checkSettings()
      const run=get(a.run_id)
      if(run.harness!=='codebuddy')throw Error('该助手 暂不支持 baton_open，请使用 baton_wait 获取结果。')
      const app=await project(run.cwd,run.harness)
      app.open()
      return {...app.webInfo(),session_id:run.session_id}
    }
    case 'cancel':{
      const r=get(a.run_id),task=active.get(r.run_id)
      if(!task)return r
      if(r.backend==='desktop'){
        await task.admitted
        if(!active.has(r.run_id))return r
        const result=await cancelDesktop(r)
        return {...result,run_id:r.run_id}
      }
      await task.conn.control({method:'session/cancel',params:{sessionId:r.session_id}})
      return {state:'cancel_requested',run_id:r.run_id}
    }
    case 'inspect':
    case 'decide':{
      const task=active.get(a.run_id),p=task?.pending[0]
      if(!p)throw Error('该任务当前没有待审批请求，请用 baton_wait 检查状态。')
      if(name==='inspect')return {id:p.id,detail:p.detail,pending_count:task.pending.length}
      if(a.id!==p.id)throw Error('审批请求已变化，请重新查看。')
      const opt=p.options.find(o=>o.kind===(a.allow?'allow_once':'reject_once'))
      if(a.allow&&!opt)throw Error('No allow_once option')
      if(p.sending)throw Error('Decision in progress')
      p.sending=true
      const outcome=opt?{outcome:'selected',optionId:opt.optionId}:{outcome:'cancelled'}
      try{await task.conn.control({id:p.id,result:{outcome}})}
      catch(e){p.sending=false;throw e}
      if(active.has(a.run_id)){
        task.dialog?.abort()
        task.dialog=null
        task.pending.shift()
        if(task.pending.length)needsInput(get(a.run_id))
        else update(get(a.run_id),'running')
      }
      return {accepted:true,pending_count:get(a.run_id).pending_count||0}
    }
    case 'shutdown':
      retire()
      return {stopping:true}
    default:throw Error('Unknown tool')
  }
}

function waitingForDialog(run){
  return run.approval_ui==='dialog'&&settings.waiting?.duringApproval!==false
}
let last=Date.now(),calls=0,closing=false
function retire(){
  if(active.size||busy.size||rechecks.size||calls>1)throw Error('Still running')
  closing=true
  setTimeout(close,100)
}
function restartBeforeDispatch(name,args){
  if(closing)return true
  if(!needsCurrentSettings(name,args))return false
  try{checkSettings();return false}
  catch{
    // An updated client can replace an idle host. Existing work must retain
    // its original credentials and owner until the turn has finished.
    try{retire()}
    catch{throw Error('旧配置仍有任务或请求进行中。请先等待或取消原任务，完成后再使用新配置。')}
    return true
  }
}
const server=net.createServer(socket=>{
  socket.on('error',()=>{})
  const ctrl=new AbortController()
  socket.on('close',()=>ctrl.abort())
  const challenge=nonce()
  socket.setTimeout(10000,()=>socket.destroy())
  const lines=createInterface({input:socket}).on('error',()=>socket.destroy())
  lines.once('line',client=>{
    if(!/^[a-f0-9]{64}$/.test(client))return socket.destroy()
    socket.write(challenge+' '+sign('host:'+client+challenge)+'\n')
    lines.once('line',async line=>{
      socket.setTimeout(0)
      calls++
      let probe=false
      try{
        const {body,mac}=JSON.parse(line)
        if(sign('client:'+client+challenge+body)!==mac)return socket.destroy()
        const {name,args,requestId}=JSON.parse(body)
        probe=name==='status'
        if(restartBeforeDispatch(name,args))return socket.end(JSON.stringify({restarting:true})+'\n')
        const data=await dispatch(name,args,ctrl.signal,requestId)
        socket.end(JSON.stringify({data})+'\n')
      }catch(e){socket.end(JSON.stringify({error:e.message})+'\n')}
      finally{calls--;if(!probe)last=Date.now()}
    })
  })
})
async function close(){
  closing=true
  server.close()
  for(const job of projects.values())(await job.catch(()=>null))?.stop()
  process.exit()
}
server.on('error',()=>process.exit(1))
if(process.platform!=='win32')sign=initHost()
server.listen(pipe,()=>{
  if(process.platform==='win32')sign=initHost()
  const saved=loadHistory(journal)
  if(saved.length){
    for(const r of saved){
      if(r.backend==='desktop'&&r.state==='running'){
        runs.set(r.run_id,r)
        void executeDesktop(r)
        continue
      }
      if(r.state==='needs_input')markPending(r.run_id,false)
      if(['running','needs_input'].includes(r.state))Object.assign(r,{state:'interrupted',reason:'host_restarted',
        error:'原 ACP 进程已断开，未重新发送。请核对原会话与实际文件后再决定是否续聊。',
        action:undefined,pending_count:undefined,approval_ui:undefined})
      r.harness??='codebuddy'
      runs.set(r.run_id,r)
    }
    save()
  }
  setInterval(()=>{if(!calls&&!active.size&&Date.now()-last>idle)void close()},30000).unref()
})
