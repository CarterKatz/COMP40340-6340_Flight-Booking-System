"""Export the pinned P2 build context without changing branches or Git metadata."""

import hashlib
import io
import json
from pathlib import Path
import subprocess
import tarfile

PINNED_COMMIT="454ec25aa9037e94d19242a6e694ef76d38916c1"

def export():
    root = Path(__file__).resolve().parents[1]
    ref = "p2/baseline-nokey"
    resolved=subprocess.run(["git","rev-parse","--verify",ref],capture_output=True,text=True)
    # Fresh clones have the commit but may not have a local tracking branch.
    commit=resolved.stdout.strip() if resolved.returncode==0 else PINNED_COMMIT
    if commit!=PINNED_COMMIT:
        raise ValueError("baseline branch moved; refusing to substitute a different Project 2 implementation")
    target = root / "data/project3/p2-baseline"
    if target.exists():
        saved = json.loads((target / "export.json").read_text())
        if saved["commit"] != commit:
            raise ValueError("baseline reference moved; preserve the old export and choose a new context")
        for name, digest in saved["files"].items():
            if hashlib.sha256((target / name).read_bytes()).hexdigest() != digest:
                raise ValueError("baseline export was modified")
        return saved
    archive = subprocess.check_output(["git", "archive", commit, "app", "db", "Dockerfile", "requirements.txt"])
    target.mkdir(parents=True)
    with tarfile.open(fileobj=io.BytesIO(archive)) as bundle:
        if any(not (member.isfile() or member.isdir()) for member in bundle.getmembers()):
            raise ValueError("baseline export contains unsupported special files")
        bundle.extractall(target, filter="data")
    files = {path.relative_to(target).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
             for path in sorted(target.rglob("*")) if path.is_file()}
    result = dict(ref=ref, commit=commit, dirty=False, files=files,
                  source_sha256=hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest())
    (target / "export.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    print(json.dumps(export(), indent=2))
