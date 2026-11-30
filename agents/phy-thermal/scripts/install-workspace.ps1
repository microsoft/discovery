#Requires -Version 7.0
<#
.SYNOPSIS
  Install the complete phy-thermal skill and optional companion into an existing project.
.DESCRIPTION
  Workspace integration only. Preflights every source and selected destination;
  differing files require explicit -Force. Preserves unrelated customizations.
  Never installs a runtime, changes operator policy, or starts scientific work.
#>
[CmdletBinding(SupportsShouldProcess)]
param(
    [Parameter(Mandatory)][string]$ProjectPath,
    [switch]$IncludeAgent,
    [switch]$Force,
    [string]$RuntimeExecutable
)

$ErrorActionPreference = 'Stop'
if (-not [IO.Path]::IsPathFullyQualified($ProjectPath)) {
    throw 'ProjectPath must be an explicit absolute path to an existing user project.'
}
$entry = [IO.Path]::GetFullPath((Split-Path -Parent $PSScriptRoot)).TrimEnd('\', '/')
$project = (Resolve-Path -LiteralPath $ProjectPath -ErrorAction Stop).Path
$projectInfo = Get-Item -LiteralPath $project -Force
if (-not $projectInfo.PSIsContainer -or ($projectInfo.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
    throw 'ProjectPath must be an existing, unlinked directory.'
}
$entryPrefix = $entry + [IO.Path]::DirectorySeparatorChar
if ($project.TrimEnd('\', '/') -eq $entry -or
        $project.StartsWith($entryPrefix, [StringComparison]::OrdinalIgnoreCase)) {
    throw 'The target user project must be separate from the acquired phy-thermal entry.'
}
if ($RuntimeExecutable) {
    if (-not [IO.Path]::IsPathFullyQualified($RuntimeExecutable) -or
            -not (Test-Path -LiteralPath $RuntimeExecutable -PathType Leaf)) {
        throw 'RuntimeExecutable must be an absolute installed discovery-thermal executable path.'
    }
}

$skillSource = Join-Path $entry 'skills/phy-thermal'
$skillInfo = Get-Item -LiteralPath $skillSource -Force
if (-not $skillInfo.PSIsContainer -or ($skillInfo.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
    throw 'The supplied skill must be a complete, unlinked source directory.'
}
foreach ($required in @('SKILL.md', 'scripts/project_results.py', 'scripts/render_report.py')) {
    if (-not (Test-Path -LiteralPath (Join-Path $skillSource $required) -PathType Leaf)) {
        throw "Required skill resource is missing; nothing copied: $required"
    }
}
$excludedDirectories = @(
    '__pycache__', '.pytest_cache', '.ruff_cache', '.mypy_cache', '.git',
    '.venv', 'venv', '.tox', '.nox', 'node_modules', 'build', 'dist'
)
function Get-SuppliedSkillFiles {
    param([string]$Directory, [string]$Relative = '')
    foreach ($item in (Get-ChildItem -LiteralPath $Directory -Force | Sort-Object Name)) {
        if ($item.PSIsContainer -and ($item.Name -in $excludedDirectories -or
                $item.Name -like '*.egg-info' -or $item.Name -like '*.dist-info')) { continue }
        if (-not $item.PSIsContainer -and ($item.Extension -in @('.pyc', '.pyo') -or
                $item.Name -in @('.DS_Store', 'Thumbs.db', '.coverage'))) { continue }
        if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) {
            throw "Linked skill resource requires review; nothing copied: $($item.FullName)"
        }
        $relativeItem = if ($Relative) { Join-Path $Relative $item.Name } else { $item.Name }
        if ($item.PSIsContainer) {
            Get-SuppliedSkillFiles -Directory $item.FullName -Relative $relativeItem
        } else {
            @{ Source = $item.FullName; Relative = (Join-Path '.github/skills/phy-thermal' $relativeItem) }
        }
    }
}

$files = @(Get-SuppliedSkillFiles -Directory $skillSource)
if ($IncludeAgent) {
    $files += @{
        Source = Join-Path $skillSource 'phy-thermal.agent.md'
        Relative = '.github/agents/phy-thermal.agent.md'
    }
}
$pending = @()
foreach ($file in $files) {
    $source = Get-Item -LiteralPath $file.Source -Force
    if ($source.PSIsContainer -or ($source.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        throw "Source must be a regular file; nothing copied: $($file.Source)"
    }
    $sourceHash = (Get-FileHash -LiteralPath $file.Source -Algorithm SHA256).Hash
    $destination = Join-Path $project $file.Relative
    $parent = Split-Path -Parent $destination
    while ($parent -and $parent -ne $project) {
        if (Test-Path -LiteralPath $parent) {
            $directory = Get-Item -LiteralPath $parent -Force
            if (-not $directory.PSIsContainer -or ($directory.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
                throw "Destination parent must be an unlinked directory; nothing copied: $parent"
            }
        }
        $parent = Split-Path -Parent $parent
    }
    if (Test-Path -LiteralPath $destination) {
        $target = Get-Item -LiteralPath $destination -Force
        if ($target.PSIsContainer -or ($target.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw "Destination must be a regular file; nothing copied: $destination"
        }
        if ($sourceHash -eq (Get-FileHash -LiteralPath $destination -Algorithm SHA256).Hash) { continue }
        if (-not $Force) {
            throw "Existing file differs; nothing copied. Review before explicit -Force: $destination"
        }
    }
    $pending += @{ Source = $file.Source; Destination = $destination; SourceHash = $sourceHash }
}

foreach ($file in $pending) {
    if ($PSCmdlet.ShouldProcess($file.Destination, 'Install phy-thermal workspace integration')) {
        if ((Get-FileHash -LiteralPath $file.Source -Algorithm SHA256).Hash -ne $file.SourceHash) {
            throw 'Source changed after preflight; stop and inspect before repeating installation.'
        }
        New-Item -ItemType Directory -Force -Path (Split-Path -Parent $file.Destination) | Out-Null
        Copy-Item -LiteralPath $file.Source -Destination $file.Destination -Force
    }
}
Write-Host 'Selected skill: .github/skills/phy-thermal/ (complete folder, including both helpers).'
if ($IncludeAgent) { Write-Host 'Selected companion: .github/agents/phy-thermal.agent.md.' }
Write-Host 'No runtime, scientific campaign, operator policy, or unrelated customization was changed.'
if ($RuntimeExecutable) {
    Write-Host 'Set DISCOVERY_THERMAL_CLI to the supplied executable in the environment launching Discovery.'
}