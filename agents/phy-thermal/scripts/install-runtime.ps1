#Requires -Version 7.0
<#
.SYNOPSIS
  Explicitly install the phy-thermal host CLI and optionally build its Linux worker.
.DESCRIPTION
  Runtime only. Does not install skills, provision/start an engine, change a VM,
  alter another physics runtime, publish images, or authorize scientific work.
  Windows x64 / PowerShell 7 is the initial target; qualification is pending.
#>
[CmdletBinding(SupportsShouldProcess)]
param(
    [string]$InstallRoot = $(if ($env:DISCOVERY_THERMAL_HOME) { $env:DISCOVERY_THERMAL_HOME } elseif ($env:LOCALAPPDATA) { Join-Path $env:LOCALAPPDATA 'DiscoveryThermal' } else { Join-Path $HOME 'DiscoveryThermal' }),
    [string]$PythonExecutable = 'python',
    [string]$Runtime,
    [string]$Image,
    [switch]$SkipImage,
    [switch]$Development
)

$ErrorActionPreference = 'Stop'
if (-not $IsWindows -or [Runtime.InteropServices.RuntimeInformation]::OSArchitecture -ne 'X64') {
    throw 'The initial installer target is Windows x64 with PowerShell 7; other platforms are unqualified.'
}
if (-not [IO.Path]::IsPathFullyQualified($InstallRoot)) { throw 'InstallRoot must be absolute.' }
$entry = [IO.Path]::GetFullPath((Split-Path -Parent $PSScriptRoot)).TrimEnd('\', '/')
$InstallRoot = [IO.Path]::GetFullPath($InstallRoot).TrimEnd('\', '/')
$entryPrefix = $entry + [IO.Path]::DirectorySeparatorChar
if ($InstallRoot -eq $entry -or $InstallRoot.StartsWith($entryPrefix, [StringComparison]::OrdinalIgnoreCase)) {
    throw 'InstallRoot must be outside the catalog source entry.'
}
# DiscoveryThermal must never reuse the sibling runtime's data, keys, or venv.
$protectedHomes = @($env:DISCOVERY_PHYSICS_HOME)
if ($env:LOCALAPPDATA) { $protectedHomes += Join-Path $env:LOCALAPPDATA 'DiscoveryPhysics' }
foreach ($otherRoot in $protectedHomes) {
    if (-not $otherRoot) { continue }
    $other = [IO.Path]::GetFullPath($otherRoot).TrimEnd('\', '/')
    $otherPrefix = $other + [IO.Path]::DirectorySeparatorChar
    $installPrefix = $InstallRoot + [IO.Path]::DirectorySeparatorChar
    if ($InstallRoot -eq $other -or $InstallRoot.StartsWith($otherPrefix, [StringComparison]::OrdinalIgnoreCase) -or
            $other.StartsWith($installPrefix, [StringComparison]::OrdinalIgnoreCase)) {
        throw 'InstallRoot must not overlap a protected application installation/data root.'
    }
}
$tool = Join-Path $entry 'tools/thermal'
foreach ($required in @('tools/thermal/pyproject.toml', 'tools/thermal/Dockerfile',
        'tools/thermal/entrypoint.sh', 'tools/thermal/src/discovery_thermal/cli.py',
        'tools/thermal/src/discovery_thermal/worker.py', 'LICENSE', 'THIRD_PARTY_NOTICES.md',
        'tools/thermal/LICENSE', 'tools/thermal/THIRD_PARTY_NOTICES.md')) {
    if (-not (Test-Path -LiteralPath (Join-Path $entry $required) -PathType Leaf)) {
        throw "Complete reviewed source is required; no installation performed: $required"
    }
}
$cursor = $InstallRoot
while ($cursor) {
    if (Test-Path -LiteralPath $cursor) {
        $item = Get-Item -LiteralPath $cursor -Force
        if (-not $item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw "InstallRoot ancestors must be unlinked directories: $cursor"
        }
    }
    $next = Split-Path -Parent $cursor
    if ($next -eq $cursor) { break }
    $cursor = $next
}

$configPath = if ($env:DISCOVERY_THERMAL_CONFIG) {
    $env:DISCOVERY_THERMAL_CONFIG
} else { Join-Path $InstallRoot 'config.json' }
if (-not [IO.Path]::IsPathFullyQualified($configPath)) { throw 'DISCOVERY_THERMAL_CONFIG must be absolute.' }
$configPath = [IO.Path]::GetFullPath($configPath)
$rootPrefix = $InstallRoot + [IO.Path]::DirectorySeparatorChar
if (-not $configPath.StartsWith($rootPrefix, [StringComparison]::OrdinalIgnoreCase)) {
    throw 'This installer writes configuration only inside InstallRoot; configure external policy manually.'
}
if ($env:DISCOVERY_PHYSICS_CONFIG -and
        $configPath -eq [IO.Path]::GetFullPath($env:DISCOVERY_PHYSICS_CONFIG)) {
    throw 'Thermal and other application configuration paths must be distinct.'
}
$configParent = Split-Path -Parent $configPath
$cursor = $configParent
while ($cursor -and $cursor -ne $InstallRoot) {
    if (Test-Path -LiteralPath $cursor) {
        $item = Get-Item -LiteralPath $cursor -Force
        if (-not $item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw "Configuration parents must be unlinked directories: $cursor"
        }
    }
    $cursor = Split-Path -Parent $cursor
}
$cfg = @{}
if (Test-Path -LiteralPath $configPath) {
    $configItem = Get-Item -LiteralPath $configPath -Force
    if ($configItem.PSIsContainer -or ($configItem.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        throw 'Existing thermal configuration must be a regular JSON file.'
    }
    $cfg = Get-Content -LiteralPath $configPath -Raw | ConvertFrom-Json -AsHashtable
    if ($cfg -isnot [Collections.IDictionary]) { throw 'Existing configuration is not a JSON object; not overwritten.' }
}
if ($cfg.ContainsKey('allow_unenforced_limits') -and
        ($cfg['allow_unenforced_limits'] -isnot [bool] -or $cfg['allow_unenforced_limits'] -ne $false)) {
    throw 'Thermal execution has no unenforced-limit fallback; review operator policy without bypassing enforcement.'
}
$selected = if ($PSBoundParameters.ContainsKey('Runtime')) { $Runtime } elseif ($cfg.ContainsKey('runtime')) {
    [string]$cfg['runtime']
} else { 'auto' }
$selectedImage = if ($PSBoundParameters.ContainsKey('Image')) { $Image } elseif ($cfg.ContainsKey('image')) {
    [string]$cfg['image']
} else { 'localhost/phy-thermal:0.1.0' }
if ([string]::IsNullOrWhiteSpace($selectedImage) -or $selectedImage.StartsWith('-') -or $selectedImage.Contains("`0")) {
    throw 'Image must be a nonempty image reference.'
}
if ([string]::IsNullOrWhiteSpace($selected) -or $selected.StartsWith('-') -or $selected.Contains("`0")) {
    throw 'Runtime must be auto, podman, docker, or an approved absolute engine executable.'
}
if ($selected -notin @('auto', 'podman', 'docker') -and -not [IO.Path]::IsPathFullyQualified($selected)) {
    throw 'A custom runtime executable must be an absolute operator-approved path.'
}

if (-not $PSCmdlet.ShouldProcess($InstallRoot, 'Install non-editable thermal CLI and selected image; no project or VM changes')) { return }
Get-Command $PythonExecutable -ErrorAction Stop | Out-Null
& $PythonExecutable -c 'import sys; assert sys.version_info >= (3, 11), "Python 3.11+ is required"'
if ($LASTEXITCODE) { throw 'Python version check failed.' }
if (-not $SkipImage) {
    if ($selected -eq 'auto') {
        $selected = if (Get-Command podman -ErrorAction SilentlyContinue) { 'podman' } elseif (
            Get-Command docker -ErrorAction SilentlyContinue) { 'docker' } else {
            throw 'Independently install and start Podman or Docker; this script does not provision an engine.'
        }
    }
    Get-Command $selected -ErrorAction Stop | Out-Null
    & $selected info | Out-Null
    if ($LASTEXITCODE) { throw 'Container engine is not ready; operator action required. No host/VM repair was attempted.' }
}

New-Item -ItemType Directory -Force -Path $InstallRoot | Out-Null
$venv = Join-Path $InstallRoot 'venv'
$py = Join-Path $venv 'Scripts/python.exe'
if (Test-Path -LiteralPath $venv) {
    $venvItem = Get-Item -LiteralPath $venv -Force
    if (-not $venvItem.PSIsContainer -or ($venvItem.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        throw 'The thermal virtual environment must be an unlinked directory.'
    }
}
if (-not (Test-Path -LiteralPath $py -PathType Leaf)) {
    & $PythonExecutable -m venv $venv
    if ($LASTEXITCODE) { throw 'Virtual environment creation failed.' }
}
$target = if ($Development) { "${tool}[dev]" } else { $tool }
& $py -m pip install --disable-pip-version-check $target
if ($LASTEXITCODE) { throw 'Non-editable thermal package installation failed.' }
& $py -m pip check
if ($LASTEXITCODE) { throw 'Installed dependencies are inconsistent.' }

$imageId = $null
if (-not $SkipImage) {
    # Match the catalog deployer: send only the tool directory to the builder.
    & $selected build --platform linux/amd64 --tag $selectedImage --file (Join-Path $tool 'Dockerfile') $tool
    if ($LASTEXITCODE) { throw 'Thermal worker image build failed.' }
    $imageId = (& $selected image inspect $selectedImage --format '{{.Id}}' | Out-String).Trim()
    if ($LASTEXITCODE -or -not $imageId) { throw 'Built image identity could not be inspected.' }
}
$cli = Join-Path $venv 'Scripts/discovery-thermal.exe'
$oldLocation = Get-Location
try {
    Set-Location -LiteralPath $InstallRoot
    & $cli schema bundle | Out-Null
    if ($LASTEXITCODE) { throw 'Installed thermal CLI failed schema parsing outside the checkout.' }
} finally { Set-Location -LiteralPath $oldLocation.Path }

# Preserve all existing policy/concurrency keys. Only explicit selections or
# initial defaults affect the thermal image/runtime; sibling configuration is untouched.
$cfg['image'] = $selectedImage
$cfg['runtime'] = $selected
if (-not $cfg.ContainsKey('allow_unenforced_limits')) { $cfg['allow_unenforced_limits'] = $false }
New-Item -ItemType Directory -Force -Path $configParent | Out-Null
[IO.File]::WriteAllText($configPath, (($cfg | ConvertTo-Json -Depth 20) + "`n"), [Text.UTF8Encoding]::new($false))
$receipt = [ordered]@{
    version = '0.1.0'; distribution = 'discovery-physics-thermal'; cli = $cli
    image = $selectedImage; image_id = $imageId; runtime = $selected; config = $configPath
    editable = $false; image_built = -not [bool]$SkipImage; schema_smoke_test = $true
    child_container_limits_validated = $false; scientific_smoke_test = $false
    timestamp_utc = [DateTime]::UtcNow.ToString('o')
}
$receiptPath = Join-Path $InstallRoot ('runtime-install-' + [DateTime]::UtcNow.ToString('yyyyMMddTHHmmssfffffffZ') + '-' + [guid]::NewGuid().ToString('N') + '.json')
[IO.File]::WriteAllText($receiptPath, (($receipt | ConvertTo-Json -Depth 20) + "`n"), [Text.UTF8Encoding]::new($false))
Write-Host "Thermal CLI installed: $cli"
Write-Host "Private installation receipt: $receiptPath"
Write-Host 'Workspace integration is separate. No scientific execution or child-container qualification was performed.'
Write-Host 'Set DISCOVERY_THERMAL_HOME and DISCOVERY_THERMAL_CLI in the environment launching Discovery for a custom root.'
if ($SkipImage) { Write-Warning 'Image build skipped. Schema parsing does not establish a compatible or bounded worker.' }