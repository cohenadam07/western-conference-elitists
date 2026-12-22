"""tools/savant-rapm/test_rapm.py: RAPM's math (pipeline/basketball/rapm.py), its second calculation and its gate.

1. A season small enough to solve on paper. A's five and B's five meet once on each floor, 50 possessions each a
   game, A winning 60 to 50 both times: no home edge, and 120 points per 100 to 100. By symmetry the five on a side share one number at each end, the league
   rate is 110, and with r the part of the 10-point edge the ratings leave over:
       offense of A = 100 r / 1500 = r / 15        defense of B = -100 r / 3000 = -r / 30
       r = 10 - 5 (r / 15) - 5 (r / 30)   =>   r = 6.667, A +0.444 on offense and +0.222 on defense.
2. Zero is the average possession, whoever plays the most; gaps between players are the ridge's own.
3. A made three counts at the shooter's own rate, pulled toward the league's: worked by hand.
4. The game gate: a final off by more than 2 points, or a hole of more than two minutes, drops the game.
5. The second calculation refuses a wrong number, a step that doesn't add up, and a missing range.
6. The committed season is what the committed stints give, to the byte.
7. A sub between a foul and its free throws, or between two of them, leaves the trip and its possession with the five
   the foul was called on; and no point sits in a stint with no possession, where a fit can't see it.
"""
import copy
import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "pipeline", "basketball"))
import rapm as RP  # noqa: E402
import rapm_check as RC  # noqa: E402
import rapm_stints as RS  # noqa: E402

A, B, C = [1, 2, 3, 4, 5], [11, 12, 13, 14, 15], [21, 22, 23, 24, 25]
SHOT = [[1, 1, 0, 1, 0]]                                  # one missed three and one missed free throw, so the league has rates


def row(h5, a5, poss, pts, sh=(SHOT, SHOT), period=1, start=720, margin=0):
    return [period, start, 0, h5, a5, poss[0], poss[1], pts[0], pts[1], margin, sh[0], sh[1]]


def game(gid, rows, neutral=False, home="AAA", away="BBB", final=None, gap=0.0):
    pts = [sum(r[7] for r in rows), sum(r[8] for r in rows)]
    return {"gid": gid, "date": "2030-01-01", "home": home, "away": away, "neutral": neutral, "rows": rows,
            "check": {"final": pts, "espn_final": final or pts, "gap_max": gap}}


def near(a, b, tol=1e-9, what=""):
    assert abs(a - b) <= tol, f"{what}: {a} is not {b}"


def col(doc, fit, pid, name):
    return doc[fit]["players"][str(pid)][doc["cols"].index(name)]


def test_by_hand():
    none = ([], [])
    gs = [game("g1", [row(A, B, (50, 50), (60, 50), none)]), game("g2", [row(B, A, (50, 50), (50, 60), none)], home="BBB", away="AAA")]
    R, _ = RP.frame(gs, {}, 0.36, 0.78, season="t")
    D = RP.Design(R)
    F = RP.fit(D, 1500, 3000)
    r = 10 / 1.5
    ix = {p: i for i, p in enumerate(D.ids)}
    for p in A:
        near(F["o"][ix[p]], r / 15, 1e-6, "A offense"); near(F["d"][ix[p]], r / 30, 1e-6, "A defense")
    for p in B:
        near(F["o"][ix[p]], -r / 15, 1e-6, "B offense"); near(F["d"][ix[p]], -r / 30, 1e-6, "B defense")
    near(F["mu"], 110, 1e-6, "league rate"); near(F["home"], 0, 1e-9, "home edge")
    H = {x[2] for x in RP.frame([dict(gs[0], neutral=True)], {}, 0.36, 0.78)[0]}
    assert H == {0.0}, "nobody is at home on a neutral floor"
    t, _ = RP.table(D)
    got = dict(zip(RP.COLS, t["players"]["1"]))
    want = {"o": 0.44, "d": 0.22, "o_margin": 10.0, "o_teammates": 1.78, "o_opponents": -1.11, "o_pull": 6.67, "d_margin": 10.0, "d_teammates": 0.89, "d_opponents": -2.22,
            "d_pull": 6.67, "poss_o": 100, "poss_d": 100}
    for k, v in want.items():
        near(got[k], v, 1e-9, k)
    for e in "od":
        near(got[e + "_margin"] - got[e + "_teammates"] + got[e + "_opponents"] - got[e + "_pull"], got[e], 1e-9, "the steps add up")


def league():
    """Three fives of very different quality and playing time, home and away."""
    return [game("g1", [row(A, B, (400, 400), (520, 400)), row(A, C, (50, 50), (70, 40))]),
            game("g2", [row(B, A, (300, 300), (300, 390))], home="BBB", away="AAA"),
            game("g3", [row(C, B, (30, 30), (24, 36)), row(C[:4] + [B[0]], A, (20, 20), (15, 30))], home="CCC", away="BBB")]


def test_zero_is_the_average_possession():
    doc, fits = RP.doc_for("2003-04", lambda s: league() if s == "2003-04" else None)
    assert "rapm3" not in doc, "no 3-year number before 2005-06"
    P = doc["season_fit"]["players"]
    for e in "od":
        k, n = RP.COLS.index(e), RP.COLS.index("poss_" + e)
        near(sum(r[k] * r[n] for r in P.values()) / sum(r[n] for r in P.values()), 0, 0.006, f"average possession, {e}")
    D, F = fits["season"]
    ix = {p: i for i, p in enumerate(D.ids)}
    plain = sum(F["o"]) / len(F["o"])
    near(plain, 0, 1e-9, "the ridge's own zero is the average man")
    assert abs(RP.centre(D, F)[0]) > 0.05, "this league's best play the most, so the two zeros differ"
    for p in (2, 12, 24):
        near(col(doc, "season_fit", p, "o") - col(doc, "season_fit", 1, "o"), F["o"][ix[p]] - F["o"][ix[1]], 0.011, "gaps are the ridge's")
    assert RC.check(doc, {"2003-04": league()}) == [], "the second calculation agrees"


def test_luck():
    k3, kft = RP.settle_k()
    a, b = [[1, 10, 5, 4, 4]], [[11, 10, 3, 6, 3]]         # who, 3PA, 3PM, FTA, FTM
    g = game("g1", [row(A, B, (50, 50), (60, 50), (a, b))])
    pct, l3, lf = RP.shooters([g], k3, kft)
    near(l3, 8 / 20); near(lf, 7 / 10)
    e3, ef = 10 * (5 + k3 * 0.4) / (10 + k3), 4 * (4 + kft * 0.7) / (4 + kft)
    R, _ = RP.frame([g], pct, l3, lf, season="t")
    near(R[0][6], 60 - 3 * (5 - e3) - (4 - ef), 1e-9, "A's points with his threes and free throws at his own rate")
    assert R[0][6] < 60 < R[0][6] + 6, "a hot night is taken back, not erased"
    near(next(iter(RC._lines([g], 1.0)))[5], 100 * R[0][6] / 50, 1e-9, "the second calculation values them the same")


def test_gate():
    r = [row(A, B, (90, 90), (100, 90))]
    games = [game("ok", r), game("off by 2", r, final=[101, 91]), game("off by 3", r, final=[103, 90]), game("hole", r, gap=121.0), game("no final", r, final=[None, 90])]
    kept, rep = RP.gate("2030-31", games, live=True)
    assert [g["gid"] for g in kept] == ["ok", "off by 2"], [g["gid"] for g in kept]
    assert rep == {"games": 5, "kept": 2, "final": 2, "gap": 1, "no_nba_final": 0}, rep


def test_second_calculation_refuses():
    games = {"2003-04": league()}
    doc, _ = RP.doc_for("2003-04", games.get)
    at = RP.COLS.index
    for what, col_, by in (("disagree on 1 players", "o", 0.05), ("add up", "o_margin", 0.05), ("90% range", "moe_t", None), ("possessions", "poss_o", 7)):
        bad = copy.deepcopy(doc)
        r = bad["season_fit"]["players"]["1"]
        r[at(col_)] = 0.0 if by is None else r[at(col_)] + by
        out = RC.check(bad, games)
        assert any(what in p for p in out), (what, out)
    gone = copy.deepcopy(doc)
    del gone["season_fit"]["players"]["1"]
    assert any("not the other" in p for p in RC.check(gone, games))


def test_three_years_or_none():
    have = {s: league() for s in ("2005-06", "2004-05")}
    doc, _ = RP.doc_for("2005-06", have.get)
    assert "rapm3" not in doc, "never fit on fewer seasons than it says"
    have["2003-04"] = league()
    doc, fits = RP.doc_for("2005-06", have.get)
    assert doc["rapm3"]["info"]["games"] == {"2005-06": 3, "2004-05": 3, "2003-04": 3}
    w = sorted({round(x[3] / x[4], 4) for x in fits["rapm3"][0].R})
    assert w == [0.25, 0.5, 1.0], w
    assert RC.check(doc, have) == []


def test_a_season_ends():
    """rapm.py finish: both files, or neither."""
    import shutil
    import tempfile
    d = tempfile.mkdtemp()
    was = RP.OUT, RP.SEED, RP.STINT_SEED, RP.nba_finals
    RP.OUT, RP.SEED, RP.STINT_SEED = d, os.path.join(d, "fit"), os.path.join(d, "stints-seed")
    said = []
    try:
        for s in ("2005-06", "2004-05", "2003-04"):
            RP.write_json(os.path.join(d, "stints", f"{s}.json.gz"), {"season": s, "games": [dict(g, check={**g["check"], "box": g["check"]["final"]}) for g in league()]})
        fin = {}
        for g in league():
            fin[(g["date"] + g["gid"], g["home"])] = fin[(g["date"] + g["gid"], g["away"])] = 0
        files = lambda: sorted(f for sub in ("fit", "stints-seed") for f in (os.listdir(os.path.join(d, sub)) if os.path.isdir(os.path.join(d, sub)) else []))  # noqa: E731
        RP.nba_finals = lambda s: None
        assert RP.finish("2005-06", said.append) == 1 and "no NBA team game log" in said[-1]
        RP.nba_finals = lambda s: fin
        assert RP.finish("2005-06", said.append) == 1 and "no saved stints for 2004-05, 2003-04" in said[-1], said
        RP.main(["stints", "2003-04", "2004-05"])
        assert RP.finish("2005-06", said.append) == 0, said
        assert files() == ["2003-04.json.gz", "2004-05.json.gz", "2005-06.json", "2005-06.json.gz"], files()
        doc = json.load(open(os.path.join(RP.SEED, "2005-06.json")))
        assert doc["rapm3"]["info"]["games"] == {"2005-06": 3, "2004-05": 3, "2003-04": 3}
        os.remove(os.path.join(RP.SEED, "2005-06.json")); os.remove(os.path.join(RP.STINT_SEED, "2005-06.json.gz"))
        real, RC.check = RC.check, lambda *a: ["season: the two calculations disagree on 1 players"]
        try:
            assert RP.finish("2005-06", said.append) == 1 and len(files()) == 2, "refused: neither file"
        finally:
            RC.check = real
        RP.nba_finals = lambda s: {**fin, **{(f"x{i}", "T"): 0 for i in range(8)}}
        assert RP.finish("2005-06", said.append) == 1 and "3 games pass the checks of 7" in said[-1], said[-1]
    finally:
        RP.OUT, RP.SEED, RP.STINT_SEED, RP.nba_finals = was
        shutil.rmtree(d)


class S:
    """A stint as espn_tables leaves it, for place(): its clock, its plays."""
    def __init__(self, start, end, *plays, period=2):
        self.period, self.start, self.end, self.plays = period, start, end, list(plays)


def play(clock, tid, team, who=None, made=False, kind="", shooting=False):
    return {"clock": clock, "tid": str(tid), "team": team, "ath": [who] if who else [], "scoring": made, "type": kind, "shooting": shooting, "period": 2}


def test_a_trip_to_the_line_stays_with_its_five():
    """OKC-HOU, 2025-26 (401809243), the last seconds of the 2nd quarter. Sengun's two free throws straddle a change for each
    team; Mitchell's three and his free throw straddle another: four points on one possession, read as one point."""
    HOU, OKC = "HOU", "OKC"
    stints = [S(91.0, 5.9),
              S(5.9, 5.1, play(5.1, 45, OKC, "Holmgren", kind="Personal Foul"), play(5.1, 98, HOU, "Sengun", True)),
              S(5.1, 0.7, play(5.1, 99, HOU, "Sengun", True), play(3.8, 45, HOU, "Thompson", kind="Personal Foul"),
                play(0.7, 131, OKC, "Mitchell", True, shooting=True), play(0.7, 44, HOU, "Okogie", kind="Shooting Foul")),
              S(0.7, 0.0, play(0.7, 97, OKC, "Mitchell", True), play(0.2, 282, HOU, "Sengun", shooting=True))]
    blank = lambda st, poss, pts, h=(), a=(): [2, st.start, st.end, A, B, *poss, *pts, 0, [list(x) for x in h], [list(x) for x in a]]  # noqa: E731
    out = [blank(stints[0], (2, 2), (2, 2)), blank(stints[1], (0, 0), (0, 1), a=[("Sengun", 0, 0, 1, 1)]),
           blank(stints[2], (0, 1), (3, 1), h=[("Mitchell", 1, 1, 0, 0)], a=[("Sengun", 0, 0, 1, 1)]),
           blank(stints[3], (1, 1), (1, 0), h=[("Mitchell", 0, 0, 1, 1)])]
    assert RS.place(stints, out, (OKC, HOU)) == [2, 2, 0, 0]
    assert [r[5:9] for r in out] == [[2, 2, 2, 2], [0, 1, 0, 2], [1, 0, 4, 0], [0, 1, 0, 0]], [r[5:9] for r in out]
    assert out[1][11] == [["Sengun", 0, 0, 2, 2]] and out[2][10] == [["Mitchell", 1, 1, 1, 1]] and out[2][11] == out[3][10] == []


def test_a_missed_last_free_throw():
    """The defense rebounds: the possession is the five's the foul was called on. The offense rebounds: it goes on, with the new five."""
    foul, miss = play(100.0, 44, "HOU", "x", kind="Shooting Foul"), play(100.0, 99, "OKC", "Dort")
    for reb, want in ((play(98.0, 155, "HOU"), [[1, 0, 0, 0], [0, 0, 0, 0]]), (play(98.0, 156, "OKC"), [[0, 0, 0, 0], [1, 0, 0, 0]])):
        st = [S(120.0, 100.0, foul), S(100.0, 90.0, miss, reb)]
        out = [[2, 120.0, 100.0, A, B, 0, 0, 0, 0, 0, [], []], [2, 100.0, 90.0, A, B, 1, 0, 0, 0, 0, [["Dort", 0, 0, 1, 0]], []]]
        RS.place(st, out, ("OKC", "HOU"))
        assert [r[5:9] for r in out] == want, (reb["tid"], out)
    # a foul called after the change is the new five's, a technical is shot by whoever is on the floor
    for plays in ([foul, dict(miss, scoring=True)], [dict(play(100.0, 35, "HOU", "x", kind="Technical Foul")), play(100.0, 103, "OKC", "Dort", True)]):
        st = [S(120.0, 100.0, foul), S(100.0, 90.0, *plays)]
        out = [[2, 120.0, 100.0, A, B, 1, 0, 2, 0, 0, [], []], [2, 100.0, 90.0, A, B, 1, 0, 1, 0, 0, [["Dort", 0, 0, 1, 1]], []]]
        assert RS.place(st, out, ("OKC", "HOU")) == [0, 0, 0, 0], plays


def test_no_points_without_a_possession():
    # a basket, then a change, then the possession ends: the points go where the possession is counted, his miss with them
    out = [[1, 700, 690, A, B, 0, 0, 2, 0, 0, [[1, 1, 0, 0, 0]], []], [1, 690, 600, A, B, 3, 2, 3, 2, 2, [], []]]
    assert RS.place([S(700, 690, period=1), S(690, 600, period=1)], out, ("OKC", "HOU")) == [0, 0, 2, 0]
    assert [r[5:9] for r in out] == [[0, 0, 0, 0], [3, 2, 5, 2]] and out[1][10] == [[1, 1, 0, 0, 0]] and out[0][10] == []
    bad = league()
    bad[0]["rows"].append(row(A, B, (0, 1), (6, 0)))
    doc, _ = RP.doc_for("2003-04", lambda s: bad if s == "2003-04" else None)
    assert any("no fit would see them" in p for p in RC.check(doc, {"2003-04": bad}))
    for s in ("2024-25", "2025-26"):
        lost, total = RC.lost_points(RP.read_stint_seed(s))
        assert lost == 0 and total > 250000, (s, lost, total)


def test_committed_season():
    s = "2025-26"
    games = RP.read_stint_seed(s)
    want = json.load(open(os.path.join(RP.SEED, f"{s}.json")))
    doc, _ = RP.doc_for(s, lambda x: games if x == s else None)
    assert json.dumps(doc["season_fit"]) == json.dumps(want["season_fit"]), "season RAPM from the committed stints"
    shai = dict(zip(want["cols"], want["rapm3"]["players"]["1628983"]))
    assert (shai["o"], shai["d"], shai["moe_t"]) == (5.98, 2.33, 2.7), shai


if __name__ == "__main__":
    tests = [(k, v) for k, v in sorted(globals().items()) if k.startswith("test_")]
    for k, v in tests:
        v()
        print("ok", k)
    print(f"{len(tests)} passed")
