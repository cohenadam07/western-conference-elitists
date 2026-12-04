"""
test_copies.py — the re-fetch rule, never-less, the manifest, the overdue gate and the Mac's morning check,
against a fake ESPN in a temporary cache (no network, nothing of the real archive touched).

    python3 -W ignore pipeline/college/test_copies.py          (npm run check:cbb-copies)
"""
import datetime as dt
import gzip
import json
import os
import shutil
import sys
import tempfile

TMP = tempfile.mkdtemp(prefix="cbb-copies-test-")
os.environ["ESPN_CBB_CACHE"] = TMP
os.environ["COLLEGE_HOME"] = os.path.join(TMP, "home")       # no games.pkl: nothing failing unless a test says so
os.environ.pop("GITHUB_ACTIONS", None)
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import copies as CP  # noqa: E402
import espn_cbb as E  # noqa: E402

S = "2026-27"
UTC = dt.timezone.utc
NOW = dt.datetime.now(UTC)
TODAY = NOW.astimezone(E._ET).date() if E._ET else NOW.date()
D = lambda n: (TODAY - dt.timedelta(n)).isoformat()  # noqa: E731
fails = []


def check(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + (f"  ({detail})" if detail and not ok else ""))
    if not ok:
        fails.append(name)


def summary(gid, reb=5, plays=40, box=True, minutes=True, final=True, attendance=1000):
    """A summary with what normalize reads: one box line per team, plays with two subs."""
    keys = ["minutes", "points", "rebounds"]
    ath = lambda i, r: {"athlete": {"id": f"{gid}{i}", "displayName": f"P{i}"}, "starter": True,  # noqa: E731
                        "stats": ["30" if minutes else "--", "10", str(r)]}
    return {"header": {"competitions": [{"status": {"type": {"name": "STATUS_FINAL" if final else "STATUS_IN_PROGRESS", "completed": final}, "period": 2},
                                         "boxscoreSource": "full" if box else "none", "playByPlaySource": "full" if plays else "none",
                                         "competitors": [{"team": {"id": "1"}, "homeAway": "home", "score": "70"}, {"team": {"id": "2"}, "homeAway": "away", "score": "60"}]}]},
            "boxscore": {"players": [{"team": {"id": t}, "statistics": [{"keys": keys, "athletes": [ath(t, reb)] if box else []}]} for t in ("1", "2")]},
            "plays": [{"id": str(k), "sequenceNumber": str(k), "type": {"id": "584" if k < 2 else "558"}, "text": "x", "period": {"number": 1},
                       "clock": {"displayValue": "10:00"}} for k in range(plays)],
            "gameInfo": {"attendance": attendance}}


def raw(d):
    return json.dumps(d).encode()


ESPN = {}                  # gid -> bytes, or None (fails)
CALLS = []


def fake_fetch(url, tries=5, timeout=30):
    gid = url.rsplit("=", 1)[1]
    CALLS.append(gid)
    if ESPN.get(gid) is None:
        raise RuntimeError("fake failure")
    return ESPN[gid]


E.fetch = fake_fetch
E.LOCK = os.path.join(TMP, "no-lock")


def ev(gid, date, status="STATUS_FINAL"):
    return {"id": gid, "date": date, "status": status, "teams": []}


def set_fetched(gid, when):
    sd = E.season_dir(S)
    m = CP.load_meta(sd)
    m[gid]["fetched"] = when.isoformat(timespec="seconds")
    CP.save_meta(sd, m)


# --- a season: two recent games, one old full game, one old unfinished (no play-by-play) ---
seen = {D(2): [ev("101", D(2)), ev("102", D(2))],
        D(20): [ev("201", D(20)), ev("202", D(20))],
        D(0): [ev("301", D(0), "STATUS_SCHEDULED")]}
os.makedirs(os.path.join(TMP, S), exist_ok=True)
json.dump(seen, open(os.path.join(TMP, S, "days.json"), "w"))
for g in ("101", "102", "201"):
    ESPN[g] = raw(summary(g))
ESPN["202"] = raw(summary("202", plays=0))

# 1. a first pull fetches every final and records it
done, missing = E.pull_summaries(S, seen, log=lambda m: None)
meta = CP.load_meta(E.season_dir(S))
check("first pull: four finals fetched, none missing", (done, missing) == (4, 0), (done, missing))
check("raw-meta.json records each copy with its fingerprint", set(meta) == {"101", "102", "201", "202"} and all(len(m["fp"]) == 16 for m in meta.values()))
check("an unfinished copy (no play-by-play) is provisional", CP.provisional(meta["202"]["holds"]) and not CP.provisional(meta["101"]["holds"]))

# 2. the rule: what is due when
for g in meta:
    set_fetched(g, NOW - dt.timedelta(hours=21))
d = E.due(S, seen, now=NOW, failing=set())
check("recent finals are due every run", "101" in d and "102" in d)
check("an unfinished final is due after 20 hours", d.get("202") == "unfinished", d)
check("an old full final is not due within the week", "201" not in d, d)
set_fetched("201", NOW - dt.timedelta(days=7, hours=1))
check("an old full final is due after a week", E.due(S, seen, now=NOW, failing=set()).get("201") == "weekly")
set_fetched("201", NOW - dt.timedelta(hours=21))
check("an old final failing the gate is due daily", E.due(S, seen, now=NOW, failing={"201"}).get("201") == "unfinished")
check("a game named in CBB_REFETCH is always due", E.due(S, seen, now=NOW, failing=set(), wanted={"201"}).get("201") == "asked for")

# 3. never-less, changes, failures
for g in meta:
    set_fetched(g, NOW - dt.timedelta(days=8))
ESPN["101"] = raw(summary("101", reb=6))                   # a revision: a rebound added
ESPN["102"] = raw(summary("102", box=False))               # a copy that holds less: the box gone
ESPN["201"] = None                                         # a failure
ESPN["202"] = raw(summary("202", plays=40))                # the play-by-play attached late
old201 = CP.load_meta(E.season_dir(S))["201"]["fetched"]
before102 = open(E.raw_path(S, "102"), "rb").read()
E.pull_summaries(S, seen, log=lambda m: None)
meta = CP.load_meta(E.season_dir(S))
check("a revision replaces the copy", CP.fingerprint(CP.read(E.raw_path(S, "101")))[0] == CP.fingerprint(CP.loads(ESPN["101"]))[0])
check("the replaced copy is kept on the Mac (raw-replaced/)", any(f.startswith("101.") for f in os.listdir(os.path.join(E.season_dir(S), "raw-replaced"))))
check("a copy that holds less is refused, ours kept", open(E.raw_path(S, "102"), "rb").read() == before102 and meta["102"].get("kept") == "box lines 2 -> 0", meta["102"].get("kept"))
check("a failed re-fetch keeps the copy and its time", meta["201"]["fetched"] == old201)
check("a late play-by-play is taken", meta["202"]["holds"]["plays"] == 40 and meta["202"]["changed"])

# 4. overdue
late = dict((g, why) for g, why, _ in E.overdue(S, seen, now=NOW + dt.timedelta(days=1), failing=set()))
check("nothing overdue right after a good run, but the failed one", set(late) == {"201"}, late)
set_fetched("101", dt.datetime.now(UTC) - dt.timedelta(hours=37))
late = dict((g, why) for g, why, _ in E.overdue(S, seen, now=dt.datetime.now(UTC), failing=set()))
check("a recent final not asked for 37 hours is overdue", late.get("101") == "recent", late)
set_fetched("101", dt.datetime.now(UTC))
ESPN["201"] = None
E.pull_summaries(S, seen, log=lambda m: None, wanted=["201"])
late = dict((g, why) for g, why, _ in E.overdue(S, seen, now=dt.datetime.now(UTC) + dt.timedelta(hours=37), failing=set()))
check("a game asked for by name that never came is overdue after 36 hours", late.get("201") == "asked for", late)
ESPN["201"] = raw(summary("201", attendance=1200))
E.pull_summaries(S, seen, log=lambda m: None, wanted=["201"])
late = dict((g, why) for g, why, _ in E.overdue(S, seen, now=dt.datetime.now(UTC) + dt.timedelta(hours=37), failing=set()))
check("once it comes, it is not", "201" not in late or late["201"] != "asked for", late)

# 5. the manifest
mf = os.path.join(TMP, "site", "data", "cbb-raw-manifest.json")
m = E.manifest(S, seen)
E.write_manifest(mf, S, m)
doc = json.load(open(mf))
check("the manifest is JSON: every final's fingerprint, no raw", doc["season"] == S and doc["games"] == m and len(m) == 4)
check("the manifest is one game a line", open(mf).read().count("\n") >= 5)

# 6. sweep: a past day with a game not settled is asked again whatever its age
asked = []
E.conferences = lambda season, seen=None, log=print, **k: {}
E.scoreboard = lambda day: asked.append(day.isoformat()) or {"events": []}
seen2 = {"2026-11-19": [ev("401", "2026-11-19", "STATUS_SCHEDULED")], "2026-11-18": [ev("402", "2026-11-18")]}
json.dump(seen2, open(os.path.join(TMP, S, "days.json"), "w"))
E.sweep(S, through=dt.date(2026, 12, 2), log=lambda m: None)
check("sweep asks again for a day still SCHEDULED 13 days on", "2026-11-19" in asked)
check("sweep leaves a settled old day alone", "2026-11-18" not in asked)
check("sweep asks for days it has never seen", "2026-11-03" in asked)
json.dump(seen, open(os.path.join(TMP, S, "days.json"), "w"))

# 7. the Mac's morning check
import mac_copies as MC  # noqa: E402
MC.STATE = os.path.join(TMP, "state.json")
mine = E.manifest(S, seen)
cloud = dict(mine)
cloud["101"] = "cloudcloudcloud1"                          # the cloud's 101 differs
cloud["201"] = "cloudcloudcloud2"                          # and so does its 201
ESPN["101"] = gzip.decompress(open(E.raw_path(S, "101"), "rb").read())   # ESPN agrees with the Mac on 101
cloud_now = CP.fingerprint(CP.loads(raw(summary("201", attendance=1300))))[0]
cloud["201"] = cloud_now
ESPN["201"] = raw(summary("201", attendance=1300))         # ESPN agrees with the cloud on 201
diff = MC.compare(S, cloud, mine, seen, TODAY)
check("the check finds the two games that differ", set(diff) == {"101", "201"}, diff)
out, tell = MC.settle(S, diff, cloud, mine, dry=False, log=lambda m: None)
check("ESPN equal to the Mac: the cloud is asked again", out.get("101") == "cloud asked again" and tell == ["101"], (out, tell))
check("ESPN equal to the cloud: the Mac's copy is replaced", out.get("201") == "Mac updated" and E.manifest(S, seen)["201"] == cloud_now, out)

shutil.rmtree(TMP)
print(f"\n{'ALL PASS' if not fails else str(len(fails)) + ' FAILED: ' + '; '.join(fails)}")
sys.exit(1 if fails else 0)
