"""
gm_refit.py — Module 8: the yearly refit, after the Finals (.github/workflows/gm-savant-refit.yml).

The season just finished becomes a target. The projection model's out-of-sample test (grouped by player, proj.py
eval) is rerun with it, and the pick curve's single-pick error comes from its new fit. Both are compared with the last
version's numbers in out/models/refit_log.json. A refit more than 1% worse on either does not ship: no new version is
written and the run fails, which lights the Control Room. Otherwise the new point-in-time versions are written
(proj_<T>, picks_<T>, instream-1.1_<T>) and old ones are never rewritten, so every frozen at-the-time grade keeps the
version it names. The in-season model's level is checked too (LEVEL, B91): out of band, the refit does not ship.

    python3 gm_refit.py [--season T]      # T = the season that just ended (default: this year after July 1)
"""
import datetime as dt, json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
MODELS = os.path.join(HERE, 'out', 'models')
LOG = os.path.join(MODELS, 'refit_log.json')
TOL = 0.01
# B91 (Dec 2026): the in-season model's level, out of sample. The version before this one, on the season just finished:
# the sum of its "this season" for everyone who had played by each cut, over what they produced. instream-1.0 drifted
# to x1.26-1.47 by 2023-26 (raw shooting and three-point rates against an era-footed target) and nothing measured it;
# 1.1 reads x1.05-1.08 at Dec 1 and the off-season model x0.90-0.96 (players who are playing beat the average).
LEVEL = (0.90, 1.15)


def run(script, *args, env=None):
    r = subprocess.run([sys.executable, os.path.join(HERE, script), *args], cwd=HERE, env={**os.environ, **(env or {})}, capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(f'{script} {" ".join(args)} failed:\n{r.stderr[-1500:]}')
    return r.stdout


def proj_rmse():
    rows = [l for l in open(os.path.join(HERE, 'out', 'proj_eval.txt')) if re.match(r'\s*\d+\s+\d+\s+[\d.]+', l)]
    vals = [float(l.split()[2]) for l in rows]
    return round(sum(vals) / len(vals), 3)


def level_problems(lvl, T, how):
    """What is wrong with an in-season level reading (instream.py level): a cut outside LEVEL, or a cut that could not be
    measured. Fails closed: a None ratio or no players means the player-game tables were missing, and a gate that cannot
    measure must not pass (review of #142: in the refit job it always read None and so never fired)."""
    out = []
    for c, v in lvl['cuts'].items():
        if v['ratio'] is None or not v['players']:
            out.append(f"in-season level ({lvl['model']} on {T}, {how}): {c} not measured ({v['players']} players; are the player-game tables there?)")
        elif not LEVEL[0] <= v['ratio'] <= LEVEL[1]:
            out.append(f"in-season level ({lvl['model']} on {T}, {how}): {c} x{v['ratio']}, outside {LEVEL}")
    return out


def main():
    t = dt.date.today()
    T = int(sys.argv[sys.argv.index('--season') + 1]) if '--season' in sys.argv else (t.year if t.month >= 7 else t.year - 1)
    log = json.load(open(LOG)) if os.path.exists(LOG) else []
    if os.path.exists(os.path.join(MODELS, f'proj_{T}.json')):
        print(f'version {T} already exists: nothing to refit'); return
    prev = log[-1] if log else None
    if prev is None:                                  # first refit: measure the current version as the baseline
        run('proj.py', 'eval', env={'GM_LAST_COMPLETE': str(T - 1)})
        pk = json.load(open(os.path.join(MODELS, f'picks_{T - 1}.json')))
        prev = {'season': T - 1, 'proj_rmse': proj_rmse(), 'picks_rmse': pk['single_pick_rmse'], 'shipped': True, 'on': 'baseline'}
        log.append(prev)
    run('proj.py', 'eval', env={'GM_LAST_COMPLETE': str(T)})
    new_proj = proj_rmse()
    run('picks.py', 'fit', env={'GM_LAST_COMPLETE': str(T), 'GM_FIT_ONLY': str(T)})
    new_picks = json.load(open(os.path.join(MODELS, f'picks_{T}.json')))['single_pick_rmse']
    worse = [n for n, a, b in (('projection', new_proj, prev['proj_rmse']), ('pick curve', new_picks, prev['picks_rmse'])) if a > b * (1 + TOL)]
    lvl = json.loads(run('instream.py', 'level', str(T), env={'GM_LAST_COMPLETE': str(T)}).strip().splitlines()[-1])
    worse += level_problems(lvl, T, 'out of sample')
    rec = {'season': T, 'proj_rmse': new_proj, 'picks_rmse': round(new_picks, 3), 'against': prev['season'], 'shipped': not worse, 'on': t.isoformat(),
           'worse': worse, 'instream_level': {c: v['ratio'] for c, v in lvl['cuts'].items()}}
    if worse:
        os.remove(os.path.join(MODELS, f'picks_{T}.json'))
        log.append(rec)
        json.dump(log, open(LOG, 'w'), indent=1)
        print(f"::error::the {T} refit is worse than version {prev['season']} on {', '.join(worse)} (projection RMSE {new_proj} vs {prev['proj_rmse']}, "
              f"pick curve {new_picks:.1f} vs {prev['picks_rmse']:.1f}); it does not ship")
        sys.exit(1)
    run('proj.py', 'fit', env={'GM_LAST_COMPLETE': str(T), 'GM_FIT_ONLY': str(T)})
    run('instream.py', 'fit', env={'GM_LAST_COMPLETE': str(T), 'GM_FIT_ONLY': str(T)})
    # the new in-season model itself, in sample on the season it was fit through, before it grades a season and is frozen
    # (the out-of-sample check above can only measure the one before it: review of #142)
    new = json.loads(run('instream.py', 'level', str(T), '--in-sample', env={'GM_LAST_COMPLETE': str(T)}).strip().splitlines()[-1])
    rec['instream_level_new'] = {c: v['ratio'] for c, v in new['cuts'].items()}
    bad = level_problems(new, T, 'in sample')
    if bad:
        for f in (os.path.join(MODELS, f'proj_{T}.json'), os.path.join(MODELS, f'picks_{T}.json'), os.path.join(MODELS, f'instream-1.1_{T}.json')):
            if os.path.exists(f):
                os.remove(f)
        rec.update(shipped=False, worse=bad)
        log.append(rec)
        json.dump(log, open(LOG, 'w'), indent=1)
        print(f"::error::the {T} refit's new in-season model is off its level ({'; '.join(bad)}); nothing ships")
        sys.exit(1)
    log.append(rec)
    json.dump(log, open(LOG, 'w'), indent=1)
    print(f'version {T} shipped: projection RMSE {new_proj} (was {prev["proj_rmse"]}), pick curve {new_picks:.1f} (was {prev["picks_rmse"]:.1f})')


if __name__ == '__main__':
    main()
