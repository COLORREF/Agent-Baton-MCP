import {test} from 'node:test'
import assert from 'node:assert/strict'
import path from 'node:path'
import fs from 'node:fs'
import os from 'node:os'
import crypto from 'node:crypto'
import {createRequire} from 'node:module'
import {setTimeout as delay} from 'node:timers/promises'
import {bridge,inspect} from '../plugins/agent-baton-dsh/index.mjs'
import {request,serve} from '../plugins/agent-baton-dsh/wire.mjs'
import {Desktop,connect,followDesktop} from '../src/dsh-desktop.mjs'
import {capabilities,configure,switchModel} from '../src/options.mjs'

test('Desktop can resolve plugin metadata and localized detail files from the package',()=>{
  const base=new URL('../plugins/agent-baton-dsh/package.json',import.meta.url)
  const local=createRequire(base)
  const name='@local/agent-baton-dsh'
  const manifest=local(name+'/package.json')
  assert.equal(manifest.name,name)
  const icon=fs.readFileSync(new URL(manifest.icon,base))
  assert.ok(icon.length>0&&icon.length<=256*1024)
  for(const lang of ['zh','en']){
    const {meta}=local(name+'/locale/'+lang+'.json')
    assert.ok(meta.title.trim()&&meta.description.trim())
    assert.match(meta.detail,/^docs\/[\w.-]+\.md$/)
    assert.match(fs.readFileSync(new URL(meta.detail,base),'utf8'),/^# /)
  }
})

const run_id=crypto.randomUUID(),offset=0
const row=(type,data)=>({type,data})
const user=id=>({source:{kind:'user',rpcId:id}})
const start=[row('agent/inbox/spliced',{inserted:[user(run_id)]}),
  row('turn/start',{turn:5}),row('user/message',user(run_id))]
const answer=text=>row('assistant/message',{turn:5,message:{content:[
  {type:'thinking',text:'private'},{type:'text',text}]}})
const end=kind=>row('turn/end',{turn:5,reason:{kind}})
const agent=(events,status='running')=>({status,session:{seq:events.length,
  header:{id:'s',cwd:process.cwd()},snapshotEvents:n=>events.slice(n)}})
const state=(events,status)=>inspect(agent(events,status),{run_id,offset})

test('only the matching request and its turn supply the receipt',()=>{
  const result=state([...start,answer('first'),end('completed'),answer('wrong'),end('error')])
  assert.equal(result.state,'turn_ended')
  assert.equal(result.summary,'first')
  assert.equal(state([answer('wrong'),end('completed')]).state,'interrupted')
  assert.equal(state(start,'idle').reason,'missing_turn_end')
  assert.equal(state([...start,end('error')]).state,'incomplete')
  assert.equal(state([...start,end('aborted')]).state,'cancelled')
  assert.equal(state([...start,end('max-tokens')]).state,'incomplete')
  assert.equal(state([...start,row('user/message',user('manual')),answer('reply'),end('completed')]).user_intervened,true)
})

test('desktop review uses only matching turn source, diffs and recognized tools',()=>{
  const events=[...start,row('assistant/message',{turn:5,message:{content:[
    {type:'tool-call',id:'c',name:'pwsh',arguments:JSON.stringify({command:'node --test private.mjs'})},
    {type:'tool-call',id:'d',name:'bash',arguments:JSON.stringify({command:'npm test && echo unrelated'})}
  ]}}),row('tool/result',{turn:5,message:{source:{callId:'c'}},meta:{exitCode:0}}),
  row('tool/result',{turn:5,message:{source:{callId:'d'}},meta:{diffs:[{path:'a.js',text:'do not retain'}]}}),
  answer('😀'.repeat(4200)),end('completed')]
  events.at(-2).data.message.source={kind:'model',provider:'vendor',model:'example'}
  const result=inspect(agent(events),{run_id,offset,receipt_v:2})
  assert.equal(result.actual_model,'vendor/example')
  assert.equal(result.summary_truncated,true)
  assert.equal([...result.summary].length,4000)
  assert.equal(result.reply_text,'😀'.repeat(4200))
  assert.equal(state(events).reply_text,undefined)
  assert.deepEqual(result.changed_files,['a.js'])
  assert.deepEqual(result.tests,[{runner:'node --test',exit_code:0,status:'exit_zero'}])
  assert.doesNotMatch(JSON.stringify(result),/private|do not retain|unrelated/)
})

test('large replies are bounded and legacy coverage is explicit',async()=>{
  const {replyFields}=await import('../plugins/agent-baton-dsh/receipt.mjs')
  const {resultPage}=await import('../src/results.mjs')
  const large=replyFields('x'.repeat(260000))
  assert.equal(large.reply_truncated,true)
  assert.equal(large.reply_text.length,256000)
  assert.equal(resultPage({state:'turn_ended',summary:'old'},{}).coverage,'summary_only')
  assert.throws(()=>resultPage({state:'running'},{}),/baton_wait/)
})

test('approval events only change progress and never decide a request',()=>{
  const events=[...start,row('approval/asked',{id:'a'}),row('approval/asked',{id:'b'})]
  assert.equal(state(events).phase,'awaiting_approval')
  events.push(row('approval/decided',{id:'a'}))
  assert.equal(state(events).phase,'awaiting_approval')
  events.push(row('approval/decided',{id:'b'}))
  assert.equal(state(events).phase,'running')
})

test('cold desktop receipts are scoped to the workspace, header and exact request without resolving agents',async()=>{
  const cwd=process.cwd(),args={cwd,session_id:'s',run_id,offset}
  const session={id:'s',cwd}
  let events=[...start,answer('original'),end('completed'),answer('unrelated')]
  const handle=bridge({on(){},agents:new Map(),workspaceRegistry:{
    resolveByPath:async()=>({sessionIds:['s']}),archivedSessionIds:[]},
    sessionController:{resolveAgent:()=>assert.fail('must not reactivate'),cancel:()=>assert.fail('must not cancel')},
    sessionQuery:{readSession:async()=>({session,events})}})
  assert.equal((await handle('wait',args)).summary,'original')
  assert.equal((await handle('inspect',args)).receipt_source,'desktop_history')
  await assert.rejects(handle('cancel',args),/未运行/)
  assert.equal((await handle('inspect',{...args,run_id:crypto.randomUUID()})).reason,'request_not_found')
  events=[...start,answer('partial'),end('interrupted')]
  assert.equal((await handle('wait',args)).state,'interrupted')
  events=[start[0],end('completed')]
  assert.equal((await handle('wait',args)).reason,'missing_turn_end')
  session.id='wrong'
  await assert.rejects(handle('inspect',args),/不匹配/)
  session.id='s'
  session.cwd=path.dirname(cwd)
  await assert.rejects(handle('wait',args),/不匹配/)
})

test('Desktop rejects overlapping sessions, wrong scopes and cancelling after user intervention',async()=>{
  const events=[...start,row('agent/inbox/spliced',{inserted:[user('manual')]})]
  const active=agent(events)
  const methods=[]
  const registry={resolveByPath:async()=>({sessionIds:['s']}),archivedSessionIds:[]}
  const handle=bridge({on:(key)=>methods.push(key),agents:{get:()=>active},workspaceRegistry:registry,
    sessionController:{cancel:()=>assert.fail('cancelled another user turn')}})
  const args={session_id:'s',cwd:process.cwd(),run_id,offset}
  await assert.rejects(handle('send',args),/busy/)
  await assert.rejects(handle('cancel',args),/手动停止/)
  await assert.rejects(handle('decide',args),/无效/)
  assert.ok(!methods.includes('approval/request'))
  registry.archivedSessionIds.push('s')
  await assert.rejects(handle('wait',args),/归档/)
  registry.archivedSessionIds=[]
  active.session.header.origin='subagent'
  await assert.rejects(handle('wait',args),/子 Agent/)
})

test('concurrent launch is coalesced, reuse never spawns, disabled launch fails early',async()=>{
  let launches=0
  const start=async()=>{launches++}
  const probe=async()=>launches?{instance:'active'}:null
  await assert.rejects(connect({autoLaunch:false},probe,start),/未连接/)
  assert.equal(launches,0)
  const results=await Promise.all([connect({},probe,start),connect({},probe,start)])
  assert.equal(results[0].instance,'active')
  await connect({},probe,start)
  assert.equal(launches,1)
})

test('lost send acknowledgement and wait disconnect do not replay the prompt',async()=>{
  const methods=[],progress=[]
  const run={run_id,session_id:'s',cwd:process.cwd()}
  const rpc=async(method,args)=>{
    assert.equal(args.run_id,run_id)
    methods.push(method)
    if(methods.length<=2)throw Object.assign(Error('lost'),{code:'ECONNRESET'})
    return {state:'turn_ended'}
  }
  const result=await followDesktop(run,'prompt',v=>progress.push(v),rpc)
  assert.equal(result.state,'turn_ended')
  assert.deepEqual(methods,['send','wait','wait'])
  assert.equal(progress[0].phase,'reconnecting')
  methods.length=0
  await followDesktop(run,undefined,()=>{},async m=>{methods.push(m);return {state:'interrupted'}})
  assert.deepEqual(methods,['wait'])
})

test('authenticated bridge reads providers and stages selection without creating a session',async t=>{
  const cwd=fs.mkdtempSync(path.join(os.tmpdir(),'baton-wire-'))
  const original=process.env.DSH_HOME
  process.env.DSH_HOME=cwd
  const calls=[]
  const stop=serve(async(method,args)=>{
    calls.push(method)
    if(method==='ping')return {protocol:1}
    if(method==='models')return {current:'p/one',models:[{id:'p/one'},{id:'q/one',efforts:['low','high']}]}
    if(method==='create')return {session_id:'s'}
    throw Error('private information')
  },assert.fail)
  t.after(async()=>{
    stop()
    await delay(50)
    if(original===undefined)delete process.env.DSH_HOME
    else process.env.DSH_HOME=original
    fs.rmSync(cwd,{recursive:true,force:true,maxRetries:3})
  })
  const app=new Desktop(cwd,{enabled:true,autoLaunch:false})
  await app.start()
  const conn=await app.session()
  await switchModel(conn,'q/one')
  assert.equal(await configure(conn,{effort:'highest'}),null)
  assert.equal(capabilities(conn).effort,'high')
  assert.equal((await configure(conn,{context_window:'1M'})).state,'context_window_unverified')
  assert.ok(!calls.includes('create'))
  await conn.open()
  assert.equal(conn.sessionId,'s')
  await assert.rejects(request('bad'),e=>e.remote&&!e.message.includes('private'))
  fs.writeFileSync(path.join(cwd,'agent-baton','ipc.key'),crypto.randomBytes(32))
  await assert.rejects(request('send',{message:'unauthorized'}))
  assert.ok(!calls.includes('send'))
})
