"""
gm_refit.py — Module 8: the yearly refit, after the Finals (.github/workflows/gm-savant-refit.yml).

The season just finished becomes a target. The projection model's out-of-sample test (grouped by player, proj.py
eval) is rerun with it, and the pick curve's single-pick error comes from its new fit. Both are compared with the last
version's numbers in out/models/refit_log.json. A refit more than 1% worse on either does not ship: no new version is
written and the run fails, which lights the Control Room. Otherwise the new point-in-time versions are written
(proj_<T>, picks_<T>, instream_<T>) and old ones are never rewritten, so every frozen at-the-time grade keeps the
version it names.

    python3 gm_refit.py [--season T]      # T = the season that just ended (default: this year after July 1)
    python3 gm_refit.py --upgrade         # when the code's model rules or settings are newer than the fitted versions (proj.VERSION,
                                          # picks.VERSION, instream.VERSION): refit every season's version by the new rules, each still on
                                          # the seasons up to its own only; the old files are kept in out/models/<version>/.
                                          # Every refresh asks (gm_update.py); it does nothing when they agree. About 5 minutes.
"""
import datetime as dt, glob, json, os, re, shutil, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
MODELS = os.path.join(HERE, 'out', 'models')
LOG = os.path.join(MODELS, 'refit_log.json')
TOL = 0.01


def run(script, *args, env=None):
    r = subprocess.run([sys.executable, os.path.join(HERE, script), *args], cwd=HERE, env={**os.environ, **(env or {})}, capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(f'{script} {" ".join(args)} failed:\n{r.stderr[-1500:]}')
    return r.stdout


def proj_rmse():
    rows = [l for l in open(os.path.join(HERE, 'out', 'proj_eval.txt')) if re.match(r'\s*\d+\s+\d+\s+[\d.]+', l)]
    vals = [float(l.split()[2]) for l in rows]
    return round(sum(vals) / len(vals), 3)


def as_now(kind, d, want):
    """Whether a fitted version is the code's: its rules (VERSION) and its settings (model_settings.json). Until B635 only the rules were
    asked about, and the settings lived in out/, so the cloud would have kept fitting 2.0.1's forecast with 2.0.0's settings."""
    import proj
    S = proj.settings('picks' if kind == 'picks' else 'proj')
    has = [d] if kind == 'picks' else list(d['k'].values())
    return d['version'].startswith(want + '@') and all(m.get(q, v) == v for m in has for q, v in S.items())


def upgrade():
    import instream, picks, proj
    fitted = []
    for kind, script, want in (('proj', 'proj.py', proj.VERSION), ('picks', 'picks.py', picks.VERSION), ('instream', 'instream.py', instream.VERSION)):
        have = {f: json.load(open(f)) for f in sorted(glob.glob(os.path.join(MODELS, f'{kind}_[0-9]*.json')))}
        old = {f: d['version'] for f, d in have.items() if not as_now(kind, d, want)}
        if not old:
            continue
        last = max(int(re.search(r'_(\d+)\.json$', f).group(1)) for f in have)
        for f, v in old.items():                         # copied, not moved: a run cut short refits them again
            keep = os.path.join(MODELS, v.split('@')[0])
            os.makedirs(keep, exist_ok=True)
            shutil.copy2(f, keep)
        run(script, 'fit', env={'GM_LAST_COMPLETE': str(last)})
        still = [f for f in old if not as_now(kind, json.load(open(f)), want)]
        if still:
            raise SystemExit(f'{len(still)} {kind} versions were not refitted, e.g. {still[0]}')
        print(f'{len(old)} {kind} versions refitted by {want}, through {last}')
        fitted.append((kind, want, last))
    if {'proj', 'picks'} & {k for k, _, _ in fitted} and os.path.exists(LOG):          # the yearly refit is judged against the last fit by the same rules
        last = max(x[2] for x in fitted)
        run('proj.py', 'eval', env={'GM_LAST_COMPLETE': str(last)})
        log = json.load(open(LOG))
        log.append({'season': last, 'proj_rmse': proj_rmse(), 'picks_rmse': round(json.load(open(os.path.join(MODELS, f'picks_{last}.json')))['single_pick_rmse'], 3),
                    'shipped': True, 'on': 'new rules: ' + ', '.join(w for _, w, _ in fitted)})
        json.dump(log, open(LOG, 'w'), indent=1)


def main():
    if '--upgrade' in sys.argv:
        return upgrade()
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
    rec = {'season': T, 'proj_rmse': new_proj, 'picks_rmse': round(new_picks, 3), 'against': prev['season'], 'shipped': not worse, 'on': t.isoformat(),
           'worse': worse}
    if worse:
        os.remove(os.path.join(MODELS, f'picks_{T}.json'))
        log.append(rec)
        json.dump(log, open(LOG, 'w'), indent=1)
        print(f"::error::the {T} refit is worse than version {prev['season']} on {', '.join(worse)} (projection RMSE {new_proj} vs {prev['proj_rmse']}, "
              f"pick curve {new_picks:.1f} vs {prev['picks_rmse']:.1f}); it does not ship")
        sys.exit(1)
    run('proj.py', 'fit', env={'GM_LAST_COMPLETE': str(T), 'GM_FIT_ONLY': str(T)})
    run('instream.py', 'fit', env={'GM_LAST_COMPLETE': str(T), 'GM_FIT_ONLY': str(T)})
    log.append(rec)
    json.dump(log, open(LOG, 'w'), indent=1)
    print(f'version {T} shipped: projection RMSE {new_proj} (was {prev["proj_rmse"]}), pick curve {new_picks:.1f} (was {prev["picks_rmse"]:.1f})')


if __name__ == '__main__':
    main()
