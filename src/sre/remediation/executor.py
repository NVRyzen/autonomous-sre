"""Guarded remediation executor.

Safety controls, in the order they are applied:
  1. Least privilege  - per-action policy: allowed target services, max parameter bounds,
                        and which roles may approve it.
  2. Approval gate    - nothing runs until a human with an allowed role approves.
  3. Idempotency      - an action keyed by (kind, target, params) executes at most once.
  4. Timeout          - every execution is bounded by asyncio.wait_for.
  5. Verify/rollback  - post-execution health check; failure or timeout triggers the undo.
  6. Audit            - every transition is written to the hash-chained audit log.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from dataclasses import dataclass, field
from typing import Any

from sre.config import get_settings
from sre.models import RemediationAction
from sre.remediation.actions import HANDLERS, Handler
from sre.remediation.audit import AuditLog


@dataclass
class ActionPolicy:
    approver_roles: set[str]
    allowed_targets: set[str] | None = None  # None = any service
    max_replicas_delta: int | None = None
    auto_approve: bool = False


DEFAULT_POLICIES: dict[str, ActionPolicy] = {
    "page_oncall": ActionPolicy(approver_roles={"system"}, auto_approve=True),
    "restart_service": ActionPolicy(approver_roles={"sre", "oncall"}),
    "scale_service": ActionPolicy(approver_roles={"sre", "oncall"}, max_replicas_delta=4),
    "rollback_deployment": ActionPolicy(approver_roles={"sre", "oncall"}),
    "rollback_config": ActionPolicy(approver_roles={"sre"}),
}


class PolicyViolation(PermissionError):
    pass


@dataclass
class RemediationExecutor:
    audit: AuditLog
    policies: dict[str, ActionPolicy] = field(default_factory=lambda: dict(DEFAULT_POLICIES))
    handlers: dict[str, Handler] = field(default_factory=lambda: dict(HANDLERS))
    timeout_s: float = 30.0
    _completed: dict[str, dict[str, Any]] = field(default_factory=dict)

    @classmethod
    def from_settings(cls) -> RemediationExecutor:
        s = get_settings()
        return cls(audit=AuditLog(s.sre_audit_log), timeout_s=s.sre_remediation_timeout_s)

    @staticmethod
    def idempotency_key(a: RemediationAction) -> str:
        raw = json.dumps({"k": a.kind, "t": a.target, "p": a.params}, sort_keys=True, default=str)
        return hashlib.sha256(raw.encode()).hexdigest()[:16]

    def _check_policy(self, a: RemediationAction) -> ActionPolicy:
        policy = self.policies.get(a.kind)
        if policy is None or a.kind not in self.handlers:
            raise PolicyViolation(f"action kind '{a.kind}' is not permitted")
        if policy.allowed_targets is not None and a.target not in policy.allowed_targets:
            raise PolicyViolation(f"'{a.kind}' not permitted on target '{a.target}'")
        delta = a.params.get("replicas_delta")
        limit = policy.max_replicas_delta
        if limit is not None and delta is not None and abs(delta) > limit:
            raise PolicyViolation(f"replicas_delta {delta} exceeds limit {policy.max_replicas_delta}")
        return policy

    def propose(self, a: RemediationAction, incident_id: str) -> RemediationAction:
        policy = self._check_policy(a)
        self.audit.record("action.proposed", "agent", incident_id=incident_id, action=a.model_dump())
        if policy.auto_approve:
            a.status = "approved"
            self.audit.record("action.auto_approved", "system", incident_id=incident_id, action_id=a.id)
        return a

    def approve(self, a: RemediationAction, approver: str, role: str, incident_id: str) -> RemediationAction:
        policy = self._check_policy(a)
        if role not in policy.approver_roles:
            self.audit.record("action.approval_denied", approver, incident_id=incident_id,
                              action_id=a.id, role=role)
            raise PolicyViolation(f"role '{role}' may not approve '{a.kind}'")
        if a.status != "pending_approval":
            raise ValueError(f"action {a.id} is {a.status}, not pending approval")
        a.status = "approved"
        self.audit.record("action.approved", approver, incident_id=incident_id, action_id=a.id, role=role)
        return a

    def reject(self, a: RemediationAction, approver: str, incident_id: str,
               reason: str = "") -> RemediationAction:
        a.status = "rejected"
        self.audit.record("action.rejected", approver, incident_id=incident_id, action_id=a.id, reason=reason)
        return a

    async def execute(self, a: RemediationAction, incident_id: str, actor: str) -> RemediationAction:
        if a.status != "approved":
            raise PolicyViolation(f"action {a.id} is not approved (status={a.status})")
        self._check_policy(a)
        key = self.idempotency_key(a)
        if key in self._completed:
            self.audit.record("action.deduplicated", actor, incident_id=incident_id,
                              action_id=a.id, idempotency_key=key)
            a.status = "executed"
            return a

        handler = self.handlers[a.kind]
        self.audit.record("action.started", actor, incident_id=incident_id, action_id=a.id,
                          idempotency_key=key, dry_run=get_settings().sre_remediation_dry_run)
        result: dict[str, Any] = {}
        try:
            result = await asyncio.wait_for(handler.execute(a.target, a.params), self.timeout_s)
            healthy = await asyncio.wait_for(handler.verify(a.target, a.params, result), self.timeout_s)
            if not healthy:
                raise RuntimeError("post-remediation health check failed")
        except Exception as exc:
            reason = "timeout" if isinstance(exc, TimeoutError) else str(exc)
            self.audit.record("action.failed", actor, incident_id=incident_id, action_id=a.id, error=reason)
            try:
                await asyncio.wait_for(handler.rollback(a.target, a.params, result), self.timeout_s)
                a.status = "rolled_back"
                self.audit.record("action.rolled_back", actor, incident_id=incident_id, action_id=a.id)
            except Exception as rb_exc:
                a.status = "failed"
                self.audit.record("action.rollback_failed", actor, incident_id=incident_id,
                                  action_id=a.id, error=str(rb_exc))
            return a

        self._completed[key] = result
        a.status = "executed"
        self.audit.record("action.executed", actor, incident_id=incident_id, action_id=a.id, result=result)
        return a
