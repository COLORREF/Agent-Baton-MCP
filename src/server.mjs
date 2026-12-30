import {efforts} from './options.mjs'
import {createInterface} from 'node:readline'
import {call} from './client.mjs'
import {settings,version} from './config.mjs'
import {waitPolicy,delegate} from './waiting.mjs'
const string={type:'string',minLength:1}
const tool=(name,description,properties,required=Object.keys(properties))=>({
  name:'baton_'+name,description,inputSchema:{type:'object',properties,required,additionalProperties:false}
})
const harness={type:'string',enum:['codebuddy','dsh'],description:'Pass the exact harness named by the user. Otherwise omit to use configured routing. Never silently substitute another harness.'}
const effort={type:'string',enum:efforts,description:'Omit unless requested. Highest available = highest, literal Max tier = max.'}
const context_window={anyOf:[{type:'integer',minimum:1},{type:'string'}],description:'Token budget, e.g. 1M, 200K, highest, lowest, default. Omit unless requested.'}
const policy=waitPolicy(settings.waiting)
const timeout_ms={type:'integer',minimum:1,maximum:3600000,description:'Omit to use the configured wait. Only shorten for an explicit user deadline.'}
const background={type:'boolean',description:'Omit to follow user settings. True returns a receipt immediately. False waits for the result.'}
const delivery=policy.background?'Background by default. Return a receipt unless foreground requested.':'Wait by default. Only use background for explicit background work or parallel dispatch.'
const workflow=policy.instructions+' On needs_input show action to the user. Never approve for them. On turn_ended independently verify changes and tests. Use baton_result if a truncated reply is needed.'
const tools=[
  tool('models','Query available models. ACP may create an empty session. Desktop reads the live catalog. No message is sent. details includes model limits and current session options.',{harness,cwd:string,session_id:string,details:{type:'boolean'}},['cwd']),
  tool('send','Delegate once. '+delivery+' '+workflow+' Follow web_hint for login. Pass requested model ID or keywords verbatim, omit if unspecified. For model_ambiguous ask for an exact ID on the returned harness. Report unsupported options or missing models, never downgrade.',{harness,cwd:string,message:string,session_id:string,model:string,effort,context_window,background,timeout_ms},['cwd','message']),
  tool('wait','Continue a prior delegation. Recheck an interrupted Desktop receipt without replay. If still interrupted, verify the original session and files. Never resend automatically. Block until any turn ends or needs human input. '+workflow,{run_ids:{type:'array',items:string,minItems:1,maxItems:100},timeout_ms},['run_ids']),
  tool('history','Recover lost receipts. Never poll during an active wait. For existing Desktop sessions pass native_sessions=true, harness=dsh and cwd.',{harness,cwd:string,native_sessions:{type:'boolean'}},[]),
  tool('result','Read saved assistant text for an ended run. Continue at next_offset until null. Check coverage (full, tail or summary_only). No delegation or retry.',{run_id:string,offset:{type:'integer',minimum:0},limit:{type:'integer',minimum:1,maximum:16000}},['run_id']),
  tool('open','CodeBuddy only. Open official Web UI for this project. Select the session if necessary.',{run_id:string}),
  tool('cancel','Request cancellation of the specified run only when explicitly requested.',{run_id:string})
]
async function invoke(name,args,signal){
  if(name!=='send'&&name!=='wait')return call(name,args,signal)
  return delegate(call,policy,name,args,signal)
}
const pending=new Map()
const send=(id,msg)=>process.stdout.write(JSON.stringify({jsonrpc:'2.0',id,...msg})+'\n')
async function handle({method,id,params}){
  if(id==null){
    if(method==='notifications/cancelled')pending.get(params?.requestId)?.abort()
    return
  }
  const ok=result=>send(id,{result})
  if(method==='initialize')return ok({protocolVersion:['2025-11-25','2025-06-18','2025-03-26','2024-11-05'].includes(params?.protocolVersion)?params.protocolVersion:'2025-06-18',capabilities:{tools:{}},instructions:delivery+' '+workflow,serverInfo:{name:'agent-baton',version}})
  if(method==='ping')return ok({})
  if(method==='tools/list')return ok({tools})
  if(method!=='tools/call'||!tools.some(t=>t.name===params?.name))return send(id,{error:{code:-32601,message:'Unknown method or tool'}})
  const ctrl=new AbortController()
  pending.set(id,ctrl)
  try{
    const result=await invoke(params.name.slice(6),params.arguments||{},ctrl.signal)
    ok({content:[{type:'text',text:JSON.stringify(result)}]})
  }catch(e){if(!ctrl.signal.aborted)ok({isError:true,content:[{type:'text',text:e.message}]})}
  finally{pending.delete(id)}
}
const input=createInterface({input:process.stdin})
input.on('line',line=>{try{void handle(JSON.parse(line))}catch{send(null,{error:{code:-32700,message:'Invalid JSON'}})}})
input.on('close',()=>{for(const ctrl of pending.values())ctrl.abort()})
