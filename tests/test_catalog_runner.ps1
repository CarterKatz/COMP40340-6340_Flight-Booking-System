# Test command ordering and failure recovery without operating Docker.
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$global:catalogRunnerCalls = [System.Collections.Generic.List[object]]::new()
$global:catalogRunnerFailMeasure = $false

function global:docker {
    $global:LASTEXITCODE = 0
    $global:catalogRunnerCalls.Add(@{Program='docker'; Arguments=@($args); Layout=$env:CATALOG_LAYOUT})
    if ($args -contains '--quiet') { 'mock-container-id' }
    elseif ($args -contains 'inspect') { '{}' }
    elseif ($args -contains 'ps' -and $args -contains '--format') { '{"Name":"mock","State":"running"}' }
}
function global:uv {
    $global:LASTEXITCODE = 0
    $global:catalogRunnerCalls.Add(@{Program='uv'; Arguments=@($args); Layout=$env:CATALOG_LAYOUT})
    if ($global:catalogRunnerFailMeasure -and $args -contains 'measure') { $global:LASTEXITCODE = 1 }
}
function global:Invoke-RestMethod { @{status='ok'} }

try {
    $destination = Join-Path $env:TEMP ('catalog-runner-mock-' + [guid]::NewGuid().ToString('N'))
    & (Join-Path $root 'scripts/run-catalog-comparison.ps1') -OutputRoot $destination
    $loads = @($global:catalogRunnerCalls | Where-Object {
        $_.Program -eq 'docker' -and $_.Arguments -contains 'run' -and $_.Arguments -contains 'catalog-setup'
    })
    if (($loads.Layout -join ',') -ne 'single,split,split,single,split') { throw 'Wrong layout order or restore.' }
    $measures = @($global:catalogRunnerCalls | Where-Object { $_.Program -eq 'uv' -and $_.Arguments -contains 'measure' })
    if ($measures.Count -ne 4) { throw 'Expected four measured phases.' }
    $stops = @($global:catalogRunnerCalls | Where-Object {
        $_.Program -eq 'docker' -and $_.Arguments -contains 'stop' -and $_.Arguments -contains 'catalog2'
    })
    if ($stops.Count -ne 2 -or ($stops.Layout | Where-Object { $_ -ne 'single' })) {
        throw 'Node 2 must stop only during single-node measurements.'
    }
    $global:catalogRunnerCalls.Clear()
    $global:catalogRunnerFailMeasure = $true
    $destination = Join-Path $env:TEMP ('catalog-runner-mock-failure-' + [guid]::NewGuid().ToString('N'))
    $failed = $false
    try { & (Join-Path $root 'scripts/run-catalog-comparison.ps1') -OutputRoot $destination }
    catch { $failed = $true }
    if (-not $failed) { throw 'Measurement failure was swallowed.' }
    $loads = @($global:catalogRunnerCalls | Where-Object {
        $_.Program -eq 'docker' -and $_.Arguments -contains 'run' -and $_.Arguments -contains 'catalog-setup'
    })
    if (($loads.Layout -join ',') -ne 'single,split') { throw 'Failed run did not restore split topology.' }
    Write-Host 'Catalog runner mocked success/failure checks passed.'
} finally {
    Remove-Item Function:\docker, Function:\uv, Function:\Invoke-RestMethod
    Remove-Variable catalogRunnerCalls, catalogRunnerFailMeasure -Scope Global
}
