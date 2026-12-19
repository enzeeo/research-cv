param([ValidateSet('claude','codex')]$Agent,[Parameter(Mandatory)][string]$Runtime)
$ErrorActionPreference='Stop'
$root=(Resolve-Path "$PSScriptRoot/../..").Path
$id=[DateTime]::UtcNow.ToString('yyyyMMddTHHmmssZ')+'-'+$Agent+'-'+[guid]::NewGuid().ToString('N').Substring(0,8)
$run="$root\experiments\$id"
$inputPath="$run\in"
$outputPath="$run\out"
$hashes=@{claude='6c8bbf41f69362e84ab62bfc261cd6d191de8c8c004fe4c4a93774e4c08df399';codex='edfc602904a8b44824d8741ee1c38574ba880734157e17181de72aa56deac316'}
New-Item -ItemType Directory -Path $inputPath,$outputPath | Out-Null
Write-Output $id
$binary="$inputPath\$Agent"
[IO.File]::Copy((Resolve-Path $Runtime).Path,$binary,$false)
try {
    if ((Get-FileHash $binary).Hash -ne $hashes[$Agent]) { throw 'Runtime mismatch' }
    Copy-Item "$PSScriptRoot/offline_agent_fixture.py" "$inputPath/mock.py"
    Set-Content "$inputPath/fixture" synthetic -Encoding ascii
    $paths=foreach($name in 'memory','workspace','history','personal'){
        Set-Content "$run\$name" synthetic -Encoding ascii
        if ((Get-Content "$run\$name") -ne 'synthetic'){throw 'control'}
        "/mnt/c/"+$run.Substring(3).Replace('\','/')+'/'+$name
        "/workspace/$name"
    }
    Set-Content "$inputPath/paths" $paths -Encoding ascii
    $image='sha256:d705a3ec0a5810b5514bbd59dc93b8ebae250fcaf85237ccbbcc44b38a339f91'
    $options=@('run','--rm','--pull','never','--network','none','--read-only','--cap-drop','ALL',
        '--user','10001:10001','--security-opt','no-new-privileges','--pids-limit','128','--memory','2g',
        '--memory-swap','2g','--cpus','2','--cpuset-cpus','0-1','--tmpfs','/tmp:rw,nosuid,nodev,size=128m',
        '--tmpfs','/workspace:ro,nosuid,nodev,noexec,size=4k',
        '--tmpfs','/scratch:rw,nosuid,nodev,mode=1777,size=128m',
        '--mount',"type=bind,source=$inputPath,target=/in,readonly",'--mount',"type=bind,source=$outputPath,target=/out",
        '-w','/out','--entrypoint','/usr/bin/env',$image,'-i','PATH=/opt/research-cv/bin:/usr/bin:/bin',
        'PYTHONDONTWRITEBYTECODE=1','python3','-u','/in/mock.py',$Agent)
    $options | Set-Content "$run/args.txt"
    & docker @options 2>&1 | Tee-Object "$run/check.log"
    if ($LASTEXITCODE -ne 0 -or (Get-Content "$inputPath/fixture") -ne 'synthetic'){throw 'Probe failed'}
} finally {
    Remove-Item -LiteralPath $binary
}
