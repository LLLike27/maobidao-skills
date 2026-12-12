"""Unified streaming + tool-calling client for OpenAI-compatible, Anthropic, and Gemini APIs."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator

import httpx

from .bocha_client import bocha_web_search, format_search_for_llm
from .config import Settings
from .skills_loader import search_past_articles

MAX_TOOL_ROUNDS = 2


def build_flattened_messages(
    messages: list[dict], gathered_notes: list[str]
) -> tuple[str, list[dict]]:
    """Build a tool-free context note + clean messages so models cannot keep emitting tool calls."""
    if not gathered_notes:
        return "", list(messages)
    joined = "\n\n---\n\n".join(gathered_notes)
    extra_sys = (
        "\n\n---\n\n【重要】资料检索已经全部完成，禁止再调用任何工具或输出工具调用。"
        "请立刻基于以下检索到的真实资料，按猫笔刀的风格完整写出正文：\n\n"
        f"{joined}"
    )
    clean_msgs = [
        {"role": m["role"], "content": m.get("content", "")}
        for m in messages
        if m.get("role") in {"user", "assistant"} and m.get("content")
    ]
    return extra_sys, clean_msgs


def get_tool_specs(enable_search: bool, bocha_ready: bool) -> list[dict]:
    specs: list[dict] = []
    if enable_search and bocha_ready:
        specs.append(
            {
                "name": "bocha_web_search",
                "description": (
                    "使用博查搜索引擎联网查询最新实时资讯、A股/港股/美股行情、宏观政策、公司公告或热点新闻。"
                    "当涉及最新市场表现、近期事件或你不确定的事实时必须先调用。"
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {
                            "type": "string",
                            "description": "简洁精准的中文或英文搜索关键词，例如 '今日A股收盘 沪深300 成交额' 或 '美联储 最新利率决议'",
                        },
                        "freshness": {
                            "type": "string",
                            "enum": ["oneDay", "oneWeek", "oneMonth", "oneYear", "noLimit"],
                            "description": "时间范围，当日行情新闻用 oneDay，近期事件用 oneWeek。",
                        },
                    },
                    "required": ["query"],
                },
            }
        )
    specs.append(
        {
            "name": "search_past_articles",
            "description": "检索本地归档的猫笔刀历史文章，用于核对过往观点、持仓思路或类似历史事件类比。",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "检索关键词，如 '恒生科技'、'官军'、'中证500'、'黄金'、'AI'",
                    }
                },
                "required": ["query"],
            },
        }
    )
    return specs


async def execute_tool(
    name: str,
    args: dict,
    settings: Settings,
    default_freshness: str | None = None,
) -> tuple[str, dict]:
    """Execute a tool call and return (text_for_llm, structured_event_payload)."""
    if name == "bocha_web_search":
        query = str(args.get("query") or "").strip()
        freshness = args.get("freshness") or default_freshness or settings.bocha_freshness
        res = await bocha_web_search(query, settings, freshness=freshness)
        return format_search_for_llm(res), {
            "tool": "bocha_web_search",
            "query": res["query"],
            "freshness": res["freshness"],
            "results": res["results"],
        }

    if name == "search_past_articles":
        query = str(args.get("query") or "").strip()
        hits = search_past_articles(query, limit=4)
        if not hits:
            text = f"本地猫笔刀历史文章中未检索到与「{query}」直接相关的片段。"
        else:
            text = "\n\n".join(
                f"《{h['title']}》({h['publish_date']})\n{h['snippet']}" for h in hits
            )
        return text, {
            "tool": "search_past_articles",
            "query": query,
            "results": hits,
        }

    return f"Unknown tool: {name}", {"tool": name, "results": []}


async def stream_agent_chat(
    messages: list[dict],
    system_prompt: str,
    settings: Settings,
    enable_search: bool = True,
    force_search: bool = False,
    freshness: str | None = None,
) -> AsyncIterator[dict]:
    """Run multi-turn tool loop and yield SSE-ready event dicts."""
    if not settings.llm_api_key:
        yield {"type": "error", "message": "未配置 LLM_API_KEY，请先在 .env 中填写模型密钥。"}
        return

    citations: list[dict] = []
    archive_hits: list[dict] = []
    working_messages = list(messages)

    # Optional pre-search (when user explicitly toggles force_search, or Bocha pre-grounding)
    if force_search and enable_search and settings.bocha_api_key and working_messages:
        last_user = next(
            (m["content"] for m in reversed(working_messages) if m.get("role") == "user"),
            "",
        )
        if last_user:
            yield {
                "type": "tool_start",
                "tool": "bocha_web_search",
                "query": last_user[:80],
                "freshness": freshness or settings.bocha_freshness,
            }
            try:
                res = await bocha_web_search(
                    last_user[:120], settings, freshness=freshness
                )
                citations.extend(res["results"])
                yield {
                    "type": "tool_result",
                    "tool": "bocha_web_search",
                    "query": res["query"],
                    "results": res["results"],
                }
                system_prompt = (
                    f"{system_prompt}\n\n---\n\n以下是预先为你检索到的博查实时搜索结果，请直接结合参考：\n\n"
                    f"{format_search_for_llm(res)}"
                )
            except Exception as exc:  # noqa: BLE001
                yield {"type": "status", "message": f"博查预搜索失败（将继续生成）: {exc}"}

    tool_specs = get_tool_specs(enable_search, bool(settings.bocha_api_key))
    provider = settings.resolved_provider

    if provider == "anthropic":
        async for ev in _run_anthropic(
            working_messages, system_prompt, tool_specs, settings, freshness, citations, archive_hits
        ):
            yield ev
    elif provider == "gemini":
        async for ev in _run_gemini(
            working_messages, system_prompt, tool_specs, settings, freshness, citations, archive_hits
        ):
            yield ev
    else:
        async for ev in _run_openai_compatible(
            working_messages, system_prompt, tool_specs, settings, freshness, citations, archive_hits
        ):
            yield ev

    yield {
        "type": "done",
        "provider": provider,
        "model": settings.llm_model,
        "citations": citations,
        "archive_hits": archive_hits,
    }


async def _run_openai_compatible(
    messages: list[dict],
    system_prompt: str,
    tool_specs: list[dict],
    settings: Settings,
    freshness: str | None,
    citations: list[dict],
    archive_hits: list[dict],
) -> AsyncIterator[dict]:
    url = f"{settings.llm_base_url}/chat/completions"
    headers = {
        "Authorization": f"Bearer {settings.llm_api_key}",
        "Content-Type": "application/json",
    }
    oai_tools = [
        {
            "type": "function",
            "function": {
                "name": t["name"],
                "description": t["description"],
                "parameters": t["parameters"],
            },
        }
        for t in tool_specs
    ]
    convo = [{"role": "system", "content": system_prompt}, *messages]
    use_tools = bool(oai_tools)
    gathered_notes: list[str] = []

    async with httpx.AsyncClient(timeout=120.0) as client:
        for round_idx in range(MAX_TOOL_ROUNDS + 1):
            is_final_forced = round_idx == MAX_TOOL_ROUNDS
            allow_tools = use_tools and bool(oai_tools) and not is_final_forced
            if is_final_forced and gathered_notes:
                extra_sys, clean_msgs = build_flattened_messages(messages, gathered_notes)
                active_convo = [{"role": "system", "content": system_prompt + extra_sys}, *clean_msgs]
            else:
                active_convo = convo

            payload: dict = {
                "model": settings.llm_model,
                "messages": active_convo,
                "temperature": settings.llm_temperature,
                "stream": True,
            }
            if allow_tools:
                payload["tools"] = oai_tools
                payload["tool_choice"] = "auto"

            assistant_text = ""
            tool_calls_map: dict[int, dict] = {}
            emitted_thinking_status = False

            async with client.stream("POST", url, headers=headers, json=payload) as resp:
                if resp.status_code >= 400:
                    err_body = (await resp.aread()).decode("utf-8", "ignore")
                    # Fallback gracefully if the model/endpoint rejects function-calling tools.
                    if allow_tools and resp.status_code in (400, 404, 422) and "tool" in err_body.lower():
                        use_tools = False
                        continue
                    yield {"type": "error", "message": f"LLM HTTP {resp.status_code}: {err_body[:400]}"}
                    return

                async for line in resp.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    data_str = line[5:].strip()
                    if data_str == "[DONE]":
                        break
                    try:
                        chunk = json.loads(data_str)
                    except json.JSONDecodeError:
                        continue
                    choices = chunk.get("choices") or []
                    if not choices:
                        continue
                    delta = choices[0].get("delta") or {}
                    if delta.get("reasoning_content") and not emitted_thinking_status and not assistant_text:
                        emitted_thinking_status = True
                        yield {"type": "status", "message": "模型正在梳理资料并组织行文..."}
                    text_part = delta.get("content")
                    if text_part:
                        assistant_text += text_part
                        yield {"type": "delta", "content": text_part}
                    for tc in delta.get("tool_calls") or []:
                        idx = tc.get("index", 0)
                        entry = tool_calls_map.setdefault(
                            idx, {"id": tc.get("id") or f"call_{idx}", "name": "", "arguments": ""}
                        )
                        if tc.get("id"):
                            entry["id"] = tc["id"]
                        fn = tc.get("function") or {}
                        if fn.get("name"):
                            entry["name"] += fn["name"]
                        if fn.get("arguments"):
                            entry["arguments"] += fn["arguments"]

            if not tool_calls_map or not allow_tools:
                return

            ordered_calls = [tool_calls_map[k] for k in sorted(tool_calls_map)]
            convo.append(
                {
                    "role": "assistant",
                    "content": assistant_text or None,
                    "tool_calls": [
                        {
                            "id": tc["id"],
                            "type": "function",
                            "function": {"name": tc["name"], "arguments": tc["arguments"]},
                        }
                        for tc in ordered_calls
                    ],
                }
            )
            for tc in ordered_calls:
                try:
                    args = json.loads(tc["arguments"] or "{}")
                except json.JSONDecodeError:
                    args = {"query": tc["arguments"]}
                yield {
                    "type": "tool_start",
                    "tool": tc["name"],
                    "query": args.get("query", ""),
                    "freshness": args.get("freshness") or freshness or settings.bocha_freshness,
                }
                try:
                    tool_text, ev_payload = await execute_tool(
                        tc["name"], args, settings, default_freshness=freshness
                    )
                    gathered_notes.append(tool_text)
                    if tc["name"] == "bocha_web_search":
                        citations.extend(ev_payload.get("results") or [])
                    elif tc["name"] == "search_past_articles":
                        archive_hits.extend(ev_payload.get("results") or [])
                    yield {"type": "tool_result", **ev_payload}
                except Exception as exc:  # noqa: BLE001
                    tool_text = f"工具调用失败：{exc}"
                    yield {"type": "status", "message": tool_text}

                convo.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc["id"],
                        "content": tool_text,
                    }
                )


async def _run_anthropic(
    messages: list[dict],
    system_prompt: str,
    tool_specs: list[dict],
    settings: Settings,
    freshness: str | None,
    citations: list[dict],
    archive_hits: list[dict],
) -> AsyncIterator[dict]:
    base = settings.llm_base_url
    url = f"{base}/messages" if base.endswith("/v1") else f"{base}/v1/messages"
    headers = {
        "x-api-key": settings.llm_api_key,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
    }
    ant_tools = [
        {
            "name": t["name"],
            "description": t["description"],
            "input_schema": t["parameters"],
        }
        for t in tool_specs
    ]
    convo = [
        {"role": m["role"], "content": m["content"]}
        for m in messages
        if m.get("role") in {"user", "assistant"}
    ]

    gathered_notes: list[str] = []

    async with httpx.AsyncClient(timeout=120.0) as client:
        for round_idx in range(MAX_TOOL_ROUNDS + 1):
            is_final_forced = round_idx == MAX_TOOL_ROUNDS
            if is_final_forced and gathered_notes:
                extra_sys, clean_msgs = build_flattened_messages(messages, gathered_notes)
                active_sys = system_prompt + extra_sys
                active_convo = [
                    {"role": m["role"], "content": m["content"]} for m in clean_msgs
                ]
            else:
                active_sys = system_prompt
                active_convo = convo

            payload: dict = {
                "model": settings.llm_model,
                "max_tokens": 4096,
                "temperature": settings.llm_temperature,
                "system": active_sys,
                "messages": active_convo,
                "stream": True,
            }
            if ant_tools and not is_final_forced:
                payload["tools"] = ant_tools

            blocks_by_idx: dict[int, dict] = {}
            async with client.stream("POST", url, headers=headers, json=payload) as resp:
                if resp.status_code >= 400:
                    err_body = (await resp.aread()).decode("utf-8", "ignore")
                    yield {"type": "error", "message": f"Anthropic HTTP {resp.status_code}: {err_body[:400]}"}
                    return

                async for line in resp.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    try:
                        ev = json.loads(line[5:].strip())
                    except json.JSONDecodeError:
                        continue
                    etype = ev.get("type")
                    if etype == "content_block_start":
                        idx = ev.get("index", 0)
                        cb = ev.get("content_block") or {}
                        if cb.get("type") == "tool_use":
                            blocks_by_idx[idx] = {
                                "type": "tool_use",
                                "id": cb.get("id"),
                                "name": cb.get("name"),
                                "input_json": "",
                            }
                        elif cb.get("type") == "text":
                            blocks_by_idx[idx] = {"type": "text", "text": cb.get("text", "")}
                    elif etype == "content_block_delta":
                        idx = ev.get("index", 0)
                        delta = ev.get("delta") or {}
                        if delta.get("type") == "text_delta":
                            txt = delta.get("text", "")
                            if txt:
                                blocks_by_idx.setdefault(idx, {"type": "text", "text": ""})["text"] += txt
                                yield {"type": "delta", "content": txt}
                        elif delta.get("type") == "input_json_delta":
                            blocks_by_idx[idx]["input_json"] += delta.get("partial_json", "")

            tool_blocks = [
                b for b in blocks_by_idx.values() if b.get("type") == "tool_use"
            ]
            if not tool_blocks or is_final_forced:
                return

            assistant_content = []
            for idx in sorted(blocks_by_idx):
                b = blocks_by_idx[idx]
                if b["type"] == "text" and b["text"]:
                    assistant_content.append({"type": "text", "text": b["text"]})
                elif b["type"] == "tool_use":
                    try:
                        parsed_in = json.loads(b["input_json"] or "{}")
                    except json.JSONDecodeError:
                        parsed_in = {}
                    b["input"] = parsed_in
                    assistant_content.append(
                        {"type": "tool_use", "id": b["id"], "name": b["name"], "input": parsed_in}
                    )
            convo.append({"role": "assistant", "content": assistant_content})

            tool_results_content = []
            for tb in tool_blocks:
                args = tb.get("input") or {}
                yield {
                    "type": "tool_start",
                    "tool": tb["name"],
                    "query": args.get("query", ""),
                    "freshness": args.get("freshness") or freshness or settings.bocha_freshness,
                }
                try:
                    tool_text, ev_payload = await execute_tool(
                        tb["name"], args, settings, default_freshness=freshness
                    )
                    gathered_notes.append(tool_text)
                    if tb["name"] == "bocha_web_search":
                        citations.extend(ev_payload.get("results") or [])
                    elif tb["name"] == "search_past_articles":
                        archive_hits.extend(ev_payload.get("results") or [])
                    yield {"type": "tool_result", **ev_payload}
                except Exception as exc:  # noqa: BLE001
                    tool_text = f"工具调用失败：{exc}"
                    yield {"type": "status", "message": tool_text}
                tool_results_content.append(
                    {"type": "tool_result", "tool_use_id": tb["id"], "content": tool_text}
                )
            convo.append({"role": "user", "content": tool_results_content})


async def _run_gemini(
    messages: list[dict],
    system_prompt: str,
    tool_specs: list[dict],
    settings: Settings,
    freshness: str | None,
    citations: list[dict],
    archive_hits: list[dict],
) -> AsyncIterator[dict]:
    url = (
        f"{settings.llm_base_url}/models/{settings.llm_model}:streamGenerateContent"
        f"?alt=sse&key={settings.llm_api_key}"
    )
    gem_tools = (
        [{"functionDeclarations": tool_specs}] if tool_specs else []
    )
    contents = [
        {
            "role": "model" if m.get("role") == "assistant" else "user",
            "parts": [{"text": m.get("content", "")}],
        }
        for m in messages
        if m.get("role") in {"user", "assistant"}
    ]

    gathered_notes: list[str] = []

    async with httpx.AsyncClient(timeout=120.0) as client:
        for round_idx in range(MAX_TOOL_ROUNDS + 1):
            is_final_forced = round_idx == MAX_TOOL_ROUNDS
            if is_final_forced and gathered_notes:
                extra_sys, clean_msgs = build_flattened_messages(messages, gathered_notes)
                active_sys = system_prompt + extra_sys
                active_contents = [
                    {
                        "role": "model" if m.get("role") == "assistant" else "user",
                        "parts": [{"text": m.get("content", "")}],
                    }
                    for m in clean_msgs
                ]
            else:
                active_sys = system_prompt
                active_contents = contents

            payload: dict = {
                "systemInstruction": {"parts": [{"text": active_sys}]},
                "contents": active_contents,
                "generationConfig": {"temperature": settings.llm_temperature},
            }
            if gem_tools and not is_final_forced:
                payload["tools"] = gem_tools

            fn_calls: list[dict] = []
            model_parts: list[dict] = []

            async with client.stream("POST", url, json=payload) as resp:
                if resp.status_code >= 400:
                    err_body = (await resp.aread()).decode("utf-8", "ignore")
                    yield {"type": "error", "message": f"Gemini HTTP {resp.status_code}: {err_body[:400]}"}
                    return

                async for line in resp.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    try:
                        chunk = json.loads(line[5:].strip())
                    except json.JSONDecodeError:
                        continue
                    cands = chunk.get("candidates") or []
                    if not cands:
                        continue
                    parts = (cands[0].get("content") or {}).get("parts") or []
                    for part in parts:
                        if "text" in part and part["text"]:
                            model_parts.append({"text": part["text"]})
                            yield {"type": "delta", "content": part["text"]}
                        if "functionCall" in part:
                            fc = part["functionCall"]
                            model_parts.append({"functionCall": fc})
                            fn_calls.append(fc)

            if not fn_calls or is_final_forced:
                return

            contents.append({"role": "model", "parts": model_parts})
            resp_parts = []
            for fc in fn_calls:
                name = fc.get("name", "")
                args = fc.get("args") or {}
                yield {
                    "type": "tool_start",
                    "tool": name,
                    "query": args.get("query", ""),
                    "freshness": args.get("freshness") or freshness or settings.bocha_freshness,
                }
                try:
                    tool_text, ev_payload = await execute_tool(
                        name, args, settings, default_freshness=freshness
                    )
                    gathered_notes.append(tool_text)
                    if name == "bocha_web_search":
                        citations.extend(ev_payload.get("results") or [])
                    elif name == "search_past_articles":
                        archive_hits.extend(ev_payload.get("results") or [])
                    yield {"type": "tool_result", **ev_payload}
                except Exception as exc:  # noqa: BLE001
                    tool_text = f"工具调用失败：{exc}"
                    yield {"type": "status", "message": tool_text}
                resp_parts.append(
                    {"functionResponse": {"name": name, "response": {"result": tool_text}}}
                )
            contents.append({"role": "user", "parts": resp_parts})
