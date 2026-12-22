"""
penalties.py — a grade of its own for each league ruling against a front office (penalties.json, by hand from the
league's announcements): what the cap circumvention cost the team, beside what the player it was about gave it.

  picks      each forfeited first at what its holder could expect that day: the pick model's value for the original team,
             season by season, by the chance a team still has the man taken there (control_model.pick_weights, as every
             traded pick is graded), 5% a year. Every one of his first ten seasons counts, whenever the draft is: a
             ten-season window from the ruling, as in GM Value Added, would drop most of a 2033 pick (`in_window` is that part)
  dead cap   cap room taken up with no player for it: each season at what players paid that share of the cap have given
             on average (contract_grades.json: every graded season within one point of the cap either side)
  the grade  minus both. A fine is dollars, with no points; a suspension is said, not scored.
  gave       the player's own production for the team, for the reader to set against it. Not credit: no one can say what
             he would have done, or where, without the arrangement.

GM Value Added is not charged twice: the picks leave the team's books on the ruling's day (forfeits.json), so what the GM
holds or leaves already falls by `in_window`, and dead cap is money, which GM Value Added never counts.

    python3 penalties.py      # prints each ruling
"""
import json, os

import grade as GR
import control_model as CM
import salary_slots as SAL

HERE = os.path.dirname(os.path.abspath(__file__))
RULINGS = json.load(open(os.path.join(HERE, 'penalties.json')))['rulings']
BAND = 0.01                             # of the cap, either side


def picks(r):
    y0, M, out = GR.season_of(r['date']), CM.version(r['date']), []
    for year, owner in r['picks']:
        aid = f'pick:{year}:1:{owner}'
        s = GR.pv(aid, r['date'])[0]
        if not s:
            raise SystemExit(f"FAIL: penalties.json: {aid} has no value on {r['date']} (is it in forfeits.json?)")
        wt = CM.pick_weights(aid, r['date'], GR.pv, M)
        by = {y: v * wt.get(y, 0.0) * GR.w(y, y0) for y, v in s.items()}
        out.append({'year': year, 'owner': owner, 'value': round(sum(by.values()), 1), 'in_window': round(sum(v for y, v in by.items() if y < y0 + GR.HORIZON), 1)})
    return out


def usual(share):
    """(average points, seasons) of the graded contract seasons paid within BAND of this share of the cap."""
    C = SAL._data()
    v = [s['realized'] for g in C['grades'].values() for c in g for s in c['seasons']
         if s['realized'] is not None and C['th'].get(s['season']) and abs(s['pay'] / C['th'][s['season']] - share) <= BAND]
    return (sum(v) / len(v), len(v)) if v else (None, 0)


def dead_cap(r):
    if not r['dead_cap'] or not SAL.AVAILABLE:
        return []
    y0, C, out = GR.season_of(r['date']), SAL._data(), []
    known = max(k for k, v in C['th'].items() if v)
    for y, pay in r['dead_cap']:
        cap = C['th'].get(SAL._label(y)) or C['th'][known]         # a cap not set yet: the latest one set
        pts, n = usual(pay / cap)
        out.append({'season': y, 'pay': pay, 'share': round(pay / cap, 4), 'usual': round(pts, 1), 'seasons_compared': n, 'value': round(pts * GR.w(y, y0), 1)})
    return out


def gave(r):
    vid = GR.vid_of(r['player'])
    return {y: round(v * GR.SHARE.get((vid, y), {}).get(r['team'], 0.0), 1) for (p, y), v in sorted(((k, v) for k, v in GR.VAL.items() if k[0] == vid), key=lambda x: x[0][1])
            if y < GR.NOW_SEASON and GR.SHARE.get((vid, y), {}).get(r['team'])}


def graded():
    out = []
    for r in RULINGS:
        if r['date'] > GR.TODAY:
            continue
        p, d, g = picks(r), dead_cap(r), gave(r)
        out.append({**r, 'picks': p, 'dead_cap': d, 'picks_value': round(sum(x['value'] for x in p), 1), 'in_window': round(sum(x['in_window'] for x in p), 1),
                    'dead_value': round(sum(x['value'] for x in d), 1), 'grade': round(-sum(x['value'] for x in p + d), 1), 'gave': g, 'gave_total': round(sum(g.values()), 1)})
    return out


if __name__ == '__main__':
    print(json.dumps(graded(), indent=1, ensure_ascii=False))
