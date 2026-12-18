import test from 'node:test'
import assert from 'node:assert/strict'
import {capabilities,configure,switchModel,tokens} from '../src/options.mjs'

function mock(){
  const calls=[]
  const select=(id,currentValue,list)=>({id,currentValue,options:list.map(value=>({value}))})
  return {current:'pro',sessionId:'test',calls,
    models:[{id:'pro',efforts:['low','high','xhigh'],max_input_tokens:1000000}],
    options:[select('thought_level','enabled',['low','high','xhigh','max','enabled']),
      select('context_window','200000',['1000000','200000'])],
    async rpc(method,{configId,value}){
      assert.equal(method,'session/set_config_option')
      calls.push([configId,value])
      return {configOptions:this.options.map(o=>o.id===configId?{...o,currentValue:value}:o)}
    }}
}

test('highest follows supported levels, exact values use ACP strings',async()=>{
  const c=mock()
  assert.equal(await configure(c,{}),null)
  assert.deepEqual(c.calls,[])
  assert.equal(await configure(c,{effort:'highest',context_window:'1M'}),null)
  assert.deepEqual(c.calls,[['thought_level','xhigh'],['context_window','1000000']])
  assert.equal(capabilities(c).context_window,1000000)
  await configure(c,{effort:'lowest',context_window:'lowest'})
  assert.equal(capabilities(c).effort,'low')
  assert.equal(capabilities(c).context_window,200000)
  assert.equal(tokens('1.5M'),1500000)
  assert.equal(tokens('0'),null)
})

test('validate before writes and never infer effective size from the model limit',async()=>{
  const c=mock()
  assert.equal((await configure(c,{effort:'max'})).state,'effort_unsupported')
  assert.equal((await configure(c,{effort:'high',context_window:'300k'})).state,'context_window_unsupported')
  c.options.pop()
  assert.equal((await configure(c,{context_window:'highest'})).state,'context_window_unverified')
  c.size=1000000
  assert.equal(await configure(c,{context_window:'highest'}),null)
  assert.equal((await configure(c,{context_window:2000000})).state,'context_window_unsupported')
  assert.deepEqual(c.calls,[])
})

test('switch clears previous usage, captures final usage, rejects missing readback',async()=>{
  const c=mock()
  c.options.push({id:'model',currentValue:'pro'})
  c.size=123
  c.rpc=async(method,params,event)=>{
    for(const size of [123,1000000])event({params:{update:{sessionUpdate:'usage_update',size}}})
    return {configOptions:[{id:'model',currentValue:'flash'}]}
  }
  await switchModel(c,'flash')
  assert.equal(capabilities(c).context_window,1000000)
  assert.deepEqual(capabilities(c).efforts,[])
  const stale=mock()
  stale.rpc=async()=>({})
  await assert.rejects(configure(stale,{effort:'high'}),/未确认/)
})
