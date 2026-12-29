// Read the selected catalog without sending a prompt or changing the saved model.
import {DeepSeek} from './dsh.mjs'
import {Desktop} from './dsh-desktop.mjs'
const [cwd,entry,nodePath,backend,auto]=process.argv.slice(2)
const app=backend==='desktop'?new Desktop(cwd,{enabled:true,exe:entry,autoLaunch:auto!=='false'})
  :new DeepSeek(cwd,{enabled:true,entry,nodePath})
try{
  await app.start()
  const {sessionId,models,current}=await app.session()
  if(!app.desktop)await app.request('session/close',{sessionId}).catch(()=>{})
  console.log(JSON.stringify({backend:app.desktop?'desktop':'acp',models,current}))
}catch(e){
  console.log(JSON.stringify({error:app.desktop?e.message:true}))
}finally{app.stop()}
