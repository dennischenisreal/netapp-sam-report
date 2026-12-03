param(
    [string]$SkillsRoot = $(if ($env:CODEX_HOME) { Join-Path $env:CODEX_HOME 'skills' } else { Join-Path $HOME '.codex\skills' }),
    [ValidateSet('netapp-performance-trend-report', 'trend-report')]
    [string]$Name = 'netapp-performance-trend-report'
)
$ErrorActionPreference = 'Stop'
$project = Split-Path -Parent $PSScriptRoot
$source = (Resolve-Path -LiteralPath (Join-Path (Join-Path $project 'skills') $Name)).Path
$target = Join-Path $SkillsRoot $Name
if (Test-Path -LiteralPath $target) {
    $existing = Get-Item -LiteralPath $target -Force
    if ($existing.LinkType -eq 'Junction' -and $existing.Target -contains $source) {
        Write-Output "Skill already points to managed source: $source"
        exit 0
    }
    throw "Refuse to replace existing Skill: $target"
}
New-Item -ItemType Directory -Path $SkillsRoot -Force | Out-Null
New-Item -ItemType Junction -Path $target -Target $source | Out-Null
Write-Output "Installed development data-layer Skill: $target"
