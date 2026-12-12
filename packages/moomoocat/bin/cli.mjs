#!/usr/bin/env node

import { createRequire } from "node:module";
import path from "node:path";
import { pathToFileURL } from "node:url";

const require = createRequire(import.meta.url);
const pkgDir = path.dirname(require.resolve("maobidao-skills/package.json"));
const cliPath = path.join(pkgDir, "bin", "cli.mjs");

await import(pathToFileURL(cliPath).href);
