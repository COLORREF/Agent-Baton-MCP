import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import {fileURLToPath} from 'node:url'
import {randomUUID} from 'node:crypto'

const name='@local/agent-baton-dsh'
const plugin=fileURLToPath(new URL('../plugins/agent-baton-dsh',import.meta.url))
const spec='link:'+plugin.replaceAll('\\','/')
export function manage(action){
  const home=path.resolve(process.env.DSH_HOME||path.join(os.homedir(),'.dsh'))
  const profile=path.join(home,'profiles','desktop')
  const file=path.join(profile,'package.json')
  const link=path.join(profile,'node_modules',name)
  if(!fs.existsSync(file))throw Error('请先启动一次 DeepSeek Harness 桌面版，完成初始化后完全退出。')
  const before=fs.readFileSync(file,'utf8')
  const doc=JSON.parse(before.replace(/^\uFEFF/,''))
  const bundles=doc.dsh?.profile?.bundles
  if(!Array.isArray(bundles)||!bundles.includes('@deepseek-ai/dsh-desktop-host'))throw Error('无法识别桌面 Profile。')
  const dependency=doc.dependencies?.[name]
  const existing=fs.lstatSync(link,{throwIfNoEntry:false})
  if(dependency&&dependency!==spec||existing&&(!existing.isSymbolicLink()||
     fs.realpathSync.native(link)!==fs.realpathSync.native(plugin)))throw Error('存在其他来源的同名插件，请先检查 Desktop Profile。')
  const registered=bundles.includes(name)
  if(action==='status')return !!(registered&&existing&&dependency)
  if(!['install','uninstall'].includes(action))throw Error('使用 install、uninstall 或 status')
  const install=action==='install'
  if(install?registered&&dependency&&existing:!registered&&!existing&&!dependency)return install
  if(install){
    if(!registered)bundles.push(name)
    doc.dependencies??={}
    doc.dependencies[name]=spec
  }else{
    doc.dsh.profile.bundles=bundles.filter(x=>x!==name)
    if(dependency)delete doc.dependencies[name]
  }
  const tmp=file+'.'+randomUUID()+'.tmp'
  const backup=path.join(home,'agent-baton','backups')
  fs.mkdirSync(backup,{recursive:true,mode:0o700})
  fs.writeFileSync(path.join(backup,'desktop-'+randomUUID()+'.json'),before,{flag:'wx',mode:0o600})
  let created=false
  try{
    fs.writeFileSync(tmp,JSON.stringify(doc,null,2)+'\n',{flag:'wx'})
    if(install&&!existing){
      fs.mkdirSync(path.dirname(link),{recursive:true})
      fs.symlinkSync(plugin,link,'junction')
      created=true
    }
    if(fs.readFileSync(file,'utf8')!==before)throw Error('桌面配置刚刚修改，请重新操作。')
    fs.renameSync(tmp,file)
  }catch(e){
    if(created)fs.unlinkSync(link)
    throw e
  }finally{fs.rmSync(tmp,{force:true})}
  if(!install&&existing)fs.unlinkSync(link)
  return install
}

if(process.argv[1]&&path.resolve(process.argv[1])===fileURLToPath(import.meta.url)){
  try{
    const registered=manage(process.argv[2])
    console.log(!registered?'桌面桥接未注册。':process.argv[2]==='status'?'桌面桥接已注册。':'桌面桥接已注册，请重启 Harness。')
  }
  catch(e){console.error(e.message);process.exitCode=1}
}
