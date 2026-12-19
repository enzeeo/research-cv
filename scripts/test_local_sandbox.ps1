[CmdletBinding()]
param(
    [ValidateSet('isolated', 'pressure', 'gpu')]
    [string]$Mode = 'isolated'
)

$ErrorActionPreference = 'Stop'
$image = 'research-cv:cu128-sm75'
$dockerContext = 'desktop-linux'
$engine = & docker --context $dockerContext info --format '{{.OSType}} {{.NCPU}} {{.MemTotal}} {{.CgroupVersion}}'
if ($LASTEXITCODE -ne 0 -or $engine -notmatch '^linux (\d+) (\d+) 2$') {
    throw 'This probe requires the local Docker Desktop Linux engine with cgroup v2.'
}
$engineCpus = [int]$Matches[1]
$engineMemory = [long]$Matches[2]
$cpuSlots = [int][math]::Min(9, [math]::Floor(0.8 * $engineCpus))
$memoryMiB = [int][math]::Min(13037, [math]::Floor(0.8 * $engineMemory / 1MB))
if ($cpuSlots -lt 1 -or $memoryMiB -lt 128 -or ($Mode -eq 'pressure' -and $cpuSlots -lt 2)) {
    throw 'The Docker engine does not have enough capacity for this probe.'
}

$cpuQuota = $cpuSlots
if ($Mode -eq 'pressure') {
    $cpuQuota = 1
    $memoryMiB = 128
}

$workspace = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../..')).Path
$runId = [DateTime]::UtcNow.ToString('yyyyMMddTHHmmssZ') + '-sandbox-' + $Mode + '-' + [guid]::NewGuid().ToString('N').Substring(0, 8)
$runPath = Join-Path $workspace "experiments/$runId"
$inputPath = Join-Path $runPath 'in'
$outputPath = Join-Path $runPath 'out'
New-Item -ItemType Directory -Path $inputPath, $outputPath | Out-Null
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'probe_local_sandbox.py') -Destination $inputPath
Set-Content -LiteralPath (Join-Path $inputPath 'fixture.txt') -Value 'synthetic-only'
Set-Content -LiteralPath (Join-Path $runPath 'unmounted.txt') -Value 'synthetic file outside worker mounts'
$logPath = Join-Path $runPath 'run.log'
$memoryLimit = "$($memoryMiB)m"

$dockerArgs = @(
    '--context', $dockerContext, 'run', '--rm', '--pull=never', '--platform', 'linux/amd64',
    '--name', $runId, '--network', 'none', '--read-only', '--user', '10001:10001',
    '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges', '--pids-limit', '128',
    '--cpus', "$cpuQuota", '--cpuset-cpus', "0-$($cpuSlots - 1)",
    '--memory', $memoryLimit, '--memory-swap', $memoryLimit,
    '--tmpfs', '/tmp:rw,nosuid,nodev,size=64m',
    '--env', 'PYTHONDONTWRITEBYTECODE=1', '--env', "OMP_NUM_THREADS=$cpuQuota",
    '--env', "OPENBLAS_NUM_THREADS=$cpuQuota", '--env', "MKL_NUM_THREADS=$cpuQuota",
    '--mount', "type=bind,source=$inputPath,target=/probe/in,readonly",
    '--mount', "type=bind,source=$outputPath,target=/probe/out"
)
if ($Mode -eq 'gpu') {
    $dockerArgs += @('--gpus', 'device=0')
}
$dockerArgs += @(
    $image, 'timeout', '--kill-after=5s', '60s', 'python', '/probe/in/probe_local_sandbox.py',
    $Mode, '--cpu-quota', "$cpuQuota", '--cpu-slots', "$cpuSlots", '--memory-mib', "$memoryMiB"
)

$imageId = & docker --context $dockerContext image inspect --format '{{.Id}}' $image
if ($LASTEXITCODE -ne 0) {
    throw "Required local image is missing: $image"
}
@("Image: $imageId", "Engine: $engine", "Command: docker $($dockerArgs -join ' ')") |
    Set-Content -LiteralPath $logPath
Write-Output "Smoke test artifacts: $runPath"
& docker @dockerArgs 2>&1 | Tee-Object -FilePath $logPath -Append
$probeStatus = $LASTEXITCODE
Add-Content -LiteralPath $logPath -Value "Exit status: $probeStatus"
if ($probeStatus -ne 0) {
    throw "Smoke probe failed with exit status $probeStatus. See $logPath."
}
if ((Get-Content -LiteralPath (Join-Path $outputPath 'receipt.txt') -Raw).Trim() -ne 'allowed staged read and output write') {
    throw 'Missing or invalid synthetic output receipt.'
}
