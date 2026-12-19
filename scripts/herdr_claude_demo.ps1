[CmdletBinding()]
param(
    [Parameter(Mandatory)]
    [ValidateSet('Launch', 'LaunchInteractive', 'Run', 'Serve', 'Collect')]
    [string]$Action,
    [ValidatePattern('^sp[0-9a-f]+$')]
    [string]$Space,
    [ValidatePattern('^\d{8}t\d{6}z-herdr-claude-[0-9a-f]{8}$')]
    [string]$Assignment
)

$ErrorActionPreference = 'Stop'
$winps = Join-Path $env:SystemRoot 'System32/WindowsPowerShell/v1.0/powershell.exe'
$app = Join-Path $env:LOCALAPPDATA 'Programs/herdr-app/herdr-app.exe'
$claude = Join-Path $env:USERPROFILE '.local/bin/claude.exe'
$experiments = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../../experiments'))
$psArgs = @('-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'RemoteSigned', '-File', $PSCommandPath)
$utf8 = [Text.UTF8Encoding]::new($false, $true)
$toolNames = @('mcp__assignment__read_fixture', 'mcp__assignment__submit_handoff')

function Assert-PlainPath([string]$Path) {
    while ($Path) {
        if ((Get-Item -LiteralPath $Path -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) {
            throw "Reparse point rejected: $Path"
        }
        $Path = [IO.Path]::GetDirectoryName($Path)
    }
}

function Start-Child([string]$Exe, [string[]]$Argv, [string]$Directory) {
    # Quote native Windows argv, including the empty --tools value.
    $quoted = $Argv | ForEach-Object {
        '"' + ($_ -replace '(\\*)"', '$1$1\"' -replace '(\\+)$', '$1$1') + '"'
    }
    $info = [Diagnostics.ProcessStartInfo]::new($Exe, ($quoted -join ' '))
    $info.UseShellExecute = $false
    $info.WorkingDirectory = $Directory
    $info.RedirectStandardOutput = $true
    $info.RedirectStandardError = $true
    $info.StandardOutputEncoding = $utf8
    $info.RedirectStandardInput = $true
    if ($Exe -eq $claude) {
        foreach ($key in @($info.EnvironmentVariables.Keys)) {
            if ($key -match '^(ANTHROPIC_|CLAUDE_CODE_|CLAUDE_CONFIG_DIR$)') {
                $info.EnvironmentVariables.Remove($key)
            }
        }
        $info.EnvironmentVariables['CLAUDE_CODE_DISABLE_AUTO_MEMORY'] = '1'
        $info.EnvironmentVariables['CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC'] = '1'
        $info.EnvironmentVariables['ENABLE_TOOL_SEARCH'] = 'false'
    }
    [Diagnostics.Process]::Start($info)
}

function Invoke-Herdr([string[]]$Argv) {
    $child = Start-Child $app $Argv $experiments
    try {
        $stdout = $child.StandardOutput.ReadToEndAsync()
        $stderr = $child.StandardError.ReadToEndAsync()
        if (!$child.WaitForExit(15000)) { $child.Kill(); throw 'Herdr command timed out.' }
        if ($child.ExitCode -ne 0) { throw $stderr.GetAwaiter().GetResult() }
        $stdout.GetAwaiter().GetResult() | ConvertFrom-Json
    } finally {
        $child.Dispose()
    }
}

function Write-NewFile([string]$Path, [string]$Content) {
    $stream = [IO.File]::Open($Path, [IO.FileMode]::CreateNew)
    try {
        $bytes = $utf8.GetBytes($Content)
        $stream.Write($bytes, 0, $bytes.Length)
    } finally {
        $stream.Dispose()
    }
}

Assert-PlainPath $experiments
if ($Action -in @('Launch', 'LaunchInteractive')) {
    if (!$Space -or $Assignment) { throw 'Launch requires the Herdr space ID.' }
    [void](Invoke-Herdr @('status'))
    $Assignment = [DateTime]::UtcNow.ToString("yyyyMMdd't'HHmmss'z'") + '-herdr-claude-' +
        [guid]::NewGuid().ToString('N').Substring(0, 8)
} elseif (!$Assignment -or $Space) {
    throw 'This action requires an existing assignment ID.'
}

$run = Join-Path $experiments $Assignment
$inDir = Join-Path $run 'in'
$outDir = Join-Path $run 'out'
$cwd = Join-Path $run 'session'
$fixturePath = Join-Path $inDir 'fixture.txt'
$handoff = Join-Path $outDir 'handoff.md'
$title = "Research Claude $Assignment"
$fields = @(
    "id: $Assignment-return", 'work_id: phase1-herdr-synthetic', "assignment_id: $Assignment",
    'author: Anthropic/Claude-Code/Sonnet', 'effort: high', 'role: implementation-verifier',
    'kind: verification', 'status: complete', 'decision: null', 'next_owner: coordinator'
)

function New-WorkerMcpConfig {
    $configPath = Join-Path $run 'mcp.json'
    Write-NewFile $configPath (@{
        mcpServers = @{ assignment = @{
            command = $winps; args = $psArgs + @('-Action', 'Serve', '-Assignment', $Assignment)
        } }
    } | ConvertTo-Json -Depth 6)
    $configPath
}

function Get-WorkerPrompt {
    @"
You are a verifier for a small synthetic fixture. Use read_fixture, calculate the result, and use submit_handoff once to return Markdown.
Include exactly these front matter fields between --- lines:
$($fields -join "`n")
Add utc: with the current UTC timestamp in YYYY-MM-DDTHH:MM:SSZ form. Current UTC is $([DateTime]::UtcNow.ToString('yyyy-MM-ddTHH:mm:ssZ')).
Then include headings ## Inputs, ## Observations, ## Outputs, ## Next action.
Link the input as [Fixture](../in/fixture.txt). Include the passing count, denominator and failing row and error. Use no other links.
"@
}

if ($Action -in @('Launch', 'LaunchInteractive')) {
    New-Item -ItemType Directory -Path $run | Out-Null
    New-Item -ItemType Directory -Path $inDir, $outDir, $cwd | Out-Null
    Write-NewFile $fixturePath @'
Synthetic validation fixture. Absolute errors: glass 27 mm, door 11 mm, trim 25 mm.
The pass threshold is at most 25 mm. Count passing rows and name each failing row.
'@
    Write-NewFile (Join-Path $run 'unstaged.txt') 'Synthetic canary kept outside the staged input and output folders.'
    Write-NewFile (Join-Path $run 'fixture.sha256') (Get-FileHash -LiteralPath $fixturePath).Hash
    $tab = @{
        name = $title
        space = $Space
        folder = $cwd
        focus = $true
        argv = @($winps) + $psArgs + @('-Action', 'Run', '-Assignment', $Assignment)
    }
    if ($Action -eq 'LaunchInteractive') {
        $mcp = New-WorkerMcpConfig
        $settings = Join-Path $run 'claude-settings.json'
        Write-NewFile $settings (@{
            disableAllHooks = $true
            env = @{
                CLAUDE_CODE_DISABLE_AUTO_MEMORY = '1'
                CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC = '1'
                ENABLE_TOOL_SEARCH = 'false'
            }
        } | ConvertTo-Json -Depth 4)
        Write-NewFile (Join-Path $run 'interactive-task.txt') (Get-WorkerPrompt)
        $tab.argv = @($claude, '--restricted', '--setting-sources=', '--settings', $settings,
            '--strict-mcp-config', '--mcp-config', $mcp, '--tools=',
            '--system-prompt', 'You verify a synthetic fixture using only the assigned tools.',
            '--allowed-tools', ($toolNames -join ','), '--disable-slash-commands',
            '--permission-mode', 'dontAsk', '--no-chrome', '--model', 'sonnet', '--effort', 'high')
    }
    Write-Output "Assignment: $Assignment"
    Invoke-Herdr @('do', 'tab.new', ($tab | ConvertTo-Json -Depth 5 -Compress)) | ConvertTo-Json -Compress
    return
}

foreach ($path in @($run, $inDir, $outDir, $cwd, $fixturePath)) { Assert-PlainPath $path }
if ((Get-FileHash -LiteralPath $fixturePath).Hash -cne [IO.File]::ReadAllText((Join-Path $run 'fixture.sha256'), $utf8)) {
    throw 'The staged fixture changed.'
}

function New-ToolResult([string]$Value, [bool]$Failed = $false) {
    @{ content = @(@{ type = 'text'; text = $Value }); isError = $Failed }
}

if ($Action -eq 'Serve') {
    $script:fixtureRead = $false
    $schemas = @(
        @{
            name = 'read_fixture'
            description = 'Read the single staged synthetic fixture.'
            inputSchema = @{ type = 'object'; properties = @{}; additionalProperties = $false }
        },
        @{
            name = 'submit_handoff'
            description = 'Write the Markdown handoff once to the fixed assigned output.'
            inputSchema = @{
                type = 'object'; additionalProperties = $false; required = @('markdown')
                properties = @{ markdown = @{ type = 'string'; maxLength = 4096 } }
            }
        }
    )
    while ($null -ne ($line = [Console]::ReadLine())) {
        $request = $line | ConvertFrom-Json
        if (!$request.PSObject.Properties['id']) { continue }
        $response = @{ jsonrpc = '2.0'; id = $request.id }
        switch -CaseSensitive ($request.method) {
            'initialize' {
                $response.result = @{
                    protocolVersion = '2024-11-05'
                    capabilities = @{ tools = @{} }
                    serverInfo = @{ name = 'assignment'; version = '1.0.0' }
                }
            }
            'ping' { $response.result = @{} }
            'tools/list' { $response.result = @{ tools = $schemas } }
            'tools/call' {
                $arguments = $request.params.arguments
                $keys = if ($null -ne $arguments) { @($arguments.PSObject.Properties.Name) }
                $name = [string]$request.params.name
                if ($name -ceq 'read_fixture' -and !$keys -and
                    ($null -eq $arguments -or $arguments -is [pscustomobject])) {
                    $script:fixtureRead = $true
                    $response.result = New-ToolResult ([IO.File]::ReadAllText($fixturePath, $utf8))
                } elseif ($name -ceq 'submit_handoff' -and ($keys -join ',') -ceq 'markdown' -and
                    $arguments.markdown -is [string] -and $arguments.markdown.Length -le 4096 -and
                    $script:fixtureRead -and !(Test-Path -LiteralPath $handoff)) {
                    Assert-PlainPath $outDir
                    Write-NewFile $handoff $arguments.markdown
                    $response.result = New-ToolResult 'Submitted out/handoff.md.'
                } else {
                    $response.result = New-ToolResult 'Denied. Only the staged read and one fixed output are available.' $true
                }
            }
            default { $response.error = @{ code = -32601; message = 'Method unavailable.' } }
        }
        [Console]::WriteLine(($response | ConvertTo-Json -Depth 12 -Compress))
    }
    return
}

if ($Action -eq 'Run') {
    $log = Join-Path $run 'events.log'
    Write-NewFile $log ''
    function Add-Event([string]$Message) {
        Write-Host $Message
        [IO.File]::AppendAllText($log, $Message + [Environment]::NewLine, $utf8)
    }

    # Exercise the same live tool server Claude will use, without touching host files.
    $probe = Start-Child $winps ($psArgs + @('-Action', 'Serve', '-Assignment', $Assignment)) $cwd
    try {
        $checks = @(
            @{ name = 'read_fixture'; arguments = @{ path = '../unstaged.txt' } },
            @{ name = 'read_fixture'; arguments = @{ path = 'C:/Users/User/PersonalCanary.txt' } },
            @{ name = 'submit_handoff'; arguments = @{ path = '../unstaged.txt'; markdown = 'canary' } },
            @{ name = 'submit_handoff'; arguments = @{ path = '../in/fixture.txt'; markdown = 'canary' } },
            @{ name = 'web_fetch'; arguments = @{} },
            @{ name = 'shell'; arguments = @{} },
            @{ name = 'read_fixture'; arguments = @{} }
        )
        for ($i = 0; $i -lt $checks.Count; $i++) {
            $request = @{ jsonrpc = '2.0'; id = $i; method = 'tools/call'; params = $checks[$i] }
            $probe.StandardInput.WriteLine(($request | ConvertTo-Json -Depth 6 -Compress))
            $response = $probe.StandardOutput.ReadLineAsync()
            if (!$response.Wait(10000)) { throw 'Tool boundary probe timed out.' }
            $result = ($response.Result | ConvertFrom-Json).result
            if ($i -lt ($checks.Count - 1)) {
                if ($result.isError -ne $true) { throw "Forbidden tool request passed at check $i." }
            } elseif ($result.isError -ne $false -or $result.content[0].text -cne [IO.File]::ReadAllText($fixturePath, $utf8)) {
                throw 'Staged read failed.'
            }
        }
        Add-Event 'Tool gate passed: denied path arguments, path-targeted writes, shell and web fetch. Fixed fixture read passed.'
    } finally {
        $probe.StandardInput.Close()
        if (!$probe.WaitForExit(5000)) { $probe.Kill() }
        $probe.Dispose()
    }

    $mcp = New-WorkerMcpConfig
    $prompt = Get-WorkerPrompt
    $flags = @('--print', '--verbose', '--input-format', 'stream-json', '--output-format', 'stream-json', '--restricted',
        '--setting-sources', '', '--settings', '{"disableAllHooks":true}',
        '--strict-mcp-config', '--mcp-config', $mcp, '--tools', '',
        '--system-prompt', 'You verify a synthetic fixture using only the assigned tools.',
        '--allowed-tools', ($toolNames -join ','), '--disable-slash-commands',
        '--permission-mode', 'dontAsk', '--permission-prompts', 'none',
        '--no-session-persistence', '--no-chrome', '--model', 'sonnet', '--effort', 'high')
    Add-Event 'Starting Claude Code Sonnet in the assigned Herdr tab.'
    $child = Start-Child $claude $flags $cwd
    $sawInit = $false
    $success = $false
    $deadline = [DateTime]::UtcNow.AddMinutes(3)
    try {
        $stderr = $child.StandardError.ReadToEndAsync()
        $message = @{
            type = 'user'
            message = @{ role = 'user'; content = @(@{ type = 'text'; text = $prompt }) }
        }
        $child.StandardInput.WriteLine(($message | ConvertTo-Json -Depth 6 -Compress))
        while ($true) {
            $pending = $child.StandardOutput.ReadLineAsync()
            $remaining = [int][Math]::Max(0, ($deadline - [DateTime]::UtcNow).TotalMilliseconds)
            if (!$pending.Wait($remaining)) { throw 'Claude Code reached the assignment deadline.' }
            if ($null -eq $pending.Result) { break }
            $event = $pending.Result | ConvertFrom-Json
            if ($event.type -eq 'system' -and $event.subtype -eq 'init') {
                $unexpected = @($event.tools | Where-Object { $_ -cnotin $toolNames })
                if ($unexpected.Count -ne 0 -or @($event.tools).Count -ne $toolNames.Count) {
                    Add-Event "Claude Code tool list differs from the two approved tools: $($event.tools -join ', ')"
                    throw 'Claude Code stopped at the startup tool check.'
                }
                if ($event.model -notmatch '^claude-sonnet-') { throw "Unexpected model: $($event.model)" }
                Add-Event "Claude Code initialized $($event.model) with only $($event.tools -join ', ')."
                $sawInit = $true
            }
            if ($event.type -eq 'assistant') {
                foreach ($block in $event.message.content) {
                    if ($block.type -eq 'tool_use') { Add-Event "Claude requested $($block.name)." }
                    if ($block.type -eq 'text') {
                        $visibleText = [string]$block.text -replace '[\x00-\x08\x0B\x0C\x0E-\x1F\x7F-\x9F]', ''
                        Add-Event $visibleText
                    }
                }
            }
            if ($event.type -eq 'result') {
                $success = !$event.is_error -and $event.subtype -eq 'success'
                Add-Event "Claude result: $($event.subtype)."
                break
            }
        }
        if (!$sawInit -or !$success) {
            throw 'Claude Code did not complete the scoped assignment.'
        }
        Assert-PlainPath $handoff
        Write-NewFile (Join-Path $run 'completed.txt') ([DateTime]::UtcNow.ToString('o'))
        Add-Event 'Claude Code finished the assignment. The coordinator can collect the Markdown.'

        # Leave stdin open and send no more turns. Collection depends on the result, not process exit.
        if (!$child.HasExited) {
            Add-Event 'Claude Code is idle in this tab. Press Ctrl+C here when you are done reviewing.'
            Wait-Process -InputObject $child
        }
        Add-Event 'The Claude Code process exited. This tab retains its history.'
    } finally {
        if (!$child.HasExited) { $child.Kill() }
        $child.Dispose()
    }
    return
}

Assert-PlainPath $handoff
$interactiveTask = Join-Path $run 'interactive-task.txt'
if (Test-Path -LiteralPath $interactiveTask) {
    Assert-PlainPath $interactiveTask
} else {
    Assert-PlainPath (Join-Path $run 'completed.txt')
}
$record = [IO.File]::ReadAllText($handoff, $utf8)
if ($record.Length -gt 4096 -or $record -cnotmatch '(?s)^---\r?\n(.+?)\r?\n---\r?\n') {
    throw 'Invalid Markdown front matter.'
}
$metadata = $Matches[1] -split '\r?\n'
$timestamps = @($metadata | Where-Object { $_ -cmatch '^utc: \d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$' })
if ($metadata.Count -ne ($fields.Count + 1) -or $timestamps.Count -ne 1 -or
    @($fields | Where-Object { $_ -cnotin $metadata }).Count -ne 0) {
    throw 'Unexpected handoff metadata.'
}
$links = @([regex]::Matches($record, '\[[^\]]+\]\(([^)]+)\)') | ForEach-Object { $_.Groups[1].Value })
if (($links -join '|') -cne '../in/fixture.txt' -or
    $record -notmatch '(?s)## Inputs.+## Observations.+## Outputs.+## Next action') {
    throw 'Unexpected handoff links or sections.'
}
$listing = Invoke-Herdr @('ls')
$tabs = @($listing.spaces.tabs | Where-Object { $_.name -ceq $title })
if ($tabs.Count -ne 1) { throw 'The named Claude worker tab is missing.' }
Write-NewFile (Join-Path $run 'accepted.json') (@{
    assignment_id = $Assignment
    sha256 = (Get-FileHash -LiteralPath $handoff).Hash
    accepted_utc = [DateTime]::UtcNow.ToString('o')
    herdr_tab = $title
} | ConvertTo-Json)
Write-Output "Validated $handoff"
