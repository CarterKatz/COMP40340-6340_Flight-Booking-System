param(
    [int]$Trials = 3,
    [string]$OutputRoot = ('data/project3/recovery-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
)
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
if ($Trials -lt 1) { throw 'At least one trial is required.' }
if (Test-Path -LiteralPath $OutputRoot) { throw 'Choose a new output directory.' }
function Invoke-Checked {
    param([string]$Program, [string[]]$Arguments)
    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Program failed with exit code $LASTEXITCODE" }
}
Invoke-Checked 'docker' @('info', '--format', '{{.ServerVersion}}')
New-Item -ItemType Directory -Path $OutputRoot | Out-Null
# Preserve actual runtime limits and backend package versions for the A/B labs.
foreach ($layout in @('baseline','replication')) {
    $file="compose.$layout.yaml"
    $ids=& docker compose -f $file ps --all --quiet
    if ($LASTEXITCODE -ne 0) { throw "Could not inspect $layout lab." }
    if ($ids) {
        $status=& docker compose -f $file ps --all --format json
        if ($LASTEXITCODE -ne 0) { throw "Could not capture $layout status." }
        $status | Set-Content (Join-Path $OutputRoot "$layout-containers.json")
        $limits=& docker inspect @ids --format '{{json .HostConfig}}'
        if ($LASTEXITCODE -ne 0) { throw "Could not capture $layout resource limits." }
        $limits | Set-Content (Join-Path $OutputRoot "$layout-resources.json")
        $packages=& docker compose -f $file exec -T app python -m pip freeze
        if ($LASTEXITCODE -ne 0) { throw "Could not capture $layout backend packages." }
        $packages | Set-Content (Join-Path $OutputRoot "$layout-packages.txt")
    }
}
for ($number = 1; $number -le $Trials; $number++) {
    $project = 'flight-recovery-' + (Get-Date -Format 'yyyyMMddHHmmss') + '-' + [guid]::NewGuid().ToString('N').Substring(0,8) + '-' + $number
    $compose = @('compose', '-f', 'compose.replication.yaml', '-f', 'compose.recovery.yaml', '-p', $project)
    try {
        Write-Host "Starting isolated recovery trial $number/$Trials ($project)"
        Invoke-Checked 'docker' ($compose + @('up', '-d', '--build'))
        $ready = $false
        for ($attempt = 0; $attempt -lt 60; $attempt++) {
            try {
                $health = Invoke-RestMethod -Uri 'http://127.0.0.1:18581/health' -Headers @{Authorization='Bearer dev-key'} -TimeoutSec 2
                if ($health.status -eq 'ok') { $ready = $true; break }
            } catch { }
            Start-Sleep -Seconds 1
        }
        if (-not $ready) { throw 'Recovery API did not become healthy.' }
        Invoke-Checked 'uv' @('run', 'python', '-m', 'experiments.recovery', '--project', $project,
            '--output', (Join-Path $OutputRoot "trial-$number"))
        $logs = & docker @compose logs --no-color --timestamps
        if ($LASTEXITCODE -ne 0) { throw 'Could not capture trial container logs.' }
        $logs | Set-Content (Join-Path $OutputRoot "trial-$number-containers.log")
        $volumes = & docker volume ls --filter "label=com.docker.compose.project=$project" --format '{{.Name}}'
        if ($LASTEXITCODE -ne 0) { throw 'Could not list retained trial volumes.' }
        $volumes | Set-Content (Join-Path $OutputRoot "trial-$number-volumes.txt")
    } finally {
        # Retain every trial's volumes and external ledger. Never restart its old primary.
        Invoke-Checked 'docker' ($compose + @('down'))
    }
}
Write-Host "Recovery trial evidence saved in $OutputRoot; database volumes retained."
