"""Model access for all agents (LlmPort). LangChain ChatOpenAI against the configured
OpenAI-compatible endpoint (BOQ_LLM_*), structured Pydantic output, one retry, SQLite cache and
local usage log. No BoQ content is logged; tracing stays local (no LangSmith upload).

Without a key or model, `NullLlm` is used: every agent then runs its deterministic fallback, so
tests and demos need no model at all.
"""

from __future__ import annotations

import hashlib
import logging
import os
import sqlite3
import threading
import time
from collections import defaultdict
from datetime import UTC, datetime
from typing import Literal, TypeVar

from pydantic import BaseModel, SecretStr, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict

from ..config import PROJECT_ROOT, get_settings

logger = logging.getLogger("boq.agents.llm")
T = TypeVar("T", bound=BaseModel)
PROMPT_VERSION = "agents-1"

# Keep LangChain tracing local: never send traces to LangSmith from this application.
os.environ["LANGCHAIN_TRACING_V2"] = "false"
os.environ["LANGSMITH_TRACING"] = "false"

SCHEMA = """
CREATE TABLE IF NOT EXISTS agent_llm_cache (
    cache_key TEXT PRIMARY KEY,
    answer_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS agent_llm_usage (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    phase TEXT NOT NULL,
    role TEXT NOT NULL,
    tokens_in INTEGER NOT NULL,
    tokens_out INTEGER NOT NULL,
    cache_hit INTEGER NOT NULL,
    ms INTEGER NOT NULL,
    created_at TEXT NOT NULL
);
"""


class LlmSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="BOQ_LLM_", env_file=PROJECT_ROOT / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    api_key: SecretStr | None = None
    base_url: str = "https://router.huggingface.co/v1"
    model: str = ""
    timeout_seconds: float = 90
    max_parallel: int = 4
    structured_method: Literal["function_calling", "json_mode", "json_schema"] = "function_calling"
    agents: Literal["auto", "off"] = "auto"   # BOQ_LLM_AGENTS=off forces the deterministic path

    @property
    def configured(self) -> bool:
        key = self.api_key.get_secret_value().strip() if self.api_key else ""
        return self.agents == "auto" and bool(key) and bool(self.model.strip())


def _connect() -> sqlite3.Connection:
    path = get_settings().database_path
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.executescript(SCHEMA)
    return connection


class Meter:
    """Per-run counters, also persisted (without content) in agent_llm_usage."""

    def __init__(self) -> None:
        self.phase = "setup"
        self.calls = 0
        self.tokens_in = 0
        self.tokens_out = 0
        self.cache_hits = 0
        self.by_role: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0, 0])
        self._lock = threading.Lock()

    def record(self, role: str, tokens_in: int, tokens_out: int, cache_hit: bool, ms: int) -> None:
        with self._lock:
            self.calls += 0 if cache_hit else 1
            self.tokens_in += tokens_in
            self.tokens_out += tokens_out
            self.cache_hits += int(cache_hit)
            row = self.by_role[f"{self.phase}:{role}"]
            row[0] += 0 if cache_hit else 1
            row[1] += tokens_in
            row[2] += tokens_out
            row[3] += int(cache_hit)
        try:
            with _connect() as connection:
                connection.execute(
                    "INSERT INTO agent_llm_usage (phase, role, tokens_in, tokens_out, cache_hit, ms, created_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (self.phase, role, tokens_in, tokens_out, int(cache_hit), ms, datetime.now(UTC).isoformat()),
                )
        except sqlite3.Error:
            logger.warning("usage_not_recorded role=%s", role)


class NullLlm:
    """No model configured: every call is 'discarded', agents use their deterministic path."""

    available = False

    def __init__(self) -> None:
        self.meter = Meter()

    def structured(self, role: str, schema: type[T], system: str, user: str) -> T | None:
        return None


class LangChainLlm:
    available = True

    def __init__(self, settings: LlmSettings) -> None:
        from langchain_openai import ChatOpenAI  # imported lazily: tests without a model never load it

        self.settings = settings
        self.meter = Meter()
        self._chat = ChatOpenAI(
            model=settings.model,
            base_url=settings.base_url,
            api_key=settings.api_key.get_secret_value() if settings.api_key else None,
            timeout=settings.timeout_seconds,
            temperature=0,
            max_retries=1,
        )

    def _key(self, role: str, schema: type[BaseModel], system: str, user: str) -> str:
        payload = "\x1f".join([PROMPT_VERSION, self.settings.model, role, schema.__name__, system, user])
        return hashlib.sha256(payload.encode()).hexdigest()

    def structured(self, role: str, schema: type[T], system: str, user: str) -> T | None:
        key = self._key(role, schema, system, user)
        started = time.perf_counter()
        with _connect() as connection:
            row = connection.execute("SELECT answer_json FROM agent_llm_cache WHERE cache_key = ?", (key,)).fetchone()
        if row:
            try:
                answer = schema.model_validate_json(row[0])
                self.meter.record(role, 0, 0, True, 0)
                return answer
            except ValidationError:
                pass
        runnable = self._chat.with_structured_output(schema, method=self.settings.structured_method, include_raw=True)
        messages = [("system", system), ("user", user)]
        for attempt in (1, 2):
            try:
                result = runnable.invoke(messages)
            except Exception as error:  # noqa: BLE001 - transport/provider errors must not stop the run
                logger.warning("llm_call_failed role=%s kind=%s", role, type(error).__name__)
                return None
            usage = getattr(result.get("raw"), "usage_metadata", None) or {}
            ms = int((time.perf_counter() - started) * 1000)
            self.meter.record(role, int(usage.get("input_tokens", 0)), int(usage.get("output_tokens", 0)), False, ms)
            parsed = result.get("parsed")
            if isinstance(parsed, schema):
                with _connect() as connection:
                    connection.execute(
                        "INSERT OR REPLACE INTO agent_llm_cache (cache_key, answer_json, created_at) VALUES (?, ?, ?)",
                        (key, parsed.model_dump_json(), datetime.now(UTC).isoformat()),
                    )
                return parsed
            logger.info("llm_answer_invalid role=%s attempt=%d", role, attempt)
        logger.warning("llm_answer_discarded role=%s", role)
        return None


def make_llm() -> NullLlm | LangChainLlm:
    settings = LlmSettings()
    return LangChainLlm(settings) if settings.configured else NullLlm()


def usage_rows() -> list[dict]:
    with _connect() as connection:
        rows = connection.execute(
            "SELECT phase, role, SUM(1 - cache_hit), SUM(tokens_in), SUM(tokens_out), SUM(cache_hit), SUM(ms) "
            "FROM agent_llm_usage GROUP BY phase, role ORDER BY phase, role"
        ).fetchall()
    keys = ("phase", "role", "calls", "tokens_in", "tokens_out", "cache_hits", "ms")
    return [dict(zip(keys, row, strict=True)) for row in rows]
