import fs from 'node:fs'
import path from 'node:path'
import os from 'node:os'
import crypto from 'node:crypto'
import {fileURLToPath} from 'node:url'

export const root=fileURLToPath(new URL('../',import.meta.url))
export const version='0.9.7'
const file=path.resolve(process.env.BATON_CONFIG||path.join(root,'package.json'))
function readSettings(){
  const raw=fs.existsSync(file)?fs.readFileSync(file,'utf8').replace(/^\uFEFF/,''):'{}'
  const parsed=JSON.parse(raw)
  const settings=parsed.baton??parsed
  // Restoring the default must find pre-dataDir histories again.
  if(settings.dataDir==='')delete settings.dataDir
  const cfg=settings.codebuddy
  if(cfg?.passwordFile)cfg.passwordFile=path.resolve(path.dirname(file),cfg.passwordFile)
  return settings
}
export const settings=readSettings()
const snapshot=JSON.stringify(settings)
export const needsCurrentSettings=(name,args)=>['send','models','open'].includes(name)||name==='history'&&args.native_sessions
export function checkSettings(){
  let current
  try{current=JSON.stringify(readSettings())}catch{}
  if(current!==snapshot)throw Error('配置已更改或无法读取，本次操作未执行。旧服务仍沿用原密码。请先处理已有任务，再重启 Agent Baton MCP 并使用新服务地址。')
}
export const cfg=settings.codebuddy||{}
export const entry=path.resolve(path.dirname(file),cfg.entry||'runtime/codebuddy/bin/codebuddy')
export const idle=Math.max(1,Number(settings.idleMinutes)||90)*60000
const hash=s=>crypto.createHash('sha256').update(s).digest('hex')
const home=path.join(path.dirname(file),'.agent-baton')
function dataRoot(value){
  if(value===undefined||value==='')return home
  if(typeof value!=='string'||!path.isAbsolute(value)||value.split(/[\\/]/).includes('..')||
     (process.platform==='win32'&&!/^[a-z]:[\\/]/i.test(value))||
     path.resolve(value)===path.parse(path.resolve(value)).root)throw Error('baton.dataDir 请填写本机专用目录的绝对路径，或留空。')
  return path.resolve(value)
}
const base=dataRoot(settings.dataDir)
// Scope the pipe and journal to the same user, configuration file and data root.
// Runtime versions and settings revisions must never split a task namespace.
const identity=p=>process.platform==='win32'?p.toLowerCase():p
const tag=hash(JSON.stringify([os.homedir(),file,base].map(identity))).slice(0,24)
function directory(base,id){
  if(!/^[a-f0-9]{24}$/.test(id))throw Error('Invalid host reference')
  const legacy=path.join(base,id)
  return base===home&&fs.existsSync(legacy)?legacy:path.join(base,'hosts',id)
}
export const dir=directory(base,tag)
// v0.9.2 used an exact configuration snapshot and executable path. Never guess
// ownership from an arbitrary directory in a potentially shared data root.
function legacyJournals(){
  const nodes=new Set([process.execPath,settings.nodePath,process.env.BATON_NODE,path.join(root,'runtime/node.exe')])
  const files=new Set()
  for(const exe of nodes){
    if(typeof exe!=='string'||!path.isAbsolute(exe))continue
    const id=hash(os.homedir()+file+snapshot+exe).slice(0,24)
    if(id!==tag)files.add(path.join(directory(base,id),'runs.json'))
  }
  return files
}
export function loadHistory(journal){
  const saved=fs.existsSync(journal)?JSON.parse(fs.readFileSync(journal,'utf8')):[]
  const ids=new Set(saved.map(r=>r.run_id))
  for(const source of legacyJournals()){
    // A damaged old log should not prevent access to the current one.
    if(!fs.existsSync(source))continue
    let records
    try{records=JSON.parse(fs.readFileSync(source,'utf8'))}catch{continue}
    if(!Array.isArray(records))continue
    for(const r of records){
      // Never replay work or claim a live approval owned by another process.
      if(typeof r?.run_id!=='string'||ids.has(r.run_id))continue
      if(!['turn_ended','cancelled','incomplete','interrupted'].includes(r.state))continue
      ids.add(r.run_id)
      saved.push(r)
    }
  }
  return saved.sort((a,b)=>String(a.updated??'').localeCompare(String(b.updated??'')))
}
// Only a host creates state. A status probe, a settings check or stop.cmd must be read-only.
export function initHost(){
  fs.mkdirSync(dir,{recursive:true,mode:0o700})
  const keyfile=path.join(dir,'key')
  try{fs.writeFileSync(keyfile,crypto.randomBytes(32),{flag:'wx',mode:0o600})}
  catch(e){if(e.code!=='EEXIST')throw e}
  return signer(dir)
}
function signer(folder){
  const key=fs.readFileSync(path.join(folder,'key'))
  if(key.length!==32)throw Error('Invalid IPC key')
  return s=>crypto.createHmac('sha256',key).update(s).digest('hex')
}
function endpoint(id,location=base){
  const folder=directory(location,id)
  const pipe=process.platform==='win32'?'\\\\.\\pipe\\agent-baton-'+id:path.join(folder,'agent.sock')
  return {pipe,sign:s=>signer(directory(location,id))(s)}
}
export const currentHost=endpoint(tag)
// A short-lived locator must survive a change of dataDir during approval.
const pendingFile=id=>path.join(home,'pending-'+hash(file+'\0'+id))
export function markPending(id,pending){
  if(!pending)return fs.rmSync(pendingFile(id),{force:true})
  fs.mkdirSync(home,{recursive:true,mode:0o700})
  fs.writeFileSync(pendingFile(id),base===home?tag:JSON.stringify({tag,base}),{mode:0o600})
}
export function approvalHost(id){
  const ref=pendingFile(id)
  if(!fs.existsSync(ref))return currentHost
  const text=fs.readFileSync(ref,'utf8')
  if(!text.startsWith('{'))return endpoint(text,home)
  const saved=JSON.parse(text)
  return endpoint(saved.tag,dataRoot(saved.base))
}
export const nonce=()=>crypto.randomBytes(32).toString('hex')
export function cliNode(value,assistant){
  if(!value)return process.execPath
  if(typeof value!=='string'||!path.isAbsolute(value)||
      (process.platform==='win32'&&path.basename(value).toLowerCase()!=='node.exe')||
      !fs.statSync(value,{throwIfNoEntry:false})?.isFile())
    throw Error('请检查 '+assistant+' 专用 Node.js 路径，或留空沿用公共版本。')
  return value
}
export function check(){
  if(!cfg.enabled)throw Error('CodeBuddy 未启用。请在 AgentBaton.pyw 中启用并保存，重启 MCP。')
  if(!fs.existsSync(entry))throw Error('请在 AgentBaton.pyw 中指定 CodeBuddy 完整版 bin/codebuddy 文件。')
}
