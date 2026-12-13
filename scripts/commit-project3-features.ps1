param(
    [string]$SnapshotRoot = 'data/project3/feature-snapshots',
    [switch]$Plan
)
$ErrorActionPreference='Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
$repository=(Get-Location).Path
$snapshot=(Resolve-Path -LiteralPath $SnapshotRoot).Path
$manifest=Get-Content -LiteralPath (Join-Path $snapshot 'manifest.json') -Raw | ConvertFrom-Json -AsHashtable
function Child-Path {
    param([string]$Root,[string]$Name)
    if ([System.IO.Path]::IsPathRooted($Name)) { throw 'Snapshot paths must be relative.' }
    $parent=[System.IO.Path]::GetFullPath($Root).TrimEnd([System.IO.Path]::DirectorySeparatorChar)
    $path=[System.IO.Path]::GetFullPath((Join-Path $parent $Name))
    if (-not $path.StartsWith($parent+[System.IO.Path]::DirectorySeparatorChar,[System.StringComparison]::OrdinalIgnoreCase)) {
        throw 'Snapshot path escapes its intended directory.'
    }
    return $path
}
function Invoke-Git {
    param([string[]]$Arguments)
    & git -c core.longpaths=true @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Git failed: $($Arguments -join ' ')" }
}
function Check-Sources {
    $changed=@(& git diff --name-only)
    if ($LASTEXITCODE -ne 0) { throw 'Could not inspect tracked source changes.' }
    $new=@(& git ls-files --others --exclude-standard -- app db docs experiments scripts tests 'Dockerfile*' 'compose*.yaml')
    if ($LASTEXITCODE -ne 0) { throw 'Could not inspect new source files.' }
    foreach ($name in @($changed)+@($new)) {
        if ($name -and -not $manifest.source_files.ContainsKey($name)) {
            throw "Source added after snapshot: $name. Regenerate a fresh snapshot instead."
        }
    }
    foreach ($name in $manifest.source_files.Keys) {
        $path=Child-Path $repository $name
        if (-not (Test-Path -LiteralPath $path)) { throw "Source disappeared: $name" }
        if ((Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant() -ne $manifest.source_files[$name]) {
            throw "Source changed after snapshot: $name. Regenerate a fresh snapshot instead."
        }
    }
}
$head=(& git rev-parse HEAD).Trim()
if ($LASTEXITCODE -ne 0 -or $head -ne $manifest.base) { throw 'HEAD differs from the reviewed base.' }
$branch=(& git branch --show-current).Trim()
if ($branch -ne $manifest.checkout) { throw 'The expected feature checkout is not active.' }
& git diff --cached --quiet
if ($LASTEXITCODE -ne 0) { throw 'Index contains staged changes; preserve them before packaging.' }
$expected=@{'catalog'='p3/catalog-sharding';'replication'='p3/booking-replication';'experiments'='p3/experiments';'docs'='p3/docs'}
if (($manifest.phases.name -join ',') -ne 'catalog,replication,experiments,docs') { throw 'Unexpected feature order.' }
foreach ($phase in $manifest.phases) {
    if ($expected[$phase.name] -ne $phase.branch) { throw 'Unexpected feature branch.' }
    $value=(& git rev-parse $phase.branch).Trim()
    if ($LASTEXITCODE -ne 0 -or $value -ne $manifest.base) { throw "Branch has advanced: $($phase.branch)" }
    foreach ($name in $phase.files.Keys) {
        $path=Child-Path (Child-Path $snapshot $phase.name) $name
        if ((Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant() -ne $phase.files[$name]) {
            throw "Snapshot was modified: $($phase.name)/$name"
        }
    }
}
& git show-ref --verify --quiet refs/heads/Project-3
$integrationExists=$LASTEXITCODE -eq 0
if ($integrationExists -and (& git rev-parse Project-3).Trim() -ne $manifest.base) {
    throw 'Project-3 has advanced; integration needs review instead of replacing its commits.'
}
Check-Sources
$manifest.phases | ForEach-Object { Write-Host "$($_.branch): $($_.message) ($($_.files.Count) files)" }
if ($Plan) {
    Write-Host 'Plan only: no worktree, index or branch was changed. No push is performed.'
    exit 0
}

$worktree=Join-Path $repository ('data/project3/feature-build-' + [guid]::NewGuid().ToString('N'))
Invoke-Git @('worktree','add','--detach',$worktree,$manifest.base)
$commits=@{}
foreach ($phase in $manifest.phases) {
    foreach ($name in $phase.files.Keys) {
        $target=Child-Path $worktree $name
        New-Item -ItemType Directory -Path (Split-Path $target -Parent) -Force | Out-Null
        Copy-Item -LiteralPath (Child-Path (Child-Path $snapshot $phase.name) $name) -Destination $target
    }
    Invoke-Git (@('-C',$worktree,'add','--') + @($phase.files.Keys))
    Invoke-Git @('-C',$worktree,'commit','-m',$phase.message)
    $commit=(& git -c core.longpaths=true -C $worktree rev-parse HEAD).Trim()
    if ($LASTEXITCODE -ne 0) { throw 'Could not identify the prepared commit.' }
    $commits[$phase.branch]=$commit
}
Check-Sources
# Advance all reviewed refs atomically only if every original ref still matches.
$transaction=@('start')
foreach ($phase in $manifest.phases) {
    $transaction += "update refs/heads/$($phase.branch) $($commits[$phase.branch]) $($manifest.base)"
}
$final=$commits['p3/docs']
if ($integrationExists) { $transaction += "update refs/heads/Project-3 $final $($manifest.base)" }
else { $transaction += "create refs/heads/Project-3 $final" }
$transaction += @('prepare','commit')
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
# Write exact LF-delimited commands; PowerShell's native pipeline appends a
# platform newline that Git can interpret as an extra transaction command.
$process.StandardInput.Write(($transaction -join "`n") + "`n")
$process.StandardInput.Close()
$process.WaitForExit()
$exitCode=$process.ExitCode
$process.Dispose()
if ($exitCode -ne 0) { throw 'Atomic ref update failed; prepared commits remain in the detached worktree.' }
# Change only HEAD and the index. Working files and unrelated IDE files are kept.
Invoke-Git @('symbolic-ref','HEAD','refs/heads/Project-3')
Invoke-Git @('reset','--mixed',$final)
$commits['Project-3']=$final
$commits | ConvertTo-Json | Set-Content (Join-Path $snapshot 'commits.json')
Write-Host 'Prepared four feature commits and fast-forwarded Project-3. No remote refs were changed.'
Write-Host "The detached build worktree was retained at $worktree"
Invoke-Git @('status','--short','--branch')
