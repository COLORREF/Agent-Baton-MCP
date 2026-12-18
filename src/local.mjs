import {createInterface} from 'node:readline/promises'
import {call} from './client.mjs'
const [, ,cmd,run_id]=process.argv
try{
  if(cmd==='approve'){
    if(!run_id)throw Error('用法：.\\approve.cmd <run_id>')
    if(!process.stdin.isTTY||!process.stdout.isTTY)throw Error('请在交互式 PowerShell 窗口直接运行，不能重定向输入或输出。')
    for(;;){
      const p=await call('inspect',{run_id})
      console.log('任务 %s，当前待审批 %d 项。请核对本次操作：',run_id,p.pending_count)
      console.log(JSON.stringify(p.detail,null,2))
      const rl=createInterface({input:process.stdin,output:process.stdout})
      let answer
      try{answer=await rl.question('输入 YES 仅允许本次操作，其他输入拒绝，Ctrl+C 退出：')}
      finally{rl.close()}
      const allow=answer==='YES'
      const result=await call('decide',{run_id,id:p.id,allow})
      console.log(allow?'已提交本次允许。':'已提交本次拒绝。')
      if(!result.pending_count)break
    }
    console.log('当前审批已处理。请让主助手继续 baton_wait，后续操作可能再次请求审批。')
  }else if(cmd==='shutdown')console.log(await call('shutdown',{},undefined,false))
  else throw Error('Expected approve or shutdown')
}catch(e){console.error(e.message);process.exitCode=1}
