import path from 'node:path'
import os from 'node:os'
import fs from 'node:fs'
import {CodeBuddy,isAuthError} from './codebuddy.mjs'
import {workbuddy} from './config.mjs'

function findEntry(exe){
  if(!path.isAbsolute(exe)||!/^workbuddy(?:-app)?\.exe$/i.test(path.basename(exe))||!fs.statSync(exe,{throwIfNoEntry:false})?.isFile())
    throw Error('请在 AgentBaton.pyw 的 WorkBuddy 页选择 WorkBuddy.exe 或 WorkBuddy-app.exe。')
  const root=path.dirname(exe),versions=path.join(root,'versions')
  const folders=[root]
  if(path.basename(exe).toLowerCase()==='workbuddy.exe'&&fs.existsSync(versions)){
    const names=fs.readdirSync(versions).filter(v=>/^\d+(?:\.\d+)+$/.test(v))
    names.sort((a,b)=>b.localeCompare(a,'en',{numeric:true}))
    folders.unshift(...names.map(v=>path.join(versions,v)))
  }
  for(const folder of folders){
    const cli=path.join(folder,'resources/app.asar.unpacked/cli')
    const entry=path.join(cli,'bin/codebuddy')
    if(fs.existsSync(entry)&&fs.existsSync(path.join(cli,'dist/codebuddy-lite-wb.mjs')))return entry
  }
  throw Error('未找到 WorkBuddy 内置 CLI，请检查桌面程序路径和版本。')
}

export class WorkBuddy extends CodeBuddy {
  constructor(cwd){
    super(cwd,{...workbuddy,openWeb:false})
    if(!workbuddy.enabled)throw Error('请在 AgentBaton.pyw 的 WorkBuddy 页启用内置 CLI。')
    this.entry=findEntry(workbuddy.exe||path.join(process.env.ProgramFiles||'C:/Program Files','WorkBuddy/WorkBuddy.exe'))
    const dir=workbuddy.configDir||path.join(os.homedir(),'.workbuddy')
    if(!path.isAbsolute(dir)||!fs.statSync(dir,{throwIfNoEntry:false})?.isDirectory())
      throw Error('请在 WorkBuddy 配置页选择已存在的 CLI 配置目录（绝对路径）。')
    this.env={CODEBUDDY_FORCE_LITE_WB_BUNDLE:'1',CODEBUDDY_CONFIG_DIR:dir,WORKBUDDY_CONFIG_DIR:dir}
    this.login='WorkBuddy 内置 CLI 未登录。请打开 AgentBaton.pyw → WorkBuddy，确认配置目录并点击“内置 CLI 登录”。如果配置中已显示登录，请先点击“退出内置 CLI 账号”，再重新登录。'
    this.authError='WorkBuddy 调用认证失败。请打开 AgentBaton.pyw → WorkBuddy，确认配置目录。若 CLI 显示已登录，请先点击“退出内置 CLI 账号”，再点击“内置 CLI 登录”重新授权。'
  }
  checkResult(result,text){
    if(isAuthError(result?.error?.message)||isAuthError(result?.message)||isAuthError(result?.stopReason)||
       /^(?:authentication (?:required|failed)\b|not (?:logged in|authenticated)\b|please (?:log in|sign in)\b|未登录|请先登录|登录已失效)/i.test(text.trim()))
      throw Error(this.authError)
  }
  open(){throw Error('WorkBuddy 暂不支持 baton_open，请使用 baton_wait 获取结果。')}
}
