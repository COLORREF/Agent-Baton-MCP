// Shared by the standalone desktop plugin and ACP. Keep tool arguments out
// of receipts. A completed shell tool is not proof that a test passed.
const runners=/^(?:npm (?:run )?test|pnpm (?:run )?test|yarn test|node --test|python3? -m (?:unittest|pytest)|pytest|ctest|cargo test|go test|dotnet test|vitest|jest)(?=\s|$)/i
export function evidence(){
  const paths=new Set(),tests=new Map(),shells=['bash','pwsh','shell','terminal','powershell','execute_command','run_command']
  let omitted=false
  return {
    diff(file){
      if(typeof file!=='string'||!file.trim())return
      if(file.length>1024||paths.size>=60&&!paths.has(file)){omitted=true;return}
      paths.add(file)
    },
    tool(id,name,input){
      if(!id||typeof name!=='string'||!shells.includes(name.toLowerCase()))return
      if(typeof input==='string'){
        try{input=JSON.parse(input)}catch{return}
      }
      const cmd=input?.command
      if(typeof cmd!=='string'||/[;&|\r\n<>]/.test(cmd))return
      const runner=runners.exec(cmd.trim())?.[0]
      if(!runner)return
      if(tests.size>=30){omitted=true;return}
      tests.set(id,{runner,status:'observed'})
    },
    result(id,status,meta){
      const test=tests.get(id)
      if(!test)return
      if(Number.isSafeInteger(meta?.exitCode))test.exit_code=meta.exitCode
      if(status==='failed'||meta?.aborted||meta?.timedOut||test.exit_code)test.status='failed'
      else if(status==='completed')test.status=test.exit_code===0?'exit_zero':'tool_completed'
    },
    fields(){
      return {reported_diffs:[...paths],changed_files:paths.size?[...paths]:null,
        tests:tests.size?[...tests.values()]:null,evidence_truncated:omitted}
    }
  }
}

// Count Unicode code points and bound the maximum serialized bridge frame.
export const replyLimit=256000
export function replyFields(text,include=true,clipped=false){
  const chars=Array.from(text.slice(-replyLimit*2-2))
  const cut=clipped||chars.length>replyLimit
  return {summary:chars.slice(-4000).join(''),summary_truncated:cut||chars.length>4000,
    reply_truncated:cut,...(include&&chars.length>4000?{reply_text:chars.slice(-replyLimit).join('')}:{})}
}
