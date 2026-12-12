"""Environment configuration loader with multi-provider auto-detection."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse
from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent.parent
ENV_PATH = ROOT_DIR / ".env"

PROVIDER_DEFAULT_URLS = {
    "openai": "https://api.openai.com/v1",
    "anthropic": "https://api.anthropic.com",
    "gemini": "https://generativelanguage.googleapis.com/v1beta",
}


@dataclass
class Settings:
    llm_provider: str
    resolved_provider: str
    llm_api_key: str
    llm_base_url: str
    llm_model: str
    llm_temperature: float
    bocha_api_key: str
    bocha_base_url: str
    bocha_freshness: str
    bocha_count: int
    app_host: str
    app_port: int
    env_exists: bool

    def public_dict(self) -> dict:
        return {
            "env_path": str(ENV_PATH),
            "env_exists": self.env_exists,
            "llm_provider": self.llm_provider,
            "resolved_provider": self.resolved_provider,
            "llm_configured": bool(self.llm_api_key),
            "llm_api_key_masked": mask_secret(self.llm_api_key),
            "llm_base_url": self.llm_base_url,
            "llm_model": self.llm_model,
            "llm_temperature": self.llm_temperature,
            "bocha_configured": bool(self.bocha_api_key),
            "bocha_api_key_masked": mask_secret(self.bocha_api_key),
            "bocha_base_url": self.bocha_base_url,
            "bocha_freshness": self.bocha_freshness,
            "bocha_count": self.bocha_count,
        }


def mask_secret(value: str) -> str:
    if not value:
        return ""
    if len(value) <= 8:
        return "*" * len(value)
    return f"{value[:4]}...{value[-4:]}"


def detect_provider(provider: str, base_url: str, model: str) -> str:
    """Resolve explicit or auto-detected LLM protocol: openai | anthropic | gemini."""
    p = (provider or "auto").strip().lower()
    if p in {"openai", "openai_compatible", "deepseek", "qwen", "glm", "moonshot", "doubao"}:
        return "openai"
    if p in {"anthropic", "claude"}:
        return "anthropic"
    if p in {"gemini", "google"}:
        return "gemini"

    url_lower = (base_url or "").lower()
    model_lower = (model or "").lower()
    if "anthropic.com" in url_lower:
        return "anthropic"
    if "generativelanguage.googleapis.com" in url_lower:
        return "gemini"
    if not url_lower:
        if model_lower.startswith("claude"):
            return "anthropic"
        if model_lower.startswith("gemini"):
            return "gemini"
    return "openai"


def normalize_base_url(resolved_provider: str, base_url: str) -> str:
    url = (base_url or "").strip().rstrip("/")
    if not url:
        return PROVIDER_DEFAULT_URLS.get(resolved_provider, PROVIDER_DEFAULT_URLS["openai"])
    if resolved_provider == "openai":
        for suffix in ("/chat/completions", "/responses"):
            if url.endswith(suffix):
                url = url[: -len(suffix)].rstrip("/")
        if urlparse(url).path in ("", "/"):
            url = f"{url}/v1"
    elif resolved_provider == "anthropic":
        if url.endswith("/v1/messages"):
            url = url[: -len("/v1/messages")].rstrip("/")
    return url


def normalize_bocha_url(base_url: str) -> str:
    url = (base_url or "").strip().rstrip("/")
    if not url:
        return "https://api.bochaai.com/v1/web-search"
    if url.endswith("/web-search"):
        return url
    if url.endswith("/v1"):
        return f"{url}/web-search"
    return f"{url}/v1/web-search"


def load_settings() -> Settings:
    """Reload .env from project root and return current Settings."""
    env_exists = ENV_PATH.exists()
    if env_exists:
        load_dotenv(ENV_PATH, override=True)

    raw_provider = os.getenv("LLM_PROVIDER", "auto").strip() or "auto"
    raw_model = (
        os.getenv("LLM_MODEL")
        or os.getenv("LLM_MODEL_NAME")
        or os.getenv("OPENAI_MODEL")
        or "deepseek-chat"
    ).strip() or "deepseek-chat"
    raw_base_url = (
        os.getenv("LLM_BASE_URL")
        or os.getenv("OPENAI_BASE_URL")
        or ""
    ).strip()
    raw_api_key = (
        os.getenv("LLM_API_KEY")
        or os.getenv("OPENAI_API_KEY")
        or os.getenv("DEEPSEEK_API_KEY")
        or os.getenv("ANTHROPIC_API_KEY")
        or os.getenv("GEMINI_API_KEY")
        or ""
    ).strip()
    resolved = detect_provider(raw_provider, raw_base_url, raw_model)
    norm_url = normalize_base_url(resolved, raw_base_url)

    try:
        temp = float(os.getenv("LLM_TEMPERATURE", "0.7"))
    except ValueError:
        temp = 0.7

    try:
        bocha_count = max(1, min(20, int(os.getenv("BOCHA_COUNT", "6"))))
    except ValueError:
        bocha_count = 6

    try:
        app_port = int(os.getenv("APP_PORT", "8000"))
    except ValueError:
        app_port = 8000

    raw_bocha_url = (
        os.getenv("BOCHA_BASE_URL")
        or os.getenv("BOCHA__BASE_URL")
        or "https://api.bochaai.com/v1/web-search"
    ).strip()

    return Settings(
        llm_provider=raw_provider,
        resolved_provider=resolved,
        llm_api_key=raw_api_key,
        llm_base_url=norm_url,
        llm_model=raw_model,
        llm_temperature=temp,
        bocha_api_key=os.getenv("BOCHA_API_KEY", "").strip(),
        bocha_base_url=normalize_bocha_url(raw_bocha_url),
        bocha_freshness=os.getenv("BOCHA_FRESHNESS", "oneWeek").strip() or "oneWeek",
        bocha_count=bocha_count,
        app_host=os.getenv("APP_HOST", "127.0.0.1").strip() or "127.0.0.1",
        app_port=app_port,
        env_exists=env_exists,
    )
