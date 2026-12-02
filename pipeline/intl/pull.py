"""pull.py — steps 2 and 3: competitions, seasons, game lists, then every game's files and bios.

    python3 pipeline/intl/pull.py lists                 game lists + people + trad for every season
    python3 pipeline/intl/pull.py games [league ...]    every played game's box (+ pbp/shots era)
    python3 pipeline/intl/pull.py report                coverage per season (the step 3 gate)

Resumable: a file already in the cache is never fetched again (except the current season's lists,
which refresh). Waits while ~/Basketball-Savant/logs/.publish.lock is held by the NBA Mac jobs.
Writes the step 2/3 report to INTL_RAW/_reports/pull.json.
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from intl import leagues as L  # noqa: E402
from intl import net  # noqa: E402
from intl.sources import euroleague as el  # noqa: E402

CURRENT = 2026


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def wait_lock():
    while net.publish_lock_held():
        log("publish lock held by the NBA Mac jobs; waiting 60s")
        time.sleep(60)


def season_plan(keys=None):
    """[(league, label, comp, code)] newest first, EuroLeague adapter leagues only."""
    plan = []
    for k, l in L.LEAGUES.items():
        if l["adapter"] != "euroleague" or (keys and k not in keys):
            continue
        comp = l["competition"]
        el.seasons(comp, refresh=True)
        for y in range(l["seasons"]["last"], l["seasons"]["first"] - 1, -1):
            for code in el.season_codes(comp, y):
                plan.append((k, L.label(y), comp, code))
    return plan


def lists(keys=None):
    out = {}
    for k, lbl, comp, code in season_plan(keys):
        wait_lock()
        cur = L.year_of(lbl) >= CURRENT
        gs = el.games(comp, code, refresh=cur)
        el.people(comp, code, refresh=cur)
        el.trad(comp, code, refresh=cur)
        played = [g for g in gs if g.get("played")]
        bad = [g["gameCode"] for g in played
               if not ((g.get("local") or {}).get("club") or {}).get("code")
               or not ((g.get("road") or {}).get("club") or {}).get("code")]
        out[f"{k}/{lbl}/{code}"] = {"games": len(gs), "played": len(played), "unknown_team": bad}
        log(k, lbl, code, "games", len(gs), "played", len(played), "unknown-team", len(bad))
    return out


def pull_games(keys=None):
    todo = []
    for k, lbl, comp, code in season_plan(keys):
        l = L.LEAGUES[k]
        want_pbp = L.year_of(lbl) >= l["pbp_from"]
        cur = L.year_of(lbl) >= CURRENT
        for g in el.games(comp, code, refresh=cur):
            if g.get("played"):
                todo.append((L.year_of(lbl), comp, code, g["gameCode"], want_pbp))
    todo.sort(key=lambda t: -t[0])           # newest seasons of every league first
    todo = [t[1:] for t in todo]
    log("games to check", len(todo))
    done = [0]

    def one(t):
        if done[0] % 200 == 0:
            wait_lock()
        comp, code, gc, want = t
        try:
            el.pull_game(comp, code, gc, want)
        except Exception as e:  # logged, retried next run
            log("FAILED", comp, code, gc, e)
        done[0] += 1
        if done[0] % 500 == 0:
            s = net.stats()
            log(f"{done[0]}/{len(todo)} games; {s['requests']} requests, {s['per_second']}/s, "
                f"max in flight {s['max_in_flight']}, errors {s['errors']}, 429s {s['rate_limited']}, rate {s['rate_now']}/s")

    net.parallel(one, todo)
    s = net.stats()
    log("done", s)
    return s


def report(keys=None):
    """Step 2/3 gates per season: box on >= 99% of played games, pbp+shots on >= 98% (pbp era)."""
    rows = {}
    for k, lbl, comp, code in season_plan(keys):
        l = L.LEAGUES[k]
        want_pbp = L.year_of(lbl) >= l["pbp_from"]
        played = [g for g in el.games(comp, code) if g.get("played")]
        n = len(played)
        nb = npb = nsh = 0
        missing = []
        for g in played:
            gc = g["gameCode"]
            b = net.read(el.game_path(comp, code, gc, "stats"))
            ok_b = bool(b and (b.get("local") or {}).get("players"))
            nb += ok_b
            if want_pbp:
                p = net.read(el.game_path(comp, code, gc, "pbp"))
                s = net.read(el.game_path(comp, code, gc, "pts"))
                ok_p = bool(p and any(p.get(q) for q in ("FirstQuarter", "SecondQuarter")))
                ok_s = bool(s and s.get("Rows"))
                npb += ok_p
                nsh += ok_s
                if not (ok_p and ok_s):
                    missing.append(gc)
        key = f"{k}/{lbl}/{code}"
        rows[key] = {"played": n, "box": nb, "pbp": npb if want_pbp else None,
                     "shots": nsh if want_pbp else None, "missing_pbp": missing[:50],
                     "box_ok": n == 0 or nb / n >= 0.99,
                     "pbp_ok": (not want_pbp) or n == 0 or (npb / n >= 0.98 and nsh / n >= 0.98)}
    os.makedirs(os.path.join(net.ROOT, "_reports"), exist_ok=True)
    with open(os.path.join(net.ROOT, "_reports", "pull.json"), "w") as f:
        json.dump(rows, f, indent=1)
    for key, r in rows.items():
        flag = "" if r["box_ok"] and r["pbp_ok"] else "  <-- GATE"
        log(key, r["played"], "box", r["box"], "pbp", r["pbp"], "shots", r["shots"], flag)
    return rows


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "report"
    keys = sys.argv[2:] or None
    if cmd == "lists":
        r = lists(keys)
        os.makedirs(os.path.join(net.ROOT, "_reports"), exist_ok=True)
        with open(os.path.join(net.ROOT, "_reports", "lists.json"), "w") as f:
            json.dump(r, f, indent=1)
        log("requests", net.stats())
    elif cmd == "games":
        pull_games(keys)
    elif cmd == "report":
        report(keys)
