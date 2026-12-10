// The Live Lineups harness (snap, replay-final, full-game and the *-test.mjs scripts) never talks to ESPN.
//
// ESPN's edge answers a headless browser with 403, and these scripts used to get past that by dressing the browser up as
// desktop Chrome. Adam's rule (Dec 2026): never present a headless browser as desktop Chrome, never get around a
// refusal, no other names. So the browser now carries the harness's own name (UA below), and every request the page
// makes to an ESPN host, or to our /api/espn-summary proxy (which would ask ESPN from the server), is answered here from
// summaries already saved on this Mac, or aborted. Nothing from this browser reaches ESPN.
//
// Saved data: ~/Basketball-Savant/espn-cache/cbb/<season>/raw/<gid>.json.gz, ESPN's own summary for each finished game
// (LL_SAVED moves the root), and <season>/days.json, from which a team's schedule is rebuilt for the season tab.
// What this cannot do: follow a game while it is being played. See fullGameFeed for the rehearsal that replaces it.
import fs from 'node:fs'; import os from 'node:os'; import zlib from 'node:zlib';

export const UA = 'WCE-Live-Lineups-harness/1.0 (+https://wcehoops.com)'; // what this browser is; never a browser's disguise
const ROOT = process.env.LL_SAVED || `${os.homedir()}/Basketball-Savant/espn-cache/cbb`;
const seasons = () => fs.readdirSync(ROOT).filter(s => /^\d{4}-\d{2}$/.test(s)).sort().reverse();
const ESPN_HOST = /^https?:\/\/([^/]*\.)?(espn\.com|espncdn\.com|espn\.net|espn\.go\.com)(:\d+)?\//;

// The season folder that holds a game's saved summary, or null; and the summary itself: { season, raw } or null
export const seasonOf = gid => seasons().find(s => fs.existsSync(`${ROOT}/${s}/raw/${gid}.json.gz`)) || null;
export function savedSummary(gid) {
  const s = seasonOf(gid);
  return s ? { season: s, raw: JSON.parse(zlib.gunzipSync(fs.readFileSync(`${ROOT}/${s}/raw/${gid}.json.gz`))) } : null;
}
// Stop before the browser starts if the game is not saved here (the page would only show "Can't reach ESPN")
export function requireSaved(gid) {
  const s = seasonOf(gid);
  if (!s) throw new Error(`${gid}: no saved summary under ${ROOT}/<season>/raw/. This harness never fetches ESPN; save the game first.`);
  return s;
}

// A team's schedule in the shape the page reads (events[].id, .date, .competitions[0].status.type), from days.json
export function savedSchedule(team, season) {
  const f = `${ROOT}/${season}/days.json`; if (!fs.existsSync(f)) return { events: [] };
  const games = Object.values(JSON.parse(fs.readFileSync(f))).flat().filter(g => (g.teams || []).some(t => t.id === String(team)));
  return { events: games.map(g => ({ id: g.id, date: g.start, competitions: [{ status: { type: { completed: g.status === 'STATUS_FINAL', state: g.status === 'STATUS_FINAL' ? 'post' : 'pre', name: g.status } } }] })) };
}

// Answer the page's ESPN reads on a Playwright page or context. feed(gid) may return a summary object for a game
// (full-game's moving cut); otherwise the saved final is served. Returns a tally: served, missing (404 here, never
// fetched) and blocked (any other ESPN request, aborted). tally.line() says so in one line for the log.
export async function serveSavedESPN(target, { season, feed } = {}) {
  let seasonNow = season;                             // else the season of the first game served (schedules follow it)
  const tally = { served: 0, missing: [], blocked: [],
    line() { return `ESPN: nothing sent; ${this.served} read(s) answered from saved data, ${this.missing.length} not saved${this.missing.length ? ' (' + [...new Set(this.missing)].join(', ') + ')' : ''}, ${this.blocked.length} other ESPN request(s) blocked`; } };
  const ok = body => ({ status: 200, contentType: 'application/json', headers: { 'access-control-allow-origin': '*' }, body: JSON.stringify(body) });
  const handler = route => {
    const u = new URL(route.request().url());
    const ev = /\/summary$/.test(u.pathname) || u.pathname.endsWith('/espn-summary') ? u.searchParams.get('event') : null;
    const sch = (u.pathname.match(/\/teams\/(\d+)\/schedule$/) || [])[1] || (u.pathname.endsWith('/espn-summary') ? u.searchParams.get('schedule') : null);
    if (ev) {
      seasonNow ||= seasonOf(ev); const body = feed?.(ev) || savedSummary(ev)?.raw;
      if (body) { tally.served++; return route.fulfill(ok(body)); }
      tally.missing.push(ev); return route.fulfill({ status: 404, contentType: 'application/json', headers: { 'access-control-allow-origin': '*' }, body: '{"error":"not saved on this Mac"}' });
    }
    if (sch) { tally.served++; return route.fulfill(ok(savedSchedule(sch, seasonNow || seasons()[0]))); }
    tally.blocked.push(u.href); return route.abort('blockedbyclient');
  };
  await target.route(ESPN_HOST, handler);
  await target.route('**/api/espn-summary**', handler);
  return tally;
}

// full-game.mjs's stand-in for a live game: the saved final summary, revealed a step of game time per poll on the live
// code path (?game=), with ESPN's live status (in progress, halftime, final) and the score of the last play shown. It
// holds at halftime for `halfPolls` polls. It cannot show what only a real night shows: ESPN's own lag, stalls,
// backfills and corrections, or the timing of TV timeouts.
const secsOf = c => { const s = String(c || '0'); if (s.includes(':')) { const [m, x] = s.split(':').map(Number); return m * 60 + x; } return Number(s) || 0; };
const elapsedAt = (per, clock) => (per <= 2 ? (per - 1) * 1200 + 1200 - secsOf(clock) : 2400 + (per - 3) * 300 + 300 - secsOf(clock));
const periodEndAt = per => (per <= 2 ? per * 1200 : 2400 + (per - 2) * 300);
const fmt = s => `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, '0')}`;
const perName = p => (p === 1 ? '1st' : p === 2 ? '2nd' : p === 3 ? 'OT' : `${p - 2}OT`);
export function fullGameFeed(gid, { step = 60, halfPolls = 3 } = {}) {
  const saved = savedSummary(gid); if (!saved) throw new Error(`no saved summary for ${gid} under ${ROOT}`);
  const raw = saved.raw; const els = raw.plays.map(p => elapsedAt(p.period.number, p.clock.displayValue)); const endT = Math.max(...els);
  const st = { t: 0, half: 0, polls: 0 };
  const periodOfT = t => (t <= 1200 ? 1 : t <= 2400 ? 2 : 3 + Math.floor((t - 2400 - 1e-9) / 300));
  const cut = () => {
    if (st.t >= endT) return raw;
    const r = structuredClone(raw); const comp = r.header.competitions[0];
    const atHalf = st.t === 1200;
    r.plays = raw.plays.filter((p, i) => els[i] < st.t || (els[i] === st.t && p.period.number <= periodOfT(st.t)));
    const last = r.plays[r.plays.length - 1];
    for (const c of comp.competitors) c.score = String(last ? (c.homeAway === 'home' ? last.homeScore : last.awayScore) : 0);
    const per = periodOfT(st.t); const clock = fmt(Math.max(0, periodEndAt(per) - st.t));
    comp.status = atHalf
      ? { period: 1, displayClock: '0:00', type: { state: 'in', name: 'STATUS_HALFTIME', completed: false, detail: 'Halftime', shortDetail: 'Halftime' } }
      : { period: per, displayClock: clock, type: { state: 'in', name: 'STATUS_IN_PROGRESS', completed: false, detail: `${clock} - ${perName(per)}${per <= 2 ? ' Half' : ''}`, shortDetail: `${clock} - ${perName(per)}` } };
    return r;
  };
  return {
    endT, state: st,
    feed(ev) {
      if (ev !== String(gid)) return null;               // other games: the saved final
      if (st.polls++ > 0) {                              // each poll after the first moves the game on
        if (st.t === 1200 && st.half + 1 < halfPolls) st.half++;   // halftime is served for halfPolls polls
        else st.t = Math.min(endT, st.t < 1200 && st.t + step > 1200 ? 1200 : st.t + step);
      } else st.t = Math.min(endT, step);
      return cut();
    },
  };
}
