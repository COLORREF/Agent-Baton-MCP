import fs from 'node:fs'
import path from 'node:path'
import {createHash} from 'node:crypto'
import {dir} from './config.mjs'

const digest=text=>createHash('sha256').update(text).digest('hex')
function file(id){
  if(!/^[a-f0-9-]{36}$/.test(id))throw Error('无效的任务编号')
  return path.join(dir,'reply-'+id+'.txt')
}

// Keep long messages out of the hot journal, history, and default MCP response.
// Failure to cache a long answer must never turn a finished run into a retry.
export function finish(run,fields){
  const {reply_text,...data}=fields
  const notes=['verify_workspace']
  if(data.failed_tools)notes.push('failed_tools')
  if(data.user_intervened)notes.push('additional_input')
  if(!data.tests?.length)notes.push('tests_unknown')
  if(data.tests?.some(t=>t.status==='failed'))notes.push('test_command_failed')
  if(data.actual_model&&data.actual_model!==run.model)notes.push('model_changed')
  if(data.evidence_truncated)notes.push('partial_evidence')
  data.review=notes
  data.reply_available=false
  data.reply_digest=undefined
  if(typeof reply_text==='string'&&data.summary_truncated){
    try{
      const target=file(run.run_id)
      fs.writeFileSync(target+'.tmp',reply_text,{flag:'wx',mode:0o600})
      fs.renameSync(target+'.tmp',target)
      data.reply_available=true
      data.reply_digest=digest(reply_text)
    }catch{notes.push('reply_not_saved')}
  }else if(data.summary_truncated===false)data.reply_available=true
  return data
}

export function readReply(run){
  if(['running','needs_input'].includes(run.state))throw Error('任务尚未结束，请继续 baton_wait。')
  let text=run.summary??''
  if(run.reply_digest){
    try{
      const target=file(run.run_id)
      const stat=fs.lstatSync(target)
      if(!stat.isFile()||stat.size>1024000)throw Error()
      text=fs.readFileSync(target,'utf8')
      if(digest(text)!==run.reply_digest)throw Error()
    }catch{throw Error('本地长回复缺失或已更改，请核对助手原会话。')}
  }
  return text
}

export function resultPage(run,{offset=0,limit=8000}){
  if(!Number.isSafeInteger(offset)||offset<0||!Number.isSafeInteger(limit)||limit<1||limit>16000)
    throw Error('offset 必须是非负整数，limit 范围为 1 到 16000。')
  const chars=Array.from(readReply(run))
  if(offset>chars.length)throw Error('offset 超出已保存的回复范围。')
  const next=offset+limit
  return {run_id:run.run_id,state:run.state,offset,total:chars.length,
    next_offset:next<chars.length?next:null,text:chars.slice(offset,next).join(''),
    coverage:!run.reply_available?'summary_only':run.reply_truncated?'tail':'full'}
}
