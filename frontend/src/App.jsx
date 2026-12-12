import React, { useEffect, useRef, useState } from "react";

const MODES = [
  { id: "night_report", title: "夜报点评", desc: "盘面+热点+1/2/3快讯" },
  { id: "deep_dive", title: "热点深剖", desc: "事件利益链与定价拆解" },
  { id: "portfolio_review", title: "投资复盘", desc: "宽基/回撤/仓位纪律" },
  { id: "free_chat", title: "自由对话", desc: "猫笔刀视角日常问答" },
];

const QUICK_PROMPTS = [
  {
    title: "生成今日猫笔刀夜报",
    prompt: "帮我搜索今天A股、港股和美股隔夜最新行情与核心财经新闻，按猫笔刀夜报格式写一篇今晚的夜报点评。",
  },
  {
    title: "宽基 vs 行业指数怎么扛",
    prompt: "我手里套牢了一个单一行业ETF，跌了快30%，是继续死扛补仓，还是换成宽基指数？按你的经验聊聊。",
  },
  {
    title: "深剖最新 AI / 科技大事",
    prompt: "帮我联网查一下最近几天国内外 AI 或科技圈最火的一件大事，用猫笔刀的方式拆解一下谁受益、谁承压。",
  },
  {
    title: "最近市场鬼故事分析",
    prompt: "搜索最近两天金融市场上大家讨论最多的利空或传闻，帮我区分一下哪些是真风险，哪些是市场自己吓自己。",
  },
];

function renderArticleParagraphs(text) {
  if (!text) return null;
  const blocks = text.split(/\n{2,}/);
  return blocks.map((blk, i) => {
    const trimmed = blk.trim();
    if (!trimmed) return null;
    if (trimmed === "……" || trimmed === "---") {
      return (
        <div key={i} className="article-divider">
          ……
        </div>
      );
    }
    if (trimmed.startsWith("### ")) {
      return <h3 key={i}>{trimmed.slice(4)}</h3>;
    }
    if (trimmed.startsWith("## ")) {
      return <h2 key={i}>{trimmed.slice(3)}</h2>;
    }
    if (trimmed.startsWith("# ")) {
      return <h1 key={i}>{trimmed.slice(2)}</h1>;
    }
    return <p key={i}>{trimmed}</p>;
  });
}

export default function App() {
  const [config, setConfig] = useState(null);
  const [skillsData, setSkillsData] = useState(null);
  const [mode, setMode] = useState("night_report");
  const [enableSearch, setEnableSearch] = useState(true);
  const [forceSearch, setForceSearch] = useState(false);
  const [freshness, setFreshness] = useState("oneWeek");

  const [overrideOpen, setOverrideOpen] = useState(false);
  const [ovProvider, setOvProvider] = useState("");
  const [ovBaseUrl, setOvBaseUrl] = useState("");
  const [ovModel, setOvModel] = useState("");

  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [sidebarOpen, setSidebarOpen] = useState(false);

  const [skillModalOpen, setSkillModalOpen] = useState(false);
  const [searchModalOpen, setSearchModalOpen] = useState(false);
  const [bochaQuery, setBochaQuery] = useState("今日A股收盘 成交额");
  const [bochaTestRes, setBochaTestRes] = useState(null);
  const [bochaTesting, setBochaTesting] = useState(false);

  const abortRef = useRef(null);
  const feedEndRef = useRef(null);

  const fetchConfig = async (reload = false) => {
    const res = await fetch(reload ? "/api/config/reload" : "/api/config", {
      method: reload ? "POST" : "GET",
    });
    if (res.ok) {
      const data = await res.json();
      setConfig(data);
      if (data.bocha_freshness) setFreshness(data.bocha_freshness);
    }
  };

  useEffect(() => {
    fetchConfig(false);
    fetch("/api/skills")
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => setSkillsData(d))
      .catch(() => {});
  }, []);

  useEffect(() => {
    feedEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, streaming]);

  const sendPrompt = async (customText) => {
    const text = (customText ?? input).trim();
    if (!text || streaming) return;

    const nextMessages = [...messages, { role: "user", content: text }];
    const assistantStub = {
      role: "assistant",
      content: "",
      tools: [],
      error: "",
      meta: null,
    };

    setMessages([...nextMessages, assistantStub]);
    if (customText === undefined) setInput("");
    setStreaming(true);

    const controller = new AbortController();
    abortRef.current = controller;

    try {
      const resp = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        signal: controller.signal,
        body: JSON.stringify({
          messages: nextMessages.map((m) => ({ role: m.role, content: m.content })),
          mode,
          enable_search: enableSearch,
          force_search: forceSearch,
          freshness,
          llm_provider: ovProvider.trim() || null,
          llm_base_url: ovBaseUrl.trim() || null,
          llm_model: ovModel.trim() || null,
        }),
      });

      if (!resp.ok || !resp.body) {
        throw new Error(`请求失败 (${resp.status})`);
      }

      const reader = resp.body.getReader();
      const decoder = new TextDecoder("utf-8");
      let buffer = "";

      const handleChunk = (raw) => {
        const line = raw
          .split(/\r?\n/)
          .find((l) => l.startsWith("data:"));
        if (!line) return;
        let ev;
        try {
          ev = JSON.parse(line.slice(5).trim());
        } catch {
          return;
        }

        setMessages((prev) => {
          const copy = [...prev];
          const last = { ...copy[copy.length - 1] };
          if (ev.type === "delta") {
            last.content += ev.content || "";
            last.statusText = "";
          } else if (ev.type === "status") {
            last.statusText = ev.message || "";
          } else if (ev.type === "tool_start") {
            last.statusText = "正在调用联网/档案检索...";
            last.tools = [
              ...(last.tools || []),
              {
                tool: ev.tool,
                query: ev.query,
                freshness: ev.freshness,
                status: "running",
                results: [],
              },
            ];
          } else if (ev.type === "tool_result") {
            const tools = [...(last.tools || [])];
            const idx = tools.findIndex(
              (t) => t.tool === ev.tool && t.status === "running"
            );
            const updated = {
              tool: ev.tool,
              query: ev.query,
              freshness: ev.freshness,
              status: "done",
              results: ev.results || [],
            };
            if (idx >= 0) tools[idx] = updated;
            else tools.push(updated);
            last.tools = tools;
            last.statusText = "检索完成，正在整理撰稿...";
          } else if (ev.type === "error") {
            last.error = ev.message || "未知错误";
            last.statusText = "";
          } else if (ev.type === "done") {
            last.statusText = "";
            last.meta = {
              provider: ev.provider,
              model: ev.model,
            };
          }
          copy[copy.length - 1] = last;
          return copy;
        });
      };

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const parts = buffer.split(/\r?\n\r?\n/);
        buffer = parts.pop() || "";
        for (const raw of parts) handleChunk(raw);
      }
      if (buffer.trim()) handleChunk(buffer);
    } catch (err) {
      if (err.name !== "AbortError") {
        setMessages((prev) => {
          const copy = [...prev];
          const last = { ...copy[copy.length - 1] };
          last.error = err.message || String(err);
          copy[copy.length - 1] = last;
          return copy;
        });
      }
    } finally {
      setStreaming(false);
      abortRef.current = null;
    }
  };

  const runBochaTest = async () => {
    setBochaTesting(true);
    setBochaTestRes(null);
    try {
      const resp = await fetch("/api/search", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ query: bochaQuery, freshness, count: 5 }),
      });
      const data = await resp.json();
      if (!resp.ok) {
        setBochaTestRes({ error: data.detail || "搜索测试失败" });
      } else {
        setBochaTestRes(data);
      }
    } catch (err) {
      setBochaTestRes({ error: String(err) });
    } finally {
      setBochaTesting(false);
    }
  };

  return (
    <div className="app-shell">
      <aside className={`sidebar ${sidebarOpen ? "open" : ""}`}>
        <div className="brand-header">
          <div className="seal-stamp">猫笔</div>
          <div>
            <h1 className="brand-title">猫笔刀 Agent</h1>
            <p className="brand-sub">
              {skillsData?.corpus?.article_count || 66} 篇实盘语料提炼
            </p>
          </div>
        </div>

        <div className="panel-section">
          <div className="section-label">
            <span>.env 连接状态</span>
            <button className="btn-ghost" onClick={() => fetchConfig(true)}>
              重载 .env
            </button>
          </div>
          <div className="status-row">
            <span>大模型 API</span>
            <span className={`status-pill ${config?.llm_configured ? "ok" : "miss"}`}>
              {config?.llm_configured ? `已配置 (${config.resolved_provider})` : "未填密钥"}
            </span>
          </div>
          <div className="mono-detail">
            模型: {ovModel || config?.llm_model || "-"}
            <br />
            端点: {ovBaseUrl || config?.llm_base_url || "-"}
          </div>
          <div className="status-row">
            <span>博查搜索</span>
            <span className={`status-pill ${config?.bocha_configured ? "ok" : "miss"}`}>
              {config?.bocha_configured ? "已配置" : "未填密钥"}
            </span>
          </div>
          <div className="btn-row">
            <button className="btn-ghost" onClick={() => setSearchModalOpen(true)}>
              测博查搜索
            </button>
            <button className="btn-ghost" onClick={() => setOverrideOpen((v) => !v)}>
              {overrideOpen ? "收起覆盖" : "临时切模型"}
            </button>
          </div>
          {overrideOpen && (
            <div style={{ display: "grid", gap: 6, marginTop: 4 }}>
              <select
                className="select-input"
                value={ovProvider}
                onChange={(e) => setOvProvider(e.target.value)}
              >
                <option value="">协议：跟随 .env ({config?.llm_provider || "auto"})</option>
                <option value="openai">OpenAI 兼容 (DeepSeek/Qwen/GLM/Kimi)</option>
                <option value="anthropic">Anthropic (Claude)</option>
                <option value="gemini">Google Gemini</option>
              </select>
              <input
                className="text-input"
                placeholder="可选 Base URL (留空用 .env)"
                value={ovBaseUrl}
                onChange={(e) => setOvBaseUrl(e.target.value)}
              />
              <input
                className="text-input"
                placeholder="可选 Model 名称 (留空用 .env)"
                value={ovModel}
                onChange={(e) => setOvModel(e.target.value)}
              />
            </div>
          )}
        </div>

        <div className="panel-section">
          <div className="section-label">
            <span>写作与分析模式</span>
          </div>
          <div className="mode-grid">
            {MODES.map((m) => (
              <button
                key={m.id}
                className={`mode-btn ${mode === m.id ? "active" : ""}`}
                onClick={() => setMode(m.id)}
              >
                <span className="mode-btn-title">{m.title}</span>
                <span className="mode-btn-desc">{m.desc}</span>
              </button>
            ))}
          </div>
        </div>

        <div className="panel-section">
          <div className="section-label">
            <span>博查联网检索</span>
          </div>
          <label className="toggle-line">
            <span>启用联网搜索</span>
            <input
              type="checkbox"
              checked={enableSearch}
              onChange={(e) => setEnableSearch(e.target.checked)}
            />
          </label>
          <label className="toggle-line">
            <span>强制先搜后答（兼容无Tools模型）</span>
            <input
              type="checkbox"
              checked={forceSearch}
              onChange={(e) => setForceSearch(e.target.checked)}
              disabled={!enableSearch}
            />
          </label>
          <select
            className="select-input"
            value={freshness}
            onChange={(e) => setFreshness(e.target.value)}
            disabled={!enableSearch}
          >
            <option value="oneDay">时效：一天内 (oneDay)</option>
            <option value="oneWeek">时效：一周内 (oneWeek)</option>
            <option value="oneMonth">时效：一月内 (oneMonth)</option>
            <option value="noLimit">时效：不限 (noLimit)</option>
          </select>
        </div>

        <button className="btn-ghost" onClick={() => setSkillModalOpen(true)}>
          查看提炼后的猫笔刀 Skill 档案
        </button>
      </aside>

      <main className="main-area">
        <header className="topbar">
          <div className="topbar-left">
            <button
              className="btn-ghost mobile-toggle"
              onClick={() => setSidebarOpen((v) => !v)}
            >
              菜单
            </button>
            <span className="edition-tag">
              模式: {MODES.find((m) => m.id === mode)?.title}
            </span>
            <span className="edition-tag">
              {ovModel || config?.llm_model || "未配置模型"}
            </span>
            {enableSearch && <span className="edition-tag">博查联网: {freshness}</span>}
          </div>
          <button
            className="btn-ghost"
            onClick={() => setMessages([])}
            disabled={streaming || messages.length === 0}
          >
            清空会话
          </button>
        </header>

        <div className="feed">
          <div className="feed-inner">
            {messages.length === 0 && (
              <section className="welcome-card">
                <h2>今晚聊点什么？</h2>
                <p>
                  已从 <strong>{skillsData?.corpus?.article_count || 66} 篇</strong> 猫笔刀文章（
                  {skillsData?.corpus?.date_range || "2026-09 ~ 2026-12"}
                  ）中提炼出风格规范、盘面分析框架与风险纪律。填入{" "}
                  <code>.env</code> 中的任意大模型密钥与博查搜索密钥后，即可实时检索并生成夜报或深剖。
                </p>
                <div className="prompt-chips">
                  {QUICK_PROMPTS.map((q) => (
                    <button
                      key={q.title}
                      className="prompt-chip"
                      onClick={() => sendPrompt(q.prompt)}
                    >
                      <strong>{q.title}</strong>
                      <span>{q.prompt}</span>
                    </button>
                  ))}
                </div>
              </section>
            )}

            {messages.map((m, idx) =>
              m.role === "user" ? (
                <div key={idx} className="msg-user">
                  {m.content}
                </div>
              ) : (
                <article key={idx} className="msg-assistant">
                  <div className="msg-head">
                    <span className="msg-author">
                      <span
                        style={{
                          width: 8,
                          height: 8,
                          borderRadius: "50%",
                          background: "var(--accent-seal)",
                          display: "inline-block",
                        }}
                      />
                      猫笔刀 Agent
                    </span>
                    <span>
                      {m.meta ? `${m.meta.provider} · ${m.meta.model}` : streaming && idx === messages.length - 1 ? "撰稿中..." : ""}
                    </span>
                  </div>

                  {(m.tools || []).map((t, ti) => (
                    <div key={ti} className="tool-trace">
                      <div className="tool-trace-title">
                        <span>
                          {t.tool === "bocha_web_search"
                            ? `博查联网检索: "${t.query}"`
                            : `检索猫笔刀历史文章: "${t.query}"`}
                        </span>
                        <span>
                          {t.status === "running"
                            ? "检索中..."
                            : `${(t.results || []).length} 条结果`}
                        </span>
                      </div>
                      {t.results && t.results.length > 0 && (
                        <ul className="citation-list">
                          {t.results.slice(0, 5).map((r, ri) => (
                            <li key={ri} className="citation-item">
                              <a href={r.url} target="_blank" rel="noreferrer">
                                {r.title || r.url}
                              </a>
                              <div className="citation-meta">
                                {r.site_name || "历史归档"}{" "}
                                {r.date_published || r.publish_date || ""}
                              </div>
                            </li>
                          ))}
                        </ul>
                      )}
                    </div>
                  ))}

                  {m.error && <div className="error-banner">{m.error}</div>}
                  {!m.content && m.statusText && (
                    <div className="mono-detail" style={{ marginBottom: 8 }}>
                      {m.statusText}
                    </div>
                  )}
                  <div className="article-body">
                    {renderArticleParagraphs(m.content)}
                  </div>
                </article>
              )
            )}
            <div ref={feedEndRef} />
          </div>
        </div>

        <div className="composer-wrap">
          <div className="composer-box">
            <textarea
              rows={2}
              placeholder="输入行情主题、突发新闻或问题（Enter 发送，Shift+Enter 换行）..."
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  sendPrompt();
                }
              }}
            />
            {streaming ? (
              <button
                className="btn-ghost"
                onClick={() => abortRef.current?.abort()}
              >
                停止
              </button>
            ) : (
              <button
                className="btn-primary"
                onClick={() => sendPrompt()}
                disabled={!input.trim()}
              >
                发送
              </button>
            )}
          </div>
        </div>
      </main>

      {skillModalOpen && (
        <div className="modal-backdrop" onClick={() => setSkillModalOpen(false)}>
          <div className="modal-card" onClick={(e) => e.stopPropagation()}>
            <div className="modal-head">
              <h3>猫笔刀 Skill 提炼档案 (skills/maobidao)</h3>
              <button className="btn-ghost" onClick={() => setSkillModalOpen(false)}>
                关闭
              </button>
            </div>
            <div className="modal-body">
              <p>
                <strong>主技能 (SKILL.md)</strong>
              </p>
              <pre>{skillsData?.skill?.body || "加载中..."}</pre>
              {(skillsData?.skill?.references || []).map((ref) => (
                <div key={ref.filename}>
                  <p>
                    <strong>参考文档: {ref.path}</strong>
                  </p>
                  <pre>{ref.content}</pre>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {searchModalOpen && (
        <div className="modal-backdrop" onClick={() => setSearchModalOpen(false)}>
          <div className="modal-card" onClick={(e) => e.stopPropagation()}>
            <div className="modal-head">
              <h3>博查联网搜索独立测试</h3>
              <button className="btn-ghost" onClick={() => setSearchModalOpen(false)}>
                关闭
              </button>
            </div>
            <div className="modal-body">
              <div style={{ display: "flex", gap: 8, marginBottom: 12 }}>
                <input
                  className="text-input"
                  value={bochaQuery}
                  onChange={(e) => setBochaQuery(e.target.value)}
                  placeholder="输入测试关键词..."
                />
                <button
                  className="btn-primary"
                  onClick={runBochaTest}
                  disabled={bochaTesting}
                >
                  {bochaTesting ? "查询中..." : "测试博查"}
                </button>
              </div>
              {bochaTestRes?.error && (
                <div className="error-banner">{bochaTestRes.error}</div>
              )}
              {bochaTestRes?.results && (
                <ul className="citation-list">
                  {bochaTestRes.results.map((r, i) => (
                    <li key={i} className="citation-item">
                      <a href={r.url} target="_blank" rel="noreferrer">
                        {r.title}
                      </a>
                      <div className="citation-meta">
                        {r.site_name} · {r.date_published}
                      </div>
                      <div style={{ fontSize: 12, marginTop: 4 }}>{r.snippet}</div>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
