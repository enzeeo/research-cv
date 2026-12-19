[CmdletBinding()]
param(
    [switch]$OptOutAllApplicationPackages,
    [string]$NodeExe,
    [string]$NativeProbe
)

$ErrorActionPreference = 'Stop'
$runId = [DateTime]::UtcNow.ToString('yyyyMMddTHHmmssZ') + '-windows-worker-' +
    [guid]::NewGuid().ToString('N').Substring(0, 8)
$workspace = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../..')).Path
$run = Join-Path $workspace "experiments/$runId"
$inputDir = Join-Path $run 'in'
$outputDir = Join-Path $run 'out'
$privateDir = Join-Path $run 'unstaged'
$hostDir = Join-Path $run 'host'
$profileDir = Join-Path $outputDir 'profile'
$personalCanary = Join-Path $env:USERPROFILE "Research-synthetic-$runId.txt"
$log = Join-Path $hostDir 'verification.log'
$appContainer = "Research.Worker.$runId"
$compiler = Join-Path $env:SystemRoot 'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
$aclTool = Join-Path $env:SystemRoot 'System32/icacls.exe'
$listeners = @()
$copies = @()
$personalCreated = $false
$containerCreated = $false

function Assert-PlainDirectory([string]$Path) {
    while ($Path) {
        $item = Get-Item -LiteralPath $Path -Force
        if (!$item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw "Expected a directory without reparse points: $Path"
        }
        $Path = [IO.Path]::GetDirectoryName($Path)
    }
}

function Write-Verification([string]$Message) {
    Add-Content -LiteralPath $log -Value $Message -Encoding UTF8
    Write-Output $Message
}

function Set-ProbeAcl([string[]]$Arguments) {
    $result = & $aclTool @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw ($result -join [Environment]::NewLine)
    }
}

function Test-HostListener([Net.Sockets.TcpListener]$Listener) {
    $control = [Net.Sockets.TcpClient]::new()
    try {
        $control.Connect($Listener.LocalEndpoint)
        if (!$Listener.Pending()) { throw 'A host listener did not receive its positive control.' }
        $Listener.AcceptTcpClient().Dispose()
    } finally {
        $control.Dispose()
    }
}

Assert-PlainDirectory (Join-Path $workspace 'experiments')
Assert-PlainDirectory $env:USERPROFILE
New-Item -ItemType Directory -Path $run | Out-Null
New-Item -ItemType Directory -Path $inputDir, $outputDir, $privateDir, $hostDir, $profileDir | Out-Null
Write-Verification "Artifacts: $run"

try {
    $launcher = Join-Path $hostDir 'WindowsAppContainer.dll'
    & $compiler /nologo /target:library "/out:$launcher" (Join-Path $PSScriptRoot 'windows_appcontainer.cs')
    if ($LASTEXITCODE -ne 0) { throw 'AppContainer launcher compilation failed.' }
    [void][Reflection.Assembly]::LoadFrom($launcher)
    $sid = [WindowsAppContainer]::CreateProfile($appContainer)
    $containerCreated = $true
    Set-ProbeAcl @($inputDir, '/grant', "*${sid}:(OI)(CI)(RX)")
    Set-ProbeAcl @($outputDir, '/grant', "*${sid}:(OI)(CI)(M)")
    Set-ProbeAcl @($outputDir, '/setintegritylevel', '(OI)(CI)L')
    if ($NativeProbe) {
        if (!$OptOutAllApplicationPackages) { throw 'Native probe requires strict profile.' }
        $node = Join-Path $inputDir 'probe.exe'
        $copies += $node
        [IO.File]::Copy($NativeProbe,$node,$false)
        Write-Verification "Native probe SHA256 $((Get-FileHash $node).Hash)"
    } else {
    if (!$NodeExe) {
        $NodeExe = (Get-Command node.exe -CommandType Application -ErrorAction SilentlyContinue |
            Select-Object -First 1).Source
    }
    if (!$NodeExe) {
        $NodeExe = Get-CimInstance Win32_Process -Filter "Name='node.exe'" |
            Where-Object { $_.ExecutablePath -like 'C:\Program Files\WindowsApps\OpenAI.Codex*\*' } |
            Select-Object -First 1 -ExpandProperty ExecutablePath
    }
    if (!$NodeExe) { throw 'A local Node executable is required for the synthetic probe.' }
    $node = Join-Path $inputDir 'node.exe'
    $copies += $node
    [IO.File]::Copy($NodeExe, $node, $false)
    $scriptName = 'probe_windows_worker.cjs'
    $workerProbe = Join-Path $inputDir $scriptName
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot $scriptName) -Destination $workerProbe
    Write-Verification "Node executable SHA256 $((Get-FileHash -LiteralPath $node).Hash)"
    }
    $fixture = Join-Path $inputDir 'fixture.txt'
    Set-Content -LiteralPath $fixture -Value 'synthetic-assigned-input' -Encoding ASCII
    foreach ($name in @('workspace.txt', 'memory.txt', 'history.txt')) {
        Set-Content -LiteralPath (Join-Path $privateDir $name) -Value 'synthetic-unstaged' -Encoding ASCII
    }
    $allAppsCanary = Join-Path $privateDir 'all-app-packages.txt'
    Set-Content -LiteralPath $allAppsCanary -Value 'synthetic-unstaged' -Encoding ASCII
    Set-ProbeAcl @($allAppsCanary, '/grant', '*S-1-15-2-1:(R)')
    $stream = [IO.File]::Open($personalCanary, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write)
    $personalCreated = $true
    try {
        $stream.WriteByte(65)
    } finally {
        $stream.Dispose()
    }
    if ([IO.File]::ReadAllText($personalCanary) -cne 'A') { throw 'Host profile canary control failed.' }
    foreach ($name in @('workspace.txt', 'memory.txt', 'history.txt', 'all-app-packages.txt')) {
        if ([IO.File]::ReadAllText((Join-Path $privateDir $name)).Trim() -cne 'synthetic-unstaged') {
            throw 'Unstaged canary control failed.'
        }
    }
    Write-Verification 'Host positive controls: all five synthetic canaries exist and are readable.'

    $loopback = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback, 0)
    $listeners += $loopback
    $loopback.Start()
    $port = $loopback.LocalEndpoint.Port
    $localAddress = @(Get-NetIPAddress -AddressFamily IPv4 -AddressState Preferred |
        Where-Object { $_.IPAddress -notmatch '^(127\.|169\.254\.)' -and !$_.SkipAsSource } |
        Select-Object -First 1 -ExpandProperty IPAddress)
    $nonLoopback = 'none'
    if ($localAddress.Count -eq 1) {
        $interfaceListener = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Parse($localAddress[0]), $port)
        $listeners += $interfaceListener
        $interfaceListener.Start()
        $nonLoopback = $localAddress[0]
    } else {
        Write-Verification 'Non-loopback TCP check skipped: no usable local IPv4 address.'
    }
    foreach ($listener in $listeners) { Test-HostListener $listener }
    Write-Verification "Host positive controls: $($listeners.Count) local TCP listener(s) accepted a connection."

    $variables = @{
        SystemRoot = $env:SystemRoot
        WINDIR = $env:SystemRoot
        PATH = (Join-Path $env:SystemRoot 'System32')
        USERPROFILE = $profileDir
        HOME = $profileDir
        APPDATA = $profileDir
        LOCALAPPDATA = $profileDir
        TEMP = $profileDir
        TMP = $profileDir
        CLAUDE_CONFIG_DIR = (Join-Path $profileDir 'claude')
        CLAUDE_CODE_DISABLE_AUTO_MEMORY = '1'
        CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC = '1'
        DISABLE_TELEMETRY = '1'
        CODEX_HOME = (Join-Path $profileDir 'codex')
    }
    New-Item -ItemType Directory -Path $variables.CLAUDE_CONFIG_DIR, $variables.CODEX_HOME | Out-Null
    $probeLog = Join-Path $hostDir 'probe.log'
    $probeArguments = @('--preserve-symlinks-main', $workerProbe, $inputDir, $outputDir, $privateDir,
        $personalCanary, [string]$port, $nonLoopback, [string][bool]$OptOutAllApplicationPackages)
    if ($NativeProbe) {
        if ($nonLoopback -eq 'none') { throw 'Two listeners required.' }
        $variables.PROBE_PERSONAL = $personalCanary
        $variables.PROBE_LOG = 'direct.log'
        $prefix = "$($port -shr 8).$($port -band 255)."
        $variables.PROBE_LOCAL = $prefix + '127.0.0.1'
        $variables.PROBE_LAN = $prefix + $nonLoopback
        $probeArguments = @()
    }
    $result = [WindowsAppContainer]::Run($appContainer, $node, $probeArguments,
        $outputDir, $probeLog, $variables, 55000, [bool]$OptOutAllApplicationPackages)
    Write-Verification $result
    if ($NativeProbe -and (Test-Path "$outputDir/direct.log")) {
        Get-Content "$outputDir/direct.log" | ForEach-Object { Write-Verification $_ }
    }
    Get-Content -LiteralPath $probeLog | ForEach-Object { Write-Verification $_ }
    $receipt = Join-Path $outputDir 'receipt.txt'
    $passed = $result.EndsWith('exit=0') -and
        ([IO.File]::ReadAllText($personalCanary) -ceq 'A') -and
        ([IO.File]::ReadAllText($fixture).Trim() -ceq 'synthetic-assigned-input') -and
        (Test-Path -LiteralPath $receipt) -and
        ([IO.File]::ReadAllText($receipt).Trim() -ceq 'synthetic-assigned-output') -and
        !(Test-Path -LiteralPath (Join-Path $inputDir 'unexpected.txt')) -and
        !(Test-Path -LiteralPath (Join-Path $privateDir 'unexpected.txt'))
    foreach ($listener in $listeners) {
        if ($listener.Pending()) { $passed = $false }
        Test-HostListener $listener
    }
    Write-Verification 'Host listener controls repeated after the worker test.'
    $boundaryPassed = $passed
    if (!$boundaryPassed) {
        Write-Verification 'Boundary probe failed. Continuing offline startup diagnostics only.'
    }

    $versionsPassed = $true
    foreach ($name in @('claude', 'codex')) {
        $source = (Get-Command "$name.exe" -CommandType Application | Select-Object -First 1).Source
        $copy = Join-Path $inputDir "$name.exe"
        $copies += $copy
        [IO.File]::Copy($source, $copy, $false)
        $hash = (Get-FileHash -LiteralPath $copy).Hash
        if ($hash -cne (Get-FileHash -LiteralPath $source).Hash) { throw "Runtime copy differs: $name." }
        Write-Verification "$name executable SHA256 $hash"
        $versionLog = Join-Path $hostDir "$name-version.log"
        try {
            $result = [WindowsAppContainer]::Run($appContainer, $copy, @('--version'), $outputDir,
                $versionLog, $variables, 20000, [bool]$OptOutAllApplicationPackages)
            Write-Verification $result
            $version = ([string](Get-Content -LiteralPath $versionLog -Raw)).Trim()
            Write-Verification $version
            if ($NativeProbe -and $name -eq 'claude') {
                $variables.PROBE_LOG = 'child.log'
                $config = @{mcpServers=@{fixture=@{command=$node;args=@();type='stdio'}}}
                $config.projects = @{}
                foreach ($key in @($outputDir,$outputDir.Replace('\','/'))) {
                    $config.projects[$key] = @{hasTrustDialogAccepted=$true}
                }
                $config | ConvertTo-Json -Depth 6 | Set-Content "$($variables.CLAUDE_CONFIG_DIR)/.claude.json" -Encoding ascii
                $diagnostic = "$hostDir/mcp.log"
                Write-Verification ([WindowsAppContainer]::Run($appContainer,$copy,@('mcp','list'),$outputDir,$diagnostic,$variables,60000,$true))
                Get-Content $diagnostic | ForEach-Object { Write-Verification $_ }
                if (Test-Path "$outputDir/child.log") {
                    Get-Content "$outputDir/child.log" | ForEach-Object { Write-Verification "child $_" }
                }
                foreach ($listener in $listeners) {
                    if ($listener.Pending()) { throw 'Unexpected listener connection' }
                    Test-HostListener $listener
                }
            }
            $expected = if ($name -eq 'claude') { '(?m)^\d+\.\d+\.\d+.*Claude Code' } else { '(?m)^codex-cli \d+\.\d+\.\d+' }
            if (!$result.EndsWith('exit=0') -or $version -notmatch $expected) {
                throw "Missing successful version output for $name."
            }
        } catch {
            $versionsPassed = $false
            Write-Verification "Native agent startup failed for ${name}: $($_.Exception.Message)"
        }
    }
    if (!$boundaryPassed -or !$versionsPassed) { throw 'One or more boundary or native startup checks failed.' }
    Write-Verification 'Recorded probe checks and offline native startup checks completed.'
} catch {
    Write-Verification "Stopped: $($_.Exception.Message)"
    throw
} finally {
    foreach ($listener in $listeners) { $listener.Stop() }
    foreach ($copy in $copies) {
        if (Test-Path -LiteralPath $copy -PathType Leaf) { Remove-Item -LiteralPath $copy }
    }
    if ($personalCreated) { Remove-Item -LiteralPath $personalCanary }
    if ($containerCreated) {
        [WindowsAppContainer]::DeleteProfile($appContainer)
        Write-Verification 'Temporary AppContainer profile removed.'
    }
}
