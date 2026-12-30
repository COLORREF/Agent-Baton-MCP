// The default probe must not create a host, a workspace or a desktop session.
import fs from 'node:fs'
import path from 'node:path'
import {call} from './client.mjs'
import {dir,settings,version} from './config.mjs'
import {pluginStatus} from './desktop-plugin.mjs'
import {protocol,request} from '../plugins/agent-baton-dsh/wire.mjs'

function journalStatus(){
  const file=path.join(dir,'runs.json')
  const rows=fs.existsSync(file)?JSON.parse(fs.readFileSync(file,'utf8')):[]
  if(!Array.isArray(rows)||rows.some(r=>!r?.run_id||!r.state))throw Error()
  const interrupted=rows.filter(r=>r.state==='interrupted').sort((a,b)=>String(a.updated).localeCompare(String(b.updated)))
  return {count:rows.length,unfinished:rows.filter(r=>['running','needs_input'].includes(r.state)).length,
    interrupted:interrupted.length,reason:interrupted.at(-1)?.reason,
    recoverable:interrupted.filter(r=>r.backend==='desktop'&&r.reason!=='desktop_interrupted').length}
}
async function probe(fn){
  try{return await fn()}catch(e){
    return {error:['ENOENT','ECONNREFUSED'].includes(e.code)?'offline':
      ['EACCES','EPERM'].includes(e.code)?'denied':e.name==='TimeoutError'||e.code==='ETIMEDOUT'?'timeout':'failed'}
  }
}
const [host,history,plugin,bridge]=await Promise.all([
  probe(()=>call('status',{},AbortSignal.timeout(2500),false)),
  probe(journalStatus),probe(pluginStatus),probe(()=>request('ping',{},2000))
])
const report={version,protocol,host,history,plugin,bridge}
if(process.argv.includes('--catalog')&&settings.dsh?.backend==='desktop'&&settings.dsh.enabled&&bridge.protocol===protocol){
  report.catalog=await probe(async()=>{
    const {models,unavailable}=await request('models',{cwd:process.cwd()},12000)
    const selected=settings.dsh.desktop?.defaultModel
    return {count:models.length,missing:!!selected&&!models.some(m=>m.id===selected),failed:unavailable?.length??0}
  })
}
console.log(JSON.stringify(report))
