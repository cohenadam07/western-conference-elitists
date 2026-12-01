"""refresh.py — the Contract tab's refresh (Module 5): signings, waivers, trades, option decisions and extensions.

    python3 refresh.py            run if due (see DUE), else say why not and exit 0
    python3 refresh.py --force    run now

Due: 20 hours since the last run (launchd starts it at 10:40 PM every night); every run inside the busy windows, the draft
(June 20-30), free agency (June 30-July 15) and the week before the trade deadline (Feb 4-11, 2027, from data/calendar_2026_27.json). One run:
  1. fetch_current.py refresh: Basketball-Reference's 30 contract pages (10 s a page; a 403 or 429 writes
     ~/.config/wce/contracts-br-hold and stops, and later runs use the cache until it is deleted), ESPN's rosters, and
     ESPN's future seasons for the players whose contract changed;
  2. build_contracts.py: every 2026-27 contract, tagged, with the nightly ESPN rule (auto_switched or held);
  2b. complete.py: fills what a source or the CBA settles, carries forward a contract a source dropped, and marks a
     team with a listed player still without a salary incomplete;
  3. what changed against the last run, player by player: a new contract, a waiver, a trade, a salary or option change;
  4. verification for the contracts it touches: module4.py's rule checks (maximum, raises, rookie scale) and the
     2026-27 team reconciliation, compared with the last run's, so a new finding on a changed contract is named;
  5. build_tab.py: the tab's files, the Leaderboard Builder's and the Data Room's.
  6. gm_contracts.py, gm_feed.py, gm_model.py: GM Savant's feed (whose seasons are whose, years of control, cap outlook, the
     cost grades), from the GM ledger gm_path.py finds. GM Savant's own nightly run makes them again on its newest ledger.
Writes out/refresh_last.json and a line in ~/Basketball-Savant/contracts_work/status.txt; refresh.sh publishes and
checks in with the Control Room (job contracts-refresh).
"""
import datetime as dt
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'out')
STATE = os.path.join(OUT, 'refresh_last.json')
STATUS = os.path.expanduser('~/Basketball-Savant/contracts_work/status.txt')
PY = sys.executable
def _windows():
    """The busy windows: the draft (June 20-30), free agency (June 30-July 15) and the week up to the trade deadline
    (data/calendar_2026_27.json: Feb 11, 2027, from the NBA's key dates)."""
    w = [('06-20', '06-30', 'the draft'), ('06-30', '07-15', 'free agency')]
    try:
        d = dt.date.fromisoformat(json.load(open(os.path.join(HERE, 'data', 'calendar_2026_27.json')))['trade_deadline']['date'])
        w.append(((d - dt.timedelta(days=7)).strftime('%m-%d'), d.strftime('%m-%d'), 'the week before the trade deadline'))
    except Exception:  # noqa: BLE001 - no calendar: the deadline window is skipped, said in the reason
        pass
    return w


WINDOWS = _windows()


def due(now, last):
    md = now.strftime('%m-%d')
    hot = next((w for a, b, w in WINDOWS if a <= md <= b), None)
    if not last:
        return True, 'first run'
    age = (now - dt.datetime.fromisoformat(last)).total_seconds() / 3600
    if hot:
        return True, f'{hot}: every run'
    return (age >= 20, f'{age:.1f} hours since the last run' + ('' if age >= 20 else '; once a day outside the busy windows'))


def run(cmd):
    r = subprocess.run([PY] + cmd, cwd=HERE, capture_output=True, text=True)
    return r.returncode, (r.stdout + r.stderr)[-2000:]


def contracts_index(path):
    if not os.path.exists(path):
        return {}
    out = {}
    for c in json.load(open(path))['contracts']:
        k = c.get('br_id') or c['player']
        out.setdefault(k, []).append({'team': c['team'], 'type': c['type'], 'signed': c.get('date_signed'),
                                      'seasons': [(s['season'], s['cap_hit'], s.get('option'), s['verification']) for s in c['seasons']],
                                      'events': [(e['kind'], e.get('date')) for e in c.get('events') or []]})
    return out


def changes(old, new):
    out = []
    for k in sorted(set(old) | set(new)):
        a, b = old.get(k, []), new.get(k, [])
        if a == b:
            continue
        name = k
        ta, tb = {x['team'] for x in a}, {x['team'] for x in b}
        kinds = []
        if not a:
            kinds.append('new to the list')
        if not b:
            kinds.append('off the list')
        if a and b and ta != tb:
            kinds.append(f"team {'/'.join(sorted(ta))} to {'/'.join(sorted(tb))}")
        ea = {e for x in a for e in x['events']}
        for e in sorted({e for x in b for e in x['events']} - ea):
            kinds.append(f'{e[0]} {e[1] or ""}'.strip())
        if a and b and [x['seasons'] for x in a] != [x['seasons'] for x in b] and not kinds:
            kinds.append('salary, option or tag changed')
        out.append({'player': name, 'changes': kinds or ['changed'], 'teams': sorted(ta | tb)})
    return out


def findings(path):
    if not os.path.exists(path):
        return set()
    m = json.load(open(path))
    f = set()
    for x in m.get('max_salary', []):
        f.add(('maximum', x['player'], x['season']))
    for x in m.get('raises', {}).get('over', []):
        if not x.get('explained'):
            f.add(('raise', x['player'], x['from']))
    for x in m.get('reconcile_2026_27', {}).get('mismatches', []):
        f.add(('reconciliation', x['team'], x['problem']))
    return f


def main():
    os.makedirs(OUT, exist_ok=True)
    last = json.load(open(STATE)) if os.path.exists(STATE) else {}
    now = dt.datetime.now()
    ok, why = due(now, last.get('success_at'))
    if not ok and '--force' not in sys.argv:
        print(f'not due: {why}')
        return 0
    prev_c = os.path.join(OUT, 'refresh_prev_contracts.json')
    prev_m = os.path.join(OUT, 'refresh_prev_module4.json')
    cur_c = os.path.join(HERE, 'data', 'contracts_current.json')
    if os.path.exists(cur_c):
        shutil.copy(cur_c, prev_c)
    if os.path.exists(os.path.join(OUT, 'module4.json')):
        shutil.copy(os.path.join(OUT, 'module4.json'), prev_m)
    report = {'started_at': now.isoformat(timespec='seconds'), 'why': why}
    for step in (['fetch_current.py', 'refresh'], ['build_contracts.py'], ['complete.py'], ['module4.py'], ['build_tab.py'],
                 ['gm_contracts.py'], ['gm_feed.py'], ['gm_model.py']):   # GM Savant's feed: the contracts, years of control, the cap outlook, the cost grades
        rc, log = run(step)
        if rc != 0:
            report.update(failed=' '.join(step), rc=rc, log=log, success_at=last.get('success_at'))
            json.dump(report, open(STATE, 'w'), indent=1)
            line = f"{now.isoformat(timespec='seconds')}  ct    refresh FAILED at {' '.join(step)} (exit {rc}){' — Basketball-Reference blocked us; held' if rc == 3 else ''}"
            open(STATUS, 'a').write(line + '\n')
            print(line)
            print(log)
            return 3 if rc == 3 else 1
    ch = changes(contracts_index(prev_c), contracts_index(cur_c))
    touched = {c['player'] for c in ch} | {t for c in ch for t in c['teams']}
    new_f = sorted(x for x in findings(os.path.join(OUT, 'module4.json')) - findings(prev_m))
    new_touched = [x for x in new_f if x[1] in touched or any(x[1] == c['player'] for c in ch)]
    sw = json.load(open(os.path.join(OUT, 'auto_switches.json'))) if os.path.exists(os.path.join(OUT, 'auto_switches.json')) else {}
    report.update(success_at=dt.datetime.now().isoformat(timespec='seconds'), changes=ch, new_findings=new_f,
                  new_findings_on_changed=new_touched, auto_switched=len(sw.get('switched', [])), held=len(sw.get('held_for_hand_check', [])),
                  espn_dead_money=sw.get('espn_dead_money', []))
    inc = json.load(open(os.path.join(HERE, 'data', 'incomplete.json')))
    report.update(incomplete=inc['line'], incomplete_status=inc['status'], incomplete_teams=inc['teams'], filled=inc['filled'], carried=inc['carried'])
    json.dump(report, open(STATE, 'w'), indent=1)
    listed = '; '.join(c['player'] + ': ' + ', '.join(c['changes']) for c in ch[:6]) + ('…' if len(ch) > 6 else '')
    line = (f"{report['success_at']}  ct    refresh: {len(ch)} contract changes"
            f"{' (' + listed + ')' if ch else ''}"
            f" | {report['auto_switched']} auto-switched, {report['held']} held, {len(report['espn_dead_money'])} ESPN-only figures left out as dead money | {len(new_f)} new rule-check findings"
            f"{' (' + str(len(new_touched)) + ' on changed contracts)' if new_touched else ''}")
    line += ' | ' + inc['line']
    mm = os.path.join(HERE, 'data', 'gm_feed', 'market_model.json')
    g = (json.load(open(mm)).get('gate') or {}) if os.path.exists(mm) else {}
    if g and not g.get('passed'):
        line += ' | contract grades outside the calibration gate: ' + '; '.join(g.get('fails') or [])
    open(STATUS, 'a').write(line + '\n')
    print(line)
    return 0


if __name__ == '__main__':
    sys.exit(main())
