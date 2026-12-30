$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$node = $env:BATON_NODE
if (!$node) {
    $file = $env:BATON_CONFIG
    if (!$file) { $file = Join-Path $root 'package.json' }
    if (Test-Path -LiteralPath $file -PathType Leaf) {
        $doc = [IO.File]::ReadAllText((Get-Item -LiteralPath $file).FullName) | ConvertFrom-Json
        $settings = if ($null -ne $doc.baton) { $doc.baton } else { $doc }
        $node = $settings.nodePath
    }
}
if (!$node) {
    $node = Join-Path $root 'runtime\node.exe'
    if (!(Test-Path -LiteralPath $node -PathType Leaf)) {
        $node = (Get-Command node.exe -CommandType Application | Select-Object -First 1).Source
    }
}
if ($node -notmatch '^(?:[a-z]:[\\/]|\\\\)' -or !(Test-Path -LiteralPath $node -PathType Leaf) -or
    [IO.Path]::GetFileName($node) -ne 'node.exe') {
    throw 'Check BATON_NODE or baton.nodePath. Expected an absolute path to node.exe.'
}
$node = (Get-Item -LiteralPath $node).FullName
$node
