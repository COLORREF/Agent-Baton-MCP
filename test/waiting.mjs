import {test} from 'node:test'
import assert from 'node:assert/strict'
import {delegate,waitPolicy} from '../src/waiting.mjs'

test('outer yield follows the next user-visible result, not internal renewal slices',async()=>{
  for(const [config,ms,action] of [
    [{},3540000,/Immediately call baton_wait/],
    [{minutes:1},3540000,/Immediately call baton_wait/],
    [{minutes:2,autoRenew:false},120000,/wait for user instructions/],
    [{progressMinutes:7},420000,/Report only the supplied progress/],
    [{supervise:true,progressMinutes:3},180000,/read-only evidence/],
    [{supervise:true},600000,/read-only evidence/]
  ]){
    const policy=waitPolicy(config)
    assert.equal(policy.budget,ms)
    assert.ok(policy.instructions.includes('"yield_time_ms":'+ms))
    assert.match(policy.instructions,/same cell_id/)
    const result=await delegate(async(name,args)=>{
      assert.equal(name,'wait')
      assert.ok(!('yield_time_ms' in args))
      assert.equal(args.progress,!!(config.progressMinutes||config.supervise))
      assert.ok(args.timeout_ms<=ms)
      return {state:'wait_timeout',run_ids:args.run_ids}
    },policy,'wait',{run_ids:['test'],timeout_ms:5})
    assert.match(result.next,action)
    if(!policy.renew)assert.doesNotMatch(result.next,/Immediately call baton_wait/)
  }
})

test('default waits 59 minutes without a flag, no polling or duplicate sends',async()=>{
  const calls=[]
  const r=await delegate(async(name,args)=>{
    calls.push(name)
    if(name==='send')return {run_id:'a'}
    assert.deepEqual(args.run_ids,['a'])
    assert.equal(args.progress,false)
    assert.ok(args.timeout_ms>3530000&&args.timeout_ms<=3540000)
    return {state:'turn_ended'}
  },waitPolicy(),'send',{})
  assert.equal(r.state,'turn_ended')
  assert.deepEqual(calls,['send','wait'])
})

test('renew internally until completion or return control at a configured boundary',async()=>{
  for(const config of [{minutes:1},{minutes:1,autoRenew:false},{progressMinutes:2}]){
    let count=0
    const r=await delegate(async(name,args)=>{
      assert.equal(name,'wait')
      assert.equal(args.progress,!!config.progressMinutes)
      assert.ok(args.timeout_ms<=(config.progressMinutes||1)*60000)
      return ++count===1?{state:'wait_timeout',run_ids:args.run_ids}:{state:'turn_ended'}
    },waitPolicy(config),'wait',{run_ids:['a']})
    assert.equal(r.state,config.autoRenew===false||config.progressMinutes?'wait_timeout':'turn_ended')
  }
})

test('background default can be overridden and approval ends foreground wait',async()=>{
  const call=async name=>name==='send'?{run_id:'a',state:'running'}:{state:'needs_input'}
  const policy=waitPolicy({background:true})
  assert.equal((await delegate(call,policy,'send',{})).state,'running')
  assert.equal((await delegate(call,policy,'send',{background:false})).state,'needs_input')
})
