import {createInterface} from 'node:readline/promises'
import {call} from './client.mjs'
const [, ,cmd,run_id]=process.argv
try{
  if(cmd==='approve'){
    if(!process.stdin.isTTY)throw Error('Requires interactive console')
    const p=await call('inspect',{run_id})
    console.log(JSON.stringify(p.detail,null,2))
    const rl=createInterface({input:process.stdin,output:process.stdout})
    const answer=await rl.question('Type YES to allow this tool once. Anything else rejects: ')
    rl.close()
    console.log(await call('decide',{run_id,id:p.id,allow:answer==='YES'}))
  }else if(cmd==='shutdown')console.log(await call('shutdown'))
  else throw Error('Expected approve or shutdown')
}catch(e){console.error(e.message);process.exitCode=1}
