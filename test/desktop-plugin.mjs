import {test} from 'node:test'
import assert from 'node:assert/strict'
import path from 'node:path'
import fs from 'node:fs'
import os from 'node:os'
import {pathToFileURL,fileURLToPath} from 'node:url'
import {createRequire} from 'node:module'

const name='@local/agent-baton-dsh'
const original={name:'test-profile',dependencies:{keep:'1.0.0'},
  dsh:{profile:{bundles:['@deepseek-ai/dsh-desktop-host','keep']}}}
async function fixture(t){
  const home=fs.mkdtempSync(path.join(os.tmpdir(),'baton test-'))
  const previous=process.env.DSH_HOME
  process.env.DSH_HOME=home
  t.after(()=>{
    if(previous===undefined)delete process.env.DSH_HOME
    else process.env.DSH_HOME=previous
    fs.rmSync(home,{recursive:true,force:true})
  })
  const profile=path.join(home,'profiles','desktop')
  const file=path.join(profile,'package.json')
  const backup=path.join(home,'agent-baton','backups')
  const target=path.join(profile,'node_modules',name)
  const snapshot=path.join(profile,'.agent-baton-dsh')
  const root=path.join(home,'Agent Baton 模拟目录')
  const source=path.join(root,'plugins','agent-baton-dsh')
  const script=path.join(root,'src','desktop-plugin.mjs')
  fs.mkdirSync(path.dirname(script),{recursive:true})
  fs.copyFileSync(new URL('../src/desktop-plugin.mjs',import.meta.url),script)
  fs.cpSync(fileURLToPath(new URL('../plugins/agent-baton-dsh',import.meta.url)),source,{recursive:true})
  fs.writeFileSync(path.join(source,'local-only.txt'),'not part of release')
  fs.mkdirSync(profile,{recursive:true})
  const write=doc=>fs.writeFileSync(file,JSON.stringify(doc))
  const read=()=>JSON.parse(fs.readFileSync(file,'utf8'))
  write(original)
  const {manage,pluginStatus}=await import(pathToFileURL(script))
  return {file,read,write,backup,target,source,snapshot,manage,pluginStatus}
}

test('the default link and independent file installation switch in both directions',async t=>{
  const {file,read,backup,target,source,snapshot,manage,pluginStatus}=await fixture(t)
  assert.equal(pluginStatus().state,'missing')
  assert.equal(manage('status'),false)
  assert.equal(fs.existsSync(backup),false)
  assert.equal(manage('install'),true)
  assert.equal(pluginStatus().state,'enabled')
  assert.equal(pluginStatus().mode,'link')
  assert.ok(read().dependencies[name].startsWith('link:'))
  assert.equal(fs.realpathSync.native(target),fs.realpathSync.native(source))
  assert.equal(manage('install','link'),true)
  assert.equal(fs.readdirSync(backup).length,1)
  assert.equal(manage('install','file'),true)
  assert.equal(read().dependencies[name],'file:./.agent-baton-dsh')
  assert.equal(read().dsh.profile.bundles.filter(x=>x===name).length,1)
  assert.equal(read().dependencies.keep,'1.0.0')
  assert.equal(fs.lstatSync(target).isSymbolicLink(),false)
  for(const dir of [target,snapshot]){
    assert.ok(!fs.existsSync(path.join(dir,'local-only.txt')))
    assert.ok(fs.existsSync(path.join(dir,'docs/DETAIL.zh.md')))
  }
  fs.renameSync(source,source+'-moved')
  assert.equal(manage('status'),true)
  const local=createRequire(file)
  assert.equal(local(name+'/package.json').name,name)
  assert.ok(local(name+'/locale/zh.json').meta.title)
  assert.equal((await import(pathToFileURL(local.resolve(name)))).name,'agent-baton-dsh')
  fs.renameSync(source+'-moved',source)
  assert.equal(manage('install','file'),true)
  assert.equal(fs.readdirSync(backup).length,2)
  fs.appendFileSync(path.join(source,'index.mjs'),'\n// simulated upgrade\n')
  assert.equal(pluginStatus().outdated,true)
  assert.doesNotMatch(fs.readFileSync(path.join(target,'index.mjs'),'utf8'),/simulated upgrade/)
  assert.equal(manage('install','file'),true)
  assert.match(fs.readFileSync(path.join(target,'index.mjs'),'utf8'),/simulated upgrade/)
  assert.equal(manage('install','link'),true)
  assert.equal(fs.existsSync(snapshot),false)
  assert.equal(fs.realpathSync.native(target),fs.realpathSync.native(source))
  assert.equal(manage('uninstall'),false)
  assert.equal(manage('uninstall'),false)
  assert.deepEqual(read(),original)
  assert.equal(fs.readdirSync(backup).length,5)
  assert.equal(fs.existsSync(path.join(source,'local-only.txt')),true)
})

test('a disabled legacy link can be re-enabled and an independent copy removed after relocation',async t=>{
  const {read,write,target,source,snapshot,manage,pluginStatus}=await fixture(t)
  fs.mkdirSync(path.dirname(target),{recursive:true})
  fs.symlinkSync(source,target,'junction')
  const doc=read()
  doc.dependencies[name]='link:../foreign'
  write(doc)
  assert.equal(pluginStatus().state,'foreign')
  assert.deepEqual(read(),doc)
  doc.dependencies[name]='link:'+source.replaceAll('\\','/')
  write(doc)
  assert.equal(pluginStatus().state,'disabled')
  assert.equal(manage('status'),false)
  assert.equal(manage('install','link'),true)
  assert.equal(manage('install','file'),true)
  fs.renameSync(source,source+'-moved')
  assert.equal(manage('uninstall'),false)
  assert.deepEqual(read(),original)
  assert.equal(fs.existsSync(target),false)
  assert.equal(fs.existsSync(snapshot),false)
})

test('install refuses unknown sources, modified copies, invalid modes and concurrent operations',async t=>{
  const {file,read,write,target,manage}=await fixture(t)
  assert.throws(()=>manage('install','other'),/link/)
  const other=read()
  other.dependencies[name]='file:../other'
  write(other)
  assert.throws(()=>manage('install','link'),/未覆盖/)
  assert.deepEqual(read(),other)
  write(original)
  const lock=path.join(path.dirname(file),'.agent-baton-install')
  fs.mkdirSync(lock)
  assert.throws(()=>manage('install'),/正在进行/)
  fs.rmdirSync(lock)
  assert.equal(manage('install','file'),true)
  const userFile=path.join(target,'my-data.txt')
  fs.writeFileSync(userFile,'keep')
  assert.throws(()=>manage('install','link'),/未覆盖/)
  assert.equal(fs.readFileSync(userFile,'utf8'),'keep')
  fs.unlinkSync(userFile)
  fs.appendFileSync(path.join(target,'index.mjs'),'\n// user edit')
  assert.throws(()=>manage('uninstall'),/未覆盖/)
  assert.match(fs.readFileSync(path.join(target,'index.mjs'),'utf8'),/user edit/)
})

test('failed manifest commit restores the previous package, source and registration',async t=>{
  const {file,read,target,snapshot,manage}=await fixture(t)
  assert.equal(manage('install','file'),true)
  const before=read()
  const rename=fs.renameSync
  const mock=t.mock.method(fs,'renameSync',(src,dest)=>{
    if(dest===file)throw Error('manifest write failed')
    return rename(src,dest)
  })
  assert.throws(()=>manage('install','link'),/manifest write failed/)
  mock.mock.restore()
  assert.deepEqual(read(),before)
  assert.equal(manage('status'),true)
  assert.equal(fs.lstatSync(target).isSymbolicLink(),false)
  assert.ok(fs.existsSync(snapshot))
  assert.equal(manage('uninstall'),false)
})
