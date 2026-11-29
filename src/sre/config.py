from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    anthropic_api_key: str = ""
    sre_llm_model: str = "claude-opus-5-5"
    sre_llm_effort: Literal["low", "medium", "high", "xhigh", "max"] = "high"

    sre_backend: Literal["simulated", "live"] = "simulated"
    sre_scenario: str = "checkout_db_pool_exhaustion"

    prometheus_url: str = "http://localhost:9090"
    elasticsearch_url: str = "http://localhost:9200"
    elasticsearch_index: str = "logs-*"
    jaeger_url: str = "http://localhost:16686"
    deploy_api_url: str = "http://localhost:8081"

    sre_retriever: Literal["memory", "qdrant"] = "memory"
    qdrant_url: str = "http://localhost:6333"
    qdrant_collection: str = "incident_knowledge"

    kafka_bootstrap: str = "localhost:9092"
    kafka_alerts_topic: str = "sre.alerts"
    kafka_results_topic: str = "sre.investigations"

    sre_tool_transport: Literal["direct", "mcp"] = "direct"

    sre_remediation_dry_run: bool = True
    sre_remediation_timeout_s: float = 30.0
    sre_audit_log: str = "data/audit/audit.jsonl"

    @property
    def llm_enabled(self) -> bool:
        return bool(self.anthropic_api_key)


@lru_cache
def get_settings() -> Settings:
    return Settings()
