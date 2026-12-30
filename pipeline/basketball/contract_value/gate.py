"""
gate.py: the nightly gate on NBA Savant's Value tab and the leaderboard's per-$1M view.

The cloud refresh runs it once the night's stats are in public/ and before anything is committed
(pipeline/basketball/cloud_run.sh). It rebuilds model.json, then runs the suite's gate tests on the season under way:
every number against the second calculation, the league's worth against the league's pay, the counts against the
card's own per-game line. If one fails, or the check can't run:

  * model.json carries "hold": the page shows no Value numbers for the season, and says why, until a run passes
  * a line goes to the run's alarms, so the job fails after the publish and /control turns red
    (the rest of NBA Savant is not this check's business and publishes as usual)

What he would be worth on a new deal (forecast.py, forecast.json) has a gate of its own: it is rebuilt from the same stats,
worked out a second time in another language (tools/savant-paid/deal.mjs), and if that fails only that card is held back.

Each team's title chance, with and without its players (own_title.py, own.json), has a third: played out again on other random
numbers by tools/savant-paid/own.py. If that fails, only those lines are held back.

The betting markets' title chances shown beside them (market.py, market.json) are read once a day and worked out twice before
they are written. A bad night leaves the last board up; two in a row raise an alarm, and after three days the page drops it.

  python3 pipeline/basketball/contract_value/gate.py            exits 0 when the numbers pass, 1 when they are held
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build  # noqa: E402
import mix  # noqa: E402
import rookies  # noqa: E402
import twos  # noqa: E402


GATES = 7                # the tests named "gate:" in check.mjs; one missing is a failure
DEAL_GATES = 4           # and the ones named "new deal gate:"
OWN_GATES = 2            # and the ones named "own title gate:"
ALARM = "NBA Savant Value tab held back: "
DEAL_ALARM = "NBA Savant new-deal forecast held back: "
OWN_ALARM = "NBA Savant team title chances held back: "
MARKET_ALARM = "NBA Savant market title odds not updated: "


def write(model, out=None):
    out = out or build.OUT
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        f.write(json.dumps(model, separators=(",", ":"), ensure_ascii=False) + "\n")


def season_now():
    return build.load(build.ROOT, "public", "savant-current.json")["seasons"][0]


def check(name="gate: ", gates=GATES):
    """What failed, in a line, or None."""
    p = subprocess.run(["node", "--test", "--test-reporter=tap", f"--test-name-pattern=^{name}",
                        os.path.join("tools", "savant-paid", "check.mjs")],
                       cwd=build.ROOT, capture_output=True, text=True, timeout=300, env={**os.environ, "SAVANT_GATE": "1"})
    bad = [x.split(" - ", 1)[-1] for x in p.stdout.splitlines() if x.startswith("not ok")]
    ran = sum(1 for x in p.stdout.splitlines() if x.startswith("ok ") and "# SKIP" not in x and f" - {name}" in x)
    if p.returncode == 0 and not bad and ran == gates:
        return None
    return "; ".join(bad)[:300] if bad else f"the check did not run ({ran} tests, exit {p.returncode})"


def clear(alarm=ALARM):
    """An earlier pass of this same run may have raised the alarm; the numbers are back, so take it down."""
    f = os.environ.get("SAVANT_ALARMS")
    if f and os.path.exists(f):
        with open(f, encoding="utf-8") as h:
            keep = [x for x in h if not x.startswith(alarm)]
        with open(f, "w", encoding="utf-8") as h:
            h.writelines(keep)


def run(check=check):
    model, why = None, None
    try:
        model = json.loads(build.text())
        write(model)
        try:                                    # tonight's luck on twos: without it last night's count stands, for as long as the gate below lets it
            if not twos.tonight() and os.environ.get("DATAROOM_HOSTED"):
                raise FileNotFoundError("no shots table among tonight's Data Room files")
        except Exception as e:                  # noqa: BLE001
            print(f"::warning::twos_now.json was not brought up to date: {repr(e)[:200]}")
        rookies.tonight(season_now())           # a man who made his first appearance tonight gets his forecast; nobody else's moves
        mix.write(season_now())                 # tonight's ratings: box scores, what lineups did beyond them, games started
        why = check()
    except Exception as e:                      # noqa: BLE001: a check that can't run has not passed
        why = repr(e)[:300]
    if why is None:
        print("Value tab: the numbers pass")
        if season_now() not in model["seasons"]:
            print(f"::warning::Value tab: {season_now()} has no price yet, so no worth is shown. Add the finished season to point.json's last era, run point.py, then build.py")
        clear()
        return 0
    try:
        if model is None:                       # the build itself failed: keep the last one, held
            model = build.load(build.OUT)
        model["hold"] = {"season": season_now(), "why": why}
        write(model)
    except Exception as e:                      # noqa: BLE001
        why += f" (and it could not be held back: {repr(e)[:120]})"
    raise_alarm(ALARM, why)
    return 1


def raise_alarm(alarm, why):
    print(f"::error::{alarm}{why}")
    if os.environ.get("SAVANT_ALARMS"):
        clear(alarm)                            # one line, however often a run tries
        with open(os.environ["SAVANT_ALARMS"], "a", encoding="utf-8") as f:
            f.write(f"{alarm}{why}\n")


def forecast_again():
    import forecast                             # pandas: only this half needs it
    import injuries
    try:                                        # who is hurt tonight: without it, last night's file stands
        if not injuries.tonight() and os.environ.get("DATAROOM_HOSTED"):
            raise FileNotFoundError("no player-games table among tonight's Data Room files")
    except Exception as e:                      # noqa: BLE001
        print(f"::warning::injuries.json was not brought up to date: {repr(e)[:200]}")
    return forecast.main()


def own_again():
    import own_title
    return own_title.write()


def alone(make, check, alarm, name, said):
    """A part with a gate of its own: made, checked, and held back by itself when it fails."""
    try:
        make()
        why = check()
    except Exception as e:                      # noqa: BLE001
        why = repr(e)[:300]
    if why is None:
        print(f"{said}: the numbers pass")
        clear(alarm)
        return 0
    raise_alarm(alarm, why)
    write({"season": season_now(), "hold": why}, os.path.join(os.path.dirname(build.OUT), name))
    return 1


def run_deals(make=forecast_again, check=lambda: check("new deal gate: ", DEAL_GATES)):
    return alone(make, check, DEAL_ALARM, "forecast.json", "New-deal forecast")


def run_own(make=own_again, check=lambda: check("own title gate: ", OWN_GATES)):
    return alone(make, check, OWN_ALARM, "own.json", "Team title chances")


def run_market(tonight=None):
    """The markets' own title chances. Nothing of ours reads them, so they can hold nothing else back."""
    try:
        import market
        own = build.load(os.path.dirname(build.OUT), "own.json")
        why = None if own.get("over") or own.get("wait") else (tonight or market.tonight)(season_now())
    except Exception as e:                      # noqa: BLE001
        why = repr(e)[:300]
    if why is None:
        clear(MARKET_ALARM)
        return 0
    raise_alarm(MARKET_ALARM, why)
    return 1


if __name__ == "__main__":
    a, b, c = run(), run_deals(), run_own()      # the last reads tonight's ratings and injuries
    run_market()
    sys.exit(a or b or c)
