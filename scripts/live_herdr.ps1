param([ValidatePattern('^live-[a-f0-9]{12}$')][string]$Run,
[ValidateSet('cycle','views','scout','boot','interactive','claude','codex')][string]$Action='interactive')
$ErrorActionPreference='Stop'
$root=(Resolve-Path "$PSScriptRoot/../..").Path
$app=Join-Path $env:LOCALAPPDATA 'Programs/herdr-app/herdr-app.exe'
$pswin=Join-Path $env:SystemRoot 'System32/WindowsPowerShell/v1.0/powershell.exe'
function New-ResearchView([string]$Title,[string[]]$Program){
    $tab=@{space='sp38847e031fd21f33915f4a666fc993e5';name=$Title;folder=$root;focus=$false;argv=$Program}
    $p=[Diagnostics.ProcessStartInfo]::new($app)
    $p.UseShellExecute=$false
    $p.CreateNoWindow=$true
    $p.RedirectStandardOutput=$true
    $p.RedirectStandardError=$true
    foreach($arg in @('do','tab.new',($tab|ConvertTo-Json -Depth 6 -Compress))){$p.ArgumentList.Add($arg)}
    $child=[Diagnostics.Process]::Start($p)
    $response=$child.StandardOutput.ReadToEnd()
    $child.WaitForExit()
    if ($child.ExitCode -ne 0){throw $child.StandardError.ReadToEnd()}
    $response
}
$titles=@{claude='Paper Analyst - Claude';codex='Reviewer - Codex';scout='Paper Scout - Codex'}
if($Action -in @('interactive','claude','codex')){
    $clients=if($Action -eq 'interactive'){@('claude','codex')}else{@($Action)}
    foreach($client in $clients){
        New-ResearchView $titles[$client] @("$env:SystemRoot\System32\wsl.exe",'-d','Ubuntu','--exec','python3','-B','-u','research-cv/scripts/interactive_agent.py',$client)
    }
} elseif(!$Run){throw 'Specify the run ID for this action'}
elseif($Action -in @('cycle','boot')){
    if(Test-Path "$root/experiments/$Run"){throw 'Existing run'}
    New-ResearchView 'Coordinator' @("$env:SystemRoot\System32\wsl.exe",'-d','Ubuntu','--exec','python3','-B','-u','research-cv/scripts/live_cycle.py',$Action,$Run)
} else {
    $roles=if($Action -eq 'views'){@('claude','codex')}else{@('scout')}
    foreach($role in $roles){
        $log=(Resolve-Path "$root/experiments/$Run/$role.log").Path
        New-ResearchView "$($titles[$role]) log" @($pswin,'-NoProfile','-NoExit','-Command',"Get-Content -LiteralPath '$log' -Wait")
    }
}
