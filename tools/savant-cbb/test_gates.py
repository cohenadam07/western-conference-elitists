"""tools/savant-cbb/test_gates.py: two refresh gates on made-up tables. Run by check.mjs.

1. A man the plays name and the box doesn't is ESPN's gap: up to UNBOXED_MAX in a season warn, one more blocks,
   and a man whose own row disagrees with his shots always blocks.
2. A short or empty AP poll answer never replaces the polls on file.
"""
import contextlib
import io
import json
import os
import sys
import tempfile

HOME = tempfile.mkdtemp()
os.environ["COLLEGE_HOME"] = HOME
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "pipeline", "college"))
import pandas as pd  # noqa: E402
import ap_poll as AP  # noqa: E402
import audit_shotstats as AS  # noqa: E402

S = "2025-26"


def tables(strangers, wrong=0):
    d = os.path.join(AS.SZ.OUT, S)
    os.makedirs(d, exist_ok=True)
    shot = lambda eid: {"gid": "1", "eid": eid, "team": "10", "made": 1, "three": 0, "fam": "dunk", "pb": 0, "tr": 0, "ast": None, "zone": "rim", "g": 0, "x": 25.0, "y": 1.0, "dist": 1.0}  # noqa: E731
    pd.DataFrame([shot("7")] + [shot(f"x{i}") for i in range(strangers)]).to_pickle(os.path.join(d, "shots.pkl"))
    row = {"gid": "1", "eid": "7", "team": "10", **{p + k: 0.0 for p in ("c_", "g_") for k in AS.KEYS}}
    row["c_dunk_m"] = 1.0 + wrong
    row.update(b_fgm=1.0, c_fgm=1.0, g_fgm=0.0)                         # his baskets, the box's and the plays'
    pd.DataFrame([row]).to_pickle(os.path.join(d, "pg.pkl"))
    pd.DataFrame([{"gid": "1", "non_d1": 0, "pbp_ok": True}]).to_pickle(os.path.join(d, "games.pkl"))
    said = io.StringIO()
    with contextlib.redirect_stdout(said):
        probs, _ = AS.check_tables(S)
    # one made-up shot is no season: the league-range checks speak too, and are not what this tests
    return [p for p in probs if "outside" not in p], said.getvalue()


probs, said = tables(0)
assert not probs and "::warning::" not in said, probs
probs, said = tables(AS.UNBOXED_MAX)
assert not probs and "no box row" in said, (probs, said)
probs, _ = tables(AS.UNBOXED_MAX + 1)
assert any("shots in the plays and no row" in p for p in probs), probs
probs, _ = tables(0, wrong=1)
assert any("on his row, the shots give" in p for p in probs), probs

os.makedirs(AP.DIR, exist_ok=True)
old = [["2025-11-03", "1", 1], ["2025-11-10", "1", 2]]
json.dump(old, open(AP.path(S), "w"))
os.utime(AP.path(S), (0, 0))
AP.C.CURRENT, AP.espn_ids = S, lambda: {5: "1"}
row = lambda d, r: {"pollType": "AP Top 25", "ranking": r, "teamId": 5, "pollDate": d}  # noqa: E731
with contextlib.redirect_stdout(io.StringIO()):
    for answer in ([], [row("2025-11-03", 1)]):
        AP.CC.get = lambda *a, **k: (answer, None)
        assert AP.fetch(S) == old and json.load(open(AP.path(S))) == old, answer
    AP.CC.get = lambda *a, **k: ([row("2025-11-03", 1), row("2025-11-10", 2), row("2025-11-17", 3)], None)
    assert len(AP.fetch(S)) == 3 == len(json.load(open(AP.path(S))))
print("ok")
