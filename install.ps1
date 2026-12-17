#requires -Version 7.2
[CmdletBinding()]
param(
    [ValidateSet('Copy','Link')][string]$Mode = 'Copy',
    [string]$InstallRoot = 'D:\ProgramData\codex\skills',
    [switch]$Status
)
$ErrorActionPreference = 'Stop'
$root = [IO.Path]::GetFullPath($InstallRoot,$PWD.Path)
$target = Join-Path $root 'codex-pptx'
$checker = Join-Path $PSScriptRoot 'uninstall.ps1'
$current = & $checker -InstallRoot $root -CheckOnly
if ($Status) { return "$current  $target" }
if (!$IsWindows) { throw '需要 Windows PowerShell 7.2 以上环境。' }
foreach ($path in 'SKILL.md','requirements.txt','scripts','assets','references','agents') {
    if (!(Test-Path -LiteralPath (Join-Path $PSScriptRoot $path))) { throw "源码缺少 $path" }
}
if ($target.StartsWith("$PSScriptRoot\",[StringComparison]::OrdinalIgnoreCase)) { throw '禁止安装到源码内部。' }
if ($current -ne 'Absent' -and $current -ne $Mode) { throw '切换模式前请先卸载。' }
[void][IO.Directory]::CreateDirectory($root)
if ($Mode -eq 'Link') {
    if ($current -eq 'Absent') {
        New-Item -ItemType Junction -Path $target -Target $PSScriptRoot -ErrorAction Stop | Out-Null
    }
} else {
    # 先在同一卷构建新副本，验证通过后才替换旧目录。
    $stage = Join-Path $root ('.stage-' + [guid]::NewGuid())
    $backup = "$stage.old"
    [void][IO.Directory]::CreateDirectory($stage)
    $hashes = @{}
    function Copy-RuntimeItem([string]$Path) {
        $item = Get-Item -LiteralPath $Path -Force
        if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw "源码包含链接 $Path" }
        $key = [IO.Path]::GetRelativePath($PSScriptRoot,$Path)
        $dest = Join-Path $stage $key
        if ($item.PSIsContainer) {
            [void][IO.Directory]::CreateDirectory($dest)
            foreach ($child in Get-ChildItem -LiteralPath $Path -Force) {
                if ($child.Name -notin '__pycache__','.git','.venv' -and $child.Extension -ne '.pyc') {
                    Copy-RuntimeItem $child.FullName
                }
            }
        } else {
            [IO.File]::Copy($Path,$dest)
            $hashes[$key] = (Get-FileHash -LiteralPath $Path).Hash
            if ((Get-FileHash -LiteralPath $dest).Hash -ne $hashes[$key]) { throw "复制校验失败 $key" }
        }
    }
    try {
        foreach ($name in 'SKILL.md','requirements.txt','scripts','assets','references','agents') {
            Copy-RuntimeItem (Join-Path $PSScriptRoot $name)
        }
        @{source=$PSScriptRoot;target=$target;files=$hashes} | ConvertTo-Json -Depth 5 |
            Set-Content -LiteralPath (Join-Path $stage '.codex-pptx-install.json')
        if ($current -eq 'Copy') {
            if ((& $checker -InstallRoot $root -CheckOnly) -ne 'Copy') { throw '安装状态已变化' }
            [IO.Directory]::Move($target,$backup)
        }
        try { [IO.Directory]::Move($stage,$target) }
        catch {
            if (Test-Path -LiteralPath $backup) { [IO.Directory]::Move($backup,$target) }
            throw
        }
        if (Test-Path -LiteralPath $backup) { Remove-Item -LiteralPath $backup -Recurse -Force }
    } finally {
        if (Test-Path -LiteralPath $stage) { Remove-Item -LiteralPath $stage -Recurse -Force }
    }
}
if ((& $checker -InstallRoot $root -CheckOnly) -ne $Mode) { throw '安装验证失败' }
"$Mode  $target"
