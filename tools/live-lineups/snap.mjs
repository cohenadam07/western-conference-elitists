// Screenshot one replay moment of a finished game, from ESPN's summary saved on this Mac (saved-espn.mjs: nothing is
// sent to ESPN, and the browser is not dressed as desktop Chrome).
// Usage: node tools/live-lineups/snap.mjs <gid> <at> <outdir> <tabs comma> <WxH,...> [drawer]
import { chromium } from 'playwright'; import fs from 'node:fs'; import { UA, requireSaved, serveSavedESPN } from './saved-espn.mjs';
const [gid, at, out, tabs, vps, drawer] = process.argv.slice(2); const season = requireSaved(gid); fs.mkdirSync(out, { recursive: true });
const b = await chromium.launch({ executablePath: process.env.LL_CHROME });
const p = await b.newPage({ userAgent: UA }); const espn = await serveSavedESPN(p, { season });
const errs = []; p.on('pageerror', e => errs.push(e.message)); p.on('console', m => m.type() === 'error' && errs.push(m.text()));
await p.goto(`http://localhost:4173/live-lineups.html?replay=${gid}&at=${at}&speed=0`); await p.waitForFunction(() => window.__ll?.A, null, { timeout: 30000 }); await p.waitForTimeout(2500);
for (const vp of vps.split(',')) { const [w, h] = vp.split('x').map(Number); await p.setViewportSize({ width: w, height: h });
  for (const t of tabs.split(',')) { await p.locator(`[data-tab="${t}"]:visible`).first().click(); await p.waitForTimeout(200);
    const over = await p.evaluate(() => document.documentElement.scrollWidth - innerWidth); await p.screenshot({ path: `${out}/${t}-${vp}.png`, fullPage: true }); console.log(t, vp, 'overflow', over); }
  if (drawer) { await p.locator('[data-tab="now"]:visible').first().click(); await p.locator('[data-act="drawer"]').click(); await p.waitForTimeout(200); await p.screenshot({ path: `${out}/drawer-${vp}.png` }); await p.locator('.drawer .x').click(); } }
console.log(errs.join('\n') || 'no errors'); console.log(espn.line()); await b.close();
