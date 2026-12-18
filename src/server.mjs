import {efforts} from './options.mjs'
import {createInterface} from 'node:readline'
import {call} from './client.mjs'
const string={type:'string',minLength:1}
const tool=(name,description,properties,required=Object.keys(properties))=>({
  name:'baton_'+name,description,inputSchema:{type:'object',properties,required,additionalProperties:false}
})
const harness={type:'string',enum:['codebuddy','workbuddy'],description:'Pass the exact harness named by the user. Otherwise omit to use configured routing. Never silently substitute another harness.'}
const effort={type:'string',enum:efforts,description:'Omit unless requested. Highest available = highest, literal Max tier = max.'}
const context_window={anyOf:[{type:'integer',minimum:1},{type:'string'}],description:'Token budget, e.g. 1M, 200K, highest, lowest, default. Omit unless requested.'}
const tools=[
  tool('models','Query the selected CLI models. Without session_id this creates an empty session. No message is sent. details includes model limits and current session options.',{harness,cwd:string,session_id:string,details:{type:'boolean'}},['cwd']),
  tool('send','Delegate once. Pass the requested model ID or keywords verbatim, omit if unspecified. Only wait with run_id. For model_ambiguous ask the user to choose an exact ID on the returned harness. For model_not_found report the mismatch. For unsupported/unverified options report the issue and ask. Never downgrade or retry automatically.',{harness,cwd:string,message:string,session_id:string,model:string,effort,context_window},['cwd','message']),
  tool('wait','Block until any turn ends or needs human input. Retry wait_timeout with same IDs. A turn end is not verified task success.',{run_ids:{type:'array',items:string,minItems:1,maxItems:100},timeout_ms:{type:'integer',minimum:1,maximum:3600000}},['run_ids']),
  tool('history','Recent Baton runs and session IDs. Do not poll.',{harness,cwd:string},[]),
  tool('open','CodeBuddy only. Open official Web UI for this project. Select the session if necessary.',{run_id:string}),
  tool('cancel','Request cancellation of the specified run only when explicitly requested.',{run_id:string})
]
const pending=new Map()
const send=(id,msg)=>process.stdout.write(JSON.stringify({jsonrpc:'2.0',id,...msg})+'\n')
async function handle({method,id,params}){
  if(id==null){
    if(method==='notifications/cancelled')pending.get(params?.requestId)?.abort()
    return
  }
  const ok=result=>send(id,{result})
  if(method==='initialize')return ok({protocolVersion:['2025-11-25','2025-06-18','2025-03-26','2024-11-05'].includes(params?.protocolVersion)?params.protocolVersion:'2025-06-18',capabilities:{tools:{}},serverInfo:{name:'agent-baton',version:'0.3.0'}})
  if(method==='ping')return ok({})
  if(method==='tools/list')return ok({tools})
  if(method!=='tools/call'||!tools.some(t=>t.name===params?.name))return send(id,{error:{code:-32601,message:'Unknown method or tool'}})
  const ctrl=new AbortController()
  pending.set(id,ctrl)
  try{
    const result=await call(params.name.slice(6),params.arguments||{},ctrl.signal)
    ok({content:[{type:'text',text:JSON.stringify(result)}]})
  }catch(e){if(!ctrl.signal.aborted)ok({isError:true,content:[{type:'text',text:e.message}]})}
  finally{pending.delete(id)}
}
const input=createInterface({input:process.stdin})
input.on('line',line=>{try{void handle(JSON.parse(line))}catch{send(null,{error:{code:-32700,message:'Invalid JSON'}})}})
input.on('close',()=>{for(const ctrl of pending.values())ctrl.abort()})
