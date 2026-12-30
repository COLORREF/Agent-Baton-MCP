import {parseArgs} from 'node:util'
import {resolve} from 'node:path'
import {text} from 'node:stream/consumers'

const usage=`Agent Baton | run from the target project, no Codex registration required
  baton.cmd run  --stdin [--harness codebuddy|dsh] [--model ID] [--cwd DIR]
  baton.cmd send --message "task" [--harness NAME] [--model ID] [--cwd DIR]
  baton.cmd wait --run-id ID [--run-id ID ...] [--timeout-ms 240000]
  baton.cmd models [--details] [--harness NAME] [--cwd DIR] [--session-id ID]
  baton.cmd history [--harness NAME] [--cwd DIR] [--native-sessions]
  baton.cmd result --run-id ID [--offset 0] [--limit 8000]
  baton.cmd recover             (reattach existing work only, never resend)
  baton.cmd open --run-id ID    (CodeBuddy only)
  baton.cmd cancel --run-id ID  (explicit cancellation only)
run/send accept --effort highest|high|max|... and --context-window highest|1M|200K|...
run/send accept --session-id ID and either --stdin (UTF-8) or --message.
run waits only with a run_id. For model_ambiguous ask the user, for model_not_found check models. Timeout applies only to wait.
On wait_timeout, wait again. On needs_input, show the user the action for local approval.
For the delegation workflow read SKILL.md alongside baton.cmd.`

const common=['harness','cwd']
const session=[...common,'session-id']
const send=[...session,'model','message','stdin','effort','context-window']
const commands={
  run:[...send,'timeout-ms'],send,models:[...session,'details'],history:[...common,'native-sessions'],
  wait:['run-id','timeout-ms'],open:['run-id'],cancel:['run-id'],recover:[],result:['run-id','offset','limit']
}
const print=value=>console.log(JSON.stringify(value))
async function main([cmd,...args]){
  if(!cmd||['help','--help','-h'].includes(cmd))return console.log(usage)
  if(!Object.hasOwn(commands,cmd))throw Error('Unknown command. See baton.cmd --help')
  const options=Object.fromEntries(commands[cmd].map(k=>[k,{
    type:['stdin','details','native-sessions'].includes(k)?'boolean':'string',multiple:k==='run-id'
  }]))
  const {values:v,tokens}=parseArgs({args,options,tokens:true})
  const seen=new Set()
  for(const {name,value} of tokens){
    if(seen.has(name)&&!(cmd==='wait'&&name==='run-id'))throw Error('Duplicate --'+name)
    if(value!==undefined&&!value.trim())throw Error('Empty --'+name)
    seen.add(name)
  }
  const input={}
  for(const field of ['offset','limit'])if(v[field]!==undefined){
    if(!/^\d+$/.test(v[field]))throw Error('Invalid --'+field)
    input[field]=Number(v[field])
  }
  if(v.harness){
    if(!['codebuddy','dsh'].includes(v.harness))throw Error('Invalid --harness')
    input.harness=v.harness
  }
  if(v.cwd||['send','run','models'].includes(cmd))input.cwd=resolve(v.cwd||'.')
  if(v.model)input.model=v.model
  if(v.details)input.details=true
  if(v['native-sessions'])Object.assign(input,{native_sessions:true,cwd:resolve(v.cwd||'.')})
  if(v.effort)input.effort=v.effort
  if(v['context-window'])input.context_window=v['context-window']
  if(v['session-id'])input.session_id=v['session-id']
  const timeout=Number(v['timeout-ms']??240000)
  if(!Number.isInteger(timeout)||timeout<1||timeout>3600000)throw Error('--timeout-ms must be 1..3600000')
  if(options['run-id']){
    const ids=v['run-id']
    if(!ids?.length||ids.length>100)throw Error('Expected 1..100 --run-id values')
    if(cmd==='wait')Object.assign(input,{run_ids:ids,timeout_ms:timeout})
    else input.run_id=ids[0]
  }
  if(cmd==='run'||cmd==='send'){
    if(Boolean(v.stdin)===Boolean(v.message))throw Error('Choose --stdin or --message')
    if(v.stdin&&process.stdin.isTTY)throw Error('Pipe a UTF-8 task to --stdin')
    input.message=v.stdin?await text(process.stdin):v.message
    if(!input.message.trim())throw Error('Empty task')
  }
  const {call}=await import('./client.mjs')
  const result=await call(cmd==='run'?'send':cmd,input)
  print(result)
  if(cmd==='run'&&result.run_id)print(await call('wait',{run_ids:[result.run_id],timeout_ms:timeout}))
}
main(process.argv.slice(2)).catch(error=>{
  console.error(JSON.stringify({error:error.message}))
  process.exitCode=1
})
