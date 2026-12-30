import {spawn} from 'node:child_process'
import {once} from 'node:events'
import fs from 'node:fs'
import path from 'node:path'
import os from 'node:os'
import {setTimeout as delay} from 'node:timers/promises'
import {request,protocol} from '../plugins/agent-baton-dsh/wire.mjs'

export function desktopExe(){
  return [path.join(os.homedir(),'AppData','Local','Programs'),process.env.ProgramFiles]
    .filter(Boolean).map(base=>path.join(base,'DeepSeek Harness','DeepSeek Harness.exe'))
    .find(file=>fs.statSync(file,{throwIfNoEntry:false})?.isFile())
}
const disconnected=e=>['ENOENT','ECONNREFUSED','ECONNRESET','EPIPE','ETIMEDOUT','EBUSY'].includes(e.code)
async function ping(){
  try{
    const result=await request('ping',{},2000)
    if(result.protocol!==protocol)throw Error('桌面桥接协议不兼容，请更新插件并重启 Harness。')
    return result
  }catch(e){
    if(['EPERM','EACCES'].includes(e.code))
      throw Error('当前进程无权访问桌面命名管道。请确认 MCP 和 Harness 在同一 Windows 用户环境运行，检查沙箱权限。')
    if(!disconnected(e))throw e
  }
}
async function launch(file){
  if(!file||!path.isAbsolute(file)||path.basename(file).toLowerCase()!=='deepseek harness.exe'||
     !fs.statSync(file,{throwIfNoEntry:false})?.isFile())throw Error('请指定 DeepSeek Harness.exe 的完整路径。')
  const env={...process.env}
  delete env.ELECTRON_RUN_AS_NODE
  const child=spawn(file,[],{env,cwd:path.dirname(file),detached:true,windowsHide:true,stdio:'ignore'})
  await once(child,'spawn')
  child.unref()
}
let starting
export async function connect(options,probe=ping,start=launch){
  if(starting)return starting
  starting=(async()=>{
    const result=await probe()
    if(result)return result
    if(options.autoLaunch===false)throw Error('桌面桥接未连接，请检查插件并启动 DeepSeek Harness。')
    await start(options.exe||desktopExe())
    const deadline=Date.now()+Math.min(120000,Math.max(1000,Number(options.connectTimeoutMs)||60000))
    while(Date.now()<deadline){
      await delay(400)
      const ready=await probe()
      if(ready)return ready
    }
    throw Error('Desktop 连接超时。请检查插件是否已注册并启用，完成首次设置后重启 Harness。')
  })()
  try{return await starting}finally{starting=undefined}
}

export class Desktop {
  constructor(cwd,options){
    this.cwd=cwd
    this.options=options
    this.desktop=true
  }
  async start(){
    if(!this.options.enabled)throw Error('请启用 DeepSeek Harness。')
    return this
  }
  stop(){} // The application belongs to the user.
  async sessions(){
    await connect(this.options)
    return request('sessions',{cwd:this.cwd})
  }
  async session(id){
    await connect(this.options)
    const cwd=this.cwd
    const data=await request('models',{cwd,session_id:id})
    const conn={
      sessionId:id,models:data.models,unavailable:data.unavailable,
      choose(modelId){
        const m=this.models.find(x=>x.id===modelId)
        this.current=modelId
        this.options=[{id:'reasoning_effort',currentValue:modelId===data.current?data.effort??m?.defaultEffort:m?.defaultEffort,
          options:(m?.efforts??[]).map(value=>({value}))}]
      },
      async open(){
        if(data.busy)throw Error('Session busy')
        if(!this.models.some(x=>x.id===this.current))throw Error('桌面默认模型不可用，请检查供应商或指定可用模型。')
        if(!id)this.sessionId=(await request('create',{cwd})).session_id
        if(!this.sessionId)throw Error('Desktop 未返回会话 ID。')
      }
    }
    conn.choose(data.current)
    return conn
  }
}

function identity(run){
  return {cwd:run.cwd,session_id:run.session_id,run_id:run.run_id,offset:run.offset??0,phase:run.phase}
}
export function cancelDesktop(run){
  return request('cancel',identity(run))
}
export function inspectDesktop(run){
  return request('inspect',{...identity(run),receipt_v:2},4000)
}

// Never retry send or launch the app while observing a previous submission.
// A lost admission reply is recovered using the original request ID.
export async function followDesktop(run,message,progress,rpc=request){
  if(message!==undefined){
    try{
      const {offset}=await rpc('send',{...identity(run),message,model:run.model,effort:run.effort})
      progress({offset})
    }catch(e){
      if(!disconnected(e))throw e
      progress({phase:'reconnecting'})
    }
  }
  let since
  for(;;){
    try{
      const status=await rpc('wait',{...identity(run),receipt_v:2})
      if(status.state!=='running')return status
      if(since||run.phase!==status.phase||run.tools_started!==status.tools_started)
        progress({phase:status.phase,tools_started:status.tools_started})
      since=undefined
    }catch(e){
      if(!disconnected(e))throw e
      if(!since){since=Date.now();progress({phase:'reconnecting'})}
      if(Date.now()-since>60000)throw Error('Desktop 连接中断，结果未确认。请检查原会话，勿自动重发。')
      await delay(1000)
    }
  }
}
