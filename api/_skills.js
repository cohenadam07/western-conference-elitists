// api/_skills.js — WCE's playbooks, served as MCP skills (Dec 2026).
//
// A skill is a folder with a SKILL.md (a name, a one-line description, then the instructions) and,
// if it needs them, reference files beside it. An assistant sees only each skill's name and
// description up front and reads the rest when a question needs it, so a skill can say far more
// than the server instructions, which Claude cuts at 4,096 characters (tools/savant-mcp/instructions.mjs).
//
// THE FOLDERS
//   connector-skills/public/<name>/     listed on every address, keyed or not
//   connector-skills/analysis/<name>/   listed only where savant_sql and savant_analyze are
//                                       (founder keys, or every key once PRO_ANALYSIS_OPEN is on)
// Adam's own content skills (research, visuals, clips) are not here and must never be: this
// connector is public and anything in these folders reaches every fan who connects.
//
// HOW IT IS SERVED
// The official skills extension (@modelcontextprotocol/server/ext/skills) answers skills/list,
// skills/get and resources/read on skill:// addresses, with every file's size and SHA-256 digest,
// which the assistant checks before it uses a byte. A changed file is a new digest, and Claude
// asks a person to approve a skill again when its files change, so batch edits to these folders.
// Apps that speak the 2026-07-28 protocol see them (Claude's typed chat, Claude Code); the tools
// and answers are the same for apps that don't.
//
// The files are read once per copy of the function (vercel.json includes the folder). A skill
// with a problem is left out and logged rather than taking the connector down with it;
// tools/savant-mcp/skills.mjs fails on any problem, so one never reaches main.

import { readdirSync, readFileSync, statSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { SkillsExtension, memorySkillFiles } from '@modelcontextprotocol/server/ext/skills'

export const SKILLS_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../connector-skills')
export const TIERS = ['public', 'analysis']

// Every file under one tier's folder, keyed by its path below the tier ('scouting-report/SKILL.md').
export function readTier(tier, root = SKILLS_ROOT) {
  const files = {}
  const base = path.join(root, tier)
  const walk = (rel) => {
    let names
    try { names = readdirSync(path.join(base, rel)) } catch { return }
    for (const name of names.sort()) {
      if (name.startsWith('.')) continue
      const r = rel ? `${rel}/${name}` : name
      const full = path.join(base, r)
      if (statSync(full).isDirectory()) walk(r)
      else files[r] = readFileSync(full)
    }
  }
  walk('')
  return files
}

const warnings = []
async function catalog(files, cacheHint) {
  try {
    return await SkillsExtension.load(memorySkillFiles(files), { cacheHint, onWarning: (w) => { warnings.push(w); console.error('[mcp] skill left out:', w.path, w.message) } })
  } catch (err) {
    console.error('[mcp] skills could not be loaded:', err)
    return SkillsExtension.load(memorySkillFiles({}))
  }
}

// Loaded once, when the function starts. Public skills may be cached by any client for five minutes;
// the analysis tier is per key, so only the asking client may keep it.
const publicFiles = readTier('public')
const analysisFiles = readTier('analysis')
const CATALOGS = {
  public: await catalog(publicFiles, { ttlMs: 300000, cacheScope: 'public' }),
  analysis: await catalog({ ...publicFiles, ...analysisFiles }, { ttlMs: 300000, cacheScope: 'private' }),
}

export const skillsFor = ({ analysis = false } = {}) => (analysis ? CATALOGS.analysis : CATALOGS.public)
export const skillNames = (tier) => skillsFor({ analysis: tier === 'analysis' }).entries.map((s) => s.frontmatter.name)
export const skillWarnings = () => [...warnings]
