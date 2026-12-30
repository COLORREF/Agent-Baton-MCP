import {test} from 'node:test'
import assert from 'node:assert/strict'
import {spawn,spawnSync} from 'node:child_process'
import {createInterface} from 'node:readline'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import {setTimeout as delay} from 'node:timers/promises'

test('password change during a run, queued approvals and fresh MCP configuration',async t=>{
  const cwd=fs.mkdtempSync(path.join(os.tmpdir(),'baton-approval-'))
  process.env.USERPROFILE=process.env.HOME=cwd
  const file=process.env.BATON_CONFIG=path.join(cwd,'package.json')
  const codebuddy={enabled:true,entry:'mock.mjs',openWeb:false,nodePath:process.env.BATON_TEST_NODE||process.execPath}
  let dataDir=path.join(cwd,'custom data')
  const save=()=>fs.writeFileSync(file,JSON.stringify({baton:{codebuddy,approvalDialog:false,dataDir}}))
  save()
  fs.writeFileSync(path.join(cwd,'mock.mjs'),String.raw`
import http from 'node:http'
import fs from 'node:fs'
fs.writeFileSync('codebuddy-runtime.txt',process.execPath)
const mode=process.argv[process.argv.indexOf('--permission-mode')+1]
let prompt
http.createServer(async(req,res)=>{
  const send=data=>res.end(JSON.stringify(data)+'\n')
  if(req.url.endsWith('/status'))return send({data:{authenticated:true}})
  if(req.url.endsWith('/connect'))return send({connectionId:'mock'})
  let body=''
  for await(const chunk of req)body+=chunk
  const {id,method,result,params}=JSON.parse(body)
  function finish(stopReason){
    prompt.res.end(JSON.stringify({id:prompt.id,result:{stopReason}})+'\n')
  }
  if(method==='session/prompt'){
    if(params.prompt[0].text==='delay'){
      return setTimeout(()=>send({id,result:{stopReason:'end_turn'}}),150)
    }
    prompt={id,res,ids:[11,12]}
    for(const n of prompt.ids){
      res.write(JSON.stringify({method:'session/request_permission',id:n,params:{
        toolCall:{title:'test '+n,rawInput:{n}},
        options:[{kind:'allow_once',optionId:'yes'},{kind:'reject_once',optionId:'no'}]
      }})+'\n')
    }
    return
  }
  if(method==='session/cancel'){finish('cancelled');return send({})}
  if(result){
    if(prompt.ids.shift()!==id||result.outcome.optionId!==(id===11?'no':'yes'))res.statusCode=400
    send({})
    if(!prompt.ids.length)finish('end_turn')
    return
  }
  send({id,result:{sessionId:'mock',models:{currentModelId:mode}}})
}).listen(Number(process.argv[process.argv.indexOf('--port')+1]),'127.0.0.1')
`)
  const {call}=await import('../src/client.mjs')
  const {dir}=await import('../src/config.mjs')
  assert.equal(path.dirname(dir),path.join(dataDir,'hosts'))
  assert.deepEqual(await call('shutdown',{},undefined,false),{stopping:false})
  assert.ok(!fs.existsSync(dataDir))
  // Each new process sees the saved configuration, like approve.cmd.
  function fresh(name,args={}){
    const code="import {call} from './src/client.mjs'; const [op,args]=JSON.parse(process.argv[1]); console.log(JSON.stringify(await call(op,args,undefined,op!=='shutdown')))"
    const r=spawnSync(process.execPath,['--input-type=module','-e',code,JSON.stringify([name,args])],
      {encoding:'utf8',windowsHide:true,timeout:10000})
    assert.equal(r.status,0,r.stderr||String(r.error))
    return JSON.parse(r.stdout)
  }
  const args={cwd,message:'mock'}
  const wait=run_id=>call('wait',{run_ids:[run_id],timeout_ms:3000})
  async function stop(client){
    for(const r of await client('history')){
      if(['running','needs_input'].includes(r.state)){
        await client('cancel',{run_id:r.run_id})
        await client('wait',{run_ids:[r.run_id],timeout_ms:3000})
      }
    }
    await client('shutdown')
  }
  t.after(async()=>{
    await stop(call)
    if(codebuddy.password)await stop(fresh)
    await delay(400)
    fs.rmSync(cwd,{recursive:true,force:true,maxRetries:4})
  })
  await t.test('MCP send blocks, times out, resumes and supports explicit background delivery',async()=>{
    const child=spawn(process.execPath,['src/server.mjs'],{windowsHide:true})
    const lines=createInterface({input:child.stdout})[Symbol.asyncIterator]()
    let id=0
    async function rpc(method,params={}){
      child.stdin.write(JSON.stringify({jsonrpc:'2.0',id:++id,method,params})+'\n')
      const {result}=JSON.parse((await lines.next()).value)
      return result
    }
    async function tool(name,args){
      const result=await rpc('tools/call',{name:'baton_'+name,arguments:args})
      assert.ok(!result.isError,result.content[0].text)
      return JSON.parse(result.content[0].text)
    }
    try{
      const {instructions}=await rpc('initialize',{protocolVersion:'2025-06-18'})
      const {tools}=await rpc('tools/list')
      assert.match(instructions,/"yield_time_ms":3540000/)
      for(const name of ['baton_send','baton_wait']){
        const tool=tools.find(t=>t.name===name)
        assert.match(tool.description,/"yield_time_ms":3540000/)
        assert.match(tool.description,/same cell_id/)
        assert.ok(!('yield_time_ms' in tool.inputSchema.properties))
      }
      const request={cwd,message:'delay'}
      const first=await tool('send',request)
      assert.equal(fs.readFileSync(path.join(cwd,'codebuddy-runtime.txt'),'utf8'),codebuddy.nodePath)
      assert.equal(first.state,'turn_ended')
      assert.equal(first.model,'default')
      const result=await tool('result',{run_id:first.run_id})
      assert.equal(result.text,first.summary)
      assert.equal(result.coverage,'full')
      const timeout=await tool('send',{...request,timeout_ms:5})
      assert.equal(timeout.state,'wait_timeout')
      assert.deepEqual(timeout.run_ids,[timeout.run_id])
      assert.match(timeout.next,/baton_wait/)
      assert.equal((await tool('wait',{run_ids:timeout.run_ids})).state,'turn_ended')
      const background=await tool('send',{...request,background:true})
      assert.equal(background.state,'running')
      assert.equal((await tool('wait',{run_ids:[background.run_id]})).state,'turn_ended')
      const approval=await tool('send',args)
      assert.equal(approval.state,'needs_input')
      assert.equal(approval.approval_ui,'console')
      await tool('cancel',{run_id:approval.run_id})
      assert.equal((await tool('wait',{run_ids:[approval.run_id]})).state,'cancelled')
      assert.equal((await tool('history',{cwd})).length,4)
    }finally{child.stdin.end()}
  })
  const first=await call('send',args)
  assert.equal(first.web_auth,'temporary')
  assert.match(first.web_hint,/baton_open/)
  assert.match(first.next,/baton_wait/)
  assert.equal(new URL(first.web_url).search,'')
  const run_id=first.run_id
  const pending=await wait(run_id)
  assert.equal(pending.state,'needs_input')
  assert.match(pending.action,/approve.cmd/)
  // A new client must find the same task before and after an in-place edit.
  codebuddy.defaultEffort='default'
  save()
  assert.equal(fresh('wait',{run_ids:[run_id],timeout_ms:500}).pending_count,2)
  assert.equal(fresh('inspect',{run_id}).id,11)
  assert.equal(fresh('history').length,5)
  codebuddy.password='fake-password-for-test-only'
  codebuddy.permissionMode='auto'
  dataDir=''
  save()
  for(const op of ['send','models','open'])await assert.rejects(call(op,args),/重启 Agent Baton MCP/)
  assert.equal((await call('history')).length,5)
  const p=fresh('inspect',{run_id})
  assert.equal(p.pending_count,2)
  assert.equal(p.detail.input.n,11)
  assert.equal(fresh('decide',{run_id,id:p.id,allow:false}).pending_count,1)
  assert.equal((await wait(run_id)).pending_count,1)
  await assert.rejects(call('decide',{run_id,id:p.id,allow:true}),/已变化/)
  const q=fresh('inspect',{run_id})
  assert.equal(q.detail.input.n,12)
  fresh('decide',{run_id,id:q.id,allow:true})
  const done=await wait(run_id)
  assert.equal(done.state,'turn_ended')
  assert.equal(done.action,undefined)
  assert.equal(done.pending_count,undefined)
  await assert.rejects(call('inspect',{run_id}),/待审批/)
  const second=fresh('send',args)
  assert.equal(second.model,'auto')
  assert.equal(second.web_auth,'fixed')
  assert.ok(!JSON.stringify(second).includes(codebuddy.password))
  assert.notEqual(first.web_url,second.web_url)
  const ids={run_ids:[second.run_id],timeout_ms:3000}
  assert.equal(fresh('wait',ids).state,'needs_input')
  fresh('cancel',{run_id:second.run_id})
  assert.equal(fresh('wait',ids).state,'cancelled')
  assert.ok(fs.existsSync(path.join(dir,'runs.json')))
  assert.ok(!fs.readdirSync(path.join(cwd,'.agent-baton')).some(x=>x.startsWith('pending-')))
})
