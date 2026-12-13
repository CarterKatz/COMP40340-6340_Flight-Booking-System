import asyncio
from copy import deepcopy

import pytest

from app.replication_setup import verify
from app import restart


def valid_state():
    return dict(primary=dict(recovery=False, cluster="project3_booking_primary",
                             synchronous_commit="remote_apply", fsync="on", full_page_writes="on",
                             synchronous_standby_names="FIRST 1 (booking_standby)", system_identifier="123"),
                standby=dict(recovery=True, cluster="project3_booking_standby", system_identifier="123"),
                replicas=[dict(state="streaming", sync_state="sync")])


def test_accepts_verified_synchronous_standby():
    verify(valid_state())


@pytest.mark.parametrize("section,field,value", [
    ("primary", "recovery", True), ("standby", "recovery", False),
    ("standby", "system_identifier", "different"),
    ("primary", "cluster", "production"), ("primary", "synchronous_commit", "off"),
    ("primary", "fsync", "off"), ("primary", "full_page_writes", "off"),
])
def test_refuses_unsafe_replication_state(section, field, value):
    state = deepcopy(valid_state())
    state[section][field] = value
    with pytest.raises(ValueError):
        verify(state)


def test_async_standby_cannot_be_reported_as_synchronous():
    state = valid_state()
    state["replicas"][0]["sync_state"] = "async"
    with pytest.raises(ValueError, match="synchronous commit"):
        verify(state)


def test_restart_deadline_survives_process_boundary(tmp_path, monkeypatch):
    path = tmp_path / "restart-until"
    monkeypatch.setenv("RESTART_STATE_FILE", str(path))
    monkeypatch.setattr(restart.time, "time", lambda: 100)
    restart.record_restart()
    assert float(path.read_text()) == 130
    monkeypatch.setattr(restart.time, "time", lambda: 112)
    sleeps = []
    async def sleep(seconds):
        sleeps.append(seconds)
    monkeypatch.setattr(restart.asyncio, "sleep", sleep)
    asyncio.run(restart.wait_after_restart())
    assert sleeps == [18]
    assert not path.exists()


def test_expired_restart_deadline_does_not_delay_startup(tmp_path, monkeypatch):
    path = tmp_path / "restart-until"
    path.write_text("50")
    monkeypatch.setenv("RESTART_STATE_FILE", str(path))
    monkeypatch.setattr(restart.time, "time", lambda: 100)
    sleeps = []
    async def sleep(seconds):
        sleeps.append(seconds)
    monkeypatch.setattr(restart.asyncio, "sleep", sleep)
    asyncio.run(restart.wait_after_restart())
    assert sleeps == [0]
