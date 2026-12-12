# 猫笔刀 (moomoocat) Skills & Night-Report Agent

把微信公众号财经博主 **猫笔刀** 的行文语感、盘面观察框架与风险纪律提炼为可跨平台安装的 Agent Skill（`skills/maobidao/`），并配套提供一个可开箱运行的 **全栈 Agent Web 应用**（兼容各大主流大模型 + 博查联网搜索）。

---

## 一、直接安装 Skill（给 Claude Code / Cursor / Antigravity / Codex 等用）

本仓库遵循开放 Agent Skills 规范，技能目录位于 [`skills/maobidao/`](skills/maobidao/SKILL.md)。仓库地址：[LLLike27/maobidao-skills](https://github.com/LLLike27/maobidao-skills)，任何人只需一行命令即可安装：

```bash
# 安装到全局（推荐，所有项目可用）
npx skills add LLLike27/maobidao-skills --skill maobidao -g

# 或仅安装到当前项目
npx skills add LLLike27/maobidao-skills --skill maobidao
```

如想手动安装，直接把 `skills/maobidao/` 整个文件夹复制到对应工具的技能目录即可：
- **Antigravity**：`~/.gemini/config/skills/maobidao/`（或项目 `.agents/skills/maobidao/`）
- **Claude Code**：`~/.claude/skills/maobidao/`
- **Cursor**：`.cursor/skills/maobidao/`

### Skill 包含内容
- `skills/maobidao/SKILL.md`：核心人设、工作流程、排版铁律与语感锚点
- `skills/maobidao/references/voice-and-lexicon.md`：真实开头/结尾、口癖、比喻与反 AI 味对照
- `skills/maobidao/references/analytical-playbook.md`：6 套核心分析框架（中位数 vs 指数、官军 ETF、宽基 vs 行业指数、回购利润天数换算等）
- `skills/maobidao/references/format-templates.md`：夜报点评与单事件深剖骨架

---

## 二、运行配套 Agent Web 应用（前端 + 后端 + 博查联网）

### 1. 克隆仓库并配置 `.env`
```bash
git clone https://github.com/LLLike27/maobidao-skills.git
cd maobidao-skills
cp .env.example .env
```

将你的大模型密钥与博查搜索密钥填入 `.env`（**切勿把真实 `.env` 提交到 GitHub**）：

支持的模型协议（`LLM_PROVIDER=auto` 自动识别）：
- **OpenAI 兼容格式**（DeepSeek、通义千问/阿里云百炼、智谱 GLM、Kimi、豆包方舟、OpenAI、OpenRouter、Ollama 等）
- **Anthropic**（Claude 原生 `/v1/messages`）
- **Google Gemini**（`generateContent`）

联网搜索对接 **博查 Web Search API**（`BOCHA_API_KEY`）。

### 2. 安装依赖并构建前端

```bash
pip install -r requirements.txt

cd frontend
npm install
npm run build
cd ..
```

### 3. 启动服务

```bash
python run_server.py
```

启动后浏览器访问 `http://127.0.0.1:8000` 即可使用（修改 `.env` 后可在页面左侧点击 **重载 .env** 即时生效）。

---

## 三、运行测试

```bash
python -m tests.test_agent
```

---

## 四、目录结构

```text
maobidao-skills/
├── skills/maobidao/      # 开放 Agent Skills 规范技能包（SKILL.md + references）
├── articles/             # 历史夜报与文章归档语料（66 篇 + metadata.json）
├── backend/              # FastAPI 后端、多模型适配与博查搜索工具
├── frontend/             # React + Vite 前端界面
├── tests/                # 后端与接口测试
├── run_server.py         # 一键启动脚本
└── .env.example          # 环境变量配置模板
```

---

## 五、开源协议与免责声明

- 代码与 Skill 模板采用 [MIT License](LICENSE) 开源。
- 本项目仅用于写作风格研究与 AI Agent 工具编排演示，生成内容**不构成任何投资建议**；涉及真实市场决策请结合一手官方信息独立判断。
