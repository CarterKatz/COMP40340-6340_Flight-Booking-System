"""Keep the contract's downtime across an abrupt container process restart."""

import asyncio
import os
from pathlib import Path
import tempfile
import time
from uuid import uuid4

RESTART_DOWNTIME = 30


def state_path():
    return Path(os.environ.get("RESTART_STATE_FILE", str(Path(tempfile.gettempdir()) / "flight-restart-until")))


def record_restart():
    path = state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + "." + uuid4().hex)
    temporary.write_text(str(time.time() + RESTART_DOWNTIME))
    os.replace(temporary, path)


async def wait_after_restart():
    path = state_path()
    if not path.exists():
        return
    deadline = float(path.read_text())
    await asyncio.sleep(max(0, min(RESTART_DOWNTIME, deadline - time.time())))
    path.unlink(missing_ok=True)
