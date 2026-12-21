const maxWait=59*60000

// Codex may yield its wrapper while the original MCP request is still pending.
// This is a hint for that wrapper, never an extra MCP argument or a sleep.
function wrapperHint(ms){
  return 'For foreground calls via Codex functions.exec, use this first line if supported:\n// @exec: {"yield_time_ms":'+ms+
    '}\nOn "Script running", immediately use functions.wait on the same cell_id with that yield_time_ms '+
    '(or the longest allowed). No new MCP call. Never pass yield_time_ms to MCP.'
}

export function waitPolicy(config={}){
  const minutes=(n,min,fallback)=>Number.isInteger(n)&&n>=min&&n<=59?n:fallback
  const interval=minutes(config.minutes,1,59)*60000
  const supervise=config.supervise===true
  const progress=minutes(config.progressMinutes,supervise?1:0,supervise?10:0)*60000
  const renew=config.autoRenew!==false
  const background=config.background===true
  const budget=Math.min(maxWait,progress||Infinity,renew?Infinity:interval)
  const hint=wrapperHint(budget)
  const progressAction=supervise?'Review progress and check relevant read-only evidence if useful. ':
    progress?'Report only the supplied progress. ':''
  const resume=renew?'Immediately call baton_wait with the same run_ids. Do not resend or end the turn.':
    'Automatic renewal is disabled. Report pending run IDs and wait for user instructions.'
  const next=progressAction+resume
  const quiet='While pending, including local dialogs, skip updates and checks of history, files or processes unless asked.'
  return {interval,progress,renew,background,budget,
    next:renew?next+' '+hint:next,
    instructions:hint+' '+quiet+' Only on MCP wait_timeout: '+next}
}

// The generated Codex registration reserves one hour per tool call.
export async function delegate(call,policy,name,args,signal){
  const limit=Math.min(policy.budget,Math.max(1,Number(args.timeout_ms)||Infinity))
  const deadline=Date.now()+limit
  let receipt,ids=args.run_ids
  if(name==='send'){
    receipt=await call('send',args,signal)
    if(!receipt.run_id)return receipt
    if(args.background??policy.background)return {...receipt,next:'后台委派已受理。保留 run_id，可用 baton_wait 等待结果。'}
    ids=[receipt.run_id]
  }
  for(;;){
    signal?.throwIfAborted()
    const remaining=deadline-Date.now()
    const timeout_ms=Math.max(1,Math.min(policy.interval,remaining))
    const result=await call('wait',{run_ids:ids,timeout_ms,progress:!!policy.progress},signal)
    if(result.state!=='wait_timeout')return result
    if(!policy.renew||remaining<=policy.interval||Date.now()>=deadline)
      return {...receipt,...result,next:policy.next}
  }
}
