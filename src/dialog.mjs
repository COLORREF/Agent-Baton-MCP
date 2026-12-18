import {spawn} from 'node:child_process'
import path from 'node:path'

// Only this static script goes on the command line. Tool input is untrusted display text.
const script=String.raw`
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Windows.Forms
[Windows.Forms.Application]::EnableVisualStyles()
[Console]::InputEncoding=[Text.UTF8Encoding]::new($false)
$detail=[Console]::In.ReadToEnd()
$form=New-Object Windows.Forms.Form
$form.Text='Agent Baton  |  请核对助手请求的操作'
$form.ClientSize=New-Object Drawing.Size(720,460)
$form.StartPosition='CenterScreen'
$form.MinimumSize=New-Object Drawing.Size(540,320)
$form.TopMost=$true
$view=New-Object Windows.Forms.TextBox
$view.Multiline=$true
$view.ReadOnly=$true
$view.ScrollBars='Vertical'
$view.Font=New-Object Drawing.Font('Microsoft YaHei UI',10)
$view.Dock='Fill'
$view.Text=$detail
$view.Select(0,0)
$bar=New-Object Windows.Forms.FlowLayoutPanel
$bar.Dock='Bottom'
$bar.Height=54
$bar.Padding=8
$bar.FlowDirection='RightToLeft'
function Add-Choice($label,$result) {
  $button=New-Object Windows.Forms.Button
  $button.Text=$label
  $button.Size=New-Object Drawing.Size(140,32)
  $button.DialogResult=$result
  $bar.Controls.Add($button)
}
Add-Choice '仅允许本次' 'Yes'
Add-Choice '拒绝本次' 'No'
Add-Choice '改用命令行' 'Cancel'
$form.Controls.Add($view)
$form.Controls.Add($bar)
$form.ActiveControl=$view
$form.Add_Shown({
  if ($form.Visible -and [Windows.Forms.SystemInformation]::UserInteractive -and
      [Windows.Forms.SystemInformation]::VirtualScreen.IntersectsWith($form.Bounds)) {
    [Console]::WriteLine('visible')
    [Console]::Out.Flush()
  } else { $form.Close() }
})
$answer=$form.ShowDialog()
$form.Dispose()
[Console]::WriteLine($answer.ToString())
`

export function askOnce(detail,signal){
  return new Promise(resolve=>{
    const exe=path.join(process.env.SystemRoot,'System32/WindowsPowerShell/v1.0/powershell.exe')
    const p=spawn(exe,['-NoProfile','-NonInteractive','-STA','-WindowStyle','Hidden','-Command',script],
      {windowsHide:true,stdio:['pipe','pipe','ignore'],signal})
    let answer=''
    const startup=setTimeout(()=>{p.kill();resolve(null)},15000)
    p.stdout.on('data',chunk=>{
      answer+=chunk
      if(answer.startsWith('visible\n')||answer.startsWith('visible\r\n'))clearTimeout(startup)
    })
    p.on('error',()=>{clearTimeout(startup);resolve(null)})
    p.on('close',code=>{
      clearTimeout(startup)
      if(code===0&&/^visible\r?\nYes$/.test(answer.trim()))resolve(true)
      else if(code===0&&/^visible\r?\nNo$/.test(answer.trim()))resolve(false)
      else resolve(null)
    })
    p.stdin.on('error',()=>resolve(null))
    const text=JSON.stringify(detail,null,2).replaceAll('\n','\r\n')
    p.stdin.end(text)
  })
}
