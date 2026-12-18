import {test} from 'node:test'
import assert from 'node:assert/strict'
import {routes,prepare,matchModel} from '../src/routing.mjs'

const ids=['deepseek-v4-pro','deepseek-v4.1-flash','dsh-api-deepseek-v4.1-flash-max']
const models=ids.map((id,i)=>({id,name:['旗舰版','快速版','自定义'][i]}))
const priority=['workbuddy','codebuddy']
const policy={priority,autoFallback:true}
const settings={workbuddy:{enabled:false},codebuddy:{enabled:true},routing:policy}

test('legacy default, fixed priority, explicit harness and continuation',()=>{
  assert.deepEqual(routes({},{workbuddy:{enabled:true}}),['workbuddy'])
  assert.deepEqual(routes({},settings),priority)
  assert.deepEqual(routes({},{...settings,routing:{priority}}),['workbuddy'])
  assert.deepEqual(routes({harness:'workbuddy'},settings),['workbuddy'])
  assert.deepEqual(routes({session_id:'x'},settings,'codebuddy'),['codebuddy'])
  assert.throws(()=>routes({harness:'workbuddy'},settings,'codebuddy'),/续聊/)
  assert.throws(()=>routes({},{}),/未启用任何/)
  assert.throws(()=>routes({harness:'bad'},settings),/Unknown/)
})

test('model ranking and ambiguity policy',()=>{
  for(const [label,index] of [[ids[1],1],['旗舰版',0],['DEEPSEEK v4 pro',0],['deepseek flash max',2]]){
    assert.equal(matchModel(label,models).id,ids[index])
  }
  const result=matchModel('DeepSeek',models,ids[1])
  assert.equal(result.state,'model_ambiguous')
  assert.equal(result.candidates.length,3)
  assert.equal(result.candidates[1].default,true)
  assert.equal(matchModel('deepseek-v4.1',models).candidates.length,2)
  assert.equal(matchModel('deepseek',models,ids[1],{ambiguousModel:'prefer_default'}).id,ids[1])
  assert.equal(matchModel('deepseek',models,'other',{ambiguousModel:'prefer_default'}).state,'model_ambiguous')
  assert.equal(matchModel('旗舰版',models,null,{modelMatch:'exact'}).state,'model_not_found')
  for(const q of ['deepseek-v5','qwen','...'])assert.equal(matchModel(q,models).state,'model_not_found')
})

test('preflight only: skip unavailable or missing, stop on ambiguity',async()=>{
  const calls=[]
  const connect=async harness=>{
    calls.push(harness)
    return {options:{},session:async()=>({
      current:'native',sessionId:'s',models:harness==='workbuddy'?models:[{id:'qwen-lite'}],
      rpc:async(method,args)=>{assert.equal(method,'session/set_model');calls.push(args.modelId)}
    })}
  }
  const a=await prepare(priority,connect,{model:'deepseek'},policy)
  assert.equal(a.issue.state,'model_ambiguous')
  assert.deepEqual(calls.splice(0),['workbuddy'])
  const b=await prepare(priority,connect,{model:'qwen'},policy)
  assert.equal(b.harness,'codebuddy')
  assert.deepEqual(calls.splice(0),[...priority,'qwen-lite'])
  const unavailable=h=>h==='workbuddy'?Promise.reject(Error('未登录')):connect(h)
  const c=await prepare(priority,unavailable,{list:true},policy)
  assert.equal(c.skipped[0].error,'未登录')
  assert.equal(c.harness,'codebuddy')
  const d=await prepare(priority,connect,{model:'missing'},policy)
  assert.equal(d.issue.skipped.length,2)
  await assert.rejects(prepare(priority,async h=>{throw Error(h+' 未启用')},{},policy),/workbuddy.*codebuddy/)
})
