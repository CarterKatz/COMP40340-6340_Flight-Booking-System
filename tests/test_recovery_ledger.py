import json
from types import SimpleNamespace

import httpx
import pytest

from experiments.recovery import Ledger, reconcile, run, guarded_worker


def test_acknowledgement_is_persisted_before_ledger_closes(tmp_path):
    path = tmp_path / "ledger.jsonl"
    ledger = Ledger(path)
    try:
        ledger.add("intent", payload={"idempotency_key":"original", "hold_id":"h1"})
        ledger.add("ack", body={"booking_id":"b1", "status":"confirmed"})
        saved = [json.loads(line) for line in path.read_text().splitlines()]
        assert saved[0]["payload"]["idempotency_key"] == "original"
        assert saved[1]["body"]["booking_id"] == "b1"
        assert saved[0]["monotonic"] <= saved[1]["monotonic"]
    finally:
        ledger.close()


@pytest.mark.parametrize("status,body,missing,changed", [
    (200, {"booking_id":"b1", "status":"confirmed"}, [], []),
    (404, {}, ["b1"], []),
    (200, {"booking_id":"b1", "status":"cancelled"}, [], ["b1"]),
])
def test_reconciliation_detects_lost_or_changed_confirmations(status, body, missing, changed):
    expected = {"booking_id":"b1", "status":"confirmed"}
    events = [dict(kind="ack", body=expected, payload={"idempotency_key":"original"})]
    with httpx.Client(base_url="http://test", transport=httpx.MockTransport(
            lambda request: httpx.Response(status, json=body))) as client:
        report = reconcile(events, client)
    assert report["acknowledged_unique"] == 1
    assert report["lost_confirmed"] == missing
    assert report["changed_confirmed"] == changed


def test_unknown_outcome_reuses_original_payload_and_key():
    payload = dict(hold_id="h1", idempotency_key="original", passengers=[{"name":"Ada"}], payment_token="tok_ok_test")
    events = [dict(kind="intent", payload=payload)]
    def answer(request):
        assert request.method == "POST" and request.url.path == "/bookings"
        assert json.loads(request.content) == payload
        return httpx.Response(201, json={"booking_id":"b1"})
    with httpx.Client(base_url="http://test", transport=httpx.MockTransport(answer)) as client:
        report = reconcile(events, client)
    assert report["acknowledged_unique"] == 0
    assert report["unknown_resolved_confirmed"] == [{"key":"original", "booking_id":"b1"}]
    assert report["lost_confirmed"] == report["unresolved"] == []


def test_failure_injection_refuses_non_recovery_projects(tmp_path):
    with pytest.raises(ValueError, match="isolated"):
        run(SimpleNamespace(project="flight-booking", output=tmp_path / "out"))
    assert not (tmp_path / "out").exists()


def test_worker_failure_stops_the_experiment(tmp_path, monkeypatch):
    import threading
    import experiments.recovery as module
    ledger=Ledger(tmp_path/"ledger.jsonl")
    stop=threading.Event()
    def fail(*args):
        raise OSError("ledger disk unavailable")
    monkeypatch.setattr(module,"worker",fail)
    try:
        guarded_worker(0,None,ledger,stop)
        assert stop.is_set()
        assert "ledger disk unavailable" in ledger.fatal_errors[0]
    finally:
        ledger.close()
