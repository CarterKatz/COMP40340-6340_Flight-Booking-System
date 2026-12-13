# Check trial isolation and teardown without running Docker or injecting failure.
$ErrorActionPreference='Stop'
$root=Split-Path $PSScriptRoot -Parent
$global:recoveryMockCalls=[System.Collections.Generic.List[object]]::new()
$global:recoveryMockFail=$false
function global:docker {
    $global:LASTEXITCODE=0
    $global:recoveryMockCalls.Add(@{Program='docker';Arguments=@($args)})
    if ($args -contains '--quiet') { 'fixture-container' }
    elseif ($args -contains 'inspect') { '{"NanoCpus":1000000000,"Memory":536870912}' }
    elseif ($args -contains 'freeze') { 'fastapi=fixture' }
    elseif ($args -contains 'logs') { 'fixture log' }
    elseif ($args -contains 'volume') { 'fixture-volume' }
    elseif ($args -contains 'ps') { '{"Name":"fixture","State":"running"}' }
}
function global:uv {
    $global:LASTEXITCODE=0
    $global:recoveryMockCalls.Add(@{Program='uv';Arguments=@($args)})
    if ($global:recoveryMockFail) { $global:LASTEXITCODE=1 }
}
function global:Invoke-RestMethod { @{status='ok'} }
try {
    $destination=Join-Path $env:TEMP ('recovery-mock-' + [guid]::NewGuid().ToString('N'))
    & (Join-Path $root 'scripts/run-recovery-trials.ps1') -Trials 2 -OutputRoot $destination
    $starts=@($global:recoveryMockCalls | Where-Object { $_.Program -eq 'docker' -and $_.Arguments -contains 'up' })
    $downs=@($global:recoveryMockCalls | Where-Object { $_.Program -eq 'docker' -and $_.Arguments -contains 'down' })
    if ($starts.Count -ne 2 -or $downs.Count -ne 2) { throw 'Each trial needs one start and one teardown.' }
    $projects=@($starts | ForEach-Object { $_.Arguments[([array]::IndexOf($_.Arguments,'-p'))+1] })
    if (($projects | Select-Object -Unique).Count -ne 2 -or ($projects | Where-Object { -not $_.StartsWith('flight-recovery-') })) {
        throw 'Trials were not isolated into different recovery projects.'
    }
    if ($global:recoveryMockCalls | Where-Object { $_.Arguments -contains '-v' -or $_.Arguments -contains '--volumes' }) {
        throw 'The driver must retain volumes.'
    }
    $global:recoveryMockCalls.Clear()
    $global:recoveryMockFail=$true
    $destination=Join-Path $env:TEMP ('recovery-mock-fail-' + [guid]::NewGuid().ToString('N'))
    $failed=$false
    try { & (Join-Path $root 'scripts/run-recovery-trials.ps1') -Trials 2 -OutputRoot $destination }
    catch { $failed=$true }
    if (-not $failed) { throw 'Failure was swallowed.' }
    $downs=@($global:recoveryMockCalls | Where-Object { $_.Program -eq 'docker' -and $_.Arguments -contains 'down' })
    if ($downs.Count -ne 1) { throw 'A failed trial must be torn down and not continue to another trial.' }
    Write-Host 'Recovery runner mocked success/failure checks passed.'
} finally {
    Remove-Item Function:\docker, Function:\uv, Function:\Invoke-RestMethod
    Remove-Variable recoveryMockCalls,recoveryMockFail -Scope Global
}
