// Local settings window only. Never start a host or reattach a conversation.
import path from 'node:path'
import {dir,loadHistory} from './config.mjs'
import {call} from './client.mjs'
import {readReply} from './results.mjs'

const [, ,action,owner,id]=process.argv
try{
  const host=path.basename(dir)
  const status=action==='reply'?{}:await call('status',{tasks:true},AbortSignal.timeout(2500),false)
  const live=new Map(status.tasks?.map(t=>[t.run_id,t.tools]))
  if(action==='list'){
    const records=loadHistory(path.join(dir,'runs.json')).reverse()
    const rows=records.map(r=>{
      const active=live.has(r.run_id)&&['running','needs_input'].includes(r.state)
      return {run_id:r.run_id,session_id:r.session_id,cwd:r.cwd,harness:r.harness,model:r.model,
        backend:r.backend,phase:r.phase,state:r.state,started:r.started,updated:r.updated,
        duration_ms:r.duration_ms,tools:live.get(r.run_id)??r.tools_started,active,
        requested_model:r.requested_model,actual_model:r.actual_model,user_intervened:r.user_intervened,
        tests:r.tests,changed_files:r.changed_files,evidence_truncated:r.evidence_truncated,
        reply_available:r.reply_available,summary_truncated:r.summary_truncated,reply_truncated:r.reply_truncated,
        summary:r.summary,error:r.error,reason:r.reason,failed_tools:r.failed_tools}
    })
    console.log(JSON.stringify({host,version:status.version,current:status.current,online:!!status.running,
      supported:!!status.tasks,rows}))
  }else if(action==='reply'){
    const run=host===owner&&loadHistory(path.join(dir,'runs.json')).find(r=>r.run_id===id)
    if(!run)throw Error('无法定位原任务，请刷新。')
    console.log(JSON.stringify({text:readReply(run),partial:!!run.reply_truncated}))
  }else if(action==='cancel'){
    if(host!==owner||!live.has(id))throw Error('任务已结束、后台已更换或无法确认任务归属，请刷新。')
    const result=await call('cancel',{run_id:id},AbortSignal.timeout(8000),false)
    if(!result.state)throw Error('连接中断，请先刷新核对任务。')
    console.log(JSON.stringify({state:result.state}))
  }else throw Error('未知操作')
}catch(e){
  console.error(e instanceof SyntaxError?'配置或任务记录无法解析。':e.message)
  process.exitCode=1
}
