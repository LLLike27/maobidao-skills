"""Bocha Web Search API async client."""

from __future__ import annotations

import httpx

from .config import Settings


async def bocha_web_search(
    query: str,
    settings: Settings,
    freshness: str | None = None,
    count: int | None = None,
) -> dict:
    """Execute a Bocha web search and return normalized citations."""
    if not settings.bocha_api_key:
        raise RuntimeError("BOCHA_API_KEY is not configured in .env")

    payload = {
        "query": query.strip(),
        "freshness": freshness or settings.bocha_freshness or "oneWeek",
        "summary": True,
        "count": count or settings.bocha_count or 6,
    }
    headers = {
        "Authorization": f"Bearer {settings.bocha_api_key}",
        "Content-Type": "application/json",
    }

    async with httpx.AsyncClient(timeout=25.0) as client:
        resp = await client.post(settings.bocha_base_url, json=payload, headers=headers)
        if resp.status_code >= 400:
            raise RuntimeError(f"Bocha HTTP {resp.status_code}: {resp.text[:300]}")
        data = resp.json()

    if isinstance(data, dict) and data.get("code") not in (None, 200):
        raise RuntimeError(f"Bocha API error {data.get('code')}: {data.get('msg') or data}")

    root = data.get("data", data) if isinstance(data, dict) else {}
    web_pages = (root.get("webPages") or {}).get("value") or []

    results = []
    for item in web_pages:
        raw_snippet = (item.get("summary") or item.get("snippet") or "").strip()
        results.append(
            {
                "title": item.get("name") or "",
                "url": item.get("url") or "",
                "snippet": raw_snippet[:800] + ("…" if len(raw_snippet) > 800 else ""),
                "site_name": item.get("siteName") or "",
                "date_published": item.get("datePublished") or "",
            }
        )

    return {
        "query": payload["query"],
        "freshness": payload["freshness"],
        "count": len(results),
        "results": results,
    }


def format_search_for_llm(search_resp: dict) -> str:
    """Format Bocha search output into concise grounded context for the LLM."""
    results = search_resp.get("results") or []
    if not results:
        return f"搜索关键词「{search_resp.get('query', '')}」未返回相关网页结果。"
    lines = [f"博查联网搜索结果（query={search_resp.get('query')}, freshness={search_resp.get('freshness')}）："]
    for i, item in enumerate(results, 1):
        date_part = f" [{item['date_published'][:10]}]" if item.get("date_published") else ""
        site_part = f" ({item['site_name']})" if item.get("site_name") else ""
        lines.append(
            f"[{i}] {item['title']}{site_part}{date_part}\n"
            f"URL: {item['url']}\n"
            f"摘要: {item['snippet'][:550]}"
        )
    return "\n\n".join(lines)
