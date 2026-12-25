import {spawn} from 'node:child_process'
import {createInterface} from 'node:readline'
import fs from 'node:fs'
import path from 'node:path'
import {settings,root} from './config.mjs'
import {observe} from './options.mjs'

// One ACP server per workspace. Route notifications by session, replies by RPC id.
export class DeepSeek {
  constructor(cwd){
    this.cwd=cwd
    this.options={...settings.dsh,openWeb:false}
    this.calls=new Map()
    this.sessions=new Map()
    this.sequence=0
  }

  async start(){
    if(!this.options.enabled)throw Error('请在 DeepSeek Harness 页启用助手。')
    const entry=path.resolve(root,this.options.entry||'runtime/dsh/lib/bin.js')
    if(!fs.statSync(entry,{throwIfNoEntry:false})?.isFile()||!/\.(?:[cm]?js|exe)$/i.test(entry))
      throw Error('请指定官方 dsh 的 lib/bin.js 或 dsh.exe。')
    const js=!entry.toLowerCase().endsWith('.exe')
    if(js&&this.options.nodePath&&!path.isAbsolute(this.options.nodePath))throw Error('请填写 DSH Node.js 绝对路径。')
    this.child=spawn(js?(this.options.nodePath||process.execPath):entry,[...(js?[entry]:[]),'--profile','acp'],{
      cwd:this.cwd,windowsHide:true,stdio:['pipe','pipe','ignore']
    })
    const fail=()=>this.stop()
    this.child.once('error',fail).once('close',fail)
    this.child.stdin.on('error',fail)
    createInterface({input:this.child.stdout}).on('error',fail).on('line',line=>{
      try{this.receive(JSON.parse(line))}catch{fail()}
    })
    const init=await this.request('initialize',{protocolVersion:1,clientCapabilities:{}})
    if(init.protocolVersion!==1)throw Error('需要支持 ACP v1 的 DeepSeek Harness。')
    return this
  }
  stop(){
    if(this.dead)return
    this.dead=true
    this.child?.stdin.end()
    for(const call of this.calls.values())call.reject(Error('DeepSeek Harness 已断开，请检查入口、Node 版本和 DSH 配置。'))
    this.calls.clear()
    const child=this.child
    if(child)setTimeout(()=>{if(child.exitCode===null)child.kill()},2000).unref()
  }
  write(message){
    if(this.dead)throw Error('DSH 已断开')
    this.child.stdin.write(JSON.stringify({jsonrpc:'2.0',...message})+'\n')
  }
  request(method,params){
    const id=++this.sequence
    return new Promise((resolve,reject)=>{
      this.write({id,method,params})
      const timer=method==='session/prompt'?null:setTimeout(()=>{
        this.calls.delete(id)
        reject(Error('DSH 配置请求超时，未发送任务。'))
      },60000)
      this.calls.set(id,{
        resolve:value=>{clearTimeout(timer);resolve(value)},
        reject:error=>{clearTimeout(timer);reject(error)}
      })
    })
  }
  receive(message){
    if(!message.method){
      const call=this.calls.get(message.id)
      if(!call)return
      this.calls.delete(message.id)
      if(message.error)call.reject(Error('DSH: '+message.error.message))
      else call.resolve(message.result)
      return
    }
    const conn=this.sessions.get(message.params?.sessionId)
    if(conn?.handler){
      observe(conn,message)
      Promise.resolve(conn.handler(message,conn.control)).catch(()=>this.stop())
    }else if(message.id!=null){
      this.write({id:message.id,error:{code:-32601,message:'No active prompt'}})
    }
  }
  async session(id){
    if(id&&this.sessions.has(id))return this.sessions.get(id)
    const result=await this.request(id?'session/resume':'session/new',{
      cwd:this.cwd,mcpServers:[],...(id?{sessionId:id}:{})
    })
    const sessionId=id||result.sessionId
    const options=result.configOptions||[]
    const model=options.find(o=>o.id==='model')
    if(!sessionId||!model?.currentValue)throw Error('DSH 未返回会话或模型配置，请检查 ACP 版本。')
    const models=model.options.flatMap(o=>o.options??[o]).map(o=>({id:o.value,name:o.name||o.value}))
    const conn={sessionId,options,models,current:model.currentValue,
      control:async message=>this.write(message),
      rpc:async(method,params,handler)=>{
        if(conn.handler)throw Error('Session busy')
        conn.handler=handler
        try{return await this.request(method,params)}
        finally{conn.handler=null}
      }}
    this.sessions.set(sessionId,conn)
    return conn
  }
}
