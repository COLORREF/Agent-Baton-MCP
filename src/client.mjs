import net from 'node:net'
import {spawn} from 'node:child_process'
import {once} from 'node:events'
import {createInterface} from 'node:readline'
import {setTimeout as delay} from 'node:timers/promises'
import {root,currentHost,approvalHost,checkSettings,needsCurrentSettings,nonce} from './config.mjs'

function request(name,args,signal,{pipe,sign}=currentHost){
  return new Promise((ok,no)=>{
    const socket=net.connect(pipe)
    const abort=()=>socket.destroy()
    signal?.addEventListener('abort',abort,{once:true})
    socket.once('error',no)
    socket.once('close',()=>{
      signal?.removeEventListener('abort',abort)
      no(Error('Host disconnected. Check history before retrying.'))
    })
    const client=nonce()
    socket.once('connect',()=>socket.write(client+'\n'))
    let sent=false
    createInterface({input:socket}).on('error',no).on('line',line=>{
      try{
        if(!sent){
          const [challenge,proof]=line.split(' ')
          if(!/^[a-f0-9]{64}$/.test(challenge)||proof!==sign('host:'+client+challenge))throw Error('Bad host handshake')
          const body=JSON.stringify({name,args})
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
  if(name==='inspect'||name==='decide'){
    try{return await request(name,args,signal,approvalHost(args.run_id))}
    catch(e){
      if(!['ENOENT','ECONNREFUSED'].includes(e.code))throw e
      throw Error('找不到待审批请求。请核对安装目录和 run_id，并用 baton_wait 确认任务仍在等待审批。宿主可能已停止。')
    }
  }
  let launched=false
  for(let i=0;i<50;i++){
    signal?.throwIfAborted()
    if(fresh)checkSettings()
    try{return await request(name,args,signal)}
    catch(e){
      // Only an explicit pre-dispatch refusal is safe to retry. Never replay
      // a send after a disconnect or an error returned by the adapter.
      if(e.code==='BATON_RESTART'){
        if(!autoStart)return {stopping:false}
        launched=false
        await delay(150)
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
