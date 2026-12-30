import {test} from 'node:test'
import assert from 'node:assert/strict'
import path from 'node:path'
import fs from 'node:fs'
import os from 'node:os'
import net from 'node:net'
import {once} from 'node:events'
import {randomUUID} from 'node:crypto'
import {createInterface} from 'node:readline'
import {setTimeout as delay} from 'node:timers/promises'
import {serve} from '../plugins/agent-baton-dsh/wire.mjs'

test('loss, restart and explicit recheck never replay work',async t=>{
  const cwd=fs.mkdtempSync(path.join(os.tmpdir(),'baton-recovery-'))
  process.env.USERPROFILE=process.env.HOME=process.env.DSH_HOME=cwd
  process.env.BATON_CONFIG=path.join(cwd,'package.json')
  fs.writeFileSync(process.env.BATON_CONFIG,'{}')
  const {call}=await import('../src/client.mjs')
  const {currentHost,initHost,dir,nonce}=await import('../src/config.mjs')
  const sign=initHost()
  let stop
  t.after(async()=>{
    await call('shutdown',{},undefined,false).catch(()=>{})
    if(stop)stop()
    await delay(400)
    fs.rmSync(cwd,{recursive:true,force:true,maxRetries:4})
  })
  await t.test('a lost admission reply identifies the original request and never retries send',async()=>{
    const observed=[]
    const fake=net.createServer(socket=>{
      const lines=createInterface({input:socket})
      lines.once('line',client=>{
        const challenge=nonce()
        socket.write(challenge+' '+sign('host:'+client+challenge)+'\n')
        lines.once('line',line=>{
          observed.push(JSON.parse(JSON.parse(line).body))
          socket.destroy()
        })
      })
    })
    fake.listen(currentHost.pipe)
    await once(fake,'listening')
    try{
      await assert.rejects(call('send',{cwd,message:'once'}),e=>
        e.message.includes(observed[0].requestId)&&e.message.includes('勿自动重发'))
      assert.equal(observed.length,1)
    }finally{fake.close();await once(fake,'close')}
  })

  const row=(state,backend='desktop')=>({run_id:randomUUID(),harness:'dsh',session_id:randomUUID(),cwd,state,backend})
  const completed=row('interrupted'),ongoing=row('interrupted'),unknown=row('interrupted')
  const acp=row('needs_input','acp'),intervened=row('interrupted')
  const records=[completed,ongoing,unknown,acp,intervened]
  fs.writeFileSync(path.join(dir,'runs.json'),JSON.stringify(records))
  const methods=[]
  let finish
  const blocked=new Promise(resolve=>{finish=resolve})
  stop=serve(async(method,args)=>{
    methods.push(method)
    assert.equal(records.find(r=>r.run_id===args.run_id)?.session_id,args.session_id)
    if(method==='inspect'){
      if(args.run_id===completed.run_id)return {state:'turn_ended',summary:'original'}
      if(args.run_id===ongoing.run_id)return {state:'running',phase:'awaiting_approval'}
      if(args.run_id===intervened.run_id)return {state:'interrupted',reason:'desktop_interrupted'}
      return {state:'interrupted',reason:'request_not_found'}
    }
    if(method==='wait')return blocked
    assert.fail('unexpected method '+method)
  },assert.fail)
  const wait=(run,timeout_ms=2500)=>call('wait',{run_ids:[run.run_id],timeout_ms,progress:true})
  try{
    const result=await call('recover')
    assert.deepEqual(result,{checked:4,recovered:2,active:1})
    assert.equal((await wait(acp)).reason,'host_restarted')
    assert.equal((await wait(completed)).summary,'original')
    assert.equal((await wait(intervened)).reason,'desktop_interrupted')
    assert.equal((await wait(unknown)).state,'interrupted')
    assert.equal((await wait(ongoing,30)).progress[0].phase,'awaiting_approval')
    assert.equal((await call('status',{},undefined,false)).active,1)
    assert.ok(methods.every(name=>['inspect','wait'].includes(name)))
  }finally{finish({state:'cancelled',reason:'cancelled'})}
  assert.equal((await wait(ongoing)).state,'cancelled')
  assert.equal((await call('status',{},undefined,false)).active,0)
})
