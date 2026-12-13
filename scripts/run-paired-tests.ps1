param([string]$OutputRoot = ('data/project3/paired-' + (Get-Date -Format 'yyyyMMdd-HHmmss')))
$ErrorActionPreference='Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
if (Test-Path -LiteralPath $OutputRoot) { throw 'Choose a new output directory.' }
if (-not $OutputRoot.Replace('\','/').StartsWith('data/project3/')) {
    throw 'OutputRoot must be a relative directory beneath data/project3 for the shared client mount.'
}
function Invoke-Checked {
    param([string]$Program, [string[]]$Arguments)
    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Program failed with exit code $LASTEXITCODE" }
}
Invoke-Checked 'docker' @('info','--format','{{.ServerVersion}}')
Invoke-Checked 'uv' @('run','python','-m','experiments.export_baseline')
Invoke-Checked 'docker' @('compose','-f','compose.baseline.yaml','up','-d','--build')
Invoke-Checked 'docker' @('compose','-f','compose.replication.yaml','up','-d','--build')
Invoke-Checked 'docker' @('compose','-f','compose.experiments.yaml','build')
New-Item -ItemType Directory -Path $OutputRoot | Out-Null
foreach ($label in @('p2','p3')) {
    if ($label -eq 'p2') {
        $env:EXPERIMENT_NETWORK='flight-p2-baseline_default'
        $database='postgresql://airline:airline@db:5432/airline'
    } else {
        $env:EXPERIMENT_NETWORK='flight-replication-lab_default'
        $database='postgresql://airline:airline@primary:5432/airline'
    }
    $output='/work/' + $OutputRoot.Replace('\','/') + '/' + $label
    Invoke-Checked 'docker' @('compose','-f','compose.experiments.yaml','run','--rm','runner',
        '--label',$label,'--url','http://app:8080','--database-url',$database,
        '--standby-url','postgresql://airline:airline@standby:5432/airline',
        '--seed','4340','--output',$output)
}
Write-Host "Paired unmodified Flight Control results: $OutputRoot"
