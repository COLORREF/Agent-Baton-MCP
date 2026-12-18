import net from 'node:net'
import {randomUUID} from 'node:crypto'
import {spawn} from 'node:child_process'
import {fileURLToPath} from 'node:url'

// A detached service has no console. Start a separate terminal for status only.
if(process.argv[1]===fileURLToPath(import.meta.url)){
  process.title='Agent Baton | CodeBuddy'
  const input=net.connect(process.argv[2])
  input.on('error',()=>process.exit(1))
  input.pipe(process.stdout)
}else{
  const pipe='\\\\.\\pipe\\baton-status-'+randomUUID()
  const queue=[]
  let output
  function line(text){
    const value=String(text).replace(/[\x00-\x1f]/g,' ')+'\r\n'
    if(output)output.write(value)
    else if(queue.length<20)queue.push(value)
  }
  line('Agent Baton | CodeBuddy | Closing this window hides status only.')
  line('此窗口仅显示状态。run_id 是任务编号，不能用于网页登录。')
  line(process.cwd())
  process.on('message',m=>{if(typeof m?.baton==='string')line(m.baton)})
  const server=net.createServer(socket=>{
    server.close()
    output=socket
    process.send?.({statusWindow:'connected'})
    socket.on('error',()=>{})
    socket.on('close',()=>{output=null})
    for(const value of queue)socket.write(value)
    queue.length=0
  })
  server.on('error',()=>{})
  server.listen(pipe,()=>{
    const child=spawn(process.env.SystemRoot+'\\System32\\cmd.exe',
      ['/d','/v:off','/c','start "" "%BATON_EXE%" "%BATON_VIEW%" '+pipe],
      {windowsVerbatimArguments:true,windowsHide:false,stdio:'ignore',
       env:{SystemRoot:process.env.SystemRoot,BATON_EXE:process.execPath,BATON_VIEW:fileURLToPath(import.meta.url)}})
    child.on('error',()=>server.close())
    setTimeout(()=>{if(server.listening)server.close()},10000).unref()
  })
}
