"""
defender_check.py: the closest-defender split and Self-creation agree (B140's refresh gate, Dec 2026).

Two code paths read the NBA's closest-defender bands. savant_engine.selfcr_values makes Self-creation
(every window) and ext_engine.rebase_defender makes the shot splits' closest-defender part (season
window). Since B140 both divide by the shots that have a defender distance, because the NBA's tracking
gives some shots none (about 1 in 100 in 2024-25 and 2025-26, 2.8% in 2026-27, almost none before).
Checked on the files a run just wrote:

  1. a panel's closest-defender shares sum to 100 (each is rounded to 0.1, so within 0.25);
  2. "defn" = [banded, all] is there exactly when the dribble split (which covers every shot) has more
     shots than the bands, and then it is those two totals; when the bands hold newer games than the dribble
     split (B588, split_days.newer_defender) it is nobody's;
  3. a player with a tight attempt in the panel has a season Self-creation, and it is
     100 x (0-2 ft + 2-4 ft) / (the bands' total) from the panel (a band he has no row in counts 0),
     equal to the published value but for float noise, with the panel's tight attempts as its count.

On the files published Dec 19 (before B140), 1 fails for 327 of the 487 players with the split
(Gilgeous-Alexander's summed to 91.0), 2 for 330 and 3 for 371; with B140's code, for none. A night when the
open and wide bands do not load makes Self-creation fall back to the NBA's own frequencies, and 3
says so.

    check(savant_doc, panels_doc, season) -> [message, ...]

cloud_refresh.defender_gate turns each message into an alarm. Published either way.
"""
import split_days as SD

VT, TT = "0-2 Feet - Very Tight", "2-4 Feet - Tight"
SUM_TOL = 0.25
SELFCR_TOL = 0.05     # both sides round the same division to 0.1; rebuilt, they agree on all 479 (Dec 19)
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
    apart = SD.newer_defender((pan or {}).get("ss") for pan in ((panels_doc or {}).get("players") or {}).values())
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
        every = sum(x[2] or 0 for x in ss["drib"].values()) if ss.get("drib") else None
        want_defn = [banded, every] if every and every > banded and not apart else None
        if ss.get("defn") != want_defn:
            bad_defn.append(f"{name} {ss.get('defn')} where the bands hold {banded} of {every}")
        p = players.get(str(pid))
        if not p or not banded:
            continue
        tight = sum((d.get(b) or [0, 0, 0])[2] or 0 for b in (VT, TT))
        if tight <= 0:
            continue
        s = ((p.get("m") or {}).get("selfcr") or {}).get("season") or {}
        if s.get("v") is None:
            bad_selfcr.append(f"{name} has none where the panel's {tight} of {banded} is {round(100 * tight / banded, 1)}")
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
