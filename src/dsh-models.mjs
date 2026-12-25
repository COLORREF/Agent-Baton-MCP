// Read the live ACP catalog without sending a prompt or changing the saved model.
import {DeepSeek} from './dsh.mjs'
const [cwd,entry,nodePath]=process.argv.slice(2)
const app=new DeepSeek(cwd,{enabled:true,entry,nodePath})
try{
  await app.start()
  const {sessionId,models,current}=await app.session()
  await app.request('session/close',{sessionId}).catch(()=>{})
  console.log(JSON.stringify({models,current}))
}catch{
  console.log(JSON.stringify({error:true}))
}finally{app.stop()}
