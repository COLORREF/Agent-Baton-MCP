import {switchModel} from './options.mjs'
const supported=['codebuddy','dsh']

export function routes(request,settings,previous){
  const {routing={},codebuddy={}}=settings
  const explicit=request.harness
  if(explicit!==undefined&&!supported.includes(explicit))
    throw Error('Unknown harness. 支持 codebuddy、dsh。')
  if(previous&&!supported.includes(previous))throw Error('该历史会话的助手已不再支持')
  if(explicit&&previous&&explicit!==previous)
    throw Error('续聊必须使用原助手 '+previous)
  if(explicit||previous)return [explicit||previous]
  if(!codebuddy.enabled&&!settings.dsh?.enabled)
    throw Error('未启用任何 CLI。请在 AgentBaton.pyw 启用 CodeBuddy 或 DeepSeek Harness，保存后重启 MCP。')
  const priority=routing.priority??[]
  if(!Array.isArray(priority)||priority.some(x=>!supported.includes(x)))
    throw Error('请检查 baton.routing.priority 中的 CLI 名称。')
  // Empty priority keeps the legacy first-enabled behaviour.
  const order=priority.length?[...new Set([...priority,...supported])]:
    supported.filter(x=>settings[x]?.enabled)
  return routing.autoFallback===true&&!request.session_id?order:order.slice(0,1)
}

const normalize=s=>s.normalize('NFKC').toLowerCase().replace(/[\s._:/-]+/gu,'')

export function matchModel(query,models,preferred,policy={}){
  const exact=models.find(m=>m.id===query)
  if(exact)return {id:exact.id}
  let candidates=[]
  if(policy.modelMatch!=='exact'){
    candidates=models.filter(m=>m.name===query)
    const needle=normalize(query)
    const words=query.split(/\s+/).map(normalize).filter(Boolean)
    const byLabel=matches=>models.filter(m=>[m.id,m.name].some(s=>s&&matches(normalize(s))))
    if(needle&&!candidates.length)candidates=byLabel(s=>s===needle)
    if(needle&&!candidates.length)candidates=byLabel(s=>words.every(w=>s.includes(w)))
  }
  if(candidates.length===1)return {id:candidates[0].id}
  const info={requested_model:query,default_model:preferred||null}
  if(!candidates.length)return {...info,state:'model_not_found',available_count:models.length,
    message:'没有匹配的模型。请确认模型 ID 或用 baton_models 查询，未发送任务。'}
  if(policy.ambiguousModel==='prefer_default'&&candidates.some(m=>m.id===preferred))
    return {id:preferred}
  return {...info,state:'model_ambiguous',candidates:candidates.map(m=>({...m,default:m.id===preferred})),
    message:'存在多个匹配模型。请用户选择后指定该助手和完整模型 ID，未发送任务。'}
}

// This phase never receives the prompt. Once it returns, the caller sends at most once.
export async function prepare(order,connect,request,policy,signal){
  const skipped=[]
  let missing
  for(const harness of order){
    signal?.throwIfAborted()
    try{
      const app=await connect(harness)
      const conn=await app.session(request.session_id)
      const configured=app.options.defaultModel
      const preferred=request.session_id?conn.current:configured||conn.current
      const model=request.model||(!request.session_id&&configured)
      if(!request.list&&model&&model!==conn.current){
        const selected=matchModel(model,conn.models,preferred,request.model?policy:{modelMatch:'exact'})
        if(selected.state==='model_ambiguous')return {issue:{...selected,harness,skipped}}
        if(selected.state==='model_not_found'){
          missing??={...selected,harness}
          skipped.push({harness,state:selected.state,model,available_count:conn.models.length})
          continue
        }
        if(selected.id!==conn.current){
          await switchModel(conn,selected.id)
        }
      }
      return {harness,app,conn,skipped:skipped.length?skipped:undefined}
    }catch(e){
      if(order.length===1)throw e
      skipped.push({harness,error:e.message})
    }
  }
  if(missing)return {issue:{...missing,skipped}}
  throw Error('没有可用的 CLI。'+skipped.map(x=>x.harness+'：'+x.error).join('；'))
}
