#requires -Version 7.2
$ErrorActionPreference = 'Stop'
$temp = [IO.Path]::GetTempPath()
$box = Join-Path $temp ("安装 测试-" + [guid]::NewGuid())
$src = Join-Path $box 'source'
$root = Join-Path $box 'skills'
$dest = Join-Path $root 'codex-pptx'
$install = Join-Path $src 'install.ps1'
$remove = Join-Path $src 'uninstall.ps1'
function Assert-Rejected([scriptblock]$Action) {
    try { & $Action } catch { return }
    throw "未阻止操作 $Action"
}
function Assert-State([string]$Expected) {
    if ((& $remove -InstallRoot $root -CheckOnly) -ne $Expected) { throw "状态异常 $Expected" }
}
try {
    foreach ($name in 'agents','scripts','references','assets','scripts/__pycache__') {
        [void][IO.Directory]::CreateDirectory((Join-Path $src $name))
    }
    foreach ($name in 'install.ps1','uninstall.ps1','install.py') {
        Copy-Item -LiteralPath (Join-Path (Split-Path $PSScriptRoot) $name) -Destination $src
    }
    foreach ($name in 'SKILL.md','requirements.txt','scripts/test.py','scripts/__pycache__/ignore.pyc') {
        Set-Content -LiteralPath (Join-Path $src $name) -Value one
    }
    Assert-State Absent
    & $install -InstallRoot $root -Mode Copy -SkipDeps
    Assert-State Copy
    if (Test-Path "$dest/scripts/__pycache__") { throw '缓存未排除' }
    Set-Content "$src/SKILL.md" two
    if ((Get-Content "$dest/SKILL.md") -ne 'one') { throw '未隔离副本' }
    & $install -InstallRoot $root -Mode Copy -SkipDeps
    if ((Get-Content "$dest/SKILL.md") -ne 'two') { throw '更新失败' }
    Assert-Rejected { & $install -InstallRoot $root -Mode Link -SkipDeps }
    Set-Content "$dest/SKILL.md" changed
    Assert-Rejected { & $remove -InstallRoot $root }
    Assert-Rejected { & $install -InstallRoot $root -Yes -SkipDeps }
    Set-Content "$dest/SKILL.md" two
    Set-Content "$dest/extra" keep
    Assert-Rejected { & $remove -InstallRoot $root }
    Remove-Item -LiteralPath "$dest/extra"
    & $remove -InstallRoot $root -WhatIf
    Assert-State Copy
    & $remove -InstallRoot $root
    Assert-State Absent
    & $install -InstallRoot $root -Mode Link -SkipDeps
    & $install -InstallRoot $root -Mode Link -SkipDeps
    Assert-State Link
    Set-Content "$src/SKILL.md" three
    if ((Get-Content "$dest/SKILL.md") -ne 'three') { throw '联接未同步' }
    & $remove -InstallRoot $root
    Assert-State Absent
    if ((Get-Content "$src/SKILL.md") -ne 'three') { throw '源码已损坏' }
    New-Item -ItemType Junction -Path $dest -Target "$src/scripts" | Out-Null
    Assert-Rejected { & $remove -InstallRoot $root }
    [IO.Directory]::Delete($dest)
    [void][IO.Directory]::CreateDirectory($dest)
    Set-Content "$dest/private" keep
    Assert-Rejected { & $install -InstallRoot $root -Yes -SkipDeps }
    Assert-Rejected { & $remove -InstallRoot $root }
    if ((Get-Content "$dest/private") -ne 'keep') { throw '未知目录损坏' }
    'PASS'
} finally {
    if ((Split-Path $box) -eq $temp.TrimEnd('\') -and (Test-Path -LiteralPath $box)) {
        Remove-Item -LiteralPath $box -Force -Recurse
    }
}
