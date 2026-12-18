// GUI helper. Inspect one transient session without sending a prompt.
import {CodeBuddy} from './codebuddy.mjs'
import {capabilities,switchModel} from './options.mjs'

const [entry,cwd,selected]=process.argv.slice(2)
const app=new CodeBuddy(cwd,{})
app.entry=entry
app.env={CODEBUDDY_FORCE_LITE_WB_BUNDLE:process.env.CODEBUDDY_FORCE_LITE_WB_BUNDLE}
const timer=setTimeout(()=>{app.stop();process.exit(1)},90000)
try{
  await app.start({persist:false})
  const conn=await app.session()
  const current=conn.current
  if(selected&&selected!==current&&conn.models.some(m=>m.id===selected))
    await switchModel(conn,selected)
  console.log(JSON.stringify({models:conn.models,current,selected:conn.current,capabilities:capabilities(conn)}))
}catch(e){
  console.log(JSON.stringify({error:e.message===app.login?'login':'models'}))
}finally{
  clearTimeout(timer)
  app.stop()
}
