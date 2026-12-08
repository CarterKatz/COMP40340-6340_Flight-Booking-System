param([string]$SnapshotRoot='data/project3/feature-snapshots')
$ErrorActionPreference='Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
$repository=(Get-Location).Path
$manifest=Get-Content (Join-Path $SnapshotRoot 'manifest.json') -Raw | ConvertFrom-Json -AsHashtable
$published=Get-Content (Join-Path $SnapshotRoot 'commits.json') -Raw | ConvertFrom-Json -AsHashtable
& git diff --cached --quiet
if ($LASTEXITCODE -ne 0) { throw 'Preserve staged work before synchronizing the index.' }
$branch=(& git branch --show-current).Trim()
if ($branch -notin @('p3/catalog-sharding','Project-3')) { throw 'Use the original catalog checkout or Project-3.' }
& git fetch origin
if ($LASTEXITCODE -ne 0) { throw 'Fetch failed; no local branch was changed.' }
$transaction=@('start')
foreach ($name in @('p3/catalog-sharding','p3/booking-replication','p3/experiments','p3/docs','Project-3')) {
    $remote=(& git rev-parse "origin/$name").Trim()
    if ($LASTEXITCODE -ne 0 -or $remote -ne $published[$name]) { throw "Remote advanced or differs: $name. Inspect before synchronizing." }
    & git show-ref --verify --quiet "refs/heads/$name"
    if ($LASTEXITCODE -eq 0) {
        $old=(& git rev-parse "refs/heads/$name").Trim()
        if ($old -notin @($manifest.base,$published[$name])) { throw "Local work has advanced: $name" }
        $transaction += "update refs/heads/$name $($published[$name]) $old"
    } else { $transaction += "create refs/heads/$name $($published[$name])" }
}
$transaction+=@('prepare','commit')
$start=[System.Diagnostics.ProcessStartInfo]::new()
$start.FileName='git'
$start.ArgumentList.Add('update-ref')
$start.ArgumentList.Add('--stdin')
$start.WorkingDirectory=$repository
$start.UseShellExecute=$false
$start.CreateNoWindow=$true
$start.RedirectStandardInput=$true
$start.StandardInputEncoding=[System.Text.UTF8Encoding]::new($false)
$process=[System.Diagnostics.Process]::Start($start)
$process.StandardInput.Write(($transaction -join "`n")+"`n")
$process.StandardInput.Close()
$process.WaitForExit()
$result=$process.ExitCode
$process.Dispose()
if ($result -ne 0) { throw 'Local ref synchronization failed.' }
& git symbolic-ref HEAD refs/heads/Project-3
if ($LASTEXITCODE -ne 0) { throw 'Could not select the integration branch.' }
& git reset --mixed $published['Project-3']
if ($LASTEXITCODE -ne 0) { throw 'Could not synchronize the index; working files were retained.' }
& git branch --set-upstream-to=origin/Project-3 Project-3
if ($LASTEXITCODE -ne 0) { throw 'Could not set integration tracking.' }
Write-Host 'Synchronized published branches and index. Working files and ignored data were not changed.'
& git status --short --branch
