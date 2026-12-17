#requires -Version 7.2
[CmdletBinding(SupportsShouldProcess)]
param(
    [string]$InstallRoot = 'D:\ProgramData\codex\skills',
    [switch]$CheckOnly
)
$ErrorActionPreference = 'Stop'
$target = Join-Path ([IO.Path]::GetFullPath($InstallRoot, $PWD.Path)) 'codex-pptx'
if ($target -eq $PSScriptRoot) { throw '请从源码目录运行，禁止删除脚本所在目录。' }
$item = Get-Item -LiteralPath $target -Force -ErrorAction SilentlyContinue
if (!$item) { return 'Absent' }

# 联接仅允许指向本源码，删除时绝不递归进入目标。
if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) {
    if ($item.LinkType -ne 'Junction' -or $item.LinkTarget -ne $PSScriptRoot) {
        throw '拒绝操作其他联接或符号链接。'
    }
    if ($CheckOnly) { return 'Link' }
    if ($PSCmdlet.ShouldProcess($target,'移除目录联接')) { [IO.Directory]::Delete($target) }
    return
}
# 逐层检查，避免递归跟随嵌套联接。只允许删除清单内未修改的文件。
function Get-InstalledFiles([string]$Path) {
    foreach ($child in Get-ChildItem -LiteralPath $Path -Force) {
        if ($child.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw "发现链接 $child" }
        if ($child.PSIsContainer) { Get-InstalledFiles $child.FullName }
        else { $child }
    }
}
$marker = Join-Path $target '.codex-pptx-install.json'
if (!(Test-Path -LiteralPath $marker -PathType Leaf)) { throw '未识别的安装目录，拒绝删除。' }
$files = @(Get-InstalledFiles $target | Where-Object FullName -ne $marker)
$record = Get-Content -LiteralPath $marker -Raw | ConvertFrom-Json -AsHashtable
if ($record.source -ne $PSScriptRoot -or $record.target -ne $target -or
    !$record.files['SKILL.md'] -or $files.Count -ne $record.files.Count) {
    throw '安装来源、路径或文件数量不匹配。'
}
foreach ($file in $files) {
    $key = [IO.Path]::GetRelativePath($target,$file.FullName)
    if ($record.files[$key] -ne (Get-FileHash -LiteralPath $file.FullName).Hash) {
        throw "文件已修改或未登记 $key"
    }
}
if ($CheckOnly) { return 'Copy' }
if ($PSCmdlet.ShouldProcess($target,'删除已核验的副本')) {
    Remove-Item -LiteralPath $target -Recurse -Force
}
