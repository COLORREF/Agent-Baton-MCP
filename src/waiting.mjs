const resume='Immediately call baton_wait with the same run_ids. Do not resend, end the turn, or check history, files or processes while waiting.'

export function waitPolicy(config={}){
  const minutes=(n,min,fallback)=>Number.isInteger(n)&&n>=min&&n<=59?n:fallback
  const interval=minutes(config.minutes,1,59)*60000
  const progress=minutes(config.progressMinutes,0,0)*60000
  const renew=config.autoRenew!==false
  const background=config.background===true
  const next=renew?(progress?'Report supplied progress if available. ':'')+resume:
    'Automatic renewal is disabled. Report the pending run IDs and wait for user instructions.'
  return {interval,progress,renew,background,next,
    instructions:(background?'Default delivery is asynchronous. ':'Keep the foreground wait active, including during local dialogs. ')+
      'On wait_timeout: '+next}
}

// The generated Codex registration reserves one hour per tool call.
export async function delegate(call,policy,name,args,signal){
  const limit=Math.min(3540000,policy.progress||Infinity,Math.max(1,Number(args.timeout_ms)||Infinity))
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
