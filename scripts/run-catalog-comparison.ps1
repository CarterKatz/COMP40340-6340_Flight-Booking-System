param(
    [string]$OutputRoot = ("data/project3/comparison-" + (Get-Date -Format 'yyyyMMdd-HHmmss')),
    [int]$Requests = 96,
    [int]$Rounds = 3,
    [int]$Concurrency = 4
)

$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
if (Test-Path -LiteralPath $OutputRoot) { throw 'Output directory already exists; choose a new directory.' }
if ($Requests -lt 8 -or $Rounds -lt 1 -or $Concurrency -lt 1) { throw 'Invalid workload dimensions.' }

function Invoke-Checked {
    param([string]$Program, [string[]]$Arguments)
    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Program failed with exit code $LASTEXITCODE" }
}

$compose = @('compose', '-f', 'compose.catalog.yaml')
# Fail before changing any running service if this terminal cannot access Docker.
Invoke-Checked 'docker' @('info', '--format', '{{.ServerVersion}}')
$env:CATALOG_YEARS = '2027,2028'

function Set-LabLayout {
    param([string]$Layout)
    $env:CATALOG_LAYOUT = $Layout
    Invoke-Checked 'docker' ($compose + @('stop', 'app'))
    Invoke-Checked 'docker' ($compose + @('up', '-d', '--wait', 'db', 'catalog1', 'catalog2'))
    Invoke-Checked 'docker' ($compose + @('run', '--rm', '--build', 'catalog-setup'))
    if ($Layout -eq 'single') {
        Invoke-Checked 'docker' ($compose + @('stop', 'catalog2'))
    }
    Invoke-Checked 'docker' ($compose + @('up', '-d', '--no-deps', '--build', 'app'))
    $healthy = $false
    for ($attempt = 0; $attempt -lt 60; $attempt++) {
        try {
            $answer = Invoke-RestMethod -Uri 'http://127.0.0.1:18080/health' -Headers @{Authorization='Bearer dev-key'} -TimeoutSec 2
            if ($answer.status -eq 'ok') { $healthy = $true; break }
        } catch { }
        Start-Sleep -Seconds 1
    }
    if (-not $healthy) { throw 'Catalog lab did not become healthy.' }
    # Record actual container status and CPU/memory limits with every layout.
    Invoke-Checked 'docker' ($compose + @('ps', '--all'))
}

New-Item -ItemType Directory -Path $OutputRoot | Out-Null
$outputs = @()
$changed = $false
try {
    # ABBA limits a simple first-run/last-run order bias. Each phase has its own
    # full warmup and three measured passes; this is a warm-cache comparison.
    $layouts = @('single', 'split', 'split', 'single')
    for ($i = 0; $i -lt $layouts.Count; $i++) {
        $layout = $layouts[$i]
        Write-Host "Phase $($i + 1)/4: $layout"
        $changed = $true
        Set-LabLayout $layout
        $output = Join-Path $OutputRoot "$($i + 1)-$layout.json"
        Invoke-Checked 'uv' @('run', 'python', '-m', 'experiments.catalog_benchmark', 'measure',
            '--layout', $layout, '--output', $output,
            '--workload', (Join-Path $OutputRoot 'workload.json'),
            '--requests', "$Requests", '--rounds', "$Rounds", '--concurrency', "$Concurrency")
        $outputs += $output
        $status = & docker @compose ps --all --format json
        if ($LASTEXITCODE -ne 0) { throw 'Could not capture container state.' }
        $status | Set-Content (Join-Path $OutputRoot "$($i + 1)-containers.json")
        $ids = & docker @compose ps --all --quiet
        if ($LASTEXITCODE -ne 0) { throw 'Could not list containers.' }
        $limits = & docker inspect @ids --format '{{json .HostConfig}}'
        if ($LASTEXITCODE -ne 0) { throw 'Could not capture resource limits.' }
        $limits | Set-Content (Join-Path $OutputRoot "$($i + 1)-resources.json")
    }
    Invoke-Checked 'uv' (@('run', 'python', '-m', 'experiments.catalog_benchmark', 'compare') +
        $outputs + @('--output', (Join-Path $OutputRoot 'comparison.md')))
} finally {
    if ($changed) {
        Write-Host 'Restoring split catalog layout without resetting reservations.'
        Set-LabLayout 'split'
    }
}
Write-Host "Evidence saved in $OutputRoot"
