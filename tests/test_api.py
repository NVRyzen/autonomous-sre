from fastapi.testclient import TestClient

from sre.tools.simulated import load_scenario


def test_incident_lifecycle(audit_path):
    from sre.api.app import app, service
    from sre.remediation.executor import RemediationExecutor

    service.executor = RemediationExecutor.from_settings()
    client = TestClient(app)
    sc = load_scenario("payments_bad_deploy")
    alert = {**sc["alert"], "scenario": "payments_bad_deploy"}

    r = client.post("/incidents/sync", json=alert)
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "diagnosed"
    assert body["report"]["root_cause"]["service"] == "payments"
    incident_id = body["incident_id"]

    rollback = next(a for a in body["actions"] if a["kind"] == "rollback_deployment")
    assert rollback["status"] == "pending_approval"
    assert rollback["params"]["to_version"] == "v2.3.7"

    # wrong role is refused
    r = client.post(f"/incidents/{incident_id}/actions/{rollback['id']}/approve",
                    json={"approver": "intern", "role": "viewer"})
    assert r.status_code == 403

    r = client.post(f"/incidents/{incident_id}/actions/{rollback['id']}/approve",
                    json={"approver": "alice", "role": "oncall"})
    assert r.status_code == 200 and r.json()["status"] == "executed"

    assert "payments" in client.get(f"/incidents/{incident_id}/report.md").text
    audit = client.get("/audit").json()
    assert audit["chain_valid"]
    assert "action.executed" in [e["event"] for e in audit["entries"]]


def test_duplicate_alert_is_deduplicated(audit_path):
    from sre.api.app import app

    client = TestClient(app)
    alert = {**load_scenario("users_disk_full")["alert"], "id": "alert-dup-1",
             "scenario": "users_disk_full"}
    a = client.post("/incidents/sync", json=alert).json()["incident_id"]
    b = client.post("/incidents/sync", json=alert).json()["incident_id"]
    assert a == b
