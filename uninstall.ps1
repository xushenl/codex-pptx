#requires -Version 7.2
[CmdletBinding(SupportsShouldProcess)]
param(
    [string]$InstallRoot,
    [switch]$CheckOnly
)
$arguments = @()
if ($InstallRoot) { $arguments += '--install-root', $InstallRoot }
if ($CheckOnly) { $arguments += '--status' }
elseif ($PSCmdlet.ShouldProcess('codex-pptx', 'Uninstall')) { $arguments += '--uninstall' }
else { return }
& python (Join-Path $PSScriptRoot 'install.py') @arguments
if ($LASTEXITCODE -ne 0) { throw "Uninstaller exited with code $LASTEXITCODE" }
