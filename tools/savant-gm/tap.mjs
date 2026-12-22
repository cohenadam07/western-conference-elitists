// GM Savant on a phone-sized screen, tapped, not hovered (jsdom; `npm i --no-save jsdom` first).
//   node tools/savant-gm/tap.mjs [public dir]
// Loads public/gm-savant.html at 375px (TAP_WIDTH=768 or 1280 for the other widths) with its data read from public/gms, and checks that every detail opens by a tap:
// each explainer button opens its own entry (title matching the key's), a second tap closes it, tapping elsewhere
// closes it, the tap-to-read details open, the portfolio chart answers a tap, and the card's newer lines render.
import fs from 'node:fs';
import path from 'node:path';
import zlib from 'node:zlib';
import { JSDOM } from 'jsdom';

const PUB = path.resolve(process.argv[2] || 'public');
let pass = 0, fail = 0;
const ok = (cond, msg) => { if (cond) { pass++; console.log('ok', msg); } else { fail++; console.log('not ok', msg); } };
const W = +process.env.TAP_WIDTH || 375;
const wait = (ms) => new Promise((r) => setTimeout(r, ms));

const html = fs.readFileSync(path.join(PUB, 'gm-savant.html'), 'utf8').replace(/<script src="\/wce-nav\.js"[^>]*><\/script>/, '');
const served = new Map();     // a path -> the file to serve in its place
const readJson = (url) => {
  const made = served.get(decodeURIComponent(new URL(url, 'http://x').pathname));
  if (made) return made();
  const p = path.join(PUB, decodeURIComponent(new URL(url, 'http://x').pathname));
  const f = fs.existsSync(p) ? p : p + '.gz';
  if (!fs.existsSync(f)) return null;
  const raw = fs.readFileSync(f);
  return JSON.parse((f.endsWith('.gz') ? zlib.gunzipSync(raw) : raw).toString('utf8'));
};
const dom = new JSDOM(html, {
  url: 'http://localhost/gm-savant.html', runScripts: 'dangerously', pretendToBeVisual: true,
  beforeParse(w) {
    w.innerWidth = W; w.innerHeight = W < 600 ? 812 : 900;
    w.matchMedia = () => ({ matches: false, addEventListener() {}, removeEventListener() {} });
    w.scrollTo = () => {}; w.Element.prototype.scrollIntoView = () => {};
    w.fetch = async (url) => { const j = readJson(url); return { ok: !!j, status: j ? 200 : 404, json: async () => j }; };
  },
});
const w = dom.window, d = w.document;
const tap = (el) => el.dispatchEvent(new w.MouseEvent('click', { bubbles: true, cancelable: true }));
const pop = () => d.getElementById('expl');
const EXPL = w.eval('EXPL');

for (let i = 0; i < 50 && !d.querySelector('#homeBoard tr.link'); i++) await wait(50);
ok(d.querySelector('#homeBoard tr.link'), `the home board loads at ${W}px`);

// every explainer button on the home page opens its own entry, and a second tap closes it
const ibs = [...d.querySelectorAll('.ib')];
const wrong = [];
for (const b of ibs) {
  tap(b);
  const k = b.dataset.x;
  if (pop().hidden || !EXPL[k] || !pop().querySelector('.xh').textContent.startsWith(EXPL[k].title)) wrong.push(k);
  tap(b);
  if (!pop().hidden) wrong.push(k + ' (did not close)');
}
ok(ibs.length > 5 && !wrong.length, `every explainer button on the home page opens its own entry and closes on a second tap (${ibs.length}; wrong: ${wrong.join(', ') || 'none'})`);
tap(ibs[0]); tap(d.body);
ok(pop().hidden, 'a tap elsewhere closes the explainer');

// every explainer key used in the page source exists, and no two entries share a title
const keys = [...new Set([...html.matchAll(/info\('([a-z_]+)'\)/g)].map((m) => m[1]))];
ok(keys.every((k) => EXPL[k]), `every info() key in the page has an entry (${keys.length})`);
const titles = Object.values(EXPL).map((e) => e.title);
ok(new Set(titles).size === titles.length, 'no two explainers share a title');

// a GM card: Krause (the inherited sentence), then the log's tap details
const idx = readJson('http://x/gms/index.json');
const file = (name) => (idx.people.find((p) => p.name === name) || {}).file;
w.location.hash = 'g=' + file('Jerry Krause');
for (let i = 0; i < 60 && !(d.getElementById('log') && d.querySelector('#log tr td')); i++) await wait(50);
ok(d.querySelector('#log tr td'), 'a GM card opens (Jerry Krause)');
const inh = d.getElementById('inhNote');
ok(inh && !inh.hidden && inh.textContent.includes('Michael Jordan'), 'the inherited sentence names Michael Jordan');
const tb = d.querySelector('#log .tipb');
if (tb) { tap(tb); ok(!pop().hidden && pop().textContent.length > 10, 'a tap-to-read detail in the log opens'); tap(d.body); }
ok(!d.querySelector('#log [title]'), 'no hover-only title details in the log');
const hit = d.querySelector('#port .hit');
if (hit) { tap(hit); ok(!d.getElementById('tip').hidden, 'the portfolio chart answers a tap'); }

// a board-era GM: draft rows carry the board, and its explainer opens
w.location.hash = 'g=' + file('Sam Presti');
await wait(300);
for (let i = 0; i < 60 && !(d.querySelector('#log .ts')); i++) await wait(50);
const draftChip = [...d.querySelectorAll('#logFilter .chip')].find((c) => c.dataset.t === 'draft');
if (draftChip) { tap(draftChip); await wait(50); }
const bn = [...d.querySelectorAll('#log .ts')].find((x) => /best available|consensus/.test(x.textContent));
ok(bn, 'a board-era draft row says where the pick stood on the consensus board (Sam Presti)');
const bib = bn && bn.querySelector('.ib');
if (bib) { tap(bib); ok(!pop().hidden && pop().querySelector('.xh').textContent.startsWith(EXPL.board.title), 'its explainer opens "The board"'); tap(d.body); }
const skill = d.querySelector('#skills');
ok(skill && skill.textContent.includes('Drafting'), 'the skills tiles render');
skill.querySelectorAll('.ib').forEach((b) => { tap(b); if (pop().hidden || !pop().querySelector('.xh').textContent.startsWith(EXPL[b.dataset.x].title)) wrong.push('skills:' + b.dataset.x); tap(b); });
ok(!wrong.length, `every explainer button on the card opens its own entry (wrong: ${wrong.join(', ') || 'none'})`);

// titles (v1.1.0): the board is ranked by the blend; the metric switch and the slider re-rank it; the card has a titles
// panel with its pool; every decision row carries expected titles and the blend
w.location.hash = '';
await wait(200);
const firstName = () => (d.querySelector('#homeBoard tr.link td') || {}).textContent;
const blendTop = firstName();
ok(blendTop === w.eval('IDX').boards.all[0].name, `the home board opens ranked by the blend (${blendTop})`);
const slider = d.getElementById('homeBlend');
slider.value = '100'; slider.dispatchEvent(new w.Event('input', { bubbles: true }));
const byTitles = w.eval('IDX').boards.all.slice().sort((a, b) => b.titles_added - a.titles_added)[0].name;
ok(firstName() === byTitles && /Titles only/.test(d.getElementById('homeBlendNote').textContent), `the slider at titles only ranks by expected titles added (${firstName()})`);
slider.value = '0'; slider.dispatchEvent(new w.Event('input', { bubbles: true }));
const byPoints = w.eval('IDX').boards.all.slice().sort((a, b) => b.gva - a.gva)[0].name;
ok(firstName() === byPoints, `the slider at wins only ranks by points (${firstName()})`);
tap([...d.querySelectorAll('#homeMetric button')].find((b) => b.dataset.v === 'titles'));
ok(d.getElementById('homeBlendCtl').hidden && firstName() === byTitles, 'the expected-titles switch ranks by titles and hides the slider');
ok(/against/.test(d.getElementById('homePool').textContent), 'the board names its pool');
w.location.hash = 'g=' + file('Jerry Krause');
for (let i = 0; i < 60 && !(d.querySelector('#tbars .row')); i++) await wait(50);
ok(d.querySelector('#tbars .row') && /vs /.test(d.getElementById('tbars').textContent), 'the card shows the blend and titles bars with their pool (Krause)');
ok(/Titles won/.test(d.getElementById('titleTiles').textContent) && /Playoff luck/.test(d.getElementById('luck').textContent), 'titles won, expected titles and playoff luck are on the card');
const hdr = d.querySelector('#log tr').textContent;
ok(/Titles, turned out/.test(hdr) && /Blended/.test(hdr), 'every decision row carries expected titles and the blend');
const ibs2 = [...d.querySelectorAll('#tbars .ib, #titleTiles .ib, #luck .ib')];
const wrong2 = ibs2.filter((b) => { tap(b); const bad = pop().hidden || !pop().querySelector('.xh').textContent.startsWith(EXPL[b.dataset.x].title); tap(b); return bad; }).map((b) => b.dataset.x);
ok(ibs2.length >= 6 && !wrong2.length, `every titles explainer on the card opens its own entry (${ibs2.length}; wrong: ${wrong2.join(', ') || 'none'})`);
const wide = [...d.querySelectorAll('.blendctl input')].every((x) => x.getAttribute('aria-label'));
ok(wide, 'the slider has a label');

// number formats on the boards (1.0.1): titles won whole, or one decimal with a shared-credit marker; every other
// titles column always to two decimals; points whole
w.location.hash = '';
await wait(300);
tap(d.querySelector('#homeSeg button[data-v="all"]'));
tap([...d.querySelectorAll('#homeMetric button')].find((b) => b.dataset.v === 'blended'));
await wait(50);
const col = (tbl, re) => { const i = [...tbl.querySelectorAll('tr:first-child th')].findIndex((th) => re.test(th.textContent)); return [...tbl.querySelectorAll('tr.link')].map((tr) => tr.children[i].textContent.trim()); };
const boards = [...d.querySelectorAll('#homeBoard table.t')];
const won = boards.flatMap((t) => col(t, /^Titles won/)), exp = boards.flatMap((t) => col(t, /^Expected titles added/)), xt = boards.flatMap((t) => col(t, /^Expected titles\b(?! added)/)), luck = boards.flatMap((t) => col(t, /^Playoff luck/)), pts = boards.flatMap((t) => col(t, /^Points/));
ok(won.length >= 20 && won.every((v) => /^\d+$|^\d+\.\d\*$/.test(v)), `titles won are whole, or one decimal with the shared marker (${[...new Set(won)].slice(0, 8).join(' ')})`);
ok([...exp, ...xt, ...luck].every((v) => /^[+−]?\d+\.\d{2}$/.test(v)) && exp.length >= 20, `expected titles added, expected titles and playoff luck are always two decimals (${exp.slice(0, 4).join(' ')})`);
ok(pts.every((v) => /^[+−]?[\d,]+$/.test(v)), 'points are whole');
// Jerry West: 4.01 titles, shared, until Dec 9 2026, when his two undated handovers were dated (B31); four of his own
// since. Nobody has a shared title now, so the marker is checked on his file as it was (commit 400ea204131's values).
const westFile = file('Jerry West');
const wonTile = async (f) => {
  w.location.hash = ''; await wait(100);
  w.location.hash = 'g=' + f;
  for (let i = 0; i < 60 && !(d.querySelector('#titleTiles .tile')); i++) await wait(50);
  await wait(300);
  return [...d.querySelectorAll('#titleTiles .tile')].find((t) => /Titles won/.test(t.textContent));
};
const west = readJson(`/gms/g/${westFile}.json`).spells[0];
const tile = await wonTile(westFile);
if (Number.isInteger(west.titles_won)) ok(tile && !tile.querySelector('.tipb.sh') && new RegExp(`Titles won\\D*${west.titles_won}(?!\\.)`).test(tile.textContent.replace(/\s+/g, ' ')), `Jerry West's titles won read ${west.titles_won}, whole and unmarked (${tile ? tile.textContent.trim().replace(/\s+/g, ' ') : 'none'})`);
served.set(`/gms/g/${westFile}-shared.json`, () => {
  const j = readJson(`/gms/g/${westFile}.json`), half = (from, to, other) => ({ from, to, people: [[other, 0.5], ['Jerry West', 0.5]], why: 'undated handover', source: null });
  Object.assign(j.spells[0], { titles_won: 4.0061, splits: [half('1982-04-18', '1982-10-29', 'Bill Sharman'), half('2000-04-19', '2000-10-31', 'Mitch Kupchak')] });
  return j;
});
const sh = (await wonTile(westFile + '-shared'))?.querySelector('.tipb.sh');
ok(sh && /^4\.0\*$/.test(sh.textContent.trim()), `a shared title reads 4.0 with the marker (${sh ? sh.textContent.trim() : 'none'})`);
if (sh) { tap(sh); ok(!pop().hidden && /Shared credit: 4\.01 titles/.test(pop().textContent), 'its tap explains shared credit'); tap(d.body); }

// salaries (1.1.0): no banner and no "coming" badge; the cost rows, cap management, the log's salary columns, the dated
// lists and the cap outlook are there
ok(d.getElementById('salaries').hidden, 'the salaries-coming banner is gone');
const open = async (n, sel) => { w.location.hash = 'g=' + file(n); for (let i = 0; i < 60 && !d.querySelector(sel); i++) await wait(50); await wait(300); };
await open('Dell Demps', '#skills .vrow');
ok(!d.querySelector('#card .soon'), 'no "salaries coming" badge on the card');
const skillText = d.getElementById('skills').textContent;
ok(/Free agency against cost/.test(skillText) && /Re-signing and extensions against cost/.test(skillText), 'the against-cost rows show (Dell Demps)');
ok(/Cap management/.test(skillText) && /over the tax in/.test(skillText), 'cap management shows');
ok(/Against cost, at signing/.test(d.getElementById('log').textContent), 'the log has the against-cost columns');
ok(/^on \d{4}-\d\d-\d\d|^today|^nothing/.test(d.getElementById('inhDay').textContent) && d.getElementById('leftDay').textContent, `each list is dated (${d.getElementById('inhDay').textContent} / ${d.getElementById('leftDay').textContent})`);
await open('Jerry Krause', '#skills .vrow');
const lfChip = [...d.querySelectorAll('#logFilter button, #logFilter .chip')].find((c) => /free agency/i.test(c.textContent) && /left/i.test(c.textContent));
ok(lfChip, 'the log has a left-in-free-agency filter (Krause)');
if (lfChip) { tap(lfChip); await wait(50); ok(!d.getElementById('logNote').hidden, 'the log filtered to left in free agency carries its note'); }
ok(!/Free agency against cost/.test(d.getElementById('skills').textContent), 'a tenure before 2005-06 has no against-cost rows');
await open('Sam Presti', '#capOut table');
const capRows = [...d.querySelectorAll('#capOut table tr')].slice(1);
ok(capRows.length === 3 && /2026-27/.test(capRows[0].textContent) && /\$\d/.test(capRows[0].textContent), 'an active GM shows the cap outlook: this season and the next two (Sam Presti)');
ok(/projected/.test(d.getElementById('capOut').textContent) && /cap holds/i.test(d.getElementById('capOut').textContent), 'the outlook says what is projected and what it leaves out');
ok(/Still in office/.test(d.getElementById('inh').textContent), 'an active GM\'s inherited list carries its note');
for (const n of ['Sam Presti', 'Mitch Kupchak', 'Scott Perry', 'Red Auerbach']) { await open(n, '#skills'); ok(!/\b(null|undefined|NaN)\b/.test(d.getElementById('card').textContent), `no null, undefined or NaN anywhere on the card (${n})`); }

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);
