import asyncio
import json

import pytest

from sre.models import RemediationAction
from sre.remediation.audit import AuditLog
from sre.remediation.executor import PolicyViolation, RemediationExecutor


class FlakyHandler:
    def __init__(self, delay=0.0, healthy=True):
        self.delay, self.healthy = delay, healthy
        self.executed = self.rolled_back = 0

    async def execute(self, target, params):
        await asyncio.sleep(self.delay)
        self.executed += 1
        return {"ok": True}

    async def rollback(self, target, params, result):
        self.rolled_back += 1

    async def verify(self, target, params, result):
        return self.healthy


def make(tmp_path, handler=None, timeout=1.0):
    ex = RemediationExecutor(audit=AuditLog(tmp_path / "audit.jsonl"), timeout_s=timeout)
    if handler:
        ex.handlers["restart_service"] = handler
    return ex


def action(**kw):
    return RemediationAction(kind=kw.pop("kind", "restart_service"), target="checkout", **kw)


async def test_requires_approval(tmp_path):
    ex = make(tmp_path)
    a = ex.propose(action(), "inc-1")
    assert a.status == "pending_approval"
    with pytest.raises(PolicyViolation):
        await ex.execute(a, "inc-1", "bob")


async def test_role_least_privilege(tmp_path):
    ex = make(tmp_path)
    a = ex.propose(action(kind="rollback_config"), "inc-1")
    with pytest.raises(PolicyViolation):
        ex.approve(a, "dev", role="oncall", incident_id="inc-1")  # config rollback is sre-only
    ex.approve(a, "alice", role="sre", incident_id="inc-1")
    assert a.status == "approved"


async def test_unknown_action_and_param_bounds_rejected(tmp_path):
    ex = make(tmp_path)
    with pytest.raises(PolicyViolation):
        ex.propose(action(kind="drop_database"), "inc-1")
    with pytest.raises(PolicyViolation):
        ex.propose(action(kind="scale_service", params={"replicas_delta": 50}), "inc-1")


async def test_idempotent_execution(tmp_path):
    h = FlakyHandler()
    ex = make(tmp_path, h)
    for _ in range(2):
        a = ex.propose(action(), "inc-1")
        ex.approve(a, "alice", "sre", "inc-1")
        await ex.execute(a, "inc-1", "alice")
        assert a.status == "executed"
    assert h.executed == 1


async def test_timeout_triggers_rollback(tmp_path):
    h = FlakyHandler(delay=0.5)
    ex = make(tmp_path, h, timeout=0.05)
    a = ex.propose(action(), "inc-1")
    ex.approve(a, "alice", "sre", "inc-1")
    await ex.execute(a, "inc-1", "alice")
    assert a.status == "rolled_back" and h.rolled_back == 1


async def test_failed_health_check_triggers_rollback(tmp_path):
    h = FlakyHandler(healthy=False)
    ex = make(tmp_path, h)
    a = ex.propose(action(), "inc-1")
    ex.approve(a, "alice", "sre", "inc-1")
    await ex.execute(a, "inc-1", "alice")
    assert a.status == "rolled_back"


async def test_audit_chain_detects_tampering(tmp_path):
    ex = make(tmp_path, FlakyHandler())
    a = ex.propose(action(), "inc-1")
    ex.approve(a, "alice", "sre", "inc-1")
    await ex.execute(a, "inc-1", "alice")
    log = ex.audit
    assert [e["event"] for e in log.entries()] == [
        "action.proposed", "action.approved", "action.started", "action.executed"]
    assert log.verify_chain()

    lines = log.path.read_text().splitlines()
    rec = json.loads(lines[1])
    rec["actor"] = "mallory"
    lines[1] = json.dumps(rec)
    log.path.write_text("\n".join(lines) + "\n")
    assert not log.verify_chain()
