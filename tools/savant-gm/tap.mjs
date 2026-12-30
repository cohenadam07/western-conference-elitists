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
// the page counts in wins: one decimal under ten, whole from there; the data is in points
const inWins = (v) => { const x = Math.abs(v) / w.eval('IDX').meta.points_per_win; return x >= 9.95 ? String(Math.round(x)) : x < 0.05 ? '0' : x.toFixed(1); }, signed = (v) => (inWins(v) === '0' ? '' : v > 0 ? '+' : '\u2212') + inWins(v);

for (let i = 0; i < 50 && !d.querySelector('#homeBoard tr.link'); i++) await wait(50);
ok(d.querySelector('#homeBoard tr.link'), `the home board loads at ${W}px`);

// every explainer button on the home page opens its own entry, and a second tap closes it
const ibs = [...d.querySelectorAll('.ib')];
const wrong = [];
for (const b of ibs) {
  tap(b);
  const k = b.dataset.x;
  if (pop().hidden || !EXPL[k] || !pop().querySelector('.xh').textContent.startsWith(EXPL[k].title) || pop().querySelector('.xh').nextElementSibling.textContent !== EXPL[k].tldr) wrong.push(k);
  tap(b);
  if (!pop().hidden) wrong.push(k + ' (did not close)');
}
ok(ibs.length > 5 && !wrong.length, `every explainer button on the home page opens its own entry, its one-line answer first, and closes on a second tap (${ibs.length}; wrong: ${wrong.join(', ') || 'none'})`);
tap(ibs[0]); tap(d.body);
ok(pop().hidden, 'a tap elsewhere closes the explainer');

// every explainer key used in the page source exists, and no two entries share a title
const keys = [...new Set([...html.matchAll(/info\('([a-z_]+)'\)/g)].map((m) => m[1]))];
ok(keys.every((k) => EXPL[k]), `every info() key in the page has an entry (${keys.length})`);
const titles = Object.values(EXPL).map((e) => e.title);
ok(new Set(titles).size === titles.length, 'no two explainers share a title');

const idx = readJson('http://x/gms/index.json');
const file = (name) => (idx.people.find((p) => p.name === name) || {}).file;
// the inherited sentence, on a card whose number is mostly what he took over (build_page.inherited_note decides whose are)
const noted = idx.people.map((p) => ({ p, g: p.spells.length === 1 && readJson(`http://x/gms/g/${p.file}.json`) })).find((x) => x.g && x.g.spells[0].inherited_note);
ok(noted, 'some card carries the inherited sentence');
w.location.hash = 'g=' + noted.p.file;
const inh = d.getElementById('inhNote');
for (let i = 0; i < 60 && !(!inh.hidden && inh.textContent); i++) await wait(50);
ok(!inh.hidden && inh.textContent.includes(noted.g.spells[0].inherited_note), `the inherited sentence names who he took over (${noted.g.name})`);

// a GM card: Krause, then the log's tap details
w.location.hash = 'g=' + file('Jerry Krause');
for (let i = 0; i < 60 && !(d.getElementById('name').textContent === 'Jerry Krause' && d.querySelector('#log tr td')); i++) await wait(50);
ok(d.getElementById('name').textContent === 'Jerry Krause' && d.querySelector('#log tr td'), 'a GM card opens (Jerry Krause)');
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
const homeName = () => (d.querySelector('#homeBoard tr.link .gl') || {}).textContent;
ok(d.querySelectorAll('#teams a').length === 30 && [...d.querySelectorAll('#teams a')].every((a) => /^#g=/.test(a.getAttribute('href')) && /: /.test(a.getAttribute('aria-label'))), 'thirty teams, each leading to who runs it');
// the front page opens on how it aged (Adam, Dec 29 2026: "It should probably default to in hindsight"; renamed Dec 30); files without the halves stay on the blend
const HALF = !!w.eval('IDX').boards.all[0].turned_out, HS = (r, m) => { const [g, t] = HALF ? r.turned_out : [r.gva, r.titles_added]; return m === 'points' ? g : m === 'titles' ? t : g + w.eval('IDX').meta.titles.lambda * t; }, topOf = (b, m) => w.eval('IDX').boards[b].slice().sort((a, c) => HS(c, m) - HS(a, m))[0].name;
ok(!HALF || (d.querySelector('#homeHow [aria-pressed="true"]').dataset.v === 'turned_out' && [...d.querySelectorAll('#homeHow button')].map((b) => b.textContent).join() === 'How it aged,At the time,Blended'), 'the rankings open in hindsight, the leftmost button');
ok(homeName() === topOf('active'), `the front page opens on the front offices in charge now (${homeName()})`);
tap(d.querySelector('#homeSeg button[data-v="all"]'));
ok(homeName() === topOf('all'), `all-time, it leads with ${homeName()}`);
tap(d.getElementById('homeMore'));
ok(d.querySelectorAll('#homeBoard tr.link:not(.nr)').length === w.eval('IDX').boards.all.length && d.querySelectorAll('#homeBoard tr.nr').length === w.eval('IDX').unranked.length, 'and "show all" shows every job, ranked or not');
tap([...d.querySelectorAll('#homeMetric button')].find((b) => b.dataset.v === 'titles'));
ok(homeName() === topOf('all', 'titles') && d.getElementById('homeBlendCtl').hidden, 'the titles switch ranks the front page by titles added');
ok(/against/.test(d.getElementById('homePool').textContent), 'the front page names its pool');
// how they are graded (Dec 29 2026): his moves as projected that day, turned out, or the score; with who is listed and wins or titles, any mix.
// The right order is worked out here from the cards' own numbers, not from the board's
if (!w.eval('IDX').boards.all[0].turned_out) ok(d.getElementById('homeHow').hidden, 'files from before the switch: it is not offered');
else {
  const I = w.eval('IDX'), cardOf = {}, press = (id, v) => tap(d.querySelector(`#${id} button[data-v="${v}"]`));
  for (const r of I.boards.all) cardOf[r.file + r.team + r.start] = JSON.parse(zlib.gunzipSync(fs.readFileSync(path.join(PUB, 'gms/g', r.file + '.json.gz')))).spells.find((s) => s.team === r.team && s.start === r.start);
  const F = { both: (c) => [c.gm_value_added['0.05'], c.titles_added], at_time: (c) => (c.on_the_day.ranked ? [c.on_the_day.points, c.on_the_day.titles] : null), turned_out: (c) => [c.gm_value_added_turned_out['0.05'], c.titles_added_turned_out] }, L = I.meta.titles.lambda, bad = [];
  let seen = 0;
  for (const whoIs of ['active', 'all']) for (const how of Object.keys(F)) for (const m of ['blended', 'points', 'titles']) {
    press('homeSeg', whoIs); press('homeHow', how); press('homeMetric', m); if (d.getElementById('homeMore')) tap(d.getElementById('homeMore'));
    const val = (r) => { const [g, t] = F[how](cardOf[r.file + r.team + r.start]); return m === 'points' ? g : m === 'titles' ? t : g + L * t; };
    const want = I.boards[whoIs].filter((r) => F[how](cardOf[r.file + r.team + r.start])).sort((a, b) => val(b) - val(a)), got = [...d.querySelectorAll('#homeBoard tr.link:not(.nr)')];
    if (got.length !== want.length || got.some((tr, i) => tr.dataset.g !== want[i].file)) bad.push(`${whoIs} ${how} ${m}`);
    const c = cardOf[want[0].file + want[0].team + want[0].start];
    if (!got[0].querySelector('.sc').textContent.startsWith(signed(F[how](c)[0]))) bad.push(`${whoIs} ${how} ${m}: the number shown`);
    // under each name, his best and worst move by the grading chosen (Adam, Dec 30 2026)
    if (want[0].moves) for (const [i, r] of want.entries()) {
      const say = [...got[i].querySelectorAll('.bw span')].map((x) => x.textContent), mv = r.moves[how].map((x, z) => x && `${['Best', 'Worst'][z]} ${x.slice(0, 40)}`).filter(Boolean);
      if (say.length !== mv.length || say.some((x, z) => !x.startsWith(mv[z]))) { bad.push(`${whoIs} ${how} ${m}: ${r.name}'s moves`); break; }
    }
    seen++;
  }
  ok(seen === 18 && !bad.length, `every mix of who, how graded and what counts is in the right order (${seen}; wrong: ${bad.join(', ') || 'none'})`);
  press('homeSeg', 'all'); press('homeMetric', 'blended'); press('homeHow', 'turned_out');
  const place = (n) => [...d.querySelectorAll('#homeBoard tr.link')].findIndex((tr) => tr.querySelector('.gl').textContent === n) + 1, lr = place('Larry Riley');
  press('homeHow', 'at_time');
  ok(lr < 40 && place('Larry Riley') > lr, `Larry Riley, who left Stephen Curry behind, is ${lr} on how it aged and ${place('Larry Riley')} at the time`);
  const blind = I.boards.all.filter((r) => !r.at_time).length;
  ok(/scored on what our models projected that day. How it worked out does not count/.test(d.getElementById('homeHowNote').textContent) && blind > 20 && d.getElementById('homePool').textContent.includes(`${blind} jobs are not ranked`), `the switch says what it does, and the pool line says who is left out (${blind})`);
  // clearer (Adam, Dec 29 2026): every row of buttons says what it changes, and each way of grading opens with its own question
  for (const k of ['home']) {
    press(k + 'Seg', 'active');
    const named = ['Seg', 'How', 'Metric'].map((q) => { const s = d.getElementById(k + q), l = d.getElementById(s.getAttribute('aria-labelledby')); return !s.hidden && !s.parentNode.hidden && l && s.parentNode.contains(l) ? l.textContent : ''; });
    ok(named.join() === 'Rank,Graded,Counting', `${k}: each row of buttons is named (${named.join(', ')})`);
    const q = ['both', 'at_time', 'turned_out'].map((h) => { press(k + 'How', h); const n = d.getElementById(k + 'HowNote'); return [n.querySelector('b').textContent, n.textContent.length]; });
    ok(new Set(q.map((x) => x[0])).size === 3 && q.every((x) => /\?$/.test(x[0]) && x[1] < 230), `${k}: each way of grading asks its own question, and is short (${q.map((x) => x.join(' ')).join('; ')})`);
  }
  press('homeHow', 'both');
  press('homeMetric', 'points'); ok(/^Did he win.*The games his teams won/.test(d.getElementById('homeHowNote').textContent), 'counting wins only, the words say games and not titles');
  press('homeHow', 'turned_out'); press('homeMetric', 'blended'); press('homeSeg', 'all');
}
// a team's name finds its GMs, whoever runs it now first; accents don't matter
const hq = d.getElementById('homeq'); hq.value = 'boston'; hq.dispatchEvent(new w.Event('input', { bubbles: true }));
const found = [...d.querySelectorAll('#homeRes .rn')].map((x) => x.textContent), nowBos = w.eval('IDX').people.filter((p) => p.spells.some((s) => s.team === 'BOS' && s.active)).map((p) => p.name);
ok(nowBos.includes(found[0]) && found.includes('Danny Ainge'), `searching a team finds its GMs, today's first (${found.slice(0, 3).join(', ')})`);
tap(d.body);
ok(d.getElementById('homeRes').hidden, 'a tap elsewhere closes the results');
w.location.hash = ''; await wait(100);
const slider = d.getElementById('homeBlend');
slider.value = '100'; slider.dispatchEvent(new w.Event('input', { bubbles: true }));
ok(homeName() === topOf('all', 'titles') && /titles added alone/.test(d.getElementById('homeBlendNote').textContent), `the slider at titles only ranks by titles added (${homeName()})`);
slider.value = '0'; slider.dispatchEvent(new w.Event('input', { bubbles: true }));
ok(homeName() === topOf('all', 'points'), `the slider at wins only ranks by wins (${homeName()})`);
slider.value = '50'; slider.dispatchEvent(new w.Event('input', { bubbles: true }));
w.location.hash = 'g=' + file('Jerry Krause');
for (let i = 0; i < 60 && !(d.getElementById('name').textContent === 'Jerry Krause' && d.querySelector('#place .pl2')); i++) await wait(50);
const nJobs = w.eval('IDX').boards.all.length, kAt = w.eval('IDX').boards.all.slice().sort((a, b) => HS(b) - HS(a)).findIndex((r) => r.file === file('Jerry Krause')) + 1;
if (HALF) ok(/how it aged/.test(d.querySelector('#place b').textContent) && /At the time .*Blended/.test(d.querySelector('#place .alts').textContent), `his card opens on how it aged, like the board, and says the other two (${d.querySelector('#place .alts').textContent})`);
ok(d.querySelectorAll('#place .pl2').length === 2 && d.getElementById('place').textContent.includes(`against those ${nJobs} jobs`) && new RegExp(`\\b${kAt}(st|nd|rd|th)\\b`).test(d.getElementById('place').textContent), `the card shows his rank (${kAt} of ${nJobs}) and the wins and titles bars with their pool (Krause)`);
ok(/titles? won.*expected from those teams.*added against an average GM/.test(d.getElementById('titleTiles').textContent) && [...d.querySelectorAll('#luck .name')].some((x) => /^Playoffs/.test(x.textContent)), 'titles won, expected titles and playoff luck are on the card');
// B603: a number asked for by a name the file does not have read as a bare dash inside a sentence
if (HALF) ok(!/(over|left|inherited|holds) —/.test(d.getElementById('p-over').textContent), 'no sentence on the overview has a blank where its number goes');
const hdr = d.querySelector('#log tr').textContent;
ok(/Titles, turned out/.test(hdr) && /together|Overall|both/i.test(hdr), `every decision row carries titles, and wins and titles together (${hdr})`);
const ibs2 = [...d.querySelectorAll('#place .ib, #titleTiles .ib, #luck .ib')];
const wrong2 = ibs2.filter((b) => { tap(b); const bad = pop().hidden || !pop().querySelector('.xh').textContent.startsWith(EXPL[b.dataset.x].title); tap(b); return bad; }).map((b) => b.dataset.x);
ok(ibs2.length >= 6 && !wrong2.length, `every titles explainer on the card opens its own entry (${ibs2.length}; wrong: ${wrong2.join(', ') || 'none'})`);
const wide = [...d.querySelectorAll('.blendctl input')].every((x) => x.getAttribute('aria-label'));
ok(wide, 'the slider has a label');

// number formats on the boards (1.0.1): titles won whole, or one decimal with a shared-credit marker; every other
// titles column always to two decimals; wins whole from ten, one decimal under
w.location.hash = '';
await wait(300);
tap(d.querySelector('#homeSeg button[data-v="all"]'));
const col = (tbl, re) => { const i = [...tbl.querySelectorAll('tr:first-child th')].findIndex((th) => re.test(th.textContent)); return [...tbl.querySelectorAll('tr.link:not(.nr)')].map((tr) => tr.children[i].textContent.trim()); };
if (d.getElementById('homeMore')) tap(d.getElementById('homeMore'));
const boards = [...d.querySelectorAll('#homeBoard table')];
const wonOf = boards.flatMap((t) => col(t, /^Titles won/)), won = wonOf.map((v) => v.split(' of ')[0].trim()), xt = wonOf.map((v) => v.split(' of ')[1]), exp = boards.flatMap((t) => col(t, /^Titles added/)).map((v) => v.replace(/ titles$/, '')), pts = boards.flatMap((t) => col(t, /^Wins added/)).map((v) => v.replace(/ wins$/, ''));
ok(won.length >= 20 && won.every((v) => /^\d+$|^\d+\.\d\*$/.test(v)), `titles won are whole, or one decimal with the shared marker (${[...new Set(won)].slice(0, 8).join(' ')})`);
ok(exp.every((v) => /^[+−]?\d+\.\d{2}$/.test(v)) && xt.every((v) => /^\d+\.\d{1,2}$/.test(v)) && exp.length >= 20, `titles added are always two decimals, titles expected one or two (${exp.slice(0, 4).join(' ')}; ${xt.slice(0, 3).join(' ')})`);
const topRow = w.eval('IDX').boards.all.slice().sort((a, b) => HS(b) - HS(a))[0];
ok(pts.length >= 20 && pts.every((v) => /^([+−]\d\.\d|[+−]\d{2,3}|0)$/.test(v)) && pts[0] === signed(HALF ? topRow.turned_out[0] : topRow.gva), `wins are whole from ten and to one decimal under it (${pts.slice(0, 4).join(' ')})`);
// everyone in office is ranked, a short job says how long it is, and the two other Leaders views open at their own addresses
const act = w.eval('IDX').boards.active, inOffice = w.eval('IDX').people.flatMap((p) => p.spells).filter((s) => s.active).length;
ok(act.length === inOffice && act.some((r) => r.short), `every GM in office is ranked (${act.length})`);
const shorts = w.eval('IDX').boards.all.filter((r) => r.short).length;
ok(shorts > 0 && d.querySelectorAll('#homeBoard .short').length === shorts, `every job under two finished seasons says how long it is (${shorts})`);
// Leaders: a card for every skill, each with its best three; the overall rankings are the front page's alone. No drop-down: it opened blank for Adam (B599)
w.location.hash = 'leaders'; await wait(100);
const SK = w.eval('SKILLS'), cardsOf = [...d.querySelectorAll('#skGrid .skc')], shownSkills = SK.filter((k) => w.eval('IDX').skills[k[0]]);
ok(!d.querySelector('select'), 'no drop-down menu anywhere on the page');
ok(shownSkills.length === Object.keys(w.eval('IDX').skills).length && cardsOf.length === shownSkills.length && cardsOf.every((c, i) => c.querySelector('h3').textContent.trim() && c.querySelector('p').textContent.length > 20 && [...c.querySelectorAll('.skr .sn')].map((x) => x.firstChild.textContent).join() === w.eval('IDX').skills[shownSkills[i][0]].rows.slice(0, 3).map((r) => r.name).join()), `every skill has a card that says what it is and names its best three (${cardsOf.length})`);
tap(d.querySelector('#skWho [data-v="active"]')); ok([...d.querySelectorAll('#skGrid .skc')].every((c, i) => { const L = w.eval('IDX').skills[shownSkills[i][0]].rows.filter((r) => r.active); return c.querySelectorAll('.skr').length === Math.min(3, L.length) && (!L.length || c.querySelector('.sn').firstChild.textContent === L[0].name); }), 'and the same for GMs in office');
tap(d.querySelector('#skWho [data-v="all"]'));
w.location.hash = d.querySelector('#skGrid .skm').getAttribute('href').slice(1); await wait(100);
const sk = w.eval('IDX').skills[SK[0][0]];
ok(d.getElementById('skGrid').hidden && !d.getElementById('skOne').hidden && d.querySelector('#skillBoard .gl').textContent === sk.rows[0].name && d.getElementById('skName').textContent.includes(SK[0][2]), `one skill opens whole, best first (${sk.rows[0].name})`);
tap(d.querySelector('#skEnd [data-v="worst"]'));
ok(d.querySelector('#skillBoard .gl').textContent === sk.rows[sk.rows.length - 1].name, 'and turns over to the worst');
tap(d.getElementById('skMore'));
ok(d.querySelectorAll('#skillBoard .lr').length === sk.rows.length, `and shows all ${sk.rows.length}`);
w.location.hash = 'leaders-skills'; await wait(100); ok(!d.getElementById('skGrid').hidden, 'the old address of By skill still opens');
tap(d.querySelector('#ltabs [data-v="trades"]')); await wait(100);
const tr0 = w.eval('IDX').skills.trades.rows.filter((r) => r.n >= 20 && r.at_time != null && r.active).sort((a, b) => b.value / b.seasons - a.value / a.seasons)[0];
ok(w.location.hash === '#leaders-trades' && d.querySelector('#callsList .gl').textContent === tr0.name && d.querySelectorAll('#callsList .lr:first-child .db').length === 2, `Trades lists who came out ahead first, both grades (${tr0.name})`);
// a GM who shares the credit for a title: whoever has one now (Jerry West did until the 1982 handover was dated)
const sharer = w.eval('IDX').boards.all.find((r) => r.titles_won % 1 > 0.05);
if (!sharer) ok(true, 'no title is shared today, so no marker to check');
else {
  w.location.hash = 'g=' + sharer.file;
  for (let i = 0; i < 80 && d.getElementById('name').textContent !== sharer.name; i++) await wait(50);
  await wait(300);
  const sh = d.querySelector('#titleTiles .tipb.sh'), one = sharer.titles_won.toFixed(1);
  ok(sh && sh.textContent.trim() === `${one}*`, `${sharer.name}'s titles won read ${one} with the marker (${sh ? sh.textContent.trim() : 'none'})`);
  if (sh) { tap(sh); ok(!pop().hidden && pop().textContent.includes(`Shared credit: ${sharer.titles_won.toFixed(2)} titles`), 'its tap explains shared credit'); tap(d.body); }
}

// salaries (1.1.0): the cost rows, cap management, the log's salary columns, the dated
// lists and the cap outlook are there
const open = async (n, sel) => { w.location.hash = 'g=' + file(n); for (let i = 0; i < 60 && !d.querySelector(sel); i++) await wait(50); await wait(300); };
await open('Dell Demps', '#skills .strip');
const skillText = d.getElementById('skills').textContent;
ok(/Free agency against cost/.test(skillText) && /Re-signing and extensions against cost/.test(skillText), 'the against-cost rows show (Dell Demps)');
const capText = d.getElementById('capman').textContent;
ok(/Dead money.*on the cap/.test(d.getElementById('capTiles').textContent) && /Tax paid/.test(d.getElementById('capTiles').textContent) && d.querySelectorAll('#capLead li').length >= 1 && (!w.eval('CUR').spells[0].books || (/Payroll, season by season/.test(capText) && d.querySelectorAll('#capman .py').length === w.eval('CUR').spells[0].books.length)), 'cap management, the tax and payroll by season show');
ok(/Against cost, at signing/.test(d.getElementById('log').textContent), 'the log has the against-cost columns');
ok(/^Valued on \d{4}-\d\d-\d\d|^Nothing/.test(d.getElementById('inhDay').textContent) && d.getElementById('leftDay').textContent, `each list is dated (${d.getElementById('inhDay').textContent} / ${d.getElementById('leftDay').textContent})`);
await open('Jerry Krause', '#skills .strip');
const lfChip = [...d.querySelectorAll('#logFilter button, #logFilter .chip')].find((c) => /free agency/i.test(c.textContent) && /left/i.test(c.textContent));
ok(lfChip, 'the log has a left-in-free-agency filter (Krause)');
if (lfChip) { tap(lfChip); await wait(50); ok(!d.getElementById('logNote').hidden, 'the log filtered to left in free agency carries its note'); }
ok(!/Free agency against cost/.test(d.getElementById('skills').textContent), 'a tenure before 2005-06 has no against-cost rows');
await open('Sam Presti', '#capOut .by');
const capRows = [...d.querySelectorAll('#capOut .by')], capOf = w.eval('CUR').spells[0].cap_outlook;
ok(capRows.length === 3 && /2026-27/.test(capRows[0].textContent) && /\$\d/.test(capRows[0].textContent), 'an active GM shows the cap outlook: this season and the next two (Sam Presti)');
ok(capRows.every((x, i) => { const L = ['cap', 'tax', 'first_apron', 'second_apron'].filter((k) => capOf[i].lines[k]), D = [...x.querySelectorAll('.dist>div')]; return D.length === L.length && D.every((q, j) => { const v = capOf[i].total - capOf[i].lines[L[j]]; return q.textContent.includes(`$${(Math.abs(v) / 1e6).toFixed(1)}M ${v > 0 ? 'over' : 'under'}`); }); }), 'and how far over or under each line every season is');
ok(/projected/.test(d.getElementById('capOut').textContent) && /cap holds/i.test(d.getElementById('capOut').textContent), 'the outlook says what is projected and what it leaves out');
ok(/What each player and pick has produced since that day, plus what is still projected/.test(d.getElementById('inh').textContent), 'an active GM\'s inherited list carries its note');
for (const n of ['Sam Presti', 'Mitch Kupchak', 'Scott Perry', 'Red Auerbach']) { await open(n, '#skills'); ok(!/\b(null|undefined|NaN)\b/.test(d.getElementById('card').textContent), `no null, undefined or NaN anywhere on the card (${n})`); }

// 2.0.0: the card's tabs. One is open at a time, each opens by a tap and by its own address, and holds what it says
await open('Sam Presti', '#skills .strip');
const shownPanes = () => [...d.querySelectorAll('.pane')].filter((p) => !p.hidden).map((p) => p.id);
ok(shownPanes().join() === 'p-over', `a card opens on its overview, one tab at a time (${shownPanes()})`);
const G = w.eval('CUR'), S = G.spells[w.eval('SPELL')];
const sumText = d.getElementById('sum').textContent, whole = (v) => Math.abs(Math.round(v)).toLocaleString('en-US'), draftLuck = S.pick_luck ? S.pick_luck['0.05'] : 0, spent = S.payroll || 0;
const VS0 = w.eval('seen')(S);
ok([S.produced_margin_adj, VS0.left, -VS0.inherited, ...(S.pick_luck ? [-draftLuck] : []), ...(S.payroll == null ? [] : [-spent]), VS0.gva].every((v) => sumText.includes(signed(v))), 'the sum shows what he won, left, took over, his luck in the draft, his payroll and the total, in wins');
ok(Math.abs(S.produced_margin_adj + VS0.left - VS0.inherited - draftLuck - spent - VS0.gva) < 1 && (!HALF || VS0.gva === S.gm_value_added_turned_out['0.05']), 'and its parts add up to the total, which is the number the board shows');
if (S.top_moves) {
  const pinned = [...d.querySelectorAll('#port .pinm')], listed = [...d.querySelectorAll('#bw .mv')];
  ok(pinned.length === listed.length && listed.length === 6 && S.top_moves.best.every((m) => m.points || m.titles) && [...S.top_moves.best, ...S.top_moves.worst].every((m) => d.getElementById('bw').textContent.includes(signed(m.points))), `every numbered mark on the chart is a move in the list (${pinned.length})`);
  tap(pinned[0]);
  ok(!d.getElementById('tip').hidden && d.getElementById('tip').textContent.length > 20, 'a tap on a mark says what the move was');
}
for (const [k, sel, what] of [['draft', '#dc .dot', 'every graded pick is a dot'], ['trades', '#ts .dot', 'every trade with both grades is a dot'], ['roster', '#left .as', 'the assets are listed'], ['log', '#log tr td', 'the log is there'], ['style', '#habitNote', 'the habits are explained']]) {
  tap(d.querySelector(`#ctabs [data-tab="${k}"]`)); await wait(30);
  ok(shownPanes().join() === `p-${k}` && d.querySelector(sel) && w.location.hash.endsWith(`&tab=${k}`), `the ${k} tab opens, alone, with its own address: ${what}`);
}
const mine = G.decisions.filter((x) => x.team === S.team && x.date >= (S.credited_from || S.start));
ok(d.querySelectorAll('#dc .dot').length === mine.filter((x) => x.type === 'draft' && x.turned_out != null).length, 'the draft chart leaves no graded pick out');
ok(d.querySelectorAll('#ts .dot').length === mine.filter((x) => /^(trade|sign-and-trade)$/.test(x.type) && x.at_time != null && x.turned_out != null).length, 'the trade chart leaves no graded trade out');
ok(!/\d(1|2|3)th\b/.test(d.getElementById('passed').textContent.replace(/1[123]th/g, '')), 'the slots of players passed on read as ordinals');
if (S.habits) ok(d.querySelectorAll('#habits .row').length === Object.keys(w.eval('IDX').meta.habits.kinds).length && /CONTEXT/.test(d.getElementById('habits').textContent), 'every habit has its bar, marked CONTEXT');
if (S.built) ok(Math.abs([...d.querySelectorAll('#mixKey b')].reduce((a, b) => a + parseInt(b.textContent, 10), 0) - 100) <= 2, 'the ways the roster was built add up to 100%');
w.location.hash = 'g=' + file('Jerry Krause') + '&tab=trades';
for (let i = 0; i < 60 && d.getElementById('name').textContent !== 'Jerry Krause'; i++) await wait(50);
ok(shownPanes().join() === 'p-trades', 'an address with a tab opens on it');

// an address that is nobody's page says so, and shows no empty panels; the next good one works
w.location.hash = 'g=nobody';
for (let i = 0; i < 60 && d.getElementById('missing').hidden; i++) await wait(50);
ok(d.getElementById('name').textContent === 'Not found' && !shownPanes().length, 'an unknown GM says so and shows no empty panels');
await open('Sam Presti', '#skills .strip');
ok(shownPanes().join() === 'p-over' && d.getElementById('missing').hidden && d.querySelectorAll('#ctabs [data-tab]').length === 7 && /What if/.test(d.getElementById('ctabs').textContent), 'and the next GM opens whole');

// Dec 22, 2026: each season's rank, two front offices side by side, and every pick owned or owed
const text = (sel, root = d) => [...root.querySelectorAll(sel)].map((x) => x.textContent), xs = (root) => [...root.querySelectorAll('.ib')].filter((b) => !EXPL[b.dataset.x]).map((b) => b.dataset.x);
const SR = S.season_ranks.slice().reverse();
ok(text('#sr .pnum').length === 8 && /So far/.test(text('#sr .srow')[0]) && !/So far/.test(text('#sr .srow')[1]), 'the seasons open on the latest eight, the one under way marked');
tap(d.getElementById('srMore'));
ok(d.querySelectorAll('#sr .srow').length === SR.length && SR.every((r, i) => parseInt(text('#sr .pnum')[i], 10) === r.rank && text('#sr .srow .rv')[i] === signed(r.value)), `and "show all" gives all ${SR.length}, each with its own rank and value`);
ok(d.getElementById('srLead').textContent.includes(`in ${SR.filter((r) => !r.so_far && r.rank <= 10).length} of ${SR.filter((r) => !r.so_far).length} finished seasons`), 'the count of top-ten seasons leaves out the one under way');

const cmp = d.querySelector('#place a.cmp').getAttribute('href');
ok(/^#compare=prestsa99x,$/.test(cmp), 'the card leads to the comparison in one tap');
const versus = async (h) => { w.location.hash = h; await wait(150); for (let i = 0; i < 60 && !(d.querySelector('#vsRows .vr') && w.eval('VS').length); i++) await wait(50); await wait(50); return w.eval('VS'); };
let V = await versus(cmp.slice(1));
const inCharge = w.eval('IDX').boards.active, nx = inCharge[inCharge.findIndex((r) => r.file === 'prestsa99x') + 1];
ok(!d.getElementById('compare').hidden && d.getElementById('card').hidden && V[0].g.name === 'Sam Presti' && V[1].file === nx.file, `it opens on him and the next on the board (${V[1].g.name})`);
V = await versus('compare=prestsa99x,moreyda99x');
const rowOf = (name) => [...d.querySelectorAll('#vsRows .vr')].find((r) => r.querySelector('.name').textContent.replace(/\s*i$/, '').trim() === name), vals = (name) => text('.vc .rv', rowOf(name));
const wants = { 'Wins added': (x) => signed(HALF ? x.gm_value_added_turned_out['0.05'] : x.gm_value_added['0.05']), ...(w.eval('IDX').boards.all[0].turned_out ? { 'His moves, at the time': (x) => signed(x.on_the_day.points) } : {}), Drafting: (x) => signed(x.detail.drafting.over_slot / x.seasons), 'Trades, at the time': (x) => signed(x.detail.trades.at_time / x.seasons),
  'Trades, turned out': (x) => signed(x.detail.trades.turned_out / x.seasons), 'Free agency': (x) => signed((x.detail.free_agency.stars + x.detail.free_agency.role) / x.seasons), 'Seasons in charge': (x) => x.seasons.toFixed(1), 'Roster and picks on day one': (x) => inWins(x.inherited['0.05']) };
for (const [k, f] of Object.entries(wants)) ok(vals(k).join() === V.map((x) => f(x.s)).join(), `side by side, ${k.toLowerCase()}: both figures are the cards' own (${vals(k).join(' and ')})`);
ok(['Trades, after pay', 'Titles won', 'Market', 'Seasons in the top ten'].every(rowOf) && /under|going|projection/.test(d.getElementById('vsNote').textContent), 'after pay, titles, the market and the season ranks are there, and a finished job beside one still going says so');
ok([...d.querySelectorAll('#vsRows .vr')].every((r) => r.querySelectorAll('.vc').length === 2 && r.querySelectorAll('.vc.up').length <= 1) && !xs(d.getElementById('compare')).length && !/\b(null|undefined|NaN)\b/.test(d.getElementById('compare').textContent), 'every row has two sides, one in bold at most, a real explainer, and no null or NaN');
const pick = d.querySelector('#vsHeads .vj'), was = V[1].i; pick.value = String(was ? 0 : 1); pick.dispatchEvent(new w.Event('change', { bubbles: true })); await wait(300);
ok(/^#compare=prestsa99x,moreyda99x(@|%40)[A-Z]{3}-\d{4}-\d\d-\d\d$/.test(w.location.hash) && w.eval('VS')[1].i !== was, `another of his jobs has its own address (${w.location.hash})`);
tap(d.querySelector('#vsHeads [data-vs="0"]'));
const vq = d.getElementById('vsq'); vq.value = 'pat riley'; vq.dispatchEvent(new w.Event('input', { bubbles: true }));
tap(d.querySelector('#vsRes [role="option"], #vsRes button, #vsRes a, #vsRes > *')); await wait(400);
ok(w.eval('VS')[0].g.name === 'Pat Riley' && w.eval('VS')[1].g.name === 'Daryl Morey', '"Change" swaps in the person searched for and keeps the other');
await versus('compare=nobody,prestsa99x');
ok(/could not be loaded/.test(d.getElementById('vsHeads').textContent) && !d.querySelector('#vsRows .vr'), 'an address with a stranger in it says so');

for (const who of [nx.name, ...['LAC', 'BKN', 'OKC'].map((t) => inCharge.find((r) => r.team === t).name)]) {
  await open(who, '#picks .tk');
  const L = w.eval('CUR').spells[w.eval('SPELL')].pick_ledger, lead = d.getElementById('pickLead').textContent, n = (r) => L.rows.filter((x) => ['own', 'from'].includes(x.kind) && x.round === r).length;
  ok(d.querySelectorAll('#picks .tk').length === L.rows.length && d.querySelectorAll('#pickAll .pk').length === L.rows.length && lead.includes(inWins(L.held)) && lead.includes(`: ${n(1)} first`), `every pick owned or owed is a row (${who}: ${L.rows.length})`);
  const tk = [...d.querySelectorAll('#picks .tk')], blank = tk.filter((b) => { tap(b); return b.getAttribute('aria-pressed') !== 'true' || d.getElementById('pickOne').textContent.trim().length < 12 || d.querySelectorAll('#picks [aria-pressed="true"]').length !== 1; });
  ok(!blank.length, `a tap on any pick says what it is (${who}: ${tk.length})`);
  ok(!/\b(null|undefined|NaN)\b/.test(d.getElementById('picksPanel').textContent), `and none reads null (${who})`);
}

// a team between GMs (Adam, Dec 30 2026): its picks show on the page of whoever left last, which says he is no longer in office; once the job is filled, neither does
{
  const I = w.eval('IDX').meta, was = I.open_vacancies, ledger = readJson(`http://x/gms/g/${nx.file}.json`).spells.find((s) => s.active).pick_ledger;
  const ex = idx.people.find((p) => p.name === 'Jon Horst'), sp = readJson(`http://x/gms/g/${ex.file}.json`).spells[0], since = new Date(Date.parse(sp.end) + 864e5).toISOString().slice(0, 10);
  await open(ex.name, '#skills .strip');
  const at = (vac, L) => { I.open_vacancies = vac; w.eval('CUR').spells[0].pick_ledger = L; w.eval('card()'); return ['goneNote', 'picksPanel', 'pickGone'].map((k) => !d.getElementById(k).hidden && !d.getElementById(k).closest('#picksPanel[hidden]')); };
  const rank = () => d.getElementById('place').textContent, plain = (at([], undefined), rank());
  ok(String(at([{ team: 'MIL', since, left: ex.name }], ledger)) === 'true,true,true' && d.querySelectorAll('#picks .tk').length === ledger.rows.length, 'job open: the picks show on the page of the last one out');
  ok(d.getElementById('goneNote').textContent === `Jon Horst is no longer in office. Milwaukee has had no GM since ${new Date(`${since}T12:00:00Z`).toLocaleDateString('en-US', { month: 'long', day: 'numeric', year: 'numeric', timeZone: 'UTC' })}.` && /no longer in office.*until the team names a GM/.test(d.getElementById('pickGone').textContent), `and it says so in words (${d.getElementById('goneNote').textContent})`);
  ok(rank() === plain, 'the picks change nothing in the place or the score');
  ok(String(at([], undefined)) === 'false,false,false', 'job filled: the note and the picks are gone from that page');
  ok(String(at([{ team: 'MIL', since: '2027-01-05', left: 'Somebody Else' }], undefined)) === 'false,false,false', 'and a later vacancy at the same team is not that page\'s');
  I.open_vacancies = was;
}

// Adam's walkthrough, Dec 29 2026: drafts by year, a trade as what was sent and received, the roster each season, the titles by season, the tree one person at a time
await open('Sam Presti', '#skills .strip');
const P1 = w.eval('CUR').spells[0], graded = w.eval('CUR').decisions.filter((x) => x.type === 'draft' && x.team === P1.team && x.turned_out != null), yearOf = (x) => +x.date.slice(0, 4);
const barsAt = () => [...d.querySelectorAll('#classBars button')];
ok(d.querySelectorAll('#lead li').length >= 3 && [...d.querySelectorAll('#lead li')].every((x) => x.textContent.length < 160), 'the summary is short bullets');
if (P1.report_parts) ok(d.querySelectorAll('#report h4').length === P1.report_parts.length && P1.report_parts.length >= 6, `the full report is cut into parts with a heading each (${P1.report_parts.length})`);
if (P1.title_seasons) ok(d.querySelectorAll('#titleBars .tcols>div').length === P1.title_seasons.length && d.querySelectorAll('#titleBars .won').length === P1.title_seasons.filter((x) => x[2]).length && [...d.querySelectorAll('#titleBars .won')].every((e, i) => e.textContent.includes(`${Math.round(P1.title_seasons.filter((x) => x[2])[i][1] * 100)}%`)), 'a column for each season\'s title chance, the one he won marked');
ok(barsAt().length === new Set(w.eval('CUR').decisions.filter((x) => x.type === 'draft' && x.team === P1.team).map(yearOf)).size && barsAt().every((b) => { const L = graded.filter((x) => yearOf(x) === +b.dataset.y); return !L.length || b.textContent.includes(signed(L.reduce((a, x) => a + x.turned_out, 0))); }), 'a bar for every draft, each the sum of its picks');
tap(barsAt().find((b) => b.dataset.y === '2008'));
const got08 = d.getElementById('pickLists').textContent;
ok(/Russell Westbrook/.test(got08) && /Serge Ibaka/.test(got08) && !/Kevin Durant/.test(got08) && graded.filter((x) => yearOf(x) === 2008).length === d.querySelectorAll('#pickLists .mv, #pickLists .pkr, #pickLists .fcr').length, 'a tap on 2008 lists that draft alone, every pick of it');
tap(barsAt().find((b) => b.dataset.y === '2009'));
ok(/Russell Westbrook/.test(d.getElementById('pickLists').textContent) && /James Harden/.test(d.getElementById('pickLists').textContent) && !/Kevin Durant/.test(d.getElementById('pickLists').textContent), 'a second year makes a stretch');
tap(d.getElementById('classAll')); ok(/Kevin Durant/.test(d.getElementById('pickLists').textContent), 'and one press brings back every draft');
const gone = [...d.querySelectorAll('#tradeLists .trd')];
ok(gone.length >= 6 && gone.every((x) => /Received/.test(x.textContent) && /Sent/.test(x.textContent) && x.querySelectorAll('.sd li').length >= 2), `every trade says what was received and what was sent, a line for each piece (${gone.length})`);
tap(d.querySelector('#ts .dot')); ok(d.querySelector('#tradeOne .trd') && /Received/.test(d.getElementById('tradeOne').textContent), 'a tap on the chart opens that trade under it');
// a team under an older name reads as its city, and Seattle's own pick was not "taken by" another team
for (const [who, gone] of [['Sam Presti', 'Seattle'], ['Elgin Baylor', 'nobody'], ['Jerry West', 'nobody'], ['Rod Thorn', 'New Jersey'], ['Bob Whitsitt', 'Seattle']]) {
  if (!file(who)) continue;
  await open(who, '#tradeLists .trd'); const seenT = d.getElementById('tradeLists').textContent;
  ok(!/\b(NJN|SEA|VAN|KCK|SDC|NOH|NOK|WSB|CHH)\b/.test(seenT) && !(who === 'Sam Presti' && seenT.includes(`taken by ${gone}`)), `no old team code in the trades (${who})`);
}
await open('Sam Presti', '#tradeLists .trd');
const links = [...d.querySelectorAll('#tradeLists a[href*="/nba-savant?p="]')];
ok(links.length > 10 && links.some((a) => /[&]s=\d{4}-\d\d$/.test(a.getAttribute('href'))) && links.every((a) => { const q = (a.getAttribute('href').match(/s=(\d{4})-(\d\d)$/) || []); return !q[1] || (+q[1] + 1) % 100 === +q[2]; }), 'a player\'s name leads to his page, in the season of the trade');
if (P1.rosters) {
  tap(d.querySelector('#yearBars [data-y="2012"]'));
  ok(/2011-12/.test(d.getElementById('yearH').textContent) && ['Kevin Durant', 'Russell Westbrook', 'James Harden'].every((n) => d.getElementById('yearList').textContent.includes(n)) && !/Gilgeous/.test(d.getElementById('yearList').textContent), 'a tap on 2012 shows that season\'s roster');
}
w.location.hash = 'tree'; await wait(150);
const T0 = w.eval('IDX').tree, ranTeam = new Set(w.eval('IDX').people.map((p) => p.name)), treeOf = (n) => new Set(T0.filter((e) => e.senior === n && ranTeam.has(e.junior)).map((e) => e.junior));
const boss = d.querySelector('#treeFams [aria-pressed="true"]').dataset.n, most = Math.max(...[...new Set(T0.map((e) => e.senior))].map((n) => treeOf(n).size));
ok(treeOf(boss).size === most && d.querySelectorAll('#treeList .tdn li').length === most && [...d.querySelectorAll('#treeList .tdn .pn')].every((x) => treeOf(boss).has(x.dataset.n)), `the tree opens on the GM most others worked under, each once (${boss}, ${most})`);
const nextUp = d.querySelector('#treeList .tdn .pn').dataset.n; tap(d.querySelector('#treeList .tdn .pn'));
ok(d.querySelector('#treeList .tme').textContent.includes(nextUp) && [...d.querySelectorAll('#treeList .tup .pchip')].some((x) => x.dataset.n === boss), `a tap on a name moves to that person, with who they worked under above (${nextUp})`);
const tq = d.getElementById('treeFind'); tq.value = 'scott perry'; tq.dispatchEvent(new w.Event('input', { bubbles: true }));
ok(/Scott Perry/.test(d.querySelector('#treeList .tme').textContent) && /Sam Presti/.test(d.querySelector('#treeList .tup').textContent), 'a search finds a person and who they worked under');
tq.value = 'nobody at all'; tq.dispatchEvent(new w.Event('input', { bubbles: true })); ok(/No link on file/.test(d.getElementById('treeList').textContent), 'and says so when there is no link on file'); tq.value = '';

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);
