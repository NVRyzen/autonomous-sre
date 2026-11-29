import os

import pytest

# Tests are hermetic: simulated backends, no LLM calls, dry-run remediation.
os.environ["ANTHROPIC_API_KEY"] = ""
os.environ["SRE_BACKEND"] = "simulated"
os.environ["SRE_TOOL_TRANSPORT"] = "direct"
os.environ["SRE_RETRIEVER"] = "memory"
os.environ["SRE_REMEDIATION_DRY_RUN"] = "true"


@pytest.fixture
def audit_path(tmp_path, monkeypatch):
    p = tmp_path / "audit.jsonl"
    monkeypatch.setenv("SRE_AUDIT_LOG", str(p))
    from sre.config import get_settings

    get_settings.cache_clear()
    return p
