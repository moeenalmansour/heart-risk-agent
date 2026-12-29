import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    llm_base_url: str
    llm_model: str
    risk_api_url: str
    prompt_style: str
    answer_mode: str
    max_input_chars: int
    max_history_messages: int
    max_output_tokens: int
    max_tool_calls: int
    llm_timeout_seconds: float


def load_settings() -> Settings:
    """Read the settings from environment variables (set in k8s/agent/deployment.yaml)."""
    return Settings(
        # Any OpenAI-compatible server: vLLM in the cluster, Ollama in CI and on laptops.
        llm_base_url=os.getenv("LLM_BASE_URL", "http://localhost:11434/v1").rstrip("/"),
        llm_model=os.getenv("LLM_MODEL", "qwen2.5:1.5b"),
        risk_api_url=os.getenv("RISK_API_URL", "http://localhost:8000").rstrip("/"),
        # "verbose" = full prompt with code table and examples (best quality, docs/COST.md),
        # "compact" = short prompt (we measured it and did not keep it)
        prompt_style=os.getenv("PROMPT_STYLE", "verbose"),
        # After a prediction: "template" = we fill a bilingual template (the FinOps
        # optimisation, docs/COST.md), "llm" = a second LLM call writes the answer (before)
        answer_mode=os.getenv("ANSWER_MODE", "template"),
        max_input_chars=int(os.getenv("MAX_INPUT_CHARS", "2000")),
        max_history_messages=int(os.getenv("MAX_HISTORY_MESSAGES", "10")),
        max_output_tokens=int(os.getenv("MAX_OUTPUT_TOKENS", "300")),
        max_tool_calls=int(os.getenv("MAX_TOOL_CALLS", "3")),
        llm_timeout_seconds=float(os.getenv("LLM_TIMEOUT_SECONDS", "120")),
    )
