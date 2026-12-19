[CmdletBinding()]
param(
    [Parameter(Mandatory)]
    [ValidateSet('Probe', 'Launch', 'Run', 'Collect')]
    [string]$Action,
    [string]$Space,
    [ValidatePattern('^\d{8}t\d{6}z-herdr-[0-9a-f]{8}$')]
    [string]$Assignment
)

$ErrorActionPreference = 'Stop'
$programs = Join-Path $env:LOCALAPPDATA 'Programs'
$app = Join-Path $programs 'herdr-app/herdr-app.exe'
$core = Join-Path $programs 'herdr-core/hc.exe'
$docker = Join-Path $programs 'DockerDesktop/resources/bin/docker.exe'
$context = 'desktop-linux'
$image = 'sha256:d705a3ec0a5810b5514bbd59dc93b8ebae250fcaf85237ccbbcc44b38a339f91'
$experiments = (Get-Item -LiteralPath (Join-Path $PSScriptRoot '../../experiments')).FullName
$inputFiles = @('assignment.json', 'fixture.txt', 'probe_local_sandbox.py', 'synthetic_handoff.py')
$utf8 = [Text.UTF8Encoding]::new($false, $true)
$utcFormat = "yyyy-MM-dd'T'HH:mm:ss'Z'"

function Assert-PlainPath([string]$Path) {
    $current = [IO.Path]::GetFullPath($Path)
    while ($current) {
        $item = Get-Item -LiteralPath $current -Force
        if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) {
            throw "Reparse point is outside the launcher boundary: $current"
        }
        $current = [IO.Path]::GetDirectoryName($current)
    }
}

function Write-NewFile([string]$Path, [string]$Text) {
    $stream = [IO.File]::Open($Path, [IO.FileMode]::CreateNew)
    try {
        $bytes = $utf8.GetBytes($Text)
        $stream.Write($bytes, 0, $bytes.Length)
    } finally {
        $stream.Dispose()
    }
}

function Invoke-Tab([string]$Arguments) {
    # Pass one JSON argument with Windows argv quoting, without invoking a shell.
    $quoted = $Arguments -replace '(\\*)"', '$1$1\"'
    $info = [Diagnostics.ProcessStartInfo]::new($app, ('do tab.new "' + $quoted + '"'))
    $info.UseShellExecute = $false
    $process = [Diagnostics.Process]::Start($info)
    try {
        if (!$process.WaitForExit(15000) -or $process.ExitCode -ne 0) {
            throw 'Herdr did not confirm tab creation. Check the window before starting another assignment.'
        }
    } finally {
        $process.Dispose()
    }
}

function Invoke-HerdrRead([string]$Command) {
    $info = [Diagnostics.ProcessStartInfo]::new($app, $Command)
    $info.UseShellExecute = $false
    $info.RedirectStandardOutput = $true
    $info.RedirectStandardError = $true
    $process = [Diagnostics.Process]::Start($info)
    try {
        $stdout = $process.StandardOutput.ReadToEndAsync()
        $stderr = $process.StandardError.ReadToEndAsync()
        if (!$process.WaitForExit(15000)) {
            $process.Kill()
            throw "Herdr $Command timed out."
        }
        if ($process.ExitCode -ne 0) {
            throw "Herdr $Command failed: $($stderr.GetAwaiter().GetResult())"
        }
        return $stdout.GetAwaiter().GetResult()
    } finally {
        $process.Dispose()
    }
}

function Get-SandboxProfile {
    $endpoint = & $docker --context $context context inspect $context --format '{{.Endpoints.docker.Host}}'
    if ($LASTEXITCODE -ne 0 -or $endpoint -cne 'npipe:////./pipe/dockerDesktopLinuxEngine') {
        throw 'Expected the local Windows Docker Desktop Linux endpoint.'
    }
    $engine = & $docker --context $context info --format '{{.OSType}} {{.NCPU}} {{.MemTotal}} {{.CgroupVersion}}'
    if ($LASTEXITCODE -ne 0 -or $engine -notmatch '^linux (\d+) (\d+) 2$') {
        throw 'The launcher requires Docker Desktop Linux with cgroup v2.'
    }
    $cpus = [int][math]::Min(9, [math]::Floor(0.8 * [int]$Matches[1]))
    $memoryMiB = [int][math]::Min(13037, [math]::Floor(0.8 * [long]$Matches[2] / 1MB))
    $imageId = & $docker --context $context image inspect --format '{{.Id}}' $image
    if ($LASTEXITCODE -ne 0 -or $imageId -cne $image -or $cpus -lt 1 -or $memoryMiB -lt 128) {
        throw 'The pinned smoke image or required engine capacity is unavailable.'
    }
    return @{ engine = $engine; cpus = $cpus; memory_mib = $memoryMiB }
}

function Read-Utc($Value) {
    if ($Value -is [DateTime] -or $Value -is [DateTimeOffset]) {
        return ([DateTimeOffset]$Value).ToUniversalTime()
    }
    [DateTimeOffset]::ParseExact([string]$Value, $utcFormat, [Globalization.CultureInfo]::InvariantCulture,
        [Globalization.DateTimeStyles]::AssumeUniversal)
}

if ($Action -eq 'Probe') {
    (Get-Item -LiteralPath $app).VersionInfo.ProductVersion
    & $core --version
    if ($LASTEXITCODE -ne 0) { throw 'Herdr Core version command failed.' }
    Invoke-HerdrRead 'status'
    Get-SandboxProfile | ConvertTo-Json -Compress
    return
}

Assert-PlainPath $experiments
if ($experiments -match '[,"]') { throw 'Unsupported Docker bind-mount path.' }
if ($Action -eq 'Launch') {
    if (!$Space -or $Assignment) { throw 'Launch requires the local Windows Herdr space ID and creates its own assignment ID.' }
    Invoke-HerdrRead 'status'
    $profile = Get-SandboxProfile
    $Assignment = [DateTime]::UtcNow.ToString("yyyyMMdd't'HHmmss'z'") + '-herdr-' +
        [guid]::NewGuid().ToString('N').Substring(0, 8)
} elseif (!$Assignment -or $Space) {
    throw 'Run and Collect require the existing assignment ID.'
}

$runPath = Join-Path $experiments $Assignment
$staged = Join-Path $runPath 'in'
$returned = Join-Path $runPath 'out'
$assignmentFile = Join-Path $staged 'assignment.json'
$hashFile = Join-Path $runPath 'inputs.json'
$recordFile = Join-Path $returned 'handoff.md'
$receiptFile = Join-Path $returned 'receipt.txt'
$exitFile = Join-Path $runPath 'exit.json'
$recordId = $Assignment + '-return'

if ($Action -eq 'Launch') {
    New-Item -ItemType Directory -Path $runPath | Out-Null
    New-Item -ItemType Directory -Path $staged, $returned | Out-Null
    $title = "Research synthetic $Assignment"
    $assignmentData = @{
        work_id = 'phase1-herdr-synthetic'
        assignment_id = $Assignment
        role = 'synthetic-worker'
        title = $title
        goal = 'Verify staged access, denied unrelated files and networking, and resource limits.'
        input = '/probe/in/fixture.txt'
        writable = '/probe/out'
        expected_record = '/probe/out/handoff.md'
        deadline_utc = [DateTime]::UtcNow.AddMinutes(3).ToString($utcFormat)
        next_owner = 'coordinator'
        limits = $profile
    }
    Write-NewFile $assignmentFile ($assignmentData | ConvertTo-Json -Depth 4)
    Write-NewFile (Join-Path $staged 'fixture.txt') 'synthetic-only'
    Write-NewFile (Join-Path $runPath 'unmounted.txt') 'synthetic file outside both mounts'
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'probe_local_sandbox.py'), (Join-Path $PSScriptRoot 'synthetic_handoff.py') -Destination $staged
    $hashes = @{}
    foreach ($name in $inputFiles) {
        $hashes[$name] = (Get-FileHash -LiteralPath (Join-Path $staged $name)).Hash
    }
    Write-NewFile $hashFile ($hashes | ConvertTo-Json)
    $tab = @{
        name = $title
        space = $Space
        folder = $runPath
        # This child uses a local unsigned script. Keep the override process-only.
        argv = @("$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe",
            '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'RemoteSigned',
            '-File', $PSCommandPath, '-Action', 'Run', '-Assignment', $Assignment)
    }
    Write-Output "Assignment: $Assignment"
    Invoke-Tab ($tab | ConvertTo-Json -Depth 4 -Compress)
    return
}

foreach ($path in @($runPath, $staged, $returned, $hashFile)) { Assert-PlainPath $path }
$hashes = Get-Content -LiteralPath $hashFile -Raw | ConvertFrom-Json
if (@(Get-ChildItem -LiteralPath $staged -Force).Count -ne $inputFiles.Count) { throw 'Unexpected staged inputs.' }
foreach ($name in $inputFiles) {
    $path = Join-Path $staged $name
    Assert-PlainPath $path
    if ((Get-FileHash -LiteralPath $path).Hash -cne $hashes.$name) {
        throw "Staged input changed: $name"
    }
}
$data = Get-Content -LiteralPath $assignmentFile -Raw | ConvertFrom-Json
if ($data.assignment_id -cne $Assignment) { throw 'Assignment ID mismatch.' }
$deadline = Read-Utc $data.deadline_utc

if ($Action -eq 'Run') {
    if ([DateTimeOffset]::UtcNow.AddSeconds(65) -ge $deadline) { throw 'Assignment window is too short or has expired.' }
    if (Get-ChildItem -LiteralPath $returned -Force) { throw 'The output directory is not empty.' }
    $profile = Get-SandboxProfile
    if ($profile.cpus -ne $data.limits.cpus -or $profile.memory_mib -ne $data.limits.memory_mib) {
        throw 'Available resources changed after assignment.'
    }
    Write-NewFile (Join-Path $runPath 'started.txt') ([DateTime]::UtcNow.ToString($utcFormat))
    $cpus = $profile.cpus
    $memoryMiB = $profile.memory_mib
    $dockerArgs = @('--context', $context, 'run', '--rm', '--pull=never', '--platform', 'linux/amd64',
        '--name', $Assignment, '--network', 'none', '--read-only', '--user', '10001:10001',
        '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges', '--pids-limit', '128',
        '--cpus', "$cpus", '--cpuset-cpus', "0-$($cpus - 1)", '--memory', "$($memoryMiB)m", '--memory-swap', "$($memoryMiB)m",
        '--tmpfs', '/tmp:rw,nosuid,nodev,size=64m',
        '--env', 'PYTHONDONTWRITEBYTECODE=1', '--env', "OMP_NUM_THREADS=$cpus",
        '--env', "OPENBLAS_NUM_THREADS=$cpus", '--env', "MKL_NUM_THREADS=$cpus",
        '--mount', "type=bind,source=$staged,target=/probe/in,readonly",
        '--mount', "type=bind,source=$returned,target=/probe/out",
        '--entrypoint', '/usr/bin/timeout', $image,
        '--kill-after=5s', '60s', 'python', '/probe/in/synthetic_handoff.py',
        '--cpu-slots', "$cpus", '--memory-mib', "$memoryMiB")
    $log = Join-Path $runPath 'run.log'
    Write-NewFile $log ("Docker arguments: " + ($dockerArgs | ConvertTo-Json -Compress) + [Environment]::NewLine)
    $workerLock = [Threading.Mutex]::new($false, 'Local\ResearchHerdrSynthetic')
    $ownsLock = $false
    try {
        $ownsLock = $workerLock.WaitOne(0)
        if (!$ownsLock) { throw 'A synthetic worker is already running.' }
        $ErrorActionPreference = 'Continue'
        & $docker @dockerArgs 2>&1 | ForEach-Object {
            [IO.File]::AppendAllText($log, ([string]$_ + [Environment]::NewLine), $utf8)
            Write-Output $_
        }
        $rc = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = 'Stop'
        if ($ownsLock) { $workerLock.ReleaseMutex() }
        $workerLock.Dispose()
    }
    $outcome = @{ exit_code = $rc; finished_utc = [DateTime]::UtcNow.ToString($utcFormat) }
    Write-NewFile $exitFile ($outcome | ConvertTo-Json)
    if ($rc -ne 0) { throw "The worker container exited with status $rc." }
    return
}

$startedFile = Join-Path $runPath 'started.txt'
foreach ($path in @($startedFile, $exitFile, $recordFile, $receiptFile)) { Assert-PlainPath $path }
$started = Read-Utc ([IO.File]::ReadAllText($startedFile, $utf8))
$outcome = Get-Content -LiteralPath $exitFile -Raw | ConvertFrom-Json
$finished = Read-Utc $outcome.finished_utc
if ($outcome.exit_code -cne 0 -or $finished -ge $deadline) { throw 'Worker failed or finished after its deadline.' }
if (@(Get-ChildItem -LiteralPath $returned -Force).Count -ne 2 -or
    (Get-Item -LiteralPath $recordFile).Length -gt 4096 -or
    (Get-Item -LiteralPath $receiptFile).Length -gt 128) { throw 'Unexpected return artifacts.' }
if ([IO.File]::ReadAllText($receiptFile, $utf8).Trim() -cne 'allowed staged read and output write') {
    throw 'Invalid sandbox receipt.'
}
$record = [IO.File]::ReadAllText($recordFile, $utf8)
$lines = $record -split '\r?\n'
if ($lines.Count -lt 13) { throw 'Incomplete handoff metadata.' }
$workerUtc = Read-Utc ($lines[4] -creplace '^utc: ', '')
if ($workerUtc -lt $started -or $workerUtc -gt $finished) { throw 'Record time is outside the run.' }
$fields = @(
    '---', "id: $recordId", 'work_id: phase1-herdr-synthetic',
    "assignment_id: $Assignment", ('utc: ' + $workerUtc.UtcDateTime.ToString($utcFormat)),
    'author: script/synthetic-handoff', 'effort: null', 'role: synthetic-worker',
    'kind: verification', 'status: complete', 'decision: null', 'next_owner: coordinator', '---'
)
if (($lines[0..12] -join '|') -cne ($fields -join '|')) { throw 'Unexpected handoff metadata.' }
$links = @([regex]::Matches($record, '\[[^\]]+\]\(([^)]+)\)') | ForEach-Object { $_.Groups[1].Value })
if (($links -join '|') -cne '../in/assignment.json|../in/fixture.txt|receipt.txt' -or
    $record -notmatch '(?s)## Inputs.+## Observations.+## Outputs.+## Next action') {
    throw 'Unexpected handoff links or sections.'
}
$tabListing = Invoke-HerdrRead 'ls'
if ($tabListing -cnotmatch ([regex]::Escape([string]$data.title))) {
    throw 'The assignment tab is missing from the Herdr window listing.'
}
$accepted = @{
    work_id = 'phase1-herdr-synthetic'
    assignment_id = $Assignment
    record_id = $recordId
    sha256 = (Get-FileHash -LiteralPath $recordFile).Hash
    accepted_utc = [DateTime]::UtcNow.ToString($utcFormat)
    herdr_tab = $data.title
    next_owner = 'coordinator'
}
Write-NewFile (Join-Path $runPath 'accepted.json') ($accepted | ConvertTo-Json)
Write-Output "Validated $recordFile and found its named tab in Herdr."
