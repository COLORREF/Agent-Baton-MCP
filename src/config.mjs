import fs from 'node:fs'
import path from 'node:path'
import os from 'node:os'
import crypto from 'node:crypto'
import {fileURLToPath} from 'node:url'

export const root=fileURLToPath(new URL('../',import.meta.url))
const file=path.resolve(process.env.BATON_CONFIG||path.join(root,'package.json'))
const raw=fs.existsSync(file)?fs.readFileSync(file,'utf8').replace(/^\uFEFF/,''):'{}'
const parsed=JSON.parse(raw)
const settings=parsed.baton??parsed
export const workbuddy=settings.workbuddy||{}
export function selectHarness(name){
  name??=cfg.enabled?'codebuddy':workbuddy.enabled?'workbuddy':'codebuddy'
  if(!['codebuddy','workbuddy'].includes(name))throw Error('Unknown harness')
  return name
}
export const cfg=settings.codebuddy||{}
if(cfg.passwordFile)cfg.passwordFile=path.resolve(path.dirname(file),cfg.passwordFile)
export const entry=path.resolve(path.dirname(file),cfg.entry||'runtime/codebuddy/bin/codebuddy')
export const idle=Math.max(1,Number(settings.idleMinutes)||90)*60000
const tag=crypto.createHash('sha256').update(os.homedir()+file+JSON.stringify(settings)+process.execPath).digest('hex').slice(0,24)
export const dir=path.join(os.homedir(),'.agent-baton',tag)
fs.mkdirSync(dir,{recursive:true,mode:0o700})
export const pipe=process.platform==='win32'?'\\\\.\\pipe\\agent-baton-'+tag:path.join(dir,'agent.sock')
const keyfile=path.join(dir,'key')
if(!fs.existsSync(keyfile)){
  try{fs.writeFileSync(keyfile,crypto.randomBytes(32),{flag:'wx',mode:0o600})}
  catch(e){if(e.code!=='EEXIST')throw e}
}
const key=fs.readFileSync(keyfile)
if(key.length!==32)throw Error('Invalid IPC key')
export const sign=s=>crypto.createHmac('sha256',key).update(s).digest('hex')
export const nonce=()=>crypto.randomBytes(32).toString('hex')
export function check(){
  if(!cfg.enabled||!fs.existsSync(entry))throw Error('请在 package.json 的 baton.codebuddy 中启用适配器并指定完整版 bin/codebuddy 文件。')
}
