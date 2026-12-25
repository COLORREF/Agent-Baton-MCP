import {test} from 'node:test'
import assert from 'node:assert/strict'
import {execFileSync} from 'node:child_process'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import {setTimeout as delay} from 'node:timers/promises'

test('default location keeps old histories and creates no state during inspection',async t=>{
  const home=fs.mkdtempSync(path.join(os.tmpdir(),'baton-dir-'))
  const install=fs.mkdtempSync(path.join(home,'install-'))
  const file=path.join(install,'package.json')
  const env={...process.env,USERPROFILE:home,HOME:home,BATON_CONFIG:file}
  const save=baton=>fs.writeFileSync(file,JSON.stringify({baton}))
  const run=code=>execFileSync(process.execPath,['--input-type=module','-e',code],
    {env,encoding:'utf8',windowsHide:true,timeout:10000,stdio:'pipe'}).trim()
  const inspect=()=>run("import {dir} from './src/config.mjs';console.log(dir)")
  const base=path.join(install,'.agent-baton')
  t.after(()=>fs.rmSync(home,{recursive:true,force:true,maxRetries:4}))
  save({dataDir:'relative'})
  assert.throws(inspect,/dataDir/)
  save({})
  const folder=inspect()
  assert.equal(path.dirname(folder),path.join(base,'hosts'))
  assert.ok(!fs.existsSync(base))
  const legacy=path.join(base,path.basename(folder))
  fs.mkdirSync(legacy,{recursive:true})
  fs.writeFileSync(path.join(legacy,'key'),Buffer.alloc(32))
  fs.writeFileSync(path.join(legacy,'runs.json'),JSON.stringify([{run_id:'previous',state:'turn_ended'}]))
  save({dataDir:''})
  assert.equal(inspect(),legacy)
  const output=run("import {call} from './src/client.mjs';try{console.log(JSON.stringify(await call('history')))}finally{await call('shutdown',{},undefined,false)}")
  assert.equal(JSON.parse(output)[0].run_id,'previous')
  assert.ok(!fs.existsSync(folder))
  await delay(400)
})
