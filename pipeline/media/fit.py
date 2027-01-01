"""
fit.py: GM Savant's forecast models, fitted again from base.py's table with GM Savant's own code, each version only on seasons finished by its year.

The fitted files themselves live in GM Savant's encrypted state (the ones in gm/out/models are an older version), so Media Savant fits its own copy:
same code, same settings (gm/model_settings.json), same table. test_price.py checks them against forecasts GM Savant has published.

    python3 fit.py proj 1985 2026 | python3 fit.py instream 2001 2026 | python3 fit.py picks 1990 2026
    python3 fit.py three 1985 2026           # then everybody's forecast each summer, for claims about points a game
"""
import json, os, sys
os.environ.setdefault('OMP_NUM_THREADS', '1')
import base
import proj, instream


def setup():
    os.makedirs(os.path.join(base.OUT, 'models'), exist_ok=True)
    proj.OUT = instream.OUT = base.OUT
    instream.PG = base.PG


if __name__ == '__main__':
    setup()
    kind, a, b = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    if kind == 'three':
        import price as P
        v = {f'{p},{T}': sum(x or 0 for x in P.forecast(p, f'{T}-07-01' if T != 2020 else '2020-10-15')['v'][:3]) / 3 for T in range(a, b + 1) for p, bp in P.BY.items() if T in bp}
        json.dump(v, open(os.path.join(base.OUT, f'three_{a}.json'), 'w'))
        sys.exit(print(len(v), 'forecasts'))
    if kind == 'picks':
        import picks
        picks.OUT, picks.drafts, picks.canonical_id = base.OUT, base.drafts, lambda pid, name: pid
        mod = picks
    else:
        mod = {'proj': proj, 'instream': instream}[kind]
    for T in range(a, b + 1):
        os.environ['GM_FIT_ONLY'] = str(T)
        mod.fit_all()
