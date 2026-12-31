#!/usr/bin/env node
// Keeps the model to the package manager of the project: next to a pnpm-lock.yaml, `npm install` does not run.
import { existsSync } from "node:fs"
import { on, plugin } from "./pib.ts"

const LOCKS = { "pnpm-lock.yaml": "pnpm", "yarn.lock": "yarn", "bun.lock": "bun", "package-lock.json": "npm" }

plugin([
  on("tool_call", "bash", ({ args, cwd }) => {
    const right = Object.entries(LOCKS).find(([file]) => existsSync(`${cwd}/${file}`))?.[1]
    const used = /(?:^|[;&|(])\s*(npm|pnpm|yarn|bun)\s+(?:install|i|ci|add|remove)\b/m.exec(args.command)?.[1]
    if (right && used && used !== right) return { block: `This project uses ${right}, not ${used}` }
  }),
])
