<#
.SYNOPSIS
  Windows compatibility wrapper for the cross-platform constitution.py sync command.

.DESCRIPTION
  All environment detection and rule-link logic lives in constitution.py.
  This wrapper only locates Python 3.10+ and forwards parameters and the exit code.

.EXAMPLE
  powershell -NoProfile -ExecutionPolicy Bypass -File .\sync-rules.ps1 -ProjectRoot D:\some-project -Ide auto
#>
[CmdletBinding()]
param(
    [string]$ProjectRoot,
    [string]$Ide = 'auto',
    [switch]$Json
)

$ErrorActionPreference = 'Stop'
$Cli = Join-Path $PSScriptRoot 'constitution.py'

function Resolve-Python {
    $candidates = @(
        @{ Name = 'python'; Prefix = @() },
        @{ Name = 'python3'; Prefix = @() },
        @{ Name = 'py'; Prefix = @('-3') }
    )
    foreach ($candidate in $candidates) {
        $command = Get-Command $candidate.Name -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($command -and $command.Path) {
            return @{ Path = $command.Path; Prefix = $candidate.Prefix }
        }
    }
    return $null
}

$python = Resolve-Python
if (-not $python) {
    Write-Error 'Python 3.10+ was not found. Install Python or invoke scripts/constitution.py directly.' -ErrorAction Continue
    exit 1
}

$arguments = @()
if ($python.Prefix.Count -gt 0) {
    $arguments += $python.Prefix
}
$arguments += $Cli
$arguments += 'sync'
if ($ProjectRoot) {
    $arguments += @('--project-root', $ProjectRoot)
}
$arguments += @('--ide', $Ide)
if ($Json) {
    $arguments += '--json'
}

& $python.Path @arguments
exit $LASTEXITCODE
