import {test} from 'node:test'
import assert from 'node:assert/strict'
import {execFileSync} from 'node:child_process'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import {setTimeout as delay} from 'node:timers/promises'
import {createHash} from 'node:crypto'

test('one task namespace across runtime and config changes, scoped import of completed legacy runs',async t=>{
  const cwd=fs.mkdtempSync(path.join(os.tmpdir(),'baton-scope-'))
  const file=path.join(cwd,'package.json')
  const env={...process.env,USERPROFILE:cwd,HOME:cwd,BATON_CONFIG:file}
  const save=baton=>fs.writeFileSync(file,JSON.stringify({baton}))
  const run=(code,overrides={})=>execFileSync(process.execPath,['--input-type=module','-e',code],
    {env:{...env,...overrides},encoding:'utf8',windowsHide:true,timeout:10000,stdio:'pipe'}).trim()
  const inspect=overrides=>run("import {dir} from './src/config.mjs';console.log(dir)",overrides)
  const base=path.join(cwd,'.agent-baton','hosts')
  t.after(()=>fs.rmSync(cwd,{recursive:true,force:true,maxRetries:4}))
  const settings={nodePath:path.join(cwd,'old','node.exe')}
  save(settings)
  const folder=inspect()
  const seed=(exe,records)=>{
    const tag=createHash('sha256').update(cwd+file+JSON.stringify(settings)+exe).digest('hex').slice(0,24)
    const dir=path.join(base,tag)
    fs.mkdirSync(dir,{recursive:true})
    fs.writeFileSync(path.join(dir,'runs.json'),JSON.stringify(records))
  }
  const one={run_id:'previous',state:'turn_ended',summary:'result'}
  seed(settings.nodePath,[one,{run_id:'active',state:'running'}])
  seed(process.execPath,[one,{run_id:'other',state:'cancelled'}])
  seed('unrelated',[{run_id:'unrelated',state:'turn_ended'}])
  const read=()=>JSON.parse(run("import {call} from './src/client.mjs';try{console.log(JSON.stringify(await call('history')))}finally{await call('shutdown',{},undefined,false)}"))
  assert.deepEqual(read().map(r=>r.run_id).sort(),['other','previous'])
  await delay(350)
  save({nodePath:process.execPath,idleMinutes:30})
  assert.equal(inspect(),folder)
  assert.deepEqual(read().map(r=>r.run_id).sort(),['other','previous'])
  await delay(350)
  const alternate=path.join(cwd,'separate.json')
  fs.copyFileSync(file,alternate)
  assert.notEqual(inspect({BATON_CONFIG:alternate}),folder)
  save({dataDir:path.join(cwd,'elsewhere')})
  assert.notEqual(path.basename(inspect()),path.basename(folder))
})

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
