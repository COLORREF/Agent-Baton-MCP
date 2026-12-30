import fs from 'node:fs'
import path from 'node:path'
import {randomUUID} from 'node:crypto'
import {serve,protocol} from './wire.mjs'
import {evidence,replyFields} from './receipt.mjs'

export const name='agent-baton-dsh'
export const inject=['workspaceRegistry','sessionController','agents','modelController','llm','sessionQuery']
const {version}=JSON.parse(fs.readFileSync(new URL('./package.json',import.meta.url),'utf8'))
const modelId=({provider,model})=>encodeURIComponent(provider)+'/'+model
function fail(publicMessage){throw Object.assign(Error(publicMessage),{publicMessage})}
const directory=cwd=>{
  if(typeof cwd!=='string'||!path.isAbsolute(cwd)||!fs.statSync(cwd).isDirectory())fail('需要绝对项目目录')
  return fs.realpathSync.native(cwd)
}
function pending(agent){
  return agent.status!=='idle'||agent.inbox?.hasPending
}
function messageSource(message){
  const source=message.source
  return ['user','retry'].includes(source?.kind)?source:null
}

// Rebuild a receipt from committed events. A new user turn must never become
// the answer to an earlier delegation, even across a bridge reload.
export function inspect(agent,{run_id,offset,receipt_v}){
  let seen=false,started=false,other=false,turn,ownedTurn,end,text='',failed=0,tools=0
  const approvals=new Set(),questions=new Set()
  const evidenceForTurn=evidence()
  let actual_model=null
  for(const {type,data} of agent.session.snapshotEvents(offset)){
    if(type==='turn/start')turn=data.turn
    if(type==='approval/asked')approvals.add(data.id)
    if(type==='approval/decided')approvals.delete(data.id)
    if(type==='agent/inbox/spliced'){
      for(const item of data.inserted){
        const source=messageSource(item)
        if(!source)continue
        if(source.rpcId===run_id)seen=true
        else if(seen)other=true
      }
    }
    if(type==='user/message'&&messageSource(data)){
      if(data.source.rpcId===run_id){
        seen=started=true
        ownedTurn=turn
      }else if(seen)other=true
    }
    if(started&&data.turn===ownedTurn){
      if(type==='assistant/message'){
        const parts=data.message.content
        const src=data.message.source
        actual_model=src?.provider&&src?.model?modelId(src):null
        text=parts.filter(p=>p.type==='text').map(p=>p.text).join('')
        for(const block of parts)if(block.type==='tool-call'){
          tools++
          evidenceForTurn.tool(block.id,block.name,block.arguments)
          if(block.name==='ask_user_question')questions.add(block.id)
        }
      }
      if(type==='tool/result'){
        const id=data.message?.source?.callId??data.message?.toolCallId
        questions.delete(id)
        evidenceForTurn.result(id,data.message?.isError?'failed':'completed',data.meta)
        if(Array.isArray(data.meta?.diffs))for(const diff of data.meta.diffs)evidenceForTurn.diff(diff?.path)
        if(data.message?.isError)failed++
      }
    }
    if(started&&type==='turn/end'&&data.turn===ownedTurn){
      end=data.reason?.kind
      break
    }
  }
  if(!seen)return {state:'interrupted',reason:'request_not_found'}
  if(!end&&agent.status!=='idle'){
    const phase=approvals.size?'awaiting_approval':questions.size?'awaiting_user':'running'
    return {state:'running',phase,user_intervened:other,tools_started:tools}
  }
  const fields={...replyFields(text,receipt_v===2),failed_tools:failed,tools_started:tools,
    ...evidenceForTurn.fields(),actual_model,user_intervened:other}
  if(end==='interrupted')return {...fields,state:'interrupted',reason:'desktop_interrupted'}
  if(end==='aborted')return {...fields,state:'cancelled',reason:'cancelled'}
  if(end==='completed'&&started)return {...fields,state:'turn_ended',reason:'end_turn'}
  if(end)return {...fields,state:'incomplete',reason:end}
  return {...fields,state:'interrupted',reason:'missing_turn_end'}
}

export function bridge(ctx){
  const registry=ctx.workspaceRegistry,controller=ctx.sessionController
  const instance=randomUUID(),claims=new Set(),waiters=new Map()
  const notify=id=>{for(const done of [...(waiters.get(id)||[])])done()}
  ctx.on('agent/status',({agent,status})=>{if(status==='idle')notify(agent.id)})
  ctx.on('session/event',(session,event)=>{
    if(['turn/end','approval/asked','approval/decided','assistant/message','tool/result'].includes(event.type))
      notify(session.header.id)
  })
  function sleep(id,signal){
    return new Promise(resolve=>{
      const set=waiters.get(id)??new Set()
      waiters.set(id,set)
      function done(){
        clearTimeout(timer)
        signal.removeEventListener('abort',done)
        set.delete(done)
        if(!set.size)waiters.delete(id)
        resolve()
      }
      const timer=setTimeout(done,45000)
      set.add(done)
      signal.addEventListener('abort',done,{once:true})
      if(signal.aborted)done()
    })
  }
  async function resolve(cwd,id,liveOnly=false){
    if(typeof id!=='string'||!id)fail('缺少桌面会话 ID')
    const ws=await registry.resolveByPath(cwd)
    if(!ws?.sessionIds.includes(id)||registry.archivedSessionIds.includes(id))fail('会话不属于该工作区或已归档')
    // Observing a run must never restart a cold Agent.
    if(!liveOnly){
      const result=await controller.resolveAgent(id)
      if(result?.error)fail('无法恢复此桌面会话')
    }
    const agent=ctx.agents.get(id)
    if(!agent&&liveOnly)return
    if(!agent)fail('无法恢复此桌面会话')
    verifyHeader(agent.session.header,cwd,id)
    return agent
  }
  function verifyHeader(header,cwd,id){
    if(header.id!==id||header.origin==='subagent'||directory(header.cwd)!==cwd)
      fail('会话目录不匹配或属于子 Agent')
  }
  // A passive read never resolves an Agent, starts a turn or resumes a queue.
  async function stored(cwd,id,a){
    if(!ctx.sessionQuery?.readSession)fail('当前桌面版本无法只读核对历史。')
    const {session,events}=await ctx.sessionQuery.readSession(id)
    verifyHeader(session,cwd,id)
    if(!Array.isArray(events)||a.offset>events.length)fail('无效的会话事件位置')
    const result=inspect({status:'idle',session:{snapshotEvents:n=>events.slice(n)}},a)
    return {...result,receipt_source:'desktop_history'}
  }
  async function catalog(agent){
    const result=await ctx.modelController.catalog()
    const models=result.groups.flatMap(group=>group.models.map(m=>({
      id:modelId({provider:group.id,model:m.id}),provider:group.id,providerName:group.name,
      model:m.id,name:m.name||m.id,efforts:m.reasoning?.efforts.map(e=>e.id)??[],
      defaultEffort:m.reasoning?.defaultEffort
    })))
    const current=agent?.model.current()??result.default
    return {models,current:current&&modelId(current),effort:current?.reasoningEffort,busy:!!agent&&pending(agent),
      unavailable:(result.failures||[]).map(x=>x.id)}
  }
  return async(method,a,signal)=>{
    if(method==='ping')return {protocol,instance,version,passiveHistory:!!ctx.sessionQuery?.readSession}
    const cwd=directory(a.cwd),id=a.session_id
    if(method==='models')return catalog(id?await resolve(cwd,id):null)
    if(method==='sessions'){
      const ws=await registry.resolveByPath(cwd)
      if(!ws)return []
      const allowed=new Set(ws.sessionIds)
      for(const archived of registry.archivedSessionIds)allowed.delete(archived)
      const {items}=await controller.list({},signal)
      return items.filter(item=>allowed.has(item.sessionId)&&item.origin!=='subagent')
        .slice(0,100).map(item=>({session_id:item.sessionId,updated:item.updatedAt,
          title:item.title??item.projections?.values?.sessionListMetadata?.title,running:item.running}))
    }
    if(method==='create'){
      const ws=await registry.resolveByPath(cwd)??await registry.create(cwd,path.basename(cwd))
      const {sessionId}=await controller.create({workspaceId:ws.id})
      return {session_id:sessionId}
    }
    if(!['send','wait','cancel','inspect'].includes(method)||!/^[-a-f0-9]{36}$/.test(a.run_id))fail('无效的桌面任务')
    const agent=await resolve(cwd,id,true)
    if(!agent){
      if(method!=='wait'&&method!=='inspect')fail('桌面会话未运行，无法发送或取消。请核对原会话。')
      if(!Number.isSafeInteger(a.offset)||a.offset<0)fail('无效的会话事件位置')
      return stored(cwd,id,a)
    }
    if(method==='send'){
      if(claims.has(id)||pending(agent))fail('Session busy')
      claims.add(id)
      try{
        if(typeof a.message!=='string'||!a.message.trim())fail('消息不能为空')
        const activity=await ctx.waterfall('workspace/session-activity',{sessionId:id},()=>Promise.resolve([]))
        if(activity.length)fail('Session busy')
        const {models}=await catalog(agent)
        const model=models.find(x=>x.id===a.model)
        if(!model)fail('桌面模型已不可用，未发送任务')
        if(a.effort&&!model.efforts.includes(a.effort))fail('不支持该思考等级')
        const selection={provider:model.provider,model:model.model,...a.effort?{reasoningEffort:a.effort}:{}}
        await ctx.llm.resolveCallConfig(selection)
        signal.throwIfAborted()
        if(pending(agent)||ctx.agents.get(id)!==agent)fail('Session busy')
        if(agent.session.snapshotEvents(0).some(e=>e.type==='user/message'&&e.data.source?.rpcId===a.run_id))
          fail('请求已存在，请恢复原任务')
        // Only touch this session. controller.selectModel also writes the global default.
        const current=agent.model.current()
        if(!current||modelId(current)!==a.model||a.effort&&a.effort!==current.reasoningEffort)
          agent.model.select(selection)
        const offset=agent.session.seq
        const admitted=await controller.prompt({sessionId:id,requestId:a.run_id,mode:'queue',
          content:[{type:'text',text:a.message}]},signal)
        if(!admitted?.accepted)fail('桌面未确认消息，请核对原会话')
        return {offset}
      }finally{claims.delete(id)}
    }
    if(!Number.isSafeInteger(a.offset)||a.offset<0||a.offset>agent.session.seq)fail('无效的会话事件位置')
    const result=inspect(agent,a)
    if(result.state!=='running'||method==='inspect')return result
    if(method==='cancel'){
      if(result.user_intervened)fail('会话已有其他输入，请在桌面版确认并手动停止')
      await controller.cancel({sessionId:id})
      return {state:'cancel_requested'}
    }
    if(result.phase!==(a.phase??'running'))return result
    await sleep(id,signal)
    return inspect(agent,a)
  }
}

export function apply(ctx){
  const handler=bridge(ctx)
  ctx.effect(()=>serve(handler,message=>ctx.logger?.warn(message)),'Agent Baton Desktop IPC')
}
