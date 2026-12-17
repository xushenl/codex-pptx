#requires -Version 7.2
[CmdletBinding()]
param(
    [ValidateSet('Copy','Link')][string]$Mode,
    [string]$InstallRoot,
    [switch]$Status,
    [switch]$Yes,
    [switch]$SkipDeps,
    [switch]$LibreOffice,
    [ValidateSet('zh','en')][string]$Lang
)
$arguments = @()
if ($Mode) { $arguments += '--mode', $Mode }
if ($InstallRoot) { $arguments += '--install-root', $InstallRoot }
if ($Status) { $arguments += '--status' }
if ($Yes) { $arguments += '--yes' }
if ($SkipDeps) { $arguments += '--skip-deps' }
if ($LibreOffice) { $arguments += '--libreoffice' }
if ($Lang) { $arguments += '--lang', $Lang }
& python (Join-Path $PSScriptRoot 'install.py') @arguments
if ($LASTEXITCODE -ne 0) { throw "Installer exited with code $LASTEXITCODE" }
