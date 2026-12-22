"""tools/savant-rapm/test_live.py: RAPM on the season in progress (pipeline/basketball/rapm_live.py), the way
cloud_refresh.py runs it: through ext_engine.apply_live, on games shaped like the parser's.

The good night, then every way it can go wrong: the feed breaks, the second calculation refuses, the code raises, a
prior season's stints are missing, a qualified man gets no number. Each must keep what was last published (or withhold it,
with its reason, when nothing was) and raise the alarm; none may touch another stat.
"""
import copy
import json
import os
import sys
import tempfile
from types import SimpleNamespace

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "pipeline", "basketball"))
import br_ext  # noqa: E402
import ext_config as XC  # noqa: E402
import ext_engine as XE  # noqa: E402
import ext_files as XFL  # noqa: E402
import rapm as R  # noqa: E402
import rapm_live as RL  # noqa: E402
import rapm_stints as RS  # noqa: E402

S = "2026-27"


def seeds(n=60):
    """Real games of the two seasons before, a slice of them, so a fit takes a second."""
    return {s: R.read_stint_seed(s)[:n] for s in ("2025-26", "2024-25")}


SEEDS = seeds()
NOW = R.read_stint_seed("2025-26")[600:660]           # stands in for tonight's season: real stints, other games


class Tables:
    """What the cloud holds after parsing: x["g"], the parser's output, and the ESPN -> NBA id map. The stints are made
    already, so rapm_stints.record is stood in for by a lookup (its own work is held to the box in the extraction)."""
    def __init__(self, games):
        self.games = {g["gid"]: g for g in games}
        ids = {str(p) for g in games for r in g["rows"] for p in r[3] + r[4]}
        self.idmap = {i: (int(i) if i.lstrip("-").isdigit() else i) for i in ids}
        self.parsed = [{"g": {"gid": g["gid"], "date": g["date"], "home": g["home"], "away": g["away"],
                              "final": {g["home"]: sum(r[7] for r in g["rows"]), g["away"]: sum(r[8] for r in g["rows"])}}} for g in games]


def run(games=NOW, prior=SEEDS.get, public=None, players=None, off=0, hole=0, boom=False, refuse=False):
    """One refresh. off, hole: that many games missing points, or with a hole in the play-by-play."""
    t = Tables(games)
    alarms, stale, logs = [], [], []
    real, realcheck = RS.record, RL.RC.check

    def record(g, x):
        i = next(k for k, y in enumerate(t.parsed) if y is x)
        r = copy.deepcopy(t.games[g["gid"]])
        for row in r["rows"]:                            # ESPN's ids are text
            row[3], row[4] = [str(v) for v in row[3]], [str(v) for v in row[4]]
        fin = [sum(q[7] for q in r["rows"]), sum(q[8] for q in r["rows"])]
        return {**r, "check": {"final": [fin[0] - (9 if i < off else 0), fin[1]], "gap_max": 400.0 if off <= i < off + hole else 10.0}}
    RS.record = record
    if refuse:
        RL.RC.check = lambda doc, g: ["season: the two calculations disagree on 3 players (player 7 by 0.400)"]
    pub = public or tempfile.mkdtemp()
    os.environ["SAVANT_PUBLIC"] = pub
    if players is None:
        ids = sorted({int(p) for g in games or NOW for r in g["rows"] for p in r[3] + r[4] if str(p).isdigit()})
        players = [{"id": p, "name": f"P{p}", "qualified": k % 2 == 0, "m": {"pts": {"season": {"v": 10.0, "n": 5}}}} for k, p in enumerate(ids)]
    live = RL.Live(t, alarms.append, log=logs.append, prior=prior, stale=stale)
    if boom:
        live.records = lambda: 1 / 0
    XE.LANE, XE.RAPM_SOURCE = "cloud", live
    XE.live_shots = lambda s: None
    br_ext.rows = lambda *a, **k: None                   # nothing here asks the network for anything
    was = XE.apply_all
    XE.apply_all = lambda *a, **k: was(*a, **{**k, "families": ("rapm",)})      # the other families need the network
    try:
        XE.apply_live(S, players, log=logs.append)
    finally:
        RS.record, RL.RC.check, XE.apply_all = real, realcheck, was
    return SimpleNamespace(players=players, alarms=alarms, stale=stale, logs=logs, public=pub)


def publish(r, through="2026-12-20"):
    """Write the run's files the way refresh_current.py does."""
    ps = copy.deepcopy(r.players)
    vals, panels = XFL.split(ps)
    doc = XFL.season_doc(S, vals, ["season", "l30", "l15"], generated="2026-12-20T10:00:00+00:00", through=through)
    XFL.write(os.path.join(r.public, "savant-ext", "s", f"{S}.json"), doc)
    XFL.write(os.path.join(r.public, "savant-ext", "panels", f"{S}.json"), XFL.panels_doc(S, panels, generated="2026-12-20T10:00:00+00:00"))
    json.dump({"seasons": [S], "generated": "2026-12-20T10:00:00+00:00", "data": {S: {"players": ps}}}, open(os.path.join(r.public, "savant-current.json"), "w"))
    return json.load(open(os.path.join(r.public, "savant-ext", "s", f"{S}.json")))


def ours(r):
    """Every RAPM cell and panel of a run."""
    return {p["id"]: ({k: v for k, v in p["m"].items() if "rapm" in k}, p.get("rp")) for p in r.players}


GOOD = run()
PUBLISHED = publish(GOOD)
KEYS = [k for ks in XE.RAPM_KEYS.values() for k in ks]


def test_a_good_night():
    assert GOOD.alarms == [] and GOOD.stale == [], (GOOD.alarms, GOOD.stale)
    have = {s: g for s, g in SEEDS.items()} | {S: NOW}
    doc, _ = R.doc_for(S, have.get)
    at = doc["cols"].index
    n = 0
    for p in GOOD.players:
        for part, (kt, ko, kd) in XE.RAPM_KEYS.items():
            r = doc[part]["players"].get(str(p["id"]))
            assert bool(r) == bool(p["m"].get(kt)), p["id"]
            if r:
                n += 1
                assert p["m"][ko]["season"] == {"v": r[at("o")], "n": r[at("poss_o")]}
                assert p["m"][kt + "_moe"]["season"]["v"] == r[at("moe_t")]
                assert set(p["m"][kt]) == {"season"}, "never under a last-10 label"
    assert n > 400, n
    assert all(p["m"]["pts"] == {"season": {"v": 10.0, "n": 5}} for p in GOOD.players)
    assert not any("rapm" in k for k in PUBLISHED["withheld"])
    assert sorted(doc["rapm3"]["info"]["games"]) == ["2024-25", "2025-26", S]


def kept(r, words):
    assert len(r.alarms) >= 1 and any(words in a for a in r.alarms), r.alarms
    assert ours(r) == ours(GOOD), "the last published numbers, ranges and breakdown, exactly"
    assert len(r.stale) == 2 and all("2026-12-20T10:00:00" in s for s in r.stale), r.stale


def test_the_feed_breaks():
    r = run(public=GOOD.public, off=4, hole=3)
    kept(r, "only 53 of 60 games pass")
    ok = run(public=GOOD.public, off=2, hole=2)
    # a man whose every game so far is one of the four has no number, and is named
    out = {str(p) for g in NOW[:4] for r in g["rows"] for p in r[3] + r[4]} - {str(p) for g in NOW[4:] for r in g["rows"] for p in r[3] + r[4]}
    lost = [p["name"] for p in ok.players if p["qualified"] and str(p["id"]) in out]
    assert ok.alarms == ([f"RAPM: {len(lost)} qualified player(s) have no number: {', '.join(lost[:8])}"] if lost else []), (ok.alarms, lost)
    assert ok.stale == [] and ours(ok) != ours(GOOD), "a few bad games are left out, and the rest are fit"


def test_the_second_calculation_refuses():
    kept(run(public=GOOD.public, refuse=True), "the second calculation refused tonight's fit (1 problem(s)): season: the two calculations disagree on 3 players")


def test_the_code_raises():
    kept(run(public=GOOD.public, boom=True), "tonight's fit failed (ZeroDivisionError")
    was = XE.rapm_pass

    def half(season, players, doc):
        was(season, players[:5], doc)
        raise KeyError("o")
    XE.rapm_pass = half
    try:
        r = run(players=copy.deepcopy(GOOD.players), public=GOOD.public)
    finally:
        XE.rapm_pass = was
    kept(r, "could not be put on the players")


def test_nothing_published_yet():
    r = run(refuse=True)
    assert r.alarms and r.stale == [] and not any(k for v, _ in ours(r).values() for k in v)
    doc = publish(r)
    assert not doc["players"], "no other ext stat in this test, so no rows"
    for k in KEYS:
        assert doc["withheld"][k] == XC.RAPM_WHY, k


def test_a_prior_season_is_not_saved():
    r = run(public=GOOD.public, prior=lambda s: SEEDS["2025-26"] if s == "2025-26" else None)
    assert len(r.alarms) == 1 and "3-year RAPM needs the stints of 2024-25" in r.alarms[0], r.alarms
    assert len(r.stale) == 1 and r.stale[0].startswith("3-year RAPM")
    for p, q in zip(r.players, GOOD.players):
        assert p["m"].get("rapm3") == q["m"].get("rapm3") and p["m"].get("rapm1") == q["m"].get("rapm1")
        assert (p.get("rp") or {}).get("s") == (q.get("rp") or {}).get("s"), "tonight's season fit still shows"


def test_a_qualified_man_with_no_number():
    ps = copy.deepcopy(GOOD.players) + [{"id": 99, "name": "Lost Man", "qualified": True, "m": {}}]
    r = run(players=ps)
    assert r.alarms == ["RAPM: 1 qualified player(s) have no number: Lost Man"], r.alarms


def test_before_the_season_and_its_first_night():
    r = run(games=[])
    assert r.alarms == [] and r.stale == [] and not any(v for v, _ in ours(r).values())
    r = run(games=NOW[:1])
    assert r.alarms == [], r.alarms
    one = [p for p in r.players if p["m"].get("rapm1")]
    assert 15 <= len(one) <= 30 and all(abs(p["m"]["rapm1"]["season"]["v"]) < 1.5 for p in one), "one game barely moves anyone off the pull"
    assert all(p["m"]["rapm1"]["season"]["n"] < 3000 for p in one), "and every bar is hatched"


def test_neutral_floors():
    g = {"gid": 1, "date": "2026-12-12", "home": "LAL", "away": "NYK"}
    assert RS.neutral({**g, "neutral": True}) and RS.neutral({**g, "extra": {"neutral": True}}) and RS.neutral({**g, "date": "2020-08-02"})
    assert not RS.neutral(g) and not RS.neutral({**g, "neutral": False, "extra": {"neutral": None}})


if __name__ == "__main__":
    tests = [(k, v) for k, v in sorted(globals().items()) if k.startswith("test_")]
    for k, v in tests:
        v()
        print("ok", k)
    print(f"{len(tests)} passed")
