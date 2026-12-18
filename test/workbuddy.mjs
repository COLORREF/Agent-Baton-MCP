import {spawnSync} from 'node:child_process'
import {test} from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'

// A disposable mock installation. Never touches the user's CLI or credentials.
test('WorkBuddy routing, configuration and authentication failures',async t=>{
  const root=fs.mkdtempSync(path.join(os.tmpdir(),'baton-mock-'))
  const cli=path.join(root,'versions/5.13.1/resources/app.asar.unpacked/cli')
  const cwd=path.join(root,'测试 project')
  const exe=path.join(root,'WorkBuddy.exe')
  const configDir=path.join(root,'test account')
  for(const dir of [cwd,configDir,path.join(cli,'bin'),path.join(cli,'dist')])fs.mkdirSync(dir,{recursive:true})
  fs.writeFileSync(exe,'')
  fs.writeFileSync(path.join(cli,'dist/codebuddy-lite-wb.mjs'),'')
  fs.writeFileSync(path.join(cli,'bin/codebuddy'),String.raw`
const http=require('node:http')
const fs=require('node:fs')
const path=require('node:path')
const env=process.env
const lite=env.CODEBUDDY_FORCE_LITE_WB_BUNDLE==='1'
const config=fs.realpathSync.native(path.join(process.cwd(),'../test account'))
const valid=!lite||(env.CODEBUDDY_CONFIG_DIR===env.WORKBUDDY_CONFIG_DIR&&fs.realpathSync.native(env.CODEBUDDY_CONFIG_DIR)===config)
http.createServer(async(req,res)=>{
  const send=data=>res.end(JSON.stringify(data)+'\n')
  if(req.url.endsWith('/status'))return send({data:{authenticated:valid&&!fs.existsSync('signed-out')}})
  if(req.url.endsWith('/connect'))return send({connectionId:'local'})
  let body=''
  for await(const chunk of req)body+=chunk
  const {method,id,params}=JSON.parse(body)
  if(method==='session/prompt'){
    const text=params.prompt[0].text
    if(text==='rpc')return send({id,error:{code:-32000,message:'Authentication required'}})
    const reply=text==='stale'?'Authentication required. Please use /login command':text
    res.write(JSON.stringify({method:'session/update',params:{update:{sessionUpdate:'agent_message_chunk',content:{type:'text',text:reply}}}})+'\n')
    return send({id,result:{stopReason:'end_turn'}})
  }
  const configOptions=[
    {id:'thought_level',currentValue:params.configId==='thought_level'?params.value:'enabled',options:[{value:'high'},{value:'max'}]},
    {id:'context_window',currentValue:'1000000',options:[{value:'200000'},{value:'1000000'}]}
  ]
  send({id,result:{configOptions,sessionId:params.sessionId||'mock',models:{currentModelId:lite?'lite':'full',availableModels:[{modelId:'other'},{modelId:'ds-pro'},{modelId:'ds-fast'}]}}})
}).listen(Number(process.argv[process.argv.indexOf('--port')+1]),'127.0.0.1')
`)
  process.env.BATON_CONFIG=path.join(root,'config.json')
  process.env.USERPROFILE=process.env.HOME=root
  fs.writeFileSync(process.env.BATON_CONFIG,JSON.stringify({
    codebuddy:{enabled:true,entry:path.join(cli,'bin/codebuddy'),openWeb:false},
    workbuddy:{enabled:true,exe,configDir,defaultModel:'other'}
  }))
  const {call}=await import('../src/client.mjs')
  t.after(async()=>{
    await call('shutdown',{},undefined,false)
    await new Promise(resolve=>setTimeout(resolve,400))
    fs.rmSync(root,{recursive:true,force:true,maxRetries:4})
  })
  const args={cwd,harness:'workbuddy'}
  fs.writeFileSync(path.join(cwd,'signed-out'),'')
  await assert.rejects(call('send',{...args,message:'test'}),/内置 CLI 未登录/)
  fs.unlinkSync(path.join(cwd,'signed-out'))
  assert.equal((await call('models',{cwd})).current,'full')
  assert.equal((await call('models',args)).current,'lite')
  await assert.rejects(call('models',{cwd,harness:'unknown'}),/Unknown harness/)
  for(const message of ['rpc','stale','hello']){
    const r=await call('send',{...args,message})
    assert.equal(r.model,'other')
    const result=await call('wait',{run_ids:[r.run_id],timeout_ms:5000})
    assert.equal(result.harness,'workbuddy')
    if(message!=='hello'){
      assert.equal(result.state,'interrupted')
      assert.match(result.error,/退出内置 CLI 账号.*内置 CLI 登录/)
    }else{
      assert.equal(result.state,'turn_ended')
      assert.equal(result.summary,message)
      await assert.rejects(call('open',{run_id:r.run_id}),/暂不支持/)
    }
  }
  assert.equal((await call('history',args)).length,3)
  assert.equal((await call('models',{cwd,session_id:'mock'})).current,'lite')

  await t.test('path-based CLI from a different project',()=>{
    function invoke(args,input){
      const env={...process.env,BATON_NODE:process.execPath,BATON_SCRIPT:path.resolve('baton.cmd')}
      const options={cwd,env,input,encoding:'utf8',windowsHide:true,timeout:15000}
      const child=process.platform==='win32'
        ?spawnSync('cmd.exe',['/d','/c','call "%BATON_SCRIPT%" '+args.join(' ')],{...options,windowsVerbatimArguments:true})
        :spawnSync(process.execPath,[path.resolve('src/cli.mjs'),...args],options)
      assert.equal(child.status,0,child.stderr||String(child.error))
      return child.stdout.trim().split(/\r?\n/).map(line=>JSON.parse(line))
    }
    const message='中文 "多行"\n100% & <test> | $HOME !'
    for(const [query,state] of [['ds','model_ambiguous'],['absent','model_not_found']]){
      const lines=invoke(['run','--harness','workbuddy','--model',query,'--stdin'],message)
      assert.equal(lines.length,1)
      assert.equal(lines[0].state,state)
      assert.equal(lines[0].run_id,undefined)
    }
    assert.equal(invoke(['history','--cwd','.'])[0].length,3)
    const [bad]=invoke(['run','--harness','codebuddy','--context-window','2M','--stdin'],message)
    assert.equal(bad.state,'context_window_unsupported')
    assert.equal(bad.run_id,undefined)
    const [receipt,done]=invoke(['run','--harness','workbuddy','--model','lite','--effort','highest','--context-window','1M','--stdin'],message)
    assert.equal(done.effort,'max')
    assert.equal(done.context_window,1000000)
    assert.equal(invoke(['models','--details','--harness','workbuddy'])[0].capabilities.context_window,1000000)
    const [,follow]=invoke(['run','--session-id',receipt.session_id,'--stdin'],message)
    assert.equal(follow.effort,'max')
    assert.equal(receipt.cwd,fs.realpathSync.native(cwd))
    assert.equal(done.summary,message)
    assert.equal(done.run_id,receipt.run_id)
    const [sent]=invoke(['send','--harness','codebuddy','--message','one'])
    assert.equal(sent.model,'full')
    assert.equal(invoke(['wait','--run-id',sent.run_id])[0].summary,'one')
    assert.equal(invoke(['history','--cwd','.'])[0][0].run_id,sent.run_id)
    assert.equal(invoke(['models','--harness','workbuddy'])[0].current,'lite')
  })
})
