param([switch]$Versioned)
$ErrorActionPreference = 'Stop'
$files = 'src','src/node.cmd','baton.cmd','SKILL.md','AgentBaton.pyw','baton_settings','codex-baton.cmd','README.md','configure.ps1','approve.cmd','login.cmd','stop.cmd','pack.ps1','LICENSE','package.example.json','docs','.gitignore','.gitattributes'
$files += 'src/resolve-node.ps1','plugins/agent-baton-dsh/package.json','plugins/agent-baton-dsh/cordis.patch.yml',
    'plugins/agent-baton-dsh/index.mjs','plugins/agent-baton-dsh/wire.mjs','plugins/agent-baton-dsh/receipt.mjs',
    'plugins/agent-baton-dsh/icon.svg','plugins/agent-baton-dsh/locale/en.json',
    'plugins/agent-baton-dsh/locale/zh.json','plugins/agent-baton-dsh/docs/DETAIL.md',
    'plugins/agent-baton-dsh/docs/DETAIL.zh.md'
$dist = New-Item -ItemType Directory -Force -Path (Join-Path $PSScriptRoot 'dist')
$target = Join-Path $dist.FullName 'agent-baton-source.zip'
if ($Versioned) {
    $version = (Get-Content -LiteralPath (Join-Path $PSScriptRoot 'package.example.json') -Raw | ConvertFrom-Json).version
    if ($version -notmatch '^\d+\.\d+\.\d+$') { throw 'Invalid release version' }
    $target = Join-Path $dist.FullName "agent-baton-$version-source.zip"
}
Add-Type -AssemblyName System.IO.Compression.FileSystem
$zip = [IO.Compression.ZipFile]::Open($target + '.tmp','Create')
try {
    foreach ($name in $files) {
        $path = Join-Path $PSScriptRoot $name
        $items = if ($name -eq 'src') { Get-ChildItem $path -File -Filter '*.mjs' }
                 elseif ($name -eq 'baton_settings') { Get-ChildItem -LiteralPath $path -File -Filter '*.py' -Recurse | Sort-Object FullName }
                 elseif ($name -eq 'docs') { Get-ChildItem $path -File -Filter '*.md' }
                 else { Get-Item -Force -LiteralPath $path }
        foreach ($item in $items) {
            $relative = $item.FullName.Substring($PSScriptRoot.Length + 1).Replace('\','/')
            [void][IO.Compression.ZipFileExtensions]::CreateEntryFromFile($zip,$item.FullName,$relative)
        }
    }
    [void][IO.Compression.ZipFileExtensions]::CreateEntryFromFile($zip,(Join-Path $PSScriptRoot 'package.example.json'),'package.json')
} finally { $zip.Dispose() }
Move-Item -LiteralPath ($target + '.tmp') -Destination $target -Force
Get-Item -LiteralPath $target
