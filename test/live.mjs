import {spawn} from 'node:child_process'
import {createInterface} from 'node:readline'
import assert from 'node:assert/strict'
import path from 'node:path'
import {call} from '../src/client.mjs'
import fs from 'node:fs'
import os from 'node:os'
const cwd=fs.mkdtempSync(path.join(os.tmpdir(),'baton-test-'))
fs.mkdirSync(path.join(cwd,'data'))
fs.writeFileSync(path.join(cwd,'data','105.txt'),'tail-cli')
let p,lines,id=0
async function invoke(method,params={}){
  p.stdin.write(JSON.stringify({jsonrpc:'2.0',id:++id,method,params})+'\n')
  const r=JSON.parse((await lines.next()).value).result
  if(r.isError)throw Error(r.content[0].text)
  if(r.content)return JSON.parse(r.content[0].text)
  return r
}
const tool=(name,args)=>invoke('tools/call',{name:'baton_'+name,arguments:args})
async function start(){
  p=spawn(process.execPath,['src/server.mjs'],{stdio:['pipe','pipe','inherit'],windowsHide:true})
  lines=createInterface({input:p.stdout})[Symbol.asyncIterator]()
  await invoke('initialize',{protocolVersion:'2025-06-18'})
  assert.equal((await invoke('tools/list')).tools.length,6)
}
async function finish(r){
  const x=await tool('wait',{run_ids:[r.run_id],timeout_ms:90000})
  console.log(x.state,x.reason,x.summary?.slice(-80),x.error)
  return x
}
try{
  await start()
  const first=await tool('send',{cwd,background:true,message:'Baton MCP test. Remember the word COBALT. Do not use tools. Only reply READY.'})
  console.log(first)
  const short=await tool('wait',{run_ids:[first.run_id],timeout_ms:1})
  console.log(short.state)
  p.stdin.end()
  await start()
  assert.match((await finish(first)).summary,/READY/)
  const next=await tool('send',{cwd,session_id:first.session_id,message:'No tools. Reply only with the word I asked you to remember.'})
  assert.match((await finish(next)).summary,/COBALT/i)
  assert.equal((await tool('history',{cwd}))[0].run_id,next.run_id)
  console.log('PASS')
}finally{p?.stdin.end();await call('shutdown').catch(e=>console.log(e.message))}
