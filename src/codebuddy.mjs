import http from 'node:http'
import net from 'node:net'
import fs from 'node:fs'
import {spawn} from 'node:child_process'
import {setTimeout as delay} from 'node:timers/promises'
import {createInterface} from 'node:readline'
import {cfg,entry,nonce} from './config.mjs'

const host='127.0.0.1'
export const login='未登录 CodeBuddy。请打开 AgentBaton.pyw 或 login.cmd，点击登录，在浏览器完成官方授权后重试。https://www.codebuddy.cn/docs/cli/quickstart'
async function freePort(){
  const s=net.createServer()
  await new Promise((ok,no)=>s.once('error',no).listen(0,host,ok))
  const port=s.address().port
  await new Promise(ok=>s.close(ok))
  return port
}

export class CodeBuddy {
  constructor(cwd){
    this.cwd=cwd
    this.fixed=Boolean(cfg.password||cfg.passwordEnv||cfg.passwordFile)
    const password=cfg.password?cfg.password:cfg.passwordEnv?process.env[cfg.passwordEnv]:
      cfg.passwordFile?fs.readFileSync(cfg.passwordFile,'utf8').replace(/^\uFEFF/,'').trim():nonce()
    if(typeof password!=='string'||!/^[-A-Za-z0-9._~+/=]{16,256}$/.test(password))
      throw Error('请检查网页密码设置，密码应为 16–256 位字母、数字或 ._~+/=-')
    this.password=password
  }
  async start(){
    this.port=await freePort()
    this.url='http://'+host+':'+this.port
    const visible=cfg.showConsole===true&&process.platform==='win32'
    const args=visible?['--import',new URL('./console.mjs',import.meta.url).href]:[]
    this.child=spawn(process.execPath,[...args,entry,'--serve','--host',host,'--port',String(this.port),'--auth','password','--permission-mode','default'],{
      cwd:this.cwd,windowsHide:!visible,detached:visible,stdio:visible?['ignore','ignore','ignore','ipc']:'ignore',
      env:{...process.env,SERVER__HOST:host,CODEBUDDY_GATEWAY_PASSWORD:this.password,DISABLE_AUTOUPDATER:'1'}
    })
    this.child.on('error',()=>{this.dead=true})
    this.child.on('exit',()=>{this.dead=true})
    const deadline=Date.now()+60000
    while(!this.dead && Date.now()<deadline){
      try{
        const r=await fetch(this.url+'/api/v1/auth/account/status',{
          headers:this.headers(),signal:AbortSignal.timeout(4000),redirect:'error'})
        if(r.ok){
          const {data}=await r.json()
          if(data?.authenticated===true){this.log('Ready: '+this.url);return this}
          if(data?.authenticated===false)throw Error(login)
        }
      }catch(e){if(e.message===login)throw e}
      await delay(400)
    }
    throw Error('CodeBuddy 服务启动或账号状态检查失败，请核对完整版路径和版本。')
  }
  log(text){
    if(this.child?.connected)this.child.send({baton:text},()=>{})
  }
  headers(){
    return {'x-codebuddy-request':'1',Authorization:'Bearer '+this.password,'Content-Type':'application/json',Accept:'application/json, text/event-stream'}
  }
  open(){
    if(process.platform!=='win32')throw Error('当前自动打开功能仅支持 Windows')
    // Official local sign-in link stays outside MCP payloads and persisted state.
    const target=this.fixed?this.url:this.url+'/?password='+this.password
    const p=spawn(process.env.SystemRoot+'\\explorer.exe',[target],{windowsHide:true,stdio:'ignore'})
    p.on('error',()=>{})
    p.unref()
  }
  async connect(){
    const r=await fetch(this.url+'/api/v1/acp/connect',{method:'POST',headers:this.headers(),redirect:'error',signal:AbortSignal.timeout(15000)})
    if(!r.ok)throw Error('ACP connect HTTP '+r.status)
    const grant=await r.json()
    if(!grant.connectionId)throw Error('Missing ACP grant')
    const headers={...this.headers(),'acp-connection-id':grant.connectionId}
    if(grant.sessionToken)headers['acp-session-token']=grant.sessionToken
    const post=body=>new Promise((resolve,reject)=>{
      const req=http.request(this.url+'/api/v1/acp',{method:'POST',headers},res=>{
        if(res.statusCode>=300){res.resume();reject(Error('ACP HTTP '+res.statusCode))}
        else resolve(res)
      })
      req.on('error',reject)
      if(body.method!=='session/prompt')req.setTimeout(60000,()=>req.destroy(Error('ACP control timeout')))
      req.end(JSON.stringify({jsonrpc:'2.0',...body}))
    })
    let seq=0
    const control=async body=>{const res=await post(body);res.resume()}
    async function rpc(method,params,event=()=>{}){
      const id=++seq
      const res=await post({id,method,params})
      for await(const line of createInterface({input:res,crlfDelay:Infinity})){
        if(!line.startsWith('data:')&&!line.startsWith('{'))continue
        const m=JSON.parse(line.replace(/^data:\s*/,''))
        if(m.method){await event(m,control);continue}
        if(m.id!==id)continue
        res.resume()
        if(m.error)throw Error(/login|authentication required|登录/i.test(m.error.message)?login:method+' failed ('+m.error.code+')')
        return m.result
      }
      throw Error('ACP stream ended without a result')
    }
    await rpc('initialize',{protocolVersion:1,clientInfo:{name:'agent-baton',version:'0.1.0'},clientCapabilities:{}})
    return {rpc,control}
  }
  async session(sessionId,model){
    const c=await this.connect()
    const params={cwd:this.cwd,mcpServers:[]}
    const result=sessionId?await c.rpc('session/load',{...params,sessionId}):await c.rpc('session/new',params)
    sessionId??=result.sessionId
    if(!sessionId)throw Error('No session id')
    const models=(result.models?.availableModels||[]).map(x=>({id:x.modelId,name:x.name}))
    let current=result.models?.currentModelId
    if(model&&model!==current){
      if(!models.some(x=>x.id===model))throw Error('未知或不可用的模型，请先调用 baton_models 查询。')
      await c.rpc('session/set_model',{sessionId,modelId:model})
      current=model
    }
    return {...c,sessionId,models,current}
  }
  stop(){this.child?.kill()}
}
