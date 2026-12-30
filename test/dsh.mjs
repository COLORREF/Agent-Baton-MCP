import {test} from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import {execFileSync} from 'node:child_process'
import {setTimeout as delay} from 'node:timers/promises'

test('DSH ACP models, effort, concurrent send/wait, approval, cancellation and resume',async t=>{
  const cwd=fs.mkdtempSync(path.join(os.tmpdir(),'baton-dsh-'))
  process.env.USERPROFILE=process.env.HOME=cwd
  const entry=path.join(cwd,'mock.mjs')
  process.env.BATON_CONFIG=path.join(cwd,'package.json')
  fs.writeFileSync(process.env.BATON_CONFIG,JSON.stringify({baton:{
    dsh:{enabled:true,entry,approvalDialog:false},dataDir:path.join(cwd,'data')
  }}))
  fs.writeFileSync(entry,`
import {createInterface} from 'node:readline'
import assert from 'node:assert/strict'
assert.deepEqual(process.argv.slice(2),['--profile','acp'])
const send=m=>console.log(JSON.stringify({jsonrpc:'2.0',...m}))
const pending=new Map()
let n=0
const configOptions=[{id:'model',currentValue:'flash',options:[{group:'deepseek',options:[{value:'flash'},{value:'pro'}]},{group:'custom',name:'External',options:[{value:'alt',name:'Pro'}]}]},
  {id:'reasoning_effort',currentValue:'low',options:[{value:'low'},{value:'high'}]}]
for await(const line of createInterface({input:process.stdin})){
  const {method,id,params:p,result}=JSON.parse(line)
  const reply=result=>send({id,result})
  if(method==='initialize')reply({protocolVersion:1})
  else if(method==='session/new')reply({sessionId:'s'+(++n),configOptions})
  else if(method==='session/resume')reply({configOptions})
  else if(method==='session/set_config_option'){
    configOptions.find(o=>o.id===p.configId).currentValue=p.value
    reply({configOptions})
  }else if(method==='session/prompt'){
    const sessionId=p.sessionId
    pending.set(sessionId,id)
    const text=p.prompt[0].text
    if(text==='ask')send({id:100,method:'session/request_permission',params:{sessionId,options:[{kind:'reject_once',optionId:'no'}]}})
    else if(text!=='wait'){
      if(text.startsWith('long-answer')){
        for(const update of [
          {sessionUpdate:'tool_call',toolCallId:'1',title:'bash',rawInput:{command:'pytest -k hiddenargument'}},
          {sessionUpdate:'tool_call_update',toolCallId:'1',status:'completed',rawOutput:{exitCode:1}},
          {sessionUpdate:'tool_call',toolCallId:'2',title:'edit',content:[{type:'diff',path:'src/example.py'}]},
          {sessionUpdate:'tool_call_update',toolCallId:'2',status:'failed'}
        ])send({method:'session/update',params:{sessionId,update}})
      }
      send({method:'session/update',params:{sessionId,update:{sessionUpdate:'agent_message_chunk',content:{type:'text',text}}}})
      reply({stopReason:'end_turn'})
    }
  }else if(method==='session/cancel')send({id:pending.get(p.sessionId),result:{stopReason:'cancelled'}})
  else if(id===100&&result.outcome.optionId==='no')send({id:pending.get('old'),result:{stopReason:'end_turn'}})
}
`)
  const {call}=await import('../src/client.mjs')
  const tasks=(...args)=>JSON.parse(execFileSync(process.execPath,['src/tasks.mjs',...args],{stdio:'pipe'}))
  assert.deepEqual(tasks('list').rows,[])
  assert.ok(!fs.existsSync(path.join(cwd,'data')))
  const wait=r=>call('wait',{run_ids:[r.run_id],timeout_ms:3000})
  t.after(async()=>{
    for(const r of await call('history'))if(['running','needs_input'].includes(r.state)){
      await call('cancel',{run_id:r.run_id})
      await wait(r)
    }
    await call('shutdown')
    await delay(500)
    fs.rmSync(cwd,{recursive:true,force:true,maxRetries:4})
  })
  const catalog=await call('models',{cwd,harness:'dsh'})
  assert.equal(catalog.current,'flash')
  assert.deepEqual(catalog.models.at(-1),{id:'alt',name:'Pro',provider:'custom',providerName:'External'})
  const a=await call('send',{cwd,message:'wait'})
  const b=await call('send',{cwd,message:'hello',model:'pro',effort:'highest'})
  assert.equal(b.model,'pro')
  assert.equal(b.effort,'high')
  assert.equal((await wait(b)).summary,'hello')
  const snapshot=tasks('list')
  assert.ok(snapshot.rows.find(r=>r.run_id===a.run_id).active)
  assert.ok(snapshot.rows.find(r=>r.run_id===b.run_id).duration_ms>=0)
  assert.throws(()=>tasks('cancel','wrong-host',a.run_id))
  assert.throws(()=>tasks('cancel',snapshot.host,b.run_id))
  assert.equal(tasks('cancel',snapshot.host,a.run_id).state,'cancel_requested')
  assert.equal((await wait(a)).state,'cancelled')
  const c=await call('send',{cwd,session_id:'old',message:'ask'})
  assert.equal((await wait(c)).approval_ui,'console')
  await call('decide',{run_id:c.run_id,id:100,allow:false})
  assert.equal((await wait(c)).state,'turn_ended')
  assert.equal((await wait(await call('send',{cwd,session_id:'old',message:'again'}))).summary,'again')
  const long='long-answer😀'+'世界'.repeat(3600)
  const {run_id}=await call('send',{cwd,message:long})
  const result=await wait({run_id})
  assert.equal(result.actual_model,null)
  assert.equal(result.summary_truncated,true)
  assert.equal(result.summary.length,4000)
  assert.equal(result.failed_tools,1)
  assert.deepEqual(result.changed_files,['src/example.py'])
  assert.deepEqual(result.tests,[{runner:'pytest',status:'failed',exit_code:1}])
  assert.ok(!JSON.stringify(result).includes('hiddenargument'))
  assert.ok(!JSON.stringify(await call('history')).includes('long-answer'))
  assert.ok(!JSON.stringify(tasks('list')).includes('long-answer'))
  assert.equal(tasks('reply',snapshot.host,run_id).text,long)
  const first=await call('result',{run_id,limit:12})
  assert.equal(first.text,'long-answer😀')
  const next=JSON.parse(execFileSync(process.execPath,['src/cli.mjs','result','--run-id',run_id,'--offset',String(first.next_offset)]))
  assert.equal(next.next_offset,null)
  assert.equal(first.text+next.text,long)
  await assert.rejects(call('result',{run_id,limit:16001}),/limit/)
  const {dir}=await import('../src/config.mjs')
  assert.ok(!fs.readFileSync(path.join(dir,'runs.json'),'utf8').includes('long-answer'))
  fs.writeFileSync(path.join(dir,'reply-'+run_id+'.txt'),'changed')
  await assert.rejects(call('result',{run_id}),/已更改/)
})
