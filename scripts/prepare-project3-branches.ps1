[CmdletBinding()]
param(
    [switch]$Push,
    [ValidateSet('', 'p3/catalog-sharding', 'p3/booking-replication', 'p3/experiments', 'p3/docs')]
    [string]$Checkout = '',
    [switch]$Plan
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$repoRoot = Split-Path -Parent $PSScriptRoot
$features = @('p3/catalog-sharding', 'p3/booking-replication', 'p3/experiments', 'p3/docs')

function Invoke-RepoGit {
    param([string[]]$GitArguments)
    $output = & git -C $repoRoot @GitArguments
    if ($LASTEXITCODE -ne 0) {
        throw "Git failed ($LASTEXITCODE): git $($GitArguments -join ' ')"
    }
    return $output
}

function Test-RepoRef {
    param([string]$RefName)
    & git -C $repoRoot show-ref --verify --quiet $RefName
    if ($LASTEXITCODE -eq 0) { return $true }
    if ($LASTEXITCODE -eq 1) { return $false }
    throw "Unable to inspect Git ref: $RefName"
}

function Ensure-FeatureBranch {
    param([string]$Name, [string]$StartCommit)
    if (Test-RepoRef "refs/heads/$Name") {
        Write-Host "Preserved existing local branch: $Name"
        return
    }
    if (Test-RepoRef "refs/remotes/origin/$Name") {
        Invoke-RepoGit -GitArguments @('branch', '--track', $Name, "origin/$Name")
        Write-Host "Tracking existing remote branch: $Name"
        return
    }
    Invoke-RepoGit -GitArguments @('branch', $Name, $StartCommit)
    if ($Push) {
        # No force or deletion. A concurrent remote creation safely rejects.
        Invoke-RepoGit -GitArguments @('push', '-u', 'origin', "${Name}:${Name}")
    }
    Write-Host "Created branch: $Name at $StartCommit"
}

if ($Plan) {
    Write-Output 'PLAN ONLY: no Git commands executed.'
    Write-Output 'Fetch origin; validate origin/Project-3 contains d6d4764.'
    Write-Output 'Preserve Project 2 at p2/baseline using the fetched origin/Ethan commit.'
    foreach ($name in $features) {
        Write-Output "Create missing $name from one captured origin/Project-3 commit; preserve existing branches."
    }
    if ($Push) { Write-Output 'Push only newly created branches, without force.' }
    if ($Checkout) { Write-Output "Switch to $Checkout after verifying tracked changes are clean." }
    return
}

# Fail before fetching or switching if tracked work could be disrupted.
$trackedChanges = @(Invoke-RepoGit -GitArguments @('status', '--porcelain', '--untracked-files=no'))
if ($trackedChanges.Count -gt 0) {
    throw 'Tracked changes exist. Commit or otherwise preserve them before branch setup. Nothing was switched.'
}

Invoke-RepoGit -GitArguments @('fetch', 'origin')
$baseCommit = (Invoke-RepoGit -GitArguments @('rev-parse', '--verify', 'refs/remotes/origin/Project-3^{commit}')).Trim()
Invoke-RepoGit -GitArguments @('merge-base', '--is-ancestor', 'd6d4764', $baseCommit)
$p2Commit = (Invoke-RepoGit -GitArguments @('rev-parse', '--verify', 'refs/remotes/origin/Ethan^{commit}')).Trim()
Invoke-RepoGit -GitArguments @('merge-base', '--is-ancestor', 'd6d4764', $p2Commit)
Write-Host "Captured Project-3 base: $baseCommit"
Write-Host "Captured Ethan baseline: $p2Commit"

# Existing local or remote branches are never moved, reset, or force-pushed.
Ensure-FeatureBranch 'p2/baseline' $p2Commit
foreach ($name in $features) { Ensure-FeatureBranch $name $baseCommit }
if ($Checkout) { Invoke-RepoGit -GitArguments @('switch', $Checkout) }
Invoke-RepoGit -GitArguments @('status', '--short', '--branch')
Write-Host 'Done. Existing branches were preserved; inspect them before merging.'
