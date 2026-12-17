import net from 'node:net'
import {spawn} from 'node:child_process'
import {createInterface} from 'node:readline'
import {setTimeout as delay} from 'node:timers/promises'
import {root,pipe,sign,nonce} from './config.mjs'

function request(name,args,signal){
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
          const {error,data}=JSON.parse(line)
          if(error)throw Error(error)
          ok(data)
          socket.end()
        }
      }catch(e){no(e);socket.destroy()}
    })
  })
}
export async function call(name,args={},signal,autoStart=true){
  for(let i=0;i<50;i++){
    signal?.throwIfAborted()
    try{return await request(name,args,signal)}
    catch(e){
      if(!['ENOENT','ECONNREFUSED'].includes(e.code))throw e
      if(!autoStart)return {stopping:false}
      if(!i){
        const host=spawn(process.execPath,['src/host.mjs'],{cwd:root,detached:true,windowsHide:true,stdio:'ignore'})
        host.unref()
      }
      await delay(100)
    }
  }
  throw Error('Agent Baton host unavailable')
}
