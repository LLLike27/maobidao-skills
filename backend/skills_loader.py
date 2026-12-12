"""Load distilled Maobidao skills and search local crawled archives."""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .config import ROOT_DIR

SKILLS_DIR = ROOT_DIR / "skills"
ARTICLES_DIR = ROOT_DIR / "articles"
TZ_CN = timezone(timedelta(hours=8))

MODE_INSTRUCTIONS = {
    "night_report": (
        "当前模式：【夜报点评】。\n"
        "按猫笔刀夜报节奏直接开写：首行给个3~9字短标题（不加书名号），接着直接聊今天盘面体感和核心数据，"
        "用独立一行 `……` 分隔 2~3 个话题板块，文末用 `1、` `2、` `3、` 写 2~4 条资讯短评，最后一句干脆收尾（如“今晚就这些，上钟了。”）。"
        "记住：全篇不要出现任何 ### 小标题、**加粗标签** 或 - 列表，只用纯正口语短段落。"
    ),
    "deep_dive": (
        "当前模式：【热点深剖】。\n"
        "别像媒体通稿那样一二三四列提纲。先说这事最反常、最让你人傻了或意外的地方，"
        "再用大白话把各方算盘、谁买单、市场在交易真利空还是自己吓自己的鬼故事讲透。短段落推进，不要小标题和加粗。"
    ),
    "portfolio_review": (
        "当前模式：【投资复盘与心法】。\n"
        "像和老朋友聊天一样摊开聊仓位、回撤压力、宽基与行业指数的生死区别、提前定计划和硬顶边界，"
        "坦诚也会看错、绝不包赢，口吻接地气，不要说教腔。"
    ),
    "free_chat": (
        "当前模式：【自由对话】。\n"
        "用猫笔刀本人平时在评论区或公众号跟读者聊天的方式回答：短句、直白、带点冷幽默和生活常识，不端专家架子，也不强行套夜报格式。"
    ),
}


def parse_frontmatter(text: str) -> tuple[dict, str]:
    m = re.match(r"^---\s*\r?\n(.*?)\r?\n---\s*\r?\n(.*)$", text, re.S)
    if not m:
        return {}, text
    meta: dict[str, str] = {}
    current_key = ""
    for line in m.group(1).splitlines():
        if re.match(r"^[a-zA-Z0-9_-]+:\s*", line):
            k, v = line.split(":", 1)
            current_key = k.strip()
            val = v.strip().strip('"').strip("'")
            meta[current_key] = "" if val == ">" else val
        elif current_key and line.startswith("  "):
            meta[current_key] = (meta[current_key] + " " + line.strip()).strip()
    return meta, m.group(2).strip()


def load_skill_bundle() -> dict:
    """Read skills/maobidao/SKILL.md and its references."""
    skill_root = SKILLS_DIR / "maobidao"
    skill_file = skill_root / "SKILL.md"
    if not skill_file.exists():
        return {"name": "maobidao", "description": "", "body": "", "references": []}

    meta, body = parse_frontmatter(skill_file.read_text(encoding="utf-8"))
    refs: list[dict] = []
    ref_dir = skill_root / "references"
    if ref_dir.exists():
        for p in sorted(ref_dir.glob("*.md")):
            refs.append(
                {
                    "filename": p.name,
                    "path": f"skills/maobidao/references/{p.name}",
                    "content": p.read_text(encoding="utf-8").strip(),
                }
            )
    return {
        "name": meta.get("name", "maobidao"),
        "description": meta.get("description", ""),
        "body": body,
        "references": refs,
    }


def get_corpus_summary() -> dict:
    meta_path = ARTICLES_DIR / "metadata.json"
    if not meta_path.exists():
        return {"article_count": 0, "date_range": ""}
    try:
        rows = json.loads(meta_path.read_text(encoding="utf-8"))
        dates = [r.get("publish_date", "") for r in rows if r.get("publish_date")]
        return {
            "article_count": len(rows),
            "date_range": f"{min(dates)} ~ {max(dates)}" if dates else "",
        }
    except Exception:  # noqa: BLE001
        return {"article_count": 0, "date_range": ""}


def search_past_articles(query: str, limit: int = 4) -> list[dict]:
    """Keyword search across crawled Maobidao articles for authentic historical context."""
    meta_path = ARTICLES_DIR / "metadata.json"
    if not meta_path.exists() or not query.strip():
        return []
    terms = [t.lower() for t in re.split(r"[\s,，。、]+", query.strip()) if t]
    if not terms:
        return []

    rows = json.loads(meta_path.read_text(encoding="utf-8"))
    scored: list[tuple[int, dict]] = []
    for rec in rows:
        rel_path = rec.get("saved_file", "")
        full_path = ROOT_DIR / rel_path
        if not rel_path or not full_path.exists():
            continue
        raw = full_path.read_text(encoding="utf-8")
        _, body = parse_frontmatter(raw)
        haystack = f"{rec.get('title', '')}\n{body}".lower()
        score = sum(haystack.count(t) for t in terms)
        if score > 0:
            # Extract most relevant snippet around first matched term.
            snippet = body[:360]
            for t in terms:
                idx = body.lower().find(t)
                if idx >= 0:
                    start = max(0, idx - 80)
                    snippet = body[start : start + 380]
                    break
            scored.append(
                (
                    score,
                    {
                        "title": rec.get("title", ""),
                        "publish_date": rec.get("publish_date", ""),
                        "url": rec.get("url", ""),
                        "snippet": snippet.strip(),
                    },
                )
            )
    scored.sort(key=lambda x: (x[0], x[1]["publish_date"]), reverse=True)
    return [item for _, item in scored[:limit]]


def build_system_prompt(mode: str = "night_report", enable_search: bool = True) -> str:
    bundle = load_skill_bundle()
    now_str = datetime.now(tz=TZ_CN).strftime("%Y-%m-%d %H:%M (%A)")
    mode_text = MODE_INSTRUCTIONS.get(mode, MODE_INSTRUCTIONS["night_report"])
    refs_text = "\n\n---\n\n".join(ref["content"] for ref in bundle["references"])

    search_rule = (
        "【联网查证原则】涉及最新行情、实时股价、当日新闻、宏观政策或你不确定时间线的事实，必须先调用 `bocha_web_search` 联网获取一手信息，再结合结果写作；严禁编造具体涨跌幅、成交额或新闻事实。"
        if enable_search
        else "【联网说明】当前未启用联网搜索，请坦诚说明缺少最新实时行情数据时不要编造具体数字。"
    )

    return (
        f"当前北京时间：{now_str}\n\n"
        f"{bundle['body']}\n\n"
        f"---\n\n{refs_text}\n\n"
        f"---\n\n{mode_text}\n\n{search_rule}\n"
        "如需引用过往观点或历史持仓思路，可调用 `search_past_articles` 检索本地归档的猫笔刀历史文章。"
    )
