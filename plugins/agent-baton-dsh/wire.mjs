import crypto from 'node:crypto'
import fs from 'node:fs'
import net from 'node:net'
import os from 'node:os'
import path from 'node:path'

export const protocol=1
const limit=4*1024*1024
const nonce=()=>crypto.randomBytes(32).toString('hex')
const valid=s=>typeof s==='string'&&/^[0-9a-f]{64}$/.test(s)
function endpoint(create=false){
  const dir=path.resolve(process.env.DSH_HOME||path.join(os.homedir(),'.dsh'),'agent-baton')
  const file=path.join(dir,'ipc.key')
  if(create){
    fs.mkdirSync(dir,{recursive:true,mode:0o700})
    try{fs.writeFileSync(file,crypto.randomBytes(32),{flag:'wx',mode:0o600})}
    catch(e){if(e.code!=='EEXIST')throw e}
  }
  const key=fs.readFileSync(file)
  if(key.length!==32)throw Error('Invalid Desktop bridge key')
  const sign=value=>crypto.createHmac('sha256',key).update(value).digest('hex')
  const pipe=process.platform==='win32'?'\\\\.\\pipe\\agent-baton-dsh-'+sign('pipe').slice(0,32):path.join(dir,'bridge.sock')
  return {pipe,sign}
}
function verify(expected,proof){
  if(!valid(proof)||!crypto.timingSafeEqual(Buffer.from(expected),Buffer.from(proof)))throw Error('Desktop bridge authentication failed')
}
function send(socket,message,end=false){
  const data=JSON.stringify(message)+'\n'
  if(Buffer.byteLength(data)>limit)throw Error('Desktop message too large')
  if(end)socket.end(data)
  else socket.write(data)
}
function receive(socket,onLine,fail){
  let buffer=''
  socket.setEncoding('utf8')
  socket.on('data',chunk=>{
    try{
      buffer+=chunk
      if(Buffer.byteLength(buffer)>limit)throw Error('Desktop frame too large')
      const i=buffer.indexOf('\n')
      if(i<0)return
      if(i!==buffer.length-1)throw Error('Unexpected Desktop frame')
      const line=JSON.parse(buffer)
      buffer=''
      onLine(line)
    }catch(e){fail(e);socket.destroy()}
  })
}

export function serve(handler,log){
  const {pipe,sign}=endpoint(true)
  const sockets=new Set()
  const server=net.createServer(socket=>{
    sockets.add(socket)
    const ctrl=new AbortController(),challenge=nonce()
    socket.once('close',()=>{sockets.delete(socket);ctrl.abort()})
    socket.on('error',()=>socket.destroy())
    socket.setTimeout(5000,()=>socket.destroy())
    let session,done=false
    receive(socket,frame=>{
      if(done)throw Error()
      if(!session){
        if(!valid(frame.client))throw Error()
        session=frame.client+challenge
        return send(socket,{challenge,proof:sign('host:'+session)})
      }
      done=true
      verify(sign('client:'+session+frame.body),frame.mac)
      const {method,args}=JSON.parse(frame.body)
      socket.setTimeout(75000)
      const reply=result=>{
        if(socket.destroyed)return
        const body=JSON.stringify(result)
        send(socket,{body,mac:sign('reply:'+session+body)},true)
      }
      Promise.resolve().then(()=>handler(method,args,ctrl.signal)).then(data=>reply({data}))
        .catch(e=>reply({error:e.publicMessage||'Desktop 操作失败，请检查会话状态及插件兼容性。'}))
        .catch(()=>socket.destroy())
    },()=>{})
  })
  server.on('error',e=>log('Agent Baton IPC: '+e.code))
  server.listen(pipe)
  return ()=>{
    server.close()
    for(const sock of sockets)sock.destroy()
  }
}

export async function request(method,args={},timeout=65000){
  const {pipe,sign}=endpoint()
  return new Promise((resolve,reject)=>{
    const client=nonce()
    let session
    const socket=net.connect(pipe)
    const timer=setTimeout(()=>socket.destroy(Object.assign(Error('Desktop 请求超时'),{code:'ETIMEDOUT'})),timeout)
    socket.once('error',reject).once('close',()=>{
      clearTimeout(timer)
      reject(Object.assign(Error('Desktop 连接已断开'),{code:'ECONNRESET'}))
    })
    socket.once('connect',()=>send(socket,{client}))
    receive(socket,frame=>{
      if(!session){
        if(!valid(frame.challenge))throw Error('Invalid Desktop handshake')
        session=client+frame.challenge
        verify(sign('host:'+session),frame.proof)
        const body=JSON.stringify({method,args})
        return send(socket,{body,mac:sign('client:'+session+body)})
      }
      verify(sign('reply:'+session+frame.body),frame.mac)
      const {data,error}=JSON.parse(frame.body)
      socket.end()
      if(error)reject(Object.assign(Error(error),{remote:true}))
      else resolve(data)
    },reject)
  })
}
