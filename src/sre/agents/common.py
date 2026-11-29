from __future__ import annotations

import time

from langchain_core.runnables import RunnableConfig

from sre.tools.base import ObservabilityTools


def tools_from(config: RunnableConfig) -> ObservabilityTools:
    return config["configurable"]["tools"]


def stamp(state: dict, msg: str) -> str:
    return f"+{time.monotonic() - state.get('started_at', time.monotonic()):6.2f}s  {msg}"
