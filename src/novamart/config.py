"""Runtime settings, read from environment variables (.env in containers)."""
from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "Test_Candidate_Pack"


@dataclass(frozen=True)
class Settings:
    project_endpoint: str
    model_name: str
    agent_name: str
    vector_store_name: str
    orders_path: Path
    policy_files: tuple[Path, ...]
    prompt_path: Path
    escalation_log_path: Path
    refusal_log_path: Path
    include_search_results: bool
    max_message_chars: int = 1000
    max_turns: int = 20
    max_output_tokens: int = 2000
    max_tool_rounds: int = 4
    request_timeout_s: float = 60.0
    off_topic_strike_limit: int = 3
    tracing: str = "off"
    capture_content: bool = False
    session_db_path: Path | None = None


def _required(env: Mapping[str, str], key: str) -> str:
    value = env.get(key, "").strip()
    if not value:
        raise RuntimeError(f"Missing required environment variable {key}")
    return value


def load_settings(env: Mapping[str, str] | None = None) -> Settings:
    env = os.environ if env is None else env
    return Settings(
        project_endpoint=_required(env, "FOUNDRY_PROJECT_ENDPOINT"),
        model_name=_required(env, "FOUNDRY_MODEL_NAME"),
        agent_name=env.get("FOUNDRY_AGENT_NAME", "novamart-support-agent"),
        vector_store_name=env.get("NOVAMART_VECTOR_STORE", "novamart-policies"),
        orders_path=DATA_DIR / "orders.json",
        policy_files=(
            DATA_DIR / "returns_policy.pdf",
            DATA_DIR / "warranty_policy.pdf",
            DATA_DIR / "shipping_faq.docx",
        ),
        prompt_path=ROOT / "prompts" / "system.md",
        escalation_log_path=ROOT / "escalations.log",
        refusal_log_path=ROOT / "logs" / "refusals.jsonl",
        include_search_results=env.get("FOUNDRY_INCLUDE_SEARCH_RESULTS", "true").lower() == "true",
        tracing=env.get("NOVAMART_TRACING", "off").strip().lower(),
        session_db_path=Path(env["NOVAMART_SESSION_DB"]) if env.get("NOVAMART_SESSION_DB") else None,
        capture_content=env.get("OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT", "false").strip().lower() == "true",
    )
