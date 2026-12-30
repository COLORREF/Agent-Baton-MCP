// Opt-in: run the installed Desktop Host with a disposable profile, no GUI
// and a loopback-only model. Never connect to the user's real Desktop.
import {spawn,execFileSync} from 'node:child_process'
import {randomBytes} from 'node:crypto'
import fs from 'node:fs'
import http from 'node:http'
import os from 'node:os'
import path from 'node:path'
import {once} from 'node:events'
import {createInterface} from 'node:readline'
import assert from 'node:assert/strict'
import {setTimeout as delay} from 'node:timers/promises'
import {manage} from '../src/desktop-plugin.mjs'
import {request} from '../plugins/agent-baton-dsh/wire.mjs'

const desktop=process.argv[2]
const mode=process.argv[3]??'link'
if(!desktop||!path.isAbsolute(desktop))throw Error('Pass Desktop installation directory')
const cwd=fs.mkdtempSync(path.join(os.tmpdir(),'baton-dsh-host-'))
const profile=path.join(cwd,'profiles','desktop')
process.env.DSH_HOME=cwd
fs.mkdirSync(profile,{recursive:true})
fs.writeFileSync(path.join(profile,'package.json'),JSON.stringify({name:'dsh-profile-desktop',private:true,
  dsh:{profile:{bundles:['@deepseek-ai/dsh-base','@deepseek-ai/dsh-web-app','@deepseek-ai/dsh-desktop-host']}}}))
fs.writeFileSync(path.join(profile,'cordis.yml'),'[]\n')
assert.equal(manage('install',mode),true)
assert.equal(manage('install',mode),true)
assert.equal(manage('status'),true)
console.log('Testing Desktop bridge installation:',mode)
let requests=0
const llm=http.createServer(async(req,res)=>{
  let body=''
  for await(const chunk of req)body+=chunk
  const data=JSON.parse(body)
  if(data.tools)requests++
  res.writeHead(200,{'Content-Type':'text/event-stream'})
  const send=(delta,finish_reason=null)=>res.write('data: '+JSON.stringify({id:'test',model:data.model,
    object:'chat.completion.chunk',created:1,choices:[{index:0,delta,finish_reason}]})+'\n\n')
  if(data.tools&&/approval-test|question-test/.test(body)&&!data.messages.some(x=>x.role==='tool')){
    const ask=body.includes('question-test')
    const name=ask?'ask_user_question':data.tools.find(t=>['pwsh','bash'].includes(t.function.name))?.function.name
    console.log('testing native interaction for',name)
    const args=ask?{questions:[{id:'test',question:'Local test?'}]}:
      {command:'echo local-test',sandbox_permissions:'danger-full-access',justification:'Local test: print text only.'}
    send({role:'assistant',tool_calls:[{index:0,id:'call_demo',type:'function',function:{name,arguments:JSON.stringify(args)}}]})
    send({},'tool_calls')
    return res.end('data: [DONE]\n\n')
  }
  send({role:'assistant',content:'local-'+data.model})
  if(data.tools&&body.includes('hold-test'))return
  send({},'stop')
  res.end('data: [DONE]\n\n')
})
llm.listen(0,'127.0.0.1')
await once(llm,'listening')
fs.writeFileSync(path.join(profile,'cordis.patch.yml'),[
  '- id: llm-pi-ai','  config:','    providers:','      baton-test:',
  '        api: openai-completions','        apiKeyEnv: BATON_TEST_KEY',
  '        baseURL: http://127.0.0.1:'+llm.address().port+'/v1','        models:',
  '          - id: one','            name: One','          - id: two','            name: Two',
  '- id: agent-default-model','  config:','    provider: baton-test','    model: one',''
].join('\n'))
const resources=path.join(desktop,'resources')
const runtime=path.join(resources,fs.existsSync(path.join(resources,'app'))?'app':'app.asar','dsh')
const entry=path.join(runtime,'node_modules','@deepseek-ai','dsh-desktop-host','lib','index.js')
let child,log=''
function startDesktop(){
  child=spawn(path.join(desktop,'DeepSeek Harness.exe'),['--expose-internals',entry,runtime,profile,path.join(resources,'runtime','primary-runtime')],{
    cwd,windowsHide:true,stdio:['ignore','pipe','pipe','ipc'],
    env:{...process.env,ELECTRON_RUN_AS_NODE:'1',DSH_PERMISSION_MODE:'workspace-write',USERPROFILE:cwd,HOME:cwd,BATON_TEST_KEY:'test-only'}
  })
  for(const stream of [child.stdout,child.stderr])stream.on('data',x=>{log=(log+x).slice(-16000)})
  return new Promise((ok,no)=>{
    const timer=setTimeout(()=>no(Error('startup timeout')),40000)
    timer.unref()
    child.on('message',m=>{
      if(m.type==='starting')child.send({type:'desktop-auth',secret:randomBytes(32).toString('base64url')})
      if(m.type==='fatal')no(Error(m.message))
      if(m.type==='ready')ok()
    })
    child.on('error',no)
    child.on('exit',code=>no(Error('Desktop Host exit '+code)))
  })
}
async function stopDesktop(){
  if(child.signalCode||child.exitCode!==null)return
  if(child.connected)child.send({type:'shutdown'})
  if(child.exitCode===null)await Promise.race([once(child,'exit'),delay(5000,null,{ref:false})])
  if(child.exitCode===null){child.kill();await once(child,'exit')}
}
try{
  await startDesktop()
  console.log('Desktop Host ready',await request('ping'))
  const plugin=action=>execFileSync(process.execPath,['src/desktop-plugin.mjs',action],
    {windowsHide:true,timeout:10000,stdio:'pipe'})
  const check=JSON.parse(plugin('report'))
  assert.equal(check.version,check.bridge.version)
  assert.equal(check.protocol,check.bridge.protocol)
  assert.equal(check.plugin.mode,mode)
  assert.throws(()=>plugin('disable'),/完全退出/)
  assert.equal(manage('status'),true)
  const models=await request('models',{cwd})
  console.log('catalog',models.current,models.models.filter(m=>m.provider==='baton-test'))
  assert.equal(models.current,'baton-test/one')
  assert.ok(models.models.some(m=>m.id==='baton-test/two'))
  process.env.BATON_CONFIG=path.join(cwd,'baton.json')
  fs.writeFileSync(process.env.BATON_CONFIG,JSON.stringify({dsh:{enabled:true,backend:'desktop',desktop:{autoLaunch:false}}}))
  const {call}=await import('../src/client.mjs')
  const wait=run=>call('wait',{run_ids:[run.run_id],timeout_ms:15000})
  const host=spawn(process.execPath,['src/host.mjs'],{windowsHide:true,stdio:'inherit'})
  try{
    for(let i=0;i<80;i++){
      if(Array.isArray(await call('history',{},undefined,false)))break
      await delay(100)
    }
    assert.equal(host.exitCode,null)
    const first=await call('send',{cwd,message:'local-test',model:'baton-test/two'})
    const result=await wait(first)
    assert.ok((await call('history',{harness:'dsh',cwd,native_sessions:true})).some(x=>x.session_id===first.session_id))
    assert.equal(result.state,'turn_ended')
    assert.equal(result.summary,'local-two')
    assert.equal(result.actual_model,'baton-test/two')
    assert.equal(result.summary_truncated,false)
    assert.equal((await call('result',{run_id:first.run_id})).coverage,'full')
    assert.equal((await call('models',{cwd})).current,'baton-test/one')
    const again=await call('send',{cwd,session_id:first.session_id,message:'second'})
    assert.equal((await wait(again)).summary,'local-two')
    const baseline=requests
    const hold=await call('send',{cwd,message:'hold-test'})
    for(let i=0;i<100&&requests===baseline;i++)await delay(100)
    assert.ok(requests>baseline)
    const report=JSON.parse(execFileSync(process.execPath,['src/diagnostics.mjs','--catalog'],{windowsHide:true,timeout:18000}))
    assert.equal(report.host.active,1)
    assert.equal(report.bridge.passiveHistory,true)
    assert.equal(report.plugin.state,'enabled')
    assert.equal(report.catalog.count,2)
    assert.equal(requests,baseline+1)
    await assert.rejects(call('send',{cwd,session_id:hold.session_id,message:'duplicate'}),/busy/)
    const pending=call('wait',{run_ids:[hold.run_id],timeout_ms:950})
    await delay(150)
    const exited=once(host,'exit')
    host.kill()
    await exited
    assert.equal((await pending).state,'wait_timeout')
    assert.equal(requests,baseline+1)
    const second=path.join(cwd,'second project')
    fs.mkdirSync(second)
    await assert.rejects(call('send',{cwd:second,session_id:first.session_id,message:'wrong cwd'}),/工作区/)
    const other=await call('send',{cwd:second,message:'other'})
    assert.equal((await wait(other)).summary,'local-one')
    assert.deepEqual((await call('history',{cwd:second,harness:'dsh',native_sessions:true})).map(s=>s.session_id),[other.session_id])
    assert.equal((await call('cancel',{run_id:hold.run_id})).state,'cancel_requested')
    assert.equal((await wait(hold)).state,'cancelled')
    console.log('Desktop send, resume, restart, concurrent projects and cancel passed')
    const approval=await call('send',{cwd,message:'approval-test'})
    const waiting=await call('wait',{run_ids:[approval.run_id],timeout_ms:2200,progress:true})
    console.log('approval result',waiting)
    assert.equal(waiting.progress?.[0].phase,'awaiting_approval')
    await call('cancel',{run_id:approval.run_id})
    assert.equal((await wait(approval)).state,'cancelled')
    const question=await call('send',{cwd,message:'question-test'})
    const asking=await call('wait',{run_ids:[question.run_id],timeout_ms:2000,progress:true})
    assert.equal(asking.progress?.[0].phase,'awaiting_user')
    await call('cancel',{run_id:question.run_id})
    assert.equal((await wait(question)).state,'cancelled')
    const server=spawn(process.execPath,['src/server.mjs'],{windowsHide:true})
    try{
      const lines=createInterface({input:server.stdout})[Symbol.asyncIterator]()
      server.stdin.write(JSON.stringify({jsonrpc:'2.0',id:1,method:'tools/call',
        params:{name:'baton_send',arguments:{cwd,harness:'dsh',message:'via mcp',timeout_ms:15000}}})+'\n')
      const {result}=JSON.parse((await lines.next()).value)
      assert.equal(JSON.parse(result.content[0].text).summary,'local-one')
      console.log('MCP foreground receipt passed')
    }finally{server.stdin.end()}
    await call('shutdown')
    await delay(400)
    await stopDesktop()
    const journal=path.join((await import('../src/config.mjs')).dir,'runs.json')
    const records=JSON.parse(fs.readFileSync(journal,'utf8'))
    const lost=records.find(x=>x.run_id===first.run_id)
    Object.assign(lost,{state:'interrupted',error:'lost connection',summary:undefined})
    fs.writeFileSync(journal,JSON.stringify(records))
    await startDesktop()
    const count=requests
    const restored=await wait(first)
    assert.equal(restored.state,'turn_ended',JSON.stringify(restored))
    assert.equal(restored.summary,'local-two')
    assert.equal(restored.actual_model,'baton-test/two')
    assert.equal(restored.receipt_source,'desktop_history')
    assert.equal(restored.recovered,true)
    assert.equal(requests,count)
    console.log('Recovered original receipt after Desktop Host restart without replay')
    const crash=await call('send',{cwd,message:'hold-test-crash'})
    for(let i=0;i<100&&requests===count;i++)await delay(100)
    assert.equal(requests,count+1)
    const gone=once(child,'exit')
    child.kill()
    await gone
    await startDesktop()
    const interrupted=await wait(crash)
    console.log('Desktop process interrupted during generation',interrupted.state,interrupted.reason)
    assert.equal(interrupted.state,'interrupted')
    assert.equal(requests,count+1)
  }finally{
    for(const r of await call('history'))if(r.state==='running'){
      await call('cancel',{run_id:r.run_id}).catch(()=>{})
      await wait(r)
    }
    await call('shutdown')
    await delay(350)
  }
} catch(e){
  console.error(log.slice(-3200))
  throw e
} finally{
  await stopDesktop()
  llm.closeAllConnections()
  llm.close()
  assert.equal(manage('uninstall'),false)
  assert.equal(manage('status'),false)
  fs.rmSync(cwd,{recursive:true,force:true,maxRetries:5})
}
