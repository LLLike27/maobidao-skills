#!/usr/bin/env node

import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const PKG_ROOT = path.resolve(__dirname, "..");
const SKILL_SRC = path.join(PKG_ROOT, "skills", "maobidao");

function readVersion() {
  const pkgPath = path.join(PKG_ROOT, "package.json");
  return JSON.parse(fs.readFileSync(pkgPath, "utf-8")).version;
}

function printHelp() {
  console.log(`maobidao-skills v${readVersion()} — 安装「猫笔刀 (moomoocat)」Agent Skill

用法:
  npx maobidao-skills [选项]

选项:
  -g, --global       安装到本机已检测到的 Agent 全局技能目录（默认）
  -p, --project      安装到当前项目目录 ./.agents/skills/maobidao
  -d, --dir <路径>   安装到指定的技能根目录（会在其下创建 maobidao/）
      --dry-run      仅预览安装目标路径，不实际写入文件
  -v, --version      显示版本号
  -h, --help         显示帮助信息

示例:
  npx maobidao-skills
  npx maobidao-skills --project
  npx maobidao-skills --dir ~/.claude/skills
`);
}

function parseArgs(argv) {
  const opts = { mode: "global", dir: "", dryRun: false, help: false, version: false };
  for (let i = 0; i < argv.length; i += 1) {
    const arg = argv[i];
    if (arg === "-h" || arg === "--help") opts.help = true;
    else if (arg === "-v" || arg === "--version") opts.version = true;
    else if (arg === "--dry-run") opts.dryRun = true;
    else if (arg === "-p" || arg === "--project") opts.mode = "project";
    else if (arg === "-g" || arg === "--global") opts.mode = "global";
    else if (arg === "-d" || arg === "--dir") {
      const next = argv[i + 1];
      if (!next) {
        console.error("错误: --dir 需要提供目标目录路径");
        process.exit(1);
      }
      opts.mode = "dir";
      opts.dir = next;
      i += 1;
    } else {
      console.error(`未知参数: ${arg}`);
      printHelp();
      process.exit(1);
    }
  }
  return opts;
}

function resolveTargets(opts) {
  const home = os.homedir();
  if (opts.mode === "project") {
    return [path.join(process.cwd(), ".agents", "skills", "maobidao")];
  }
  if (opts.mode === "dir") {
    const resolved = opts.dir.startsWith("~")
      ? path.join(home, opts.dir.slice(1))
      : path.resolve(opts.dir);
    return [path.join(resolved, "maobidao")];
  }

  const candidates = [
    { root: path.join(home, ".gemini", "config"), target: path.join(home, ".gemini", "config", "skills", "maobidao") },
    { root: path.join(home, ".claude"), target: path.join(home, ".claude", "skills", "maobidao") },
    { root: path.join(home, ".codex"), target: path.join(home, ".codex", "skills", "maobidao") },
    { root: path.join(home, ".cursor"), target: path.join(home, ".cursor", "skills", "maobidao") },
    { root: path.join(home, ".agents"), target: path.join(home, ".agents", "skills", "maobidao") },
  ];

  const detected = candidates.filter((c) => fs.existsSync(c.root)).map((c) => c.target);
  if (detected.length > 0) return detected;
  return [path.join(home, ".agents", "skills", "maobidao")];
}

function main() {
  const opts = parseArgs(process.argv.slice(2));
  if (opts.help) {
    printHelp();
    return;
  }
  if (opts.version) {
    console.log(readVersion());
    return;
  }
  if (!fs.existsSync(SKILL_SRC)) {
    console.error(`错误: 未找到技能源目录 ${SKILL_SRC}`);
    process.exit(1);
  }

  const targets = resolveTargets(opts);
  for (const dest of targets) {
    if (opts.dryRun) {
      console.log(`[dry-run] 将安装 maobidao Skill 到: ${dest}`);
      continue;
    }
    fs.mkdirSync(path.dirname(dest), { recursive: true });
    fs.cpSync(SKILL_SRC, dest, { recursive: true, force: true });
    console.log(`已安装 maobidao Skill 到: ${dest}`);
  }

  if (!opts.dryRun) {
    console.log("\n安装完成！现在可以在对话中直接使用 maobidao 技能了。");
  }
}

main();
