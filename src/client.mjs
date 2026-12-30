import net from 'node:net'
import {randomUUID} from 'node:crypto'
import {spawn} from 'node:child_process'
import {once} from 'node:events'
import {createInterface} from 'node:readline'
import {setTimeout as delay} from 'node:timers/promises'
import {root,currentHost,approvalHost,checkSettings,needsCurrentSettings,nonce} from './config.mjs'

function request(name,args,signal,{pipe,sign}=currentHost,requestId){
  return new Promise((ok,no)=>{
    signal?.throwIfAborted()
    const socket=net.connect(pipe)
    const abort=()=>{no(signal.reason);socket.destroy()}
    signal?.addEventListener('abort',abort,{once:true})
    let sent=false
    const lost=e=>{
      if(!sent&&e?.code)return no(e)
      const hint=name==='send'?'委派回执丢失。请用 baton_wait 核对 run_id '+requestId+'，若无记录请检查原会话，勿自动重发。'
        :'后台连接中断，请核对任务状态。'
      no(Object.assign(Error(hint),{code:'BATON_DISCONNECTED'}))
    }
    socket.once('error',lost)
    socket.once('close',()=>{
      signal?.removeEventListener('abort',abort)
      lost()
    })
    const client=nonce()
    socket.once('connect',()=>socket.write(client+'\n'))
    createInterface({input:socket}).on('error',lost).on('line',line=>{
      try{
        if(!sent){
          const [challenge,proof]=line.split(' ')
          if(!/^[a-f0-9]{64}$/.test(challenge)||proof!==sign('host:'+client+challenge))throw Error('Bad host handshake')
          const body=JSON.stringify({name,args,requestId})
          socket.write(JSON.stringify({body,mac:sign('client:'+client+challenge+body)})+'\n')
          sent=true
        }else{
          const {error,data,restarting}=JSON.parse(line)
          if(restarting)throw Object.assign(Error('Host restarting'),{code:'BATON_RESTART'})
          if(error)throw Error(error)
          ok(data)
          socket.end()
        }
      }catch(e){no(e);socket.destroy()}
    })
  })
}
export async function call(name,args={},signal,autoStart=true){
  const fresh=needsCurrentSettings(name,args)
  const requestId=name==='send'?randomUUID():undefined
  const passive=name==='wait'||name==='history'&&!args.native_sessions
  const deadline=Date.now()+Math.min(3600000,Math.max(1,Number(args.timeout_ms)||240000))
  if(name==='inspect'||name==='decide'){
    try{return await request(name,args,signal,approvalHost(args.run_id))}
    catch(e){
      if(!['ENOENT','ECONNREFUSED'].includes(e.code))throw e
      throw Error('找不到待审批请求。请核对安装目录和 run_id，并用 baton_wait 确认任务仍在等待审批。宿主可能已停止。')
    }
  }
  let launched=false,reconnects=0
  for(let i=0;i<50;i++){
    signal?.throwIfAborted()
    if(fresh)checkSettings()
    const input=reconnects&&name==='wait'?{...args,timeout_ms:Math.max(1,deadline-Date.now())}:args
    try{return await request(name,input,signal,currentHost,requestId)}
    catch(e){
      // Only an explicit pre-dispatch refusal is safe to retry. Never replay
      // a send after a disconnect or an error returned by the adapter.
      if(e.code==='BATON_RESTART'){
        if(!autoStart)return {stopping:false}
        launched=false
        await delay(150)
        continue
      }
      if(passive&&autoStart&&['BATON_DISCONNECTED','ECONNRESET','EPIPE','EBUSY'].includes(e.code)&&reconnects++<2){
        launched=false
        await delay(100,undefined,{signal})
        continue
      }
      if(!['ENOENT','ECONNREFUSED'].includes(e.code))throw e
      if(!autoStart)return {stopping:false}
      if(!launched){
        checkSettings()
        launched=true
        const host=spawn(process.execPath,['src/host.mjs'],{cwd:root,detached:true,windowsHide:true,stdio:'ignore'})
        await once(host,'spawn')
        host.unref()
      }
      await delay(100)
    }
  }
  throw Error('Agent Baton host unavailable')
}
