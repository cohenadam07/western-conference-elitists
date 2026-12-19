"""
defender_check.py: the closest-defender split and Self-creation agree (B140's refresh gate, Dec 2026).

Two code paths read the NBA's closest-defender bands. savant_engine.selfcr_values makes Self-creation
(every window) and ext_engine.rebase_defender makes the shot splits' closest-defender part (season
window). Since B140 both divide by the shots that have a defender distance, because the NBA's tracking
gives some shots none (about 1 in 100 in 2024-25 and 2025-26, 2.8% in 2026-27, almost none before).
Checked on the files a run just wrote:

  1. a panel's four closest-defender shares sum to 100 (each is rounded to 0.1, so within 0.25);
  2. its "defn" = [banded, all] is its own band total, and "all" is more;
  3. the season Self-creation is 100 x (0-2 ft + 2-4 ft) / (all four bands) from the panel, within 0.15,
     and its count is the panel's 0-2 ft + 2-4 ft attempts.

On the files published Dec 19 (before B140), 1 fails for 327 of the 487 players with the split
(Gilgeous-Alexander's summed to 91.0) and 3 for 307; with B140's code, for none. A night when the
open and wide bands do not load makes Self-creation fall back to the NBA's own frequencies, and 3
says so.

    check(savant_doc, panels_doc, season) -> [message, ...]

cloud_refresh.defender_gate turns each message into an alarm. Published either way.
"""
VT, TT = "0-2 Feet - Very Tight", "2-4 Feet - Tight"
BANDS = (VT, TT, "4-6 Feet - Open", "6+ Feet - Wide Open")
SUM_TOL = 0.25
SELFCR_TOL = 0.15
SHOW = 3


def _names(savant_doc, season):
    ps = ((savant_doc or {}).get("data") or {}).get(season, {}).get("players") or []
    return {str(p.get("id")): p for p in ps}


def _say(what, bad):
    eg = "; ".join(bad[:SHOW])
    return f"{what}: {len(bad)} player{'s' if len(bad) != 1 else ''} ({eg}{'; ...' if len(bad) > SHOW else ''})"


def check(savant_doc, panels_doc, season):
    players = _names(savant_doc, season)
    bad_sum, bad_defn, bad_selfcr, bad_n = [], [], [], []
    for pid, pan in ((panels_doc or {}).get("players") or {}).items():
        ss = (pan or {}).get("ss") or {}
        d = ss.get("def")
        if not d:
            continue
        name = (players.get(str(pid)) or {}).get("name") or str(pid)
        total = sum(x[0] or 0 for x in d.values())
        if abs(total - 100) > SUM_TOL:
            bad_sum.append(f"{name} {total:.1f}")
        banded = sum(x[2] or 0 for x in d.values())
        defn = ss.get("defn")
        if defn is not None and (defn[0] != banded or defn[1] <= defn[0]):
            bad_defn.append(f"{name} {defn} against {banded} banded")
        p = players.get(str(pid))
        if not p or any(b not in d for b in BANDS) or not banded:
            continue
        tight = (d[VT][2] or 0) + (d[TT][2] or 0)
        s = ((p.get("m") or {}).get("selfcr") or {}).get("season") or {}
        if s.get("v") is None or tight <= 0:
            continue
        want = round(100 * tight / banded, 1)
        if abs(s["v"] - want) > SELFCR_TOL:
            bad_selfcr.append(f"{name} {s['v']} where the panel's {tight} of {banded} is {want}")
        if s.get("n") is not None and s["n"] != tight:
            bad_n.append(f"{name} {s['n']} tight attempts where the panel has {tight}")
    out = []
    if bad_sum:
        out.append(_say("closest-defender shares do not sum to 100", bad_sum))
    if bad_defn:
        out.append(_say("closest-defender coverage (defn) does not match its bands", bad_defn))
    if bad_selfcr:
        out.append(_say("Self-creation disagrees with the closest-defender split", bad_selfcr))
    if bad_n:
        out.append(_say("Self-creation's tight attempts disagree with the closest-defender split", bad_n))
    return out
