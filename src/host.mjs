import {configure,capabilities,efforts,tokens} from './options.mjs'
import fs from 'node:fs'
import path from 'node:path'
import net from 'node:net'
import {createInterface} from 'node:readline'
import {randomUUID} from 'node:crypto'
import {EventEmitter} from 'node:events'
import {CodeBuddy} from './codebuddy.mjs'
import {pipe,dir,idle,sign,nonce,check,settings} from './config.mjs'
import {routes,prepare} from './routing.mjs'
import {WorkBuddy} from './workbuddy.mjs'

const key=(harness,id)=>JSON.stringify([harness,id])
const projects=new Map(),runs=new Map(),active=new Map(),busy=new Set()
const events=new EventEmitter()
events.setMaxListeners(0)
const journal=path.join(dir,'runs.json')
function save(){
  fs.writeFileSync(journal+'.tmp',JSON.stringify([...runs.values()]),{mode:0o600})
  fs.renameSync(journal+'.tmp',journal)
}
function update(run,state,fields={}){
  projects.get(key(run.harness,run.cwd))?.then(app=>app.log([state,run.run_id,run.model].join(' ')),()=>{})
  Object.assign(run,fields,{state,updated:new Date().toISOString()})
  save()
  events.emit('change')
}
async function project(cwd,harness){
  if(harness==='codebuddy')check()
  const id=key(harness,cwd)
  const job=projects.get(id)
  if(job && (await job).dead && projects.get(id)===job)projects.delete(id)
  if(!projects.has(id)){
    const app=harness==='workbuddy'?new WorkBuddy(cwd):new CodeBuddy(cwd)
    projects.set(id,app.start().catch(e=>{app.stop();projects.delete(id);throw e}))
  }
  return projects.get(id)
}
function get(id){
  const run=runs.get(id)
  if(!run)throw Error('Unknown run_id')
  return run
}
function wait(ids,ms,signal){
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
    const inspect=()=>{
      const run=list.find(r=>r.state!=='running')
      if(run)finish(run)
    }
    const timer=setTimeout(()=>finish({state:'wait_timeout',run_ids:ids}),Math.min(3600000,Math.max(1,Number(ms)||240000)))
    signal.addEventListener('abort',abort,{once:true})
    events.on('change',inspect)
    signal.aborted?abort():inspect()
  })
}
async function execute(run,conn,message,app,shouldOpen){
  let text=''
  function show(){
    if(!shouldOpen||process.platform!=='win32')return
    shouldOpen=false
    app.open()
  }
  const failed=new Set(),files=new Set()
  const {sessionId}=conn
  const task={conn}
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
        task.pending={id:m.id,options:m.params.options,detail:{cwd:run.cwd,session_id:sessionId,title:t?.title,input:t?.rawInput}}
        update(run,'needs_input',{action:'请在 MCP 目录运行 approve.cmd '+run.run_id+' 查看并处理本次授权。'})
        return
      }
      const u=m.params?.update
      if(u?.sessionUpdate==='agent_message_chunk'&&u.content?.type==='text')text=(text+u.content.text).slice(-4000)
      if(u?.status==='failed')failed.add(u.toolCallId)
      if(u?.sessionUpdate==='tool_call'||u?.sessionUpdate==='tool_call_update'){
        for(const item of u.content||[])if(item.type==='diff'&&item.path)files.add(item.path)
      }
    })
    show()
    app.checkResult?.(result,text)
    const reason=result?.stopReason
    update(run,reason==='cancelled'?'cancelled':reason==='end_turn'?'turn_ended':'incomplete',
      {reason,summary:text,failed_tools:failed.size,reported_diffs:[...files].slice(0,60),action:undefined})
  }catch(e){update(run,'interrupted',{error:e.message,action:undefined})}
  finally{active.delete(run.run_id);busy.delete(key(run.harness,sessionId))}
}
async function dispatch(name,a,signal){
  switch(name){
    case 'models':
    case 'send':{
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
        if(name==='models'){
          busy.delete(lock)
          return {harness,skipped,session_id:conn.sessionId,current:conn.current,default_model:cfg.defaultModel||null,
            capabilities:a.details?capabilities(conn):undefined,
            models:a.details?conn.models:conn.models.map(({id,name})=>({id,name}))}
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
        const run={harness,skipped,effort,context_window,preferences,run_id:randomUUID(),session_id:conn.sessionId,model:conn.current,cwd,web_url:harness==='codebuddy'?app.url:undefined}
        runs.set(run.run_id,run)
        update(run,'running')
        busy.add(key(harness,conn.sessionId))
        void execute(run,conn,a.message,app,cfg.openWeb!==false&&!a.session_id)
        return run
      }catch(e){busy.delete(lock);throw e}
    }
    case 'wait':return wait(a.run_ids,a.timeout_ms,signal)
    case 'history':{
      const cwd=a.cwd&&fs.existsSync(a.cwd)?fs.realpathSync.native(a.cwd):a.cwd
      return [...runs.values()].filter(x=>(!cwd||x.cwd===cwd)&&(!a.harness||x.harness===a.harness))
        .slice(-20).reverse().map(({summary,...x})=>x)
    }
    case 'open':{
      const run=get(a.run_id)
      if(run.harness==='workbuddy')throw Error('WorkBuddy 暂不支持 baton_open，请使用 baton_wait 获取结果。')
      const app=await project(run.cwd,run.harness)
      app.open()
      return {web_url:app.url,session_id:get(a.run_id).session_id}
    }
    case 'cancel':{
      const r=get(a.run_id),task=active.get(r.run_id)
      if(!task)return r
      await task.conn.control({method:'session/cancel',params:{sessionId:r.session_id}})
      return {state:'cancel_requested',run_id:r.run_id}
    }
    case 'inspect':
    case 'decide':{
      const task=active.get(a.run_id),p=task?.pending
      if(!p)throw Error('No pending request')
      if(name==='inspect')return {id:p.id,detail:p.detail}
      if(a.id!==p.id)throw Error('Request changed')
      const opt=p.options.find(o=>o.kind===(a.allow?'allow_once':'reject_once'))
      if(a.allow&&!opt)throw Error('No allow_once option')
      if(p.sending)throw Error('Decision in progress')
      p.sending=true
      const outcome=opt?{outcome:'selected',optionId:opt.optionId}:{outcome:'cancelled'}
      try{await task.conn.control({id:p.id,result:{outcome}})}
      catch(e){p.sending=false;throw e}
      if(task.pending===p&&active.has(a.run_id)){
        task.pending=null
        update(get(a.run_id),'running',{action:undefined})
      }
      return {accepted:true}
    }
    case 'shutdown':
      if(active.size||busy.size)throw Error('Still running')
      setTimeout(close,100)
      return {stopping:true}
    default:throw Error('Unknown tool')
  }
}

let last=Date.now(),calls=0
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
      try{
        const {body,mac}=JSON.parse(line)
        if(sign('client:'+client+challenge+body)!==mac)return socket.destroy()
        const {name,args}=JSON.parse(body)
        const data=await dispatch(name,args,ctrl.signal)
        socket.end(JSON.stringify({data})+'\n')
      }catch(e){socket.end(JSON.stringify({error:e.message})+'\n')}
      finally{calls--;last=Date.now()}
    })
  })
})
async function close(){
  server.close()
  for(const job of projects.values())(await job.catch(()=>null))?.stop()
  process.exit()
}
server.on('error',()=>process.exit(1))
server.listen(pipe,()=>{
  if(fs.existsSync(journal)){
    for(const r of JSON.parse(fs.readFileSync(journal,'utf8'))){
      if(['running','needs_input'].includes(r.state))Object.assign(r,{state:'interrupted',action:undefined})
      r.harness??='codebuddy'
      runs.set(r.run_id,r)
    }
    save()
  }
  setInterval(()=>{if(!calls&&!active.size&&Date.now()-last>idle)void close()},30000).unref()
})
