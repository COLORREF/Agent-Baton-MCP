param(
    [string]$NodePath,
    [string]$CodeBuddyEntry,
    [string]$DataDir,
    [switch]$NoBrowser
)
$ErrorActionPreference = 'Stop'
$server = Join-Path $PSScriptRoot 'src\server.mjs'
$config = Join-Path $PSScriptRoot 'package.json'
if (!(Test-Path -LiteralPath $config)) {
    [IO.File]::Copy((Join-Path $PSScriptRoot 'package.example.json'), $config)
}
$settings = [IO.File]::ReadAllText($config) | ConvertFrom-Json
if ($NodePath) {
    $item = Get-Item -LiteralPath $NodePath
    if ($item.PSIsContainer -or $item.Name -ne 'node.exe') {throw 'Expected node.exe'}
    $settings.baton | Add-Member -Force -NotePropertyName nodePath -NotePropertyValue $item.FullName
}
$node = $env:BATON_NODE
if (!$node) { $node = $settings.baton.nodePath }
if (!$node) {
    $node = Join-Path $PSScriptRoot 'runtime\node.exe'
    if (!(Test-Path -LiteralPath $node -PathType Leaf)) { $node = (Get-Command node.exe -CommandType Application | Select-Object -First 1).Source }
}
$node = (Get-Item -LiteralPath $node).FullName
if ($CodeBuddyEntry) {
    $entry = Get-Item -LiteralPath $CodeBuddyEntry
    if ($entry.PSIsContainer -or $entry.Name -ne 'codebuddy') {throw 'Expected the official JS entry .../bin/codebuddy'}
    $settings.baton.codebuddy.enabled=$true
    $settings.baton.codebuddy.entry=$entry.FullName
    if ($NoBrowser) {$settings.baton.codebuddy.openWeb=$false}
}
if ($PSBoundParameters.ContainsKey('DataDir')) {
    if ($DataDir) {
        if ($DataDir -notmatch '^[A-Za-z]:[\\/]' -or ($DataDir -split '[\\/]') -contains '..') {
            throw 'Provide a local absolute data directory or an empty string for the default.'
        }
        $DataDir = [IO.Path]::GetFullPath($DataDir)
        if ($DataDir -eq [IO.Path]::GetPathRoot($DataDir) -or (Test-Path -LiteralPath $DataDir -PathType Leaf)) {
            throw 'Select a dedicated data directory, not a drive root or a file.'
        }
    }
    $settings.baton | Add-Member -Force -NotePropertyName dataDir -NotePropertyValue $DataDir
}
if ($NodePath -or $CodeBuddyEntry -or $PSBoundParameters.ContainsKey('DataDir')) {
    [IO.File]::WriteAllText($config,($settings | ConvertTo-Json -Depth 20))
}
if ($node.Contains("'") -or $server.Contains("'")) {throw "TOML path contains quote"}
@"
[mcp_servers.agent_baton]
command = '$node'
args = ['$server']
tool_timeout_sec = 3600
"@
