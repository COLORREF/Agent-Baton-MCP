param(
    [string]$NodePath = (Join-Path $PSScriptRoot 'runtime\node.exe'),
    [string]$CodeBuddyEntry,
    [switch]$NoBrowser
)
$ErrorActionPreference = 'Stop'
$node = (Get-Item -LiteralPath $NodePath).FullName
$server = Join-Path $PSScriptRoot 'src\server.mjs'
$config = Join-Path $PSScriptRoot 'package.json'
if (!(Test-Path -LiteralPath $config)) {
    [IO.File]::Copy((Join-Path $PSScriptRoot 'package.example.json'), $config)
}
if ($CodeBuddyEntry) {
    $entry = Get-Item -LiteralPath $CodeBuddyEntry
    if ($entry.PSIsContainer -or $entry.Name -ne 'codebuddy') {throw 'Expected the official JS entry .../bin/codebuddy'}
    $settings = [IO.File]::ReadAllText($config) | ConvertFrom-Json
    $settings.baton.codebuddy.enabled=$true
    $settings.baton.codebuddy.entry=$entry.FullName
    if ($NoBrowser) {$settings.baton.codebuddy.openWeb=$false}
    [IO.File]::WriteAllText($config,($settings | ConvertTo-Json -Depth 20))
}
if ($node.Contains("'") -or $server.Contains("'")) {throw "TOML path contains quote"}
@"
[mcp_servers.agent_baton]
command = '$node'
args = ['$server']
tool_timeout_sec = 3600
"@
