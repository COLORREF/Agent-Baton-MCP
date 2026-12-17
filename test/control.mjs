import {call} from '../src/client.mjs'
import path from 'node:path'
import fs from 'node:fs'
import os from 'node:os'
const cwd=fs.mkdtempSync(path.join(os.tmpdir(),'baton-test-'))
fs.mkdirSync(path.join(cwd,'data'))
fs.writeFileSync(path.join(cwd,'data','105.txt'),'tail-cli')
const send=message=>call('send',{cwd,message})
const wait=(r,ms)=>call('wait',{run_ids:[r.run_id],timeout_ms:ms})
try{
  const r=await send('No tools. List 100 short examples of colors.')
  await new Promise(ok=>setTimeout(ok,1200))
  console.log(await call('cancel',{run_id:r.run_id}))
  const x=await wait(r,20000)
  console.log('cancel',x.state,x.reason,x.error)
  const q=await send('Only request Bash to run exactly cat data/105.txt in this directory. No other tools. If denied stop and reply DENIED.')
  const y=await wait(q,30000)
  console.log('permission',y.state,y.error)
  if(y.state==='needs_input'){
    const {id}=await call('inspect',{run_id:q.run_id})
    await call('decide',{run_id:q.run_id,id,allow:false})
    const z=await wait(q,30000)
    console.log('reject',z.state,z.reason,z.error,z.failed_tools)
  }else if(y.state==='wait_timeout')await call('cancel',{run_id:q.run_id})
}finally{await call('shutdown').catch(e=>console.log(e.message))}
