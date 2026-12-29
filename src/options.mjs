const levels=['minimal','low','medium','high','xhigh','max']
export const efforts=['default','enabled','disabled','off','lowest','highest',...levels]

export function tokens(value){
  const match=/^(\d+(?:\.\d+)?)([km]?)$/i.exec(String(value).trim())
  if(!match)return null
  const size=Number(match[1])*({'':1,k:1000,m:1000000})[match[2].toLowerCase()]
  return Number.isSafeInteger(size)&&size>0?size:null
}

export function observe(conn,event){
  const u=event.params?.update
  if(u?.sessionUpdate==='usage_update'&&tokens(u.size))conn.size=tokens(u.size)
  if(u?.sessionUpdate==='config_option_update'&&u.configOptions)conn.options=u.configOptions
}

function option(conn,id){return conn.options?.find(o=>o.id===id)}
function values(o){return (o?.options||[]).map(x=>String(x.value))}
export function capabilities(conn){
  const thought=option(conn,'reasoning_effort')??option(conn,'thought_level'),window=option(conn,'context_window')
  const model=conn.models.find(m=>m.id===conn.current)
  const declared=model?.efforts||[]
  const choices=values(thought).filter(x=>!levels.includes(x)||!declared.length||declared.includes(x))
  return {
    effort:thought?.currentValue??null,efforts:choices,
    context_window:tokens(window?.currentValue)??conn.size??null,
    context_windows:values(window).map(tokens).filter(Boolean).sort((a,b)=>a-b),
    max_input_tokens:model?.max_input_tokens??null
  }
}

async function setOption(conn,configId,value){
  if(conn.choose){
    option(conn,configId).currentValue=value
    return
  }
  const result=await conn.rpc('session/set_config_option',{sessionId:conn.sessionId,configId,value},m=>observe(conn,m))
  if(result?.configOptions)conn.options=result.configOptions
  if(String(option(conn,configId)?.currentValue)!==String(value))
    throw Error('CLI 未确认配置 '+configId+'，未发送任务。')
}

export async function switchModel(conn,id){
  if(conn.choose)return conn.choose(id)
  conn.size=null
  if(option(conn,'model')){
    await setOption(conn,'model',id)
  }else{
    conn.options=[]
    await conn.rpc('session/set_model',{sessionId:conn.sessionId,modelId:id},m=>observe(conn,m))
  }
  conn.current=id
}

export async function configure(conn,preferences){
  const caps=capabilities(conn)
  const error=(state,requested)=>({state,requested,model:conn.current,...caps,
    message:'未发送任务。请核对模型能力并选择支持的档位，或指定 default 沿用原生设置。'})
  const effort=preferences.effort??'default'
  const window=preferences.context_window??'default'
  const changes=[]
  if(effort!=='default'){
    const ranked=levels.filter(x=>caps.efforts.includes(x))
    const value=effort==='highest'?ranked.at(-1):effort==='lowest'?ranked[0]:effort
    if(!value||!caps.efforts.includes(value))return error('effort_unsupported',effort)
    changes.push([option(conn,'reasoning_effort')?'reasoning_effort':'thought_level',value])
  }
  let desired
  if(window!=='default'){
    const available=caps.context_windows
    const max=caps.max_input_tokens
    desired=window==='highest'?available.at(-1)??max:window==='lowest'?available[0]:tokens(window)
    if(!desired)return error('context_window_unverified',window)
    if(desired!==caps.context_window){
      if(!available.length){
        if(desired&&max&&desired>max)return error('context_window_unsupported',window)
        return error('context_window_unverified',window)
      }
      const choice=option(conn,'context_window').options.find(x=>tokens(x.value)===desired)
      if(!choice)return error('context_window_unsupported',window)
      changes.push(['context_window',choice.value])
    }
  }
  // Validate both fields before writing either one. Verify the final combined state.
  for(const [key,value] of changes){
    if(option(conn,key)?.currentValue!==value)await setOption(conn,key,value)
  }
  for(const [key,value] of changes){
    if(String(option(conn,key)?.currentValue)!==String(value))return error('option_unverified',value)
  }
  if(desired&&capabilities(conn).context_window!==desired)return error('context_window_unverified',window)
  return null
}
