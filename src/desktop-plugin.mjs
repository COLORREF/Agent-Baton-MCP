import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import {fileURLToPath} from 'node:url'
import {createHash,randomUUID} from 'node:crypto'

const name='@local/agent-baton-dsh'
const plugin=fileURLToPath(new URL('../plugins/agent-baton-dsh',import.meta.url))
const specs={link:'link:'+plugin.replaceAll('\\','/'),file:'file:./.agent-baton-dsh'}
const files=['package.json','cordis.patch.yml','index.mjs','wire.mjs','icon.svg',
  'locale/en.json','locale/zh.json','docs/DETAIL.md','docs/DETAIL.zh.md','receipt.mjs']
const stamp='.agent-baton-copy'
const stat=p=>fs.lstatSync(p,{throwIfNoEntry:false})
const same=(a,b)=>path.relative(a,b)===''
function conflict(){
  throw Error('存在其他来源的同名插件或副本已被修改。请检查 Desktop Profile，未覆盖原文件。')
}

// Copy only the release files. Never recursively follow a checkout or a junction.
function contents(root,entries=files){
  const hash=createHash('sha256')
  const data=new Map()
  const realRoot=fs.realpathSync.native(root)
  for(const file of entries){
    const source=path.join(root,file)
    if(!stat(source)?.isFile()||!same(fs.realpathSync.native(source),path.join(realRoot,file)))
      throw Error('插件文件缺失或不是普通文件：'+file)
    const bytes=fs.readFileSync(source)
    data.set(file,bytes)
    hash.update(file+'\0'+bytes.length+'\0').update(bytes)
  }
  if(JSON.parse(data.get('package.json')).name!==name)conflict()
  return {data,digest:hash.digest('hex')}
}

function writeCopy(dest,source){
  fs.mkdirSync(dest)
  for(const [file,bytes] of source.data){
    const target=path.join(dest,file)
    fs.mkdirSync(path.dirname(target),{recursive:true})
    fs.writeFileSync(target,bytes,{flag:'wx'})
  }
  fs.writeFileSync(path.join(dest,stamp),source.digest,{flag:'wx'})
}

function copyDigest(root){
  if(!stat(root)?.isDirectory()||!stat(path.join(root,stamp))?.isFile())conflict()
  // Refuse to replace local additions, modified files and nested links.
  // Pre-0.9.6 copies use the original nine files and their original stamp.
  const entries=stat(path.join(root,'receipt.mjs'))?files:files.filter(f=>f!=='receipt.mjs')
  const expected=new Set([...entries,stamp,'docs','locale'])
  for(const sub of ['','docs','locale']){
    for(const entry of fs.readdirSync(path.join(root,sub),{withFileTypes:true})){
      const key=sub?sub+'/'+entry.name:entry.name
      if(!expected.delete(key)||entry.isSymbolicLink())conflict()
    }
  }
  if(expected.size)conflict()
  const {digest}=contents(root,entries)
  if(fs.readFileSync(path.join(root,stamp),'utf8')!==digest)conflict()
  return digest
}

function dependencyMode(dep,profile,snapshot){
  if(dep===undefined)return
  const match=typeof dep==='string'&&/^(file|link):(.+)$/.exec(dep)
  if(!match)conflict()
  const target=path.resolve(profile,match[2].replace(/^~(?=[\\/])/,()=>os.homedir()))
  if(!same(target,match[1]==='link'?plugin:snapshot))conflict()
  return match[1]
}

function inspect(profile){
  const file=path.join(profile,'package.json')
  if(!stat(file)?.isFile())throw Error('请先启动一次 DeepSeek Harness 桌面版，完成初始化后完全退出。')
  const before=fs.readFileSync(file,'utf8')
  const doc=JSON.parse(before.replace(/^\uFEFF/,''))
  const bundles=doc.dsh?.profile?.bundles
  if(!Array.isArray(bundles)||!bundles.includes('@deepseek-ai/dsh-desktop-host'))throw Error('无法识别桌面 Profile。')
  const target=path.join(profile,'node_modules',name)
  const snapshot=path.join(profile,'.agent-baton-dsh')
  const mode=dependencyMode(doc.dependencies?.[name],profile,snapshot)
  const enabled=bundles.includes(name)
  for(const parent of [path.join(profile,'node_modules'),path.dirname(target)]){
    if(stat(parent)?.isSymbolicLink())conflict()
  }
  const existing=stat(target)
  let installed,digest
  if(existing?.isSymbolicLink()){
    if(!same(fs.realpathSync.native(target),fs.realpathSync.native(plugin)))conflict()
    installed='link'
  }else if(existing){
    digest=copyDigest(target)
    installed='file'
  }
  const saved=stat(snapshot)?copyDigest(snapshot):undefined
  if((installed&&mode&&installed!==mode)||(saved&&mode==='link'))conflict()
  const complete=!!mode&&installed===mode&&(mode==='link'||saved===digest)
  return {file,before,doc,bundles,target,snapshot,mode,enabled,installed,digest,saved,complete}
}

// Stage both the installed package and the independent file: source in the
// profile. Keep the former entries until the manifest has been committed.
function replace(state,mode,source,work,backup){
  const {file,before,doc,bundles,target,snapshot,installed,saved}=state
  if(mode){
    if(!state.enabled)bundles.push(name)
    doc.dependencies??={}
    doc.dependencies[name]=specs[mode]
    fs.mkdirSync(path.dirname(target),{recursive:true})
    if(mode==='link'){
      try{fs.symlinkSync(plugin,path.join(work,'next'),'junction')}
      catch(e){
        if(['EPERM','EACCES','ENOTSUP'].includes(e.code))
          throw Error('无法创建目录链接，请检查目录权限或改选 file 安装。')
        throw e
      }
    }else{
      writeCopy(path.join(work,'source'),source)
      writeCopy(path.join(work,'next'),source)
    }
  }else{
    doc.dsh.profile.bundles=bundles.filter(x=>x!==name)
    if(doc.dependencies)delete doc.dependencies[name]
  }
  const temp=path.join(work,'package.json')
  fs.writeFileSync(temp,JSON.stringify(doc,null,2)+'\n',{flag:'wx'})
  fs.mkdirSync(backup,{recursive:true,mode:0o700})
  fs.writeFileSync(path.join(backup,'desktop-'+randomUUID()+'.json'),before,{flag:'wx',mode:0o600})
  const unchanged=()=>{
    if(fs.readFileSync(file,'utf8')!==before)throw Error('桌面配置刚刚修改，请重新操作。')
  }
  const moved=[]
  function move(from,to){
    fs.renameSync(from,to)
    moved.push([to,from])
  }
  unchanged()
  try{
    if(installed)move(target,path.join(work,'previous'))
    if(saved)move(snapshot,path.join(work,'old-source'))
    if(mode==='file')move(path.join(work,'source'),snapshot)
    if(mode)move(path.join(work,'next'),target)
    unchanged()
    fs.renameSync(temp,file)
  }catch(e){
    for(const [from,to] of moved.reverse())fs.renameSync(from,to)
    throw e
  }
}

function run(action,mode='link'){
  if(!['install','uninstall','status'].includes(action)||!['link','file'].includes(mode))
    throw Error('使用 install [link|file]、uninstall 或 status')
  const home=path.resolve(process.env.DSH_HOME||path.join(os.homedir(),'.dsh'))
  const profile=path.join(home,'profiles','desktop')
  if(action==='status')return inspect(profile)
  if(!stat(path.join(profile,'package.json'))?.isFile())throw Error('请先启动一次 DeepSeek Harness 桌面版，完成初始化后完全退出。')
  const work=path.join(profile,'.agent-baton-install')
  try{fs.mkdirSync(work)}
  catch(e){
    if(e.code==='EEXIST')throw Error('插件安装正在进行或上次操作未完成，请检查 '+work)
    throw e
  }
  let committed=false
  try{
    const state=inspect(profile)
    const install=action==='install'
    const source=install?contents(plugin):null
    if(install&&state.enabled&&state.complete&&state.mode===mode&&
       (mode==='link'||state.digest===source.digest))return state
    if(!install&&!state.enabled&&!state.mode&&!state.installed&&!state.saved)return state
    replace(state,install?mode:null,source,work,path.join(home,'agent-baton','backups'))
    committed=true
    return inspect(profile)
  }finally{
    // Never traverse the linked source. A failed rollback leaves its backups in place.
    if(committed||(!stat(path.join(work,'previous'))&&!stat(path.join(work,'old-source')))){
      for(const entry of ['previous','next']){
        const dest=path.join(work,entry)
        if(stat(dest)?.isSymbolicLink())fs.unlinkSync(dest)
      }
      fs.rmSync(work,{recursive:true,force:true})
    }
  }
}

export function manage(action,mode){
  const state=run(action,mode)
  return state.enabled&&state.complete
}

// Only describe an untrusted dependency. Never load code from a foreign checkout.
export function pluginStatus(){
  const profile=path.resolve(process.env.DSH_HOME||path.join(os.homedir(),'.dsh'),'profiles/desktop')
  const manifest=path.join(profile,'package.json')
  if(!stat(manifest)?.isFile())return {state:'no_profile'}
  const doc=JSON.parse(fs.readFileSync(manifest,'utf8').replace(/^\uFEFF/,''))
  const spec=doc.dependencies?.[name]
  const match=typeof spec==='string'&&/^(link|file):(.+)$/.exec(spec)
  const source=match?path.resolve(profile,match[2].replace(/^~(?=[\\/])/,()=>os.homedir())):undefined
  const detail={source,mode:match?.[1],enabled:doc.dsh?.profile?.bundles?.includes(name)}
  if(match?.[1]==='link'&&!same(source,plugin))return {...detail,state:'foreign'}
  let data
  try{data=inspect(profile)}catch{return {...detail,state:'conflict'}}
  if(!data.complete)return {...detail,state:!spec&&!data.installed&&!data.enabled?'missing':'incomplete'}
  const {version}=JSON.parse(fs.readFileSync(path.join(data.target,'package.json'),'utf8'))
  const outdated=data.mode==='file'&&data.digest!==contents(plugin).digest
  return {...detail,version,outdated,state:data.enabled?'enabled':'disabled'}
}

if(process.argv[1]&&path.resolve(process.argv[1])===fileURLToPath(import.meta.url)){
  try{
    const [action,mode]=process.argv.slice(2)
    const state=run(action,mode)
    if(action==='uninstall')console.log('桌面桥接插件已卸载。')
    else if(!state.complete)console.log(state.mode||state.installed||state.enabled?'插件安装不完整，请重新安装。':'桌面桥接插件未安装。')
    else if(action==='install')console.log('桌面桥接插件已安装（'+state.mode+'），请启动 Harness 并获取模型验证连接。')
    else console.log('桌面桥接插件已安装（'+state.mode+'），'+(state.enabled?'已注册。':'尚未启用。'))
  }catch(e){console.error(e.message);process.exitCode=1}
}
