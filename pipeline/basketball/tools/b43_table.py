"""b43_table.py — step 12 (B43): per season, the play-by-play counters before (seed/ext-pbp) and after (a new count),
and the two stats the transition counters feed, as ext_engine.pbp_pass computes them:
  trfreq = tr_fga / (tr_fga + hc_fga)          trefg = (tr_fgm + 0.5 * tr_fg3m) / tr_fga

    python3 tools/b43_table.py <before dir> <after dir> [public/savant-data.json] > before-after.md

League figures: the share over every shot counted, and the median over players with 200 or more shots counted (a
fixed floor, so before and after are the same pool). "moved" lists counters that changed for any player; "new"
those that were 0 or absent for every player before.
"""
import json
import os
import statistics
import sys

before_dir, after_dir = sys.argv[1], sys.argv[2]
data_p = sys.argv[3] if len(sys.argv) > 3 else os.path.join(os.path.dirname(__file__), '..', '..', '..', 'public', 'savant-data.json')
names = {}
try:
    d = json.load(open(data_p))['data']
    for s, v in d.items():
        for p in v.get('players', []):
            names[(s, str(p['id']))] = p.get('name') or p.get('n') or str(p['id'])
except Exception:  # noqa: BLE001 - names are a convenience
    pass
FLOOR = 200


def stats(c):
    fga = c.get('tr_fga', 0) + c.get('hc_fga', 0)
    tf = c.get('tr_fga', 0) / fga if fga else None
    te = (c.get('tr_fgm', 0) + 0.5 * c.get('tr_fg3m', 0)) / c['tr_fga'] if c.get('tr_fga') else None
    return fga, tf, te


def pct(x):
    return '—' if x is None else f'{100 * x:.1f}%'


print('| season | players | tr_fga | league trfreq | median trfreq (≥200) | league trefg | lost values | moved | new |')
print('|---|---|---|---|---|---|---|---|---|')
moves = {}
for f in sorted(os.listdir(after_dir)):
    if not f.endswith('.json'):
        continue
    s = f[:-5]
    a = json.load(open(os.path.join(before_dir, f))) if os.path.exists(os.path.join(before_dir, f)) else {}
    b = json.load(open(os.path.join(after_dir, f)))
    keys = sorted({k for v in list(a.values()) + list(b.values()) for k in v})
    moved = [k for k in keys if any(abs(a.get(p, {}).get(k, 0) - b.get(p, {}).get(k, 0)) > 1e-9 for p in set(a) | set(b))]
    new = [k for k in moved if all(not a.get(p, {}).get(k) for p in a)]
    lost = sum(1 for p in a for k, v in a[p].items() if v and not b.get(p, {}).get(k))
    tot = lambda m, k: sum(v.get(k, 0) for v in m.values())  # noqa: E731
    lt = lambda m: tot(m, 'tr_fga') / ((tot(m, 'tr_fga') + tot(m, 'hc_fga')) or 1)  # noqa: E731
    le = lambda m: (tot(m, 'tr_fgm') + 0.5 * tot(m, 'tr_fg3m')) / (tot(m, 'tr_fga') or 1)  # noqa: E731
    med = lambda m: statistics.median([stats(v)[1] for v in m.values() if stats(v)[0] >= FLOOR] or [0])  # noqa: E731
    print(f"| {s} | {len(a)} → {len(b)} | {tot(a, 'tr_fga'):,.0f} → {tot(b, 'tr_fga'):,.0f} | {pct(lt(a))} → {pct(lt(b))} | "
          f"{pct(med(a))} → {pct(med(b))} | {pct(le(a))} → {pct(le(b))} | {lost} | "
          f"{', '.join(k for k in moved if k not in new)} | {', '.join(new) or '—'} |")
    rows = []
    for p in set(a) & set(b):
        fa, ta, ea = stats(a[p])
        fb, tb, eb = stats(b[p])
        if fb >= FLOOR and ta is not None and tb is not None:
            rows.append((abs(tb - ta), p, ta, tb, ea, eb))
    moves[s] = sorted(rows, reverse=True)[:5]
print('\n**Top 5 trfreq moves per season (≥200 shots counted): player, trfreq before → after, trefg before → after**\n')
for s, rows in moves.items():
    print(f"- {s}: " + '; '.join(f"{names.get((s, p), p)} {pct(ta)} → {pct(tb)} (trefg {pct(ea)} → {pct(eb)})" for _, p, ta, tb, ea, eb in rows))
