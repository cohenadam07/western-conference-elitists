import fs from 'fs'; import { project } from './project.mjs';
const d = JSON.parse(fs.readFileSync(new URL('./roster_builder.json', import.meta.url))), T = JSON.parse(fs.readFileSync('/tmp/w/roster/js_check.json'));
let worst = 0, sum = 0; for (const t of T) { const r = project(d, t.team, t.men); worst = Math.max(worst, Math.abs(r.net - t.net)); sum = Math.max(sum, Math.abs(r.men.reduce((a, m) => a + m.share, 0) - 5)); }
console.log(T.length, 'rosters, biggest gap to Python', worst.toFixed(5), '| shares off 5 by at most', sum.toExponential(1)); if (worst > .01) process.exit(1);
