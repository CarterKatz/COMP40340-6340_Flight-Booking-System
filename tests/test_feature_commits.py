"""Exercise branch packaging in a tiny temporary Git repo, never the team repo."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

import pytest


@pytest.fixture
def short_git_root(tmp_path):
    # Git's Windows worktree metadata has a hard path-length limit even when
    # core.longpaths is enabled. The app sandbox's default temp path is long.
    base=Path(__file__).resolve().parents[1]/"data/project3"
    if os.name=="nt":
        base.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="git-test-",dir=base) as folder:
            target=Path(folder).resolve()
            assert target.parent==base.resolve()
            yield target
    else:
        yield tmp_path


@pytest.mark.skipif(not shutil.which("git") or not shutil.which("pwsh"), reason="Git and PowerShell 7 required")
def test_feature_commits_preserve_files_and_separate_branches(short_git_root):
    repository=short_git_root/"repo"
    repository.mkdir()
    def git(*args):
        return subprocess.check_output(["git","-C",str(repository),*args],text=True,stderr=subprocess.STDOUT).strip()
    git("init")
    git("config","user.name","Fixture Test")
    git("config","user.email","fixture@example.invalid")
    git("config","core.longpaths","true")
    (repository/".gitignore").write_text("data/\n")
    (repository/".gitattributes").write_text("* text=auto eol=lf\nexperiments/results/** -text\n")
    (repository/"shared.txt").write_text("base\n")
    (repository/"README.md").write_text("base\n")
    git("add",".")
    git("commit","-m","base")
    base=git("rev-parse","HEAD")
    git("switch","-c","p3/catalog-sharding")
    for branch in ["p3/booking-replication","p3/experiments","p3/docs"]:
        git("branch",branch)
    script=Path(__file__).resolve().parents[1]/"scripts/commit-project3-features.ps1"
    sync=script.with_name("sync-published-project3.ps1")
    (repository/"scripts").mkdir()
    shutil.copyfile(script,repository/"scripts"/script.name)
    final={"shared.txt":b"replication\n","catalog.txt":b"catalog\n","replication.txt":b"replication\n",
           "experiment.txt":b"experiment\n","README.md":b"final docs\n",
           "experiments/results/raw.json":b'{"raw":true}\r\n',
           "scripts/commit-project3-features.ps1":script.read_bytes(),
           "scripts/sync-published-project3.ps1":sync.read_bytes()}
    for path,data in final.items():
        (repository/path).parent.mkdir(parents=True,exist_ok=True)
        (repository/path).write_bytes(data)
    (repository/".vs").mkdir()
    (repository/".vs/keep.txt").write_text("unrelated IDE data\n")
    snapshots=repository/"data/snapshots"
    phases=[]
    specifications=[("catalog","p3/catalog-sharding",{"shared.txt":b"catalog\n","catalog.txt":final["catalog.txt"]}),
                    ("replication","p3/booking-replication",{"shared.txt":final["shared.txt"],"replication.txt":final["replication.txt"]}),
                    ("experiments","p3/experiments",{"experiment.txt":final["experiment.txt"],"experiments/results/raw.json":final["experiments/results/raw.json"],"scripts/commit-project3-features.ps1":script.read_bytes(),"scripts/sync-published-project3.ps1":sync.read_bytes()}),
                    ("docs","p3/docs",{"README.md":final["README.md"]})]
    for name,branch,files in specifications:
        hashes={}
        for path,data in files.items():
            target=snapshots/name/path
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(data)
            hashes[path]=hashlib.sha256(data).hexdigest()
        phases.append(dict(name=name,branch=branch,message=name,files=hashes))
    manifest=dict(base=base,checkout="p3/catalog-sharding",phases=phases,
                  source_files={name:hashlib.sha256(data).hexdigest() for name,data in final.items()})
    (snapshots/"manifest.json").write_text(json.dumps(manifest))
    command=["pwsh","-NoProfile","-File",str(repository/"scripts"/script.name),"-SnapshotRoot","data/snapshots"]
    subprocess.run(command+["-Plan"],check=True,capture_output=True,text=True)
    assert git("rev-parse","HEAD")==base
    (repository/"docs").mkdir()
    added=repository/"docs/new-after-snapshot.md"
    added.write_text("new work\n")
    rejected=subprocess.run(command+["-Plan"],capture_output=True,text=True)
    assert rejected.returncode!=0 and "Source added after snapshot" in rejected.stderr
    added.unlink()
    (repository/"shared.txt").write_text("newer work\n")
    rejected=subprocess.run(command+["-Plan"],capture_output=True,text=True)
    assert rejected.returncode!=0 and "Source changed after snapshot" in rejected.stderr
    (repository/"shared.txt").write_bytes(final["shared.txt"])
    result=subprocess.run(command,capture_output=True,text=True)
    assert result.returncode==0, result.stdout+result.stderr
    assert git("branch","--show-current")=="Project-3"
    assert git("rev-list","--count",f"{base}..Project-3")=="4"
    assert git("show","p3/catalog-sharding:shared.txt")=="catalog"
    assert git("show","p3/booking-replication:shared.txt")=="replication"
    assert git("diff","--name-only")==""
    assert subprocess.check_output(["git","-C",str(repository),"show","HEAD:experiments/results/raw.json"])==final["experiments/results/raw.json"]
    for path,data in final.items():
        assert (repository/path).read_bytes()==data
    assert (repository/".vs/keep.txt").read_text()=="unrelated IDE data\n"
    committed=git("rev-parse","HEAD")
    assert subprocess.run(command,capture_output=True).returncode!=0
    assert git("rev-parse","HEAD")==committed
    # All objects already exist in this fixture. Seed remote-tracking refs and
    # mock only fetch: Windows AppContainer forbids Git's MSYS file transport.
    git("remote","add","origin","https://example.invalid/fixture.git")
    published=json.loads((snapshots/"commits.json").read_text(encoding="utf-8-sig"))
    for name,commit in published.items():
        git("update-ref",f"refs/remotes/origin/{name}",commit)
    git("symbolic-ref","HEAD","refs/heads/p3/catalog-sharding")
    for branch in ["p3/catalog-sharding","p3/booking-replication","p3/experiments","p3/docs","Project-3"]:
        git("update-ref",f"refs/heads/{branch}",base)
    git("reset","--mixed",base)
    wrapper=repository/"data/test-sync.ps1"
    wrapper.write_text("""$global:fixtureGitExecutable=(Get-Command git).Source
function global:git {
    if ($args[0] -eq 'fetch') { $global:LASTEXITCODE=0; return }
    & $global:fixtureGitExecutable @args
}
& (Join-Path $PSScriptRoot '../scripts/sync-published-project3.ps1') -SnapshotRoot 'data/snapshots'
""")
    result=subprocess.run(["pwsh","-NoProfile","-File",str(wrapper)],capture_output=True,text=True)
    assert result.returncode==0,result.stdout+result.stderr
    assert git("branch","--show-current")=="Project-3"
    assert git("rev-parse","HEAD")==committed
    for path,data in final.items():
        assert (repository/path).read_bytes()==data
    assert (repository/".vs/keep.txt").read_text()=="unrelated IDE data\n"
