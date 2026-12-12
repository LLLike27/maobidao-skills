# 猫笔刀 (moomoocat) Skills & Night-Report Agent

把微信公众号财经博主 **猫笔刀** 的行文语感、盘面观察框架与风险纪律提炼为可跨平台安装的 Agent Skill（[`skills/maobidao/`](skills/maobidao/SKILL.md)），并配套提供一个可开箱运行的 **全栈 Agent Web 应用**（兼容各大主流大模型 + 博查联网搜索）。

> **小白先看这里：我该看哪一部分？**
> - **只想给现有 AI 助手加上“猫笔刀文风”**（WorkBuddy、Zcode、Codex、Claude Code、Cursor、Antigravity 等）→ 只看 **第一部分**，复制一句话发给它就行，**不需要装 Python，也不用折腾配置**。
> - **想在浏览器里自己跑一个“猫笔刀夜报网页版”**（自带联网查行情 + 66 篇历史文章检索）→ 跟着 **第二部分** 一步步操作即可。

---

## 一、直接安装 Skill（给现有 AI 助手用，最简单）

本仓库遵循开放 Agent Skills 规范，技能目录位于 [`skills/maobidao/`](skills/maobidao/SKILL.md)，托管于 [LLLike27/maobidao-skills](https://github.com/LLLike27/maobidao-skills)。

### 方式 1：发给 Agent 一句话自动安装（最推荐，小白首选）

直接复制下面这句话发给你正在使用的 Agent（WorkBuddy、Zcode、Codex、Claude Code、Cursor、Antigravity 等均可）：

```text
请帮我从 https://github.com/LLLike27/maobidao-skills 安装 maobidao 技能：优先运行 `npx skills add LLLike27/maobidao-skills --skill maobidao -g`；若环境不支持 npx，请克隆该仓库并将 `skills/maobidao/` 完整复制到你当前的技能目录（保留 SKILL.md 和 references/），完成后向我确认已可用。
```

### 方式 2：命令行一键安装（适合会开终端的同学）

```bash
# 方式 A：通过 npm 包直接安装（以下 4 个包名均可，会自动识别本机已装的 Agent 全局目录）
npx maobidao
npx maobidao-skills
npx moomoocat
npx moomoocat-skills

# 或仅安装到当前项目 ./.agents/skills/maobidao
npx maobidao --project

# 方式 B：通过通用 skills CLI 从 GitHub 安装
npx skills add LLLike27/maobidao-skills --skill maobidao -g
npx skills add LLLike27/maobidao-skills --skill maobidao
```

### 方式 3：手动复制安装

下载本仓库后，把 `skills/maobidao/` 整个文件夹复制到对应工具的技能目录即可：
- **Antigravity**：`~/.gemini/config/skills/maobidao/`（或项目 `.agents/skills/maobidao/`）
- **Claude Code**：`~/.claude/skills/maobidao/`
- **Cursor**：`.cursor/skills/maobidao/`

### 装好后怎么用？（提问示例）

安装完成后，直接在对话里提到“猫笔刀”或让它写夜报/复盘，Agent 就会自动按规则调用该技能：

- **写每日夜报**：
  > 用 `maobidao` 技能，先联网查一下今天A股、港股和美股隔夜行情与核心财经新闻，按猫笔刀夜报格式写一篇今晚的盘面点评。
- **单事件深剖**：
  > 用猫笔刀的视角拆解一下最近这两天 AI 圈最火的大新闻，别写公关通稿，说说这事谁买单、市场是真利好还是瞎炒。
- **投资心态与仓位复盘**：
  > 我手里一个行业 ETF 跌了快 30%，一直补仓越套越深，用猫笔刀的思路跟我聊聊该怎么处理，宽基和行业指数到底差在哪。

#### 效果示例（输出风格预览）

```text
今天下午又托了一下

今天大盘走得挺憋屈，早上开盘看着还像那么回事，结果没撑过半小时就开始一路阴跌，好在最后20分钟官军又进场捞了一把，硬生生把沪深300拉红了。不过你看中位数还是跌的，说明大部分人今天其实没吃着肉。

经过观察最近切换的都是节能护盘模式，前面不管让市场自己走，临收盘掏钱买一把510300和510500，花小钱办大事，至少晚上大家打开账户没那么难看。

……

1、某公司公告计划回购10个亿，我顺手折算了一下大概相当于它今年7天半的利润，听着数字挺唬人，散户别一看回购就激动得把老本全押上。

2、海外科技股昨晚又震了一下，AI 算力这条线短期波动会比较大，没想明白之前控制好仓位，输得起最重要。

今晚就这些，上钟了。
```

### Skill 目录里有什么
- `skills/maobidao/SKILL.md`：核心人设、工作流程、排版铁律与语感锚点
- `skills/maobidao/references/voice-and-lexicon.md`：真实开头/结尾、口癖、比喻与反 AI 味对照
- `skills/maobidao/references/analytical-playbook.md`：6 套核心分析框架（中位数 vs 指数、官军 ETF、宽基 vs 行业指数、回购利润天数换算等）
- `skills/maobidao/references/format-templates.md`：夜报点评与单事件深剖骨架

---

## 二、从零运行配套 Agent Web 应用（独立网页版）

如果你想在本地浏览器里打开完整网页界面，体验 **多模型切换 + 博查实时联网 + 66 篇历史文章检索**，按下面 5 步走即可。

### 第 1 步：准备基础环境

开始前确认电脑已安装以下工具（打开终端输入对应命令有版本号输出即可）：
- **Python 3.10 及以上**：检查命令 `python --version`（[Python 官网下载](https://www.python.org/downloads/)，Windows 安装时记得勾选 **Add Python to PATH**）
- **Node.js 18 及以上**：检查命令 `node -v`（[Node.js 官网下载](https://nodejs.org/)，安装自带 `npm`）
- **Git**（可选）：不会用 Git 也可以直接在 GitHub 页面右上角点 `Code -> Download ZIP` 下载解压。

### 第 2 步：下载代码到电脑

```bash
git clone https://github.com/LLLike27/maobidao-skills.git
cd maobidao-skills
```

> 如果是下载的 ZIP 压缩包，解压后打开终端进入 `maobidao-skills` 文件夹即可。

### 第 3 步：配置环境变量 `.env`

先复制一份模板文件 `.env.example` 并命名为 `.env`：

```bash
# macOS / Linux / Git Bash
cp .env.example .env

# Windows CMD 命令提示符
copy .env.example .env
```

用记事本或任意编辑器打开 `.env`，填入密钥（**切勿把真实 `.env` 上传到 GitHub**）。以最常用的 **DeepSeek** 为例，小白只需改这两行就能跑起来：

```env
# 1. 必填：大模型 API Key（这里填你的真实 Key）
LLM_API_KEY=sk-你的大模型密钥

# 2. 强烈推荐：博查联网搜索 Key（去 https://open.bochaai.com 申请）
# 不填也能聊天，但无法联网搜索当日实时行情和新闻
BOCHA_API_KEY=sk-你的博查密钥
```

`.env.example` 里默认已配好 `LLM_BASE_URL=https://api.deepseek.com/v1` 和 `LLM_MODEL_NAME=deepseek-chat`。如果你想换用其他大模型，修改 `LLM_BASE_URL` 和 `LLM_MODEL_NAME` 即可（`LLM_PROVIDER=auto` 会自动识别协议）：
- **OpenAI 兼容格式**：DeepSeek、通义千问/阿里云百炼、智谱 GLM、Kimi、豆包方舟、OpenAI、OpenRouter、Ollama 等
- **Anthropic**：Claude 原生 `/v1/messages`
- **Google Gemini**：`generateContent`

### 第 4 步：安装依赖并构建前端页面

在项目根目录依次执行下面几行命令（首次运行需要下载依赖，耐心等 1~2 分钟）：

```bash
pip install -r requirements.txt

cd frontend
npm install
npm run build
cd ..
```

### 第 5 步：启动服务并打开网页

回到项目根目录，执行：

```bash
python run_server.py
```

看到终端输出类似下面的提示就说明启动成功了：

```text
Starting 猫笔刀 Skill Agent at http://127.0.0.1:8000
Loaded .env: True | Provider: openai (deepseek-chat)
```

保持这个终端窗口不要关闭，打开浏览器访问：**http://127.0.0.1:8000**

#### 网页界面使用小贴士
1. **检查状态**：左侧边栏 `.env 连接状态` 中，`大模型 API` 和 `博查搜索` 显示绿色“已配置”即正常；如果启动后才改了 `.env`，点一下左侧 **重载 .env** 按钮就能立即生效，无需重启。
2. **测试搜索**：点左侧 **测博查搜索**，可直接验证联网接口通不通。
3. **选择模式**：支持 **夜报点评**、**热点深剖**、**投资复盘**、**自由对话** 4 种模式；欢迎页还有 4 张快捷卡片，点一下就能直接跑示例。
4. **兼容无工具模型**：如果你接的模型不支持 Function Calling（或只回答不搜索），勾选左侧 **强制先搜后答（兼容无Tools模型）**，后端会先替模型联网检索再生成文章。

---

## 三、常见问题排查（小白踩坑指南）

- **Windows 下提示 `python` 不是内部或外部命令**：安装 Python 时漏勾了 `Add Python to PATH`，重装并勾选即可，或尝试改用 `py run_server.py`、`py -m pip install -r requirements.txt`。
- **打开网页看到 `Frontend not built yet`**：说明还没执行第 4 步的前端打包命令，进入 `frontend` 目录运行 `npm install && npm run build` 后刷新页面。
- **明明填了 `.env`，页面还是显示“未填密钥”**：Windows 记事本保存时容易自动加上 `.txt` 后缀变成 `.env.txt`，请确认文件名严格为 `.env`；修改后记得点网页左侧的 **重载 .env**。
- **8000 端口被占用了怎么办**：打开 `.env`，把最后一行改成 `APP_PORT=8001`，保存后重新运行 `python run_server.py`，浏览器改访问 `http://127.0.0.1:8001`。

---

## 四、运行测试（开发者验证）

```bash
python -m tests.test_agent
```

看到 `All backend & API tests passed.` 即表示后端配置解析、Skill 加载、历史语料检索与接口均正常。

---

## 五、目录结构

```text
maobidao-skills/
├── bin/cli.mjs                  # npx maobidao-skills 一键安装脚本
├── packages/
│   ├── maobidao/                # npx maobidao 短命令入口包
│   ├── moomoocat/               # npx moomoocat 入口包
│   └── moomoocat-skills/        # npx moomoocat-skills 入口包
├── skills/maobidao/             # 开放 Agent Skills 规范技能包（SKILL.md + references）
├── articles/             # 历史夜报与文章归档语料（66 篇 + metadata.json）
├── backend/              # FastAPI 后端、多模型适配与博查搜索工具
├── frontend/             # React + Vite 前端界面
├── tests/                # 后端与接口测试
├── package.json          # npm 发布配置（只打包 bin/ 与 skills/maobidao/）
├── requirements.txt      # Python 后端依赖清单
├── run_server.py         # 一键启动脚本
└── .env.example          # 环境变量配置模板
```

---

## 六、开源协议与免责声明

- 代码与 Skill 模板采用 [MIT License](LICENSE) 开源。
- 本项目仅用于写作风格研究与 AI Agent 工具编排演示，生成内容**不构成任何投资建议**；涉及真实市场决策请结合一手官方信息独立判断。
