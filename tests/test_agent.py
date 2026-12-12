"""Self-checks and API tests for the Maobidao Skill Agent."""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from backend.app import app
from backend.config import (
    Settings,
    detect_provider,
    load_settings,
    normalize_base_url,
    normalize_bocha_url,
)
from backend.llm_client import MAX_TOOL_ROUNDS, stream_agent_chat
from backend.skills_loader import (
    build_system_prompt,
    load_skill_bundle,
    search_past_articles,
)


def test_provider_and_url_normalization() -> None:
    assert detect_provider("auto", "https://api.deepseek.com", "deepseek-chat") == "openai"
    assert detect_provider("auto", "https://api.anthropic.com", "claude-sonnet-4-5") == "anthropic"
    assert detect_provider("auto", "", "gemini-2.5-flash") == "gemini"
    assert detect_provider("auto", "https://openrouter.ai/api/v1", "anthropic/claude-3.7-sonnet") == "openai"

    assert normalize_base_url("openai", "https://api.deepseek.com") == "https://api.deepseek.com/v1"
    assert normalize_base_url("openai", "https://api.openai.com/v1/chat/completions") == "https://api.openai.com/v1"
    assert normalize_base_url("openai", "https://open.bigmodel.cn/api/paas/v4") == "https://open.bigmodel.cn/api/paas/v4"
    assert normalize_bocha_url("https://api.bochaai.com") == "https://api.bochaai.com/v1/web-search"
    assert normalize_bocha_url("https://api.bochaai.com/v1/web-search") == "https://api.bochaai.com/v1/web-search"


def test_skills_and_archive() -> None:
    bundle = load_skill_bundle()
    assert bundle["name"] == "maobidao"
    assert len(bundle["references"]) == 3

    prompt = build_system_prompt(mode="night_report", enable_search=True)
    assert "猫笔刀" in prompt and "bocha_web_search" in prompt

    hits = search_past_articles("恒生科技", limit=3)
    assert len(hits) >= 1
    assert any("恒生科技" in h["snippet"] or "恒生科技" in h["title"] for h in hits)


def test_api_endpoints_and_mocked_search() -> None:
    client = TestClient(app)
    r_health = client.get("/api/health")
    assert r_health.status_code == 200 and r_health.json()["ok"] is True

    r_cfg = client.get("/api/config")
    assert r_cfg.status_code == 200
    assert "resolved_provider" in r_cfg.json()

    r_skills = client.get("/api/skills")
    assert r_skills.status_code == 200
    assert r_skills.json()["corpus"]["article_count"] == 66

    r_root = client.get("/")
    assert r_root.status_code == 200
    assert "text/html" in r_root.headers["content-type"]

    mock_bocha = {
        "query": "A股",
        "freshness": "oneDay",
        "count": 1,
        "results": [
            {
                "title": "A股收盘快讯",
                "url": "https://example.com/a",
                "snippet": "成交额1.6万亿",
                "site_name": "财经网",
                "date_published": "2026-12-12",
            }
        ],
    }
    with patch("backend.app.bocha_web_search", new=AsyncMock(return_value=mock_bocha)):
        r_search = client.post("/api/search", json={"query": "A股", "freshness": "oneDay"})
        assert r_search.status_code == 200
        assert r_search.json()["results"][0]["title"] == "A股收盘快讯"


def test_chat_sse_stream_mocked() -> None:
    client = TestClient(app)

    async def fake_stream(**kwargs):
        yield {"type": "tool_start", "tool": "bocha_web_search", "query": "A股", "freshness": "oneDay"}
        yield {"type": "delta", "content": "今天大盘走得挺憋屈。"}
        yield {"type": "done", "provider": "openai", "model": "deepseek-chat", "citations": [], "archive_hits": []}

    with patch("backend.app.stream_agent_chat", side_effect=fake_stream):
        r = client.post(
            "/api/chat",
            json={
                "messages": [{"role": "user", "content": "写个夜报"}],
                "mode": "night_report",
                "llm_api_key": "sk-test",
            },
        )
        assert r.status_code == 200
        events = [
            json.loads(line[5:].strip())
            for line in r.text.splitlines()
            if line.startswith("data:")
        ]
        assert any(e["type"] == "delta" and "今天大盘" in e["content"] for e in events)
        assert events[-1]["type"] == "done"


def test_max_tool_rounds_still_generates_final_answer() -> None:
    """Regression: exhausting MAX_TOOL_ROUNDS must still force a final text generation turn."""
    import asyncio

    seen_payloads: list[dict] = []

    class FakeStreamResp:
        def __init__(self, lines: list[str]) -> None:
            self._lines = lines
            self.status_code = 200

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def aiter_lines(self):
            for ln in self._lines:
                yield ln

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        def stream(self, method, url, headers=None, json=None):
            seen_payloads.append(json)
            has_tool_history = any(m.get("role") == "tool" for m in json.get("messages", []))
            if json.get("tools") or has_tool_history:
                chunk = {
                    "choices": [
                        {
                            "delta": {
                                "tool_calls": [
                                    {
                                        "index": 0,
                                        "id": f"call_{len(seen_payloads)}",
                                        "function": {
                                            "name": "bocha_web_search",
                                            "arguments": '{"query": "A股"}',
                                        },
                                    }
                                ]
                            }
                        }
                    ]
                }
                return FakeStreamResp([f"data: {json_dumps(chunk)}", "data: [DONE]"])
            chunk = {"choices": [{"delta": {"content": "今天大盘也就那样，今晚就这些。"}}]}
            return FakeStreamResp([f"data: {json_dumps(chunk)}", "data: [DONE]"])

    def json_dumps(obj):
        return json.dumps(obj, ensure_ascii=False)

    fake_settings = Settings(
        llm_provider="openai",
        resolved_provider="openai",
        llm_api_key="sk-test",
        llm_base_url="https://api.example.com/v1",
        llm_model="test-model",
        llm_temperature=0.7,
        bocha_api_key="bocha-test",
        bocha_base_url="https://api.bochaai.com/v1/web-search",
        bocha_freshness="oneDay",
        bocha_count=3,
        app_host="127.0.0.1",
        app_port=8000,
        env_exists=True,
    )
    mock_bocha = {
        "query": "A股",
        "freshness": "oneDay",
        "count": 1,
        "results": [{"title": "快讯", "url": "https://x.com", "snippet": "内容", "site_name": "网", "date_published": "2026-12-12"}],
    }

    async def run():
        events = []
        with patch("backend.llm_client.httpx.AsyncClient", FakeClient), patch(
            "backend.llm_client.bocha_web_search", new=AsyncMock(return_value=mock_bocha)
        ):
            async for ev in stream_agent_chat(
                messages=[{"role": "user", "content": "写夜报"}],
                system_prompt="sys",
                settings=fake_settings,
                enable_search=True,
            ):
                events.append(ev)
        return events

    events = asyncio.run(run())
    deltas = "".join(e["content"] for e in events if e["type"] == "delta")
    assert len(seen_payloads) == MAX_TOOL_ROUNDS + 1
    assert "tools" not in seen_payloads[-1]
    assert "今天大盘也就那样" in deltas


if __name__ == "__main__":
    s = load_settings()
    test_provider_and_url_normalization()
    test_skills_and_archive()
    test_api_endpoints_and_mocked_search()
    test_chat_sse_stream_mocked()
    test_max_tool_rounds_still_generates_final_answer()
    print(
        f"All backend & API tests passed. "
        f"(.env exists={s.env_exists}, resolved_provider={s.resolved_provider}, model={s.llm_model})"
    )
