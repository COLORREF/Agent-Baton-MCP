import fs from 'node:fs'
import path from 'node:path'
import os from 'node:os'
import crypto from 'node:crypto'
import {fileURLToPath} from 'node:url'

export const root=fileURLToPath(new URL('../',import.meta.url))
const file=path.resolve(process.env.BATON_CONFIG||path.join(root,'package.json'))
function readSettings(){
  const raw=fs.existsSync(file)?fs.readFileSync(file,'utf8').replace(/^\uFEFF/,''):'{}'
  const parsed=JSON.parse(raw)
  const settings=parsed.baton??parsed
  const cfg=settings.codebuddy
  if(cfg?.passwordFile)cfg.passwordFile=path.resolve(path.dirname(file),cfg.passwordFile)
  return settings
}
export const settings=readSettings()
const snapshot=JSON.stringify(settings)
export function checkSettings(){
  let current
  try{current=JSON.stringify(readSettings())}catch{}
  if(current!==snapshot)throw Error('配置已更改或无法读取，本次操作未执行。旧服务仍沿用原密码。请先处理已有任务，再重启 Agent Baton MCP 并使用新服务地址。')
}
export const workbuddy=settings.workbuddy||{}
export const cfg=settings.codebuddy||{}
export const entry=path.resolve(path.dirname(file),cfg.entry||'runtime/codebuddy/bin/codebuddy')
export const idle=Math.max(1,Number(settings.idleMinutes)||90)*60000
const hash=s=>crypto.createHash('sha256').update(s).digest('hex')
const tag=hash(os.homedir()+file+snapshot+process.execPath).slice(0,24)
const base=path.join(os.homedir(),'.agent-baton')
export const dir=path.join(base,tag)
fs.mkdirSync(dir,{recursive:true,mode:0o700})
const keyfile=path.join(dir,'key')
if(!fs.existsSync(keyfile)){
  try{fs.writeFileSync(keyfile,crypto.randomBytes(32),{flag:'wx',mode:0o600})}
  catch(e){if(e.code!=='EEXIST')throw e}
}
function endpoint(id){
  if(!/^[a-f0-9]{24}$/.test(id))throw Error('Invalid host reference')
  const folder=path.join(base,id)
  const key=fs.readFileSync(path.join(folder,'key'))
  if(key.length!==32)throw Error('Invalid IPC key')
  const pipe=process.platform==='win32'?'\\\\.\\pipe\\agent-baton-'+id:path.join(folder,'agent.sock')
  return {pipe,sign:s=>crypto.createHmac('sha256',key).update(s).digest('hex')}
}
export const currentHost=endpoint(tag)
// Only the local approval client follows this reference. Never start a replacement host.
const pendingFile=id=>path.join(base,'pending-'+hash(file+'\0'+id))
export function markPending(id,pending){
  if(pending)fs.writeFileSync(pendingFile(id),tag,{mode:0o600})
  else fs.rmSync(pendingFile(id),{force:true})
}
export function approvalHost(id){
  const ref=pendingFile(id)
  return fs.existsSync(ref)?endpoint(fs.readFileSync(ref,'utf8')):currentHost
}
export const nonce=()=>crypto.randomBytes(32).toString('hex')
export function check(){
  if(!cfg.enabled)throw Error('CodeBuddy 未启用。请在 AgentBaton.pyw 中启用并保存，重启 MCP。')
  if(!fs.existsSync(entry))throw Error('请在 AgentBaton.pyw 中指定 CodeBuddy 完整版 bin/codebuddy 文件。')
}
