import {test} from 'node:test'
import assert from 'node:assert/strict'
import {spawn} from 'node:child_process'
import {createInterface} from 'node:readline'
import fs from 'node:fs'
import os from 'node:os'
import {resolve} from 'node:path'

test('mock signed out: MCP returns login guidance without login or sending a prompt',async()=>{
  const tmp=fs.mkdtempSync(resolve(os.tmpdir(),'baton-offline-'))
  const config=resolve(tmp,'package.json')
  const settings=JSON.parse(fs.readFileSync(resolve('test/offline.json'),'utf8'))
  settings.codebuddy.entry=resolve('test',settings.codebuddy.entry)
  fs.writeFileSync(config,JSON.stringify(settings))
  const child=spawn(process.execPath,['src/server.mjs'],{env:{...process.env,BATON_CONFIG:config},windowsHide:true})
  const output=createInterface({input:child.stdout})[Symbol.asyncIterator]()
  try{
    child.stdin.write(JSON.stringify({jsonrpc:'2.0',id:1,method:'tools/call',params:{name:'baton_send',arguments:{cwd:process.cwd(),message:'mock'}}})+'\n')
    const result=JSON.parse((await output.next()).value).result
    assert.equal(result.isError,true)
    assert.match(result.content[0].text,/login.cmd/)
  }finally{
    child.stdin.end()
    process.env.BATON_CONFIG=config
    const {call}=await import('../src/client.mjs')
    await call('shutdown')
  }
})
