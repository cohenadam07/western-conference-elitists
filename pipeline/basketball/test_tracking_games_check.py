"""The Mac's check of the game-by-game tracking days against NBA.com's season totals
(tracking_games.cmd_check and cmd_nightly), with NBA.com stood in for by saved answers.

    python3 -W ignore pipeline/basketball/test_tracking_games_check.py

Cases from the first nightly runs (Dec 19 2026): NBA.com's season table gave a traded player one
row per team in the morning and put all his games under his new team by the afternoon (Terance
Mann, BKN then NOP), its season totals trailed its day answers by hours (the table through Dec 18
did not hold Dec 18 yet), and it revised a few past games' drive counts after they were saved.
"""
import datetime as dt
import gzip
import json
import os
import sys
import tempfile
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import tracking_games as tg  # noqa: E402

tg.log = lambda *a: None
SEASON = "2026-27"
DAYS = ["2026-12-16", "2026-12-17", "2026-12-18"]
# each day: [player_id, name, team, drives]; player 1 is traded from BKN to NOP before Dec 18
PLAY = {
    "2026-12-16": [[1, "Terance Mann", "BKN", 4], [2, "AJ Dybantsa", "WAS", 9]],
    "2026-12-17": [[1, "Terance Mann", "BKN", 2]],
    "2026-12-18": [[1, "Terance Mann", "NOP", 0], [2, "AJ Dybantsa", "WAS", 11]],
}
# every column the bundle reads; only DRIVES carries a number, the rest are zeros
OTHER = sorted({src for _, src in tg.COLUMNS.values() if isinstance(src, str) and src != "DRIVES"}
               | {"AVG_DRIB_PER_TOUCH", "AVG_SEC_PER_TOUCH"})
H = ["PLAYER_ID", "PLAYER_NAME", "TEAM_ABBREVIATION", "GP", "G", "DRIVES", *OTHER]
Z = [0] * len(OTHER)


def answer(rows):
    return {"resultSets": [{"headers": H, "rowSet": rows}]}


def fake_nba(totals_hold_through, bad=None, relabel=False, revised=None):
    """NBA.com: day answers for every day; season totals only through totals_hold_through.
    relabel: the season table puts a traded player's games all under his newest team.
    revised: {day: {player_id: drives}}, NBA.com's current numbers where they differ from the saved ones."""
    revised = revised or {}

    def now(d):
        return [[pid, name, team, revised.get(d, {}).get(pid, drv)] for pid, name, team, drv in PLAY[d]]

    def ask(mod, cls, p):
        ask.calls.append((cls, p.get("pt_measure_type"), p.get("date_from_nullable")))
        if cls == "LeagueGameLog":
            return {"resultSets": [{"headers": ["GAME_DATE"], "rowSet": [[d + "T00:00:00"] for d in DAYS]}]}
        to = dt.datetime.strptime(p["date_to_nullable"], "%m/%d/%Y").date().isoformat()
        if p.get("date_from_nullable"):
            return answer([[pid, name, team, 1, 1, drv, *Z] for pid, name, team, drv in now(to)])
        newest = {}
        for d in DAYS:
            for pid, _, team, _ in PLAY[d]:
                if d <= to:
                    newest[pid] = team
        agg = {}
        for d in DAYS:
            if d > to or d > totals_hold_through:
                continue
            for pid, name, team, drv in now(d):
                r = agg.setdefault((pid, newest[pid] if relabel else team), [pid, name, newest[pid] if relabel else team, 0, 0, 0, *Z])
                r[3] += 1
                r[4] += 1
                r[5] += drv
        rows = list(agg.values())
        if bad:
            for r in rows:
                if r[0] == bad:
                    r[5] += 1
        return answer(rows)
    ask.calls = []
    return ask


def saved_root():
    root = tempfile.mkdtemp()
    for d in DAYS:
        folder = os.path.join(root, SEASON, d)
        os.makedirs(folder)
        rows = [[pid, name, team, 1, 1, drv, *Z] for pid, name, team, drv in PLAY[d]]
        for name, *_ in tg.TABLES:
            with gzip.open(os.path.join(folder, name + ".json.gz"), "wt") as g:
                json.dump({"headers": H, "rows": rows}, g)
        open(os.path.join(folder, "done.json"), "w").write("{}")
    return root


def args(root):
    return types.SimpleNamespace(root=root, season=SEASON, out=tempfile.mkdtemp(), since=None, limit=None)


def bundle(a):
    with gzip.open(os.path.join(a.out, "games", SEASON + ".json.gz"), "rt") as g:
        return json.load(g)


def test_traded_player_one_row_per_team():
    tg.ask = fake_nba("2026-12-18")
    a = args(saved_root())
    assert tg.cmd_check(a) == 0, a.result
    assert a.result["ok"] and a.result["off"] == 0 and a.result["through"] == "2026-12-18"


def test_traded_player_all_under_his_new_team():
    tg.ask = fake_nba("2026-12-18", relabel=True)
    a = args(saved_root())
    assert tg.cmd_check(a) == 0, a.result
    assert a.result["ok"] and a.result["off"] == 0


def test_a_revised_past_game_is_asked_again_and_then_checks():
    tg.ask = fake_nba("2026-12-18", revised={"2026-12-16": {2: 10}})
    tg.cmd_fetch = lambda a: 0
    a = args(saved_root())
    assert tg.cmd_nightly(a) == 0, a.result
    assert a.result["ok"] and a.result["through"] == "2026-12-18"
    asked = {(m, d) for c, m, d in tg.ask.calls if d}
    assert asked == {("Drives", "12/16/2026"), ("Drives", "12/17/2026"), ("Drives", "12/18/2026")}, asked
    doc = bundle(a)
    i = doc["columns"].index("drives")
    assert [r[i] for r in doc["rows"] if r[0] == "2026-12-16" and r[1] == 2] == [10]


def test_season_totals_trailing_a_day_publish_through_the_day_before():
    tg.ask = fake_nba("2026-12-17")
    tg.cmd_fetch = lambda a: 0
    a = args(saved_root())
    assert tg.cmd_nightly(a) == 0, a.result
    assert a.result["ok"] and a.result["through"] == "2026-12-17" and a.result["held"] == ["2026-12-18"]
    doc = bundle(a)
    assert doc["through"] == "2026-12-17" and doc["days"] == 2
    assert sorted({r[0] for r in doc["rows"]}) == ["2026-12-16", "2026-12-17"]
    assert doc["check"]["ok"]


def test_a_real_mismatch_is_never_published():
    tg.ask = fake_nba("2026-12-18", bad=2)
    tg.cmd_fetch = lambda a: 0
    a = args(saved_root())
    assert tg.cmd_nightly(a) == 1
    assert not a.result["ok"] and a.result["through"] == "2026-12-18" and a.result["off"] >= 1
    assert a.result["tables_off"] == {"drives": 1}
    doc = bundle(a)
    assert not doc["check"]["ok"] and doc["through"] == "2026-12-18"


def test_no_step_back_past_the_limit():
    tg.ask = fake_nba("2026-12-15")   # totals hold none of the saved days
    tg.cmd_fetch = lambda a: 0
    a = args(saved_root())
    assert tg.cmd_nightly(a) == 1
    assert not a.result["ok"] and a.result["through"] == "2026-12-18"


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f()
            n += 1
            print("ok", k)
    print(f"{n} passed")
