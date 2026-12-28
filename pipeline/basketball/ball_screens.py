"""
ball_screens.py — the NBA's Ball Screen Actions (Inside the Game, powered by AWS; added Dec 17 2026)
for NBA Savant: player bars, the player's "Ball screens" panel, and the team page's block.

What the NBA publishes (nba_extra_endpoints.BallScreensPlayer / BallScreensTeam, 2025-26 on):
every ball screen and dribble handoff, with what the ball handler did (used it, rejected it,
asked for a re-screen, snaked), what the screener did (roll, pop, slip, ghost), what both
defenders did (over, under, switch, blitz on the ball; up to touch, drop, show, contain, switch,
blitz on the screener), and the possessions with those screens and the points scored on them.
The player table is by two-player pair (handler and screener on offense; their two defenders on
defense), one "All" row per pair plus one row per coverage the screener's defender played.

How a player's number is built (the Stat Ledger row "nba.ball_screens" says the same):
  * a player's screens as the ball handler = the sum of BALL_SCREENS over the "All" rows of every
    pair he is the handler in (as the screener: every pair he set the screen in). A double
    screen sits in two pairs, so it counts once for each screener.
  * a share (reject %, roll %, drop % ...) = the action's count / his screens, both summed the
    same way. The NBA's counts partition the screens exactly (used + rejected + other = screens;
    roll + pop + slip + ghost + other = screens; on-ball and screener defense likewise): check_pairs
    holds that. The per-coverage rows are the one near miss: they never hold more screens than the
    pair's All row, and fall short by one or two in 77 of about 25,000 pairs (2025-26 and 2026-27,
    checked Dec 18 2026), so a coverage share leaves at most two screens unlabeled.
  * points per possession = summed PTS / summed POSS over those pairs. A possession with screens
    from two teammates is in two pairs and counts in both (the NBA's pair table can't separate
    them), so this is the pairs' possession-weighted average, not a count of distinct possessions.
  * per 75 = his screens / his on-court possessions x 75 (NBA Savant's possessions, as every other
    per-75 bar).
The team block uses the team table as published (no pair sums).

Nothing here guesses: a pair table that fails check_pairs, or a team whose pair sums don't sit
where they always do against the team table (TEAM_RATIO), stops the whole family for the season
(the stats are withheld with the reason, and the build log says which check failed).

The team table can stop while the pair table goes on: from Dec 18 2026 the NBA served the same team rows
every day (B510). teams_behind sees it from the two tables alone, and then only the team block is withheld
(a stale count is not shown as today's); the players' numbers never read the team table, and are still held
to the same TEAM_RATIO limits, per game (check_teams). The alarm is raised either way.
"""
import os
from collections import defaultdict

FIRST = "2025-26"

# column names, offense and defense
OFF_IDS = ("BALL_HANDLER_PLAYER_ID", "BALL_HANDLER_PLAYER_NAME", "SCREENER_PLAYER_ID", "SCREENER_PLAYER_NAME")
DEF_IDS = ("BALL_HANDLER_DEFENDER_PLAYER_ID", "BALL_HANDLER_DEFENDER_PLAYER_NAME",
           "SCREENER_DEFENDER_PLAYER_ID", "SCREENER_DEFENDER_PLAYER_NAME")
ALL = "All"
COVERAGES = ["Drop", "Switch", "Blitz", "Show", "Contain", "Up to Touch", "Other"]

# the exact partitions of BALL_SCREENS the NBA publishes (check_pairs)
PARTS = {
    "handler": ("SCREENS_USED", "SCREENS_REJECTED", "BH_ACTION_OTHER"),
    "screener": ("SC_ROLL", "SC_POP", "SC_SLIP", "SC_GHOST", "SC_OTHER"),
    "handler_def": ("BH_DEF_OVER", "BH_DEF_UNDER", "BH_DEF_SWITCH", "BH_DEF_BLITZ", "BH_DEF_OTHER"),
    "screener_def": ("SC_DEF_UP_TO_TOUCH", "SC_DEF_DROP", "SC_DEF_SHOW", "SC_DEF_CONTAIN",
                     "SC_DEF_SWITCH", "SC_DEF_BLITZ", "SC_DEF_OTHER"),
}
COUNTS = ("POSS", "PTS", "BALL_SCREENS", "SCREENS_REJECTED", "BH_RESCREEN", "BH_SNAKE",
          "SC_ROLL", "SC_POP", "SC_SLIP", "SC_GHOST",
          "BH_DEF_OVER", "BH_DEF_UNDER", "BH_DEF_SWITCH", "BH_DEF_BLITZ",
          "SC_DEF_UP_TO_TOUCH", "SC_DEF_DROP", "SC_DEF_SHOW", "SC_DEF_CONTAIN", "SC_DEF_SWITCH", "SC_DEF_BLITZ")

# A team's pair sums against its own team row (measured Dec 18 2026, all 30 teams, both sides):
# screens summed over pairs run 1.03 to 1.17 times the team's count (2025-26 1.03-1.08, 2026-27
# 1.06-1.17; double screens and re-screens sit in more than one pair) and possessions 1.13 to 1.50
# times. Outside these bounds the tables disagree about something and nothing is published.
TEAM_RATIO = {"BALL_SCREENS": (1.0, 1.3), "POSS": (1.0, 2.0)}
# While the team table is behind, the pairs' screens PER GAME can't fall this far under the team's either
# (measured 0.970 to 1.086 on every day of Dec 18-23 2026, both sides; a game or two of lag moves it)
LOW_PER_GAME = 0.9
# the most screens a pair's coverage rows have been seen to fall short of its All row (see above)
COV_GAP = 2

# player bars: key -> (role, numerator column or None for per-75 / PPP)
OFF_KEYS = ("bsh75", "bshppp", "bshrej", "bshrs", "bss75", "bssppp", "bssroll", "bsspop", "bssslip", "bssghost")
DEF_KEYS = ("bsdhppp", "bsdhov", "bsdhun", "bsdhsw", "bsdsppp", "bsdsdrop", "bsdssw", "bsdsbl")
KEYS = OFF_KEYS + DEF_KEYS


def _n(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return 0.0
    return f if f == f else 0.0


def records(df):
    """A DataFrame or a list of dicts -> a list of dicts."""
    if df is None:
        return []
    if hasattr(df, "to_dict"):
        return df.to_dict("records")
    return list(df)


def is_all(r):
    return str(r.get("SC_DEF_COVERAGE") or "").strip().lower() == "all"


# ------------------------------------------------------------------ checks (the refresh gate)
def check_pairs(rows, side):
    """Problems in one season-side pair table (a list of strings; empty = fine)."""
    ids = OFF_IDS if side == "offense" else DEF_IDS
    out = []
    if not rows:
        return [f"{side}: no pair rows"]
    allrows = [r for r in rows if is_all(r)]
    if not allrows:
        out.append(f"{side}: no 'All' coverage rows")
    seen = set()
    for r in allrows:
        key = (r.get("TEAM_ID"), r.get(ids[0]), r.get(ids[2]))
        if key in seen:
            out.append(f"{side}: pair {key} listed twice")
        seen.add(key)
        scr = _n(r.get("BALL_SCREENS"))
        if scr < 0 or _n(r.get("POSS")) < 0 or _n(r.get("PTS")) < 0:
            out.append(f"{side}: negative count in pair {key}")
        if _n(r.get("POSS")) > scr:
            out.append(f"{side}: pair {key} has more possessions ({r.get('POSS')}) than screens ({scr:g})")
        for part in PARTS:
            tot = sum(_n(r.get(c)) for c in PARTS[part])
            if abs(tot - scr) > 0.5:
                out.append(f"{side}: pair {key} {part} actions sum to {tot:g}, not its {scr:g} screens")
                break
    # coverage rows: never more screens than the pair's All row, and at most COV_GAP fewer
    cov = defaultdict(float)
    for r in rows:
        if not is_all(r):
            cov[(r.get("TEAM_ID"), r.get(ids[0]), r.get(ids[2]))] += _n(r.get("BALL_SCREENS"))
    for r in allrows:
        key = (r.get("TEAM_ID"), r.get(ids[0]), r.get(ids[2]))
        gap = _n(r.get("BALL_SCREENS")) - cov.get(key, 0.0)
        if key in cov and (gap < -0.5 or gap > COV_GAP + 0.5):
            out.append(f"{side}: pair {key} coverage rows hold {cov[key]:g} screens, its All row {_n(r.get('BALL_SCREENS')):g}")
    return out[:20]


def teams_behind(pair_rows, team_rows):
    """The teams whose own row covers fewer games than one of their pairs has played, which can't be when the
    two tables are in step (0 of 30 teams, both sides, over all of 2025-26). Any one means the NBA stopped
    updating the team table: it is written whole, so all 30 rows are as old."""
    most = defaultdict(float)
    for r in pair_rows:
        if is_all(r):
            most[r.get("TEAM_ID")] = max(most[r.get("TEAM_ID")], _n(r.get("GP")))
    return [str(t.get("TEAM_ABBREVIATION")) for t in team_rows if most[t.get("TEAM_ID")] > _n(t.get("GP"))]


def check_teams(pair_rows, team_rows, side, played=None):
    """Each team's pair sums against its team row (TEAM_RATIO); and the team rows' own partitions.
    played: {team id: games it has played}, given only when the team table is behind. The pairs then cover more
    games than the team row, so the upper limits are held per game; the lower ones still hold on the totals
    (more games can't hold fewer screens), with LOW_PER_GAME beside them. No games for a team: it fails."""
    out = []
    if len(team_rows) != 30:
        out.append(f"{side}: {len(team_rows)} team rows, not 30")
    sums = defaultdict(lambda: defaultdict(float))
    for r in pair_rows:
        if is_all(r):
            for c in TEAM_RATIO:
                sums[r.get("TEAM_ID")][c] += _n(r.get(c))
    for t in team_rows:
        tid, scr = t.get("TEAM_ID"), _n(t.get("BALL_SCREENS"))
        for part in PARTS:
            tot = sum(_n(t.get(c)) for c in PARTS[part])
            if abs(tot - scr) > 0.5:
                out.append(f"{side}: team {t.get('TEAM_ABBREVIATION')} {part} actions sum to {tot:g}, not its {scr:g} screens")
        if tid not in sums:
            out.append(f"{side}: team {t.get('TEAM_ABBREVIATION')} has no pairs")
            continue
        for c, (lo, hi) in TEAM_RATIO.items():
            base = _n(t.get(c))
            r_ = sums[tid][c] / base if base else None
            if played is not None and r_ is not None:
                gp, n = _n(t.get("GP")), _n(played.get(tid))
                if not gp or n < gp:
                    out.append(f"{side}: team {t.get('TEAM_ABBREVIATION')} has {n:g} games played, its team row {gp:g}")
                    continue
                pg = r_ * gp / n
                if r_ < lo or not (LOW_PER_GAME <= pg <= hi):
                    out.append(f"{side}: team {t.get('TEAM_ABBREVIATION')} pairs sum to {sums[tid][c]:g} {c}, {r_:.3f} x its "
                               f"team row and {pg:.3f} x per game; expected {lo} or more, and {LOW_PER_GAME} to {hi} per game")
                continue
            if r_ is None or not (lo <= r_ <= hi):
                out.append(f"{side}: team {t.get('TEAM_ABBREVIATION')} pairs sum to {sums[tid][c]:g} {c}, "
                           f"{'n/a' if r_ is None else f'{r_:.3f}'} x its team row ({base:g}); expected {lo} to {hi}")
    return out


def check_season(off_pairs, def_pairs, off_teams, def_teams, played=None):
    return (check_pairs(off_pairs, "offense") + check_pairs(def_pairs, "defense")
            + check_teams(off_pairs, off_teams, "offense", played) + check_teams(def_pairs, def_teams, "defense", played))


def alarm(msg, log=print):
    """A failed check: an ::error:: in the log and a line in $SAVANT_ALARMS, which turns the cloud run
    (and its Control Room light) red after the publish (basketball-savant-cloud.yml, step "Alarms";
    the same file cloud_refresh.alarm writes)."""
    log(f"::error::{msg}")
    path = os.environ.get("SAVANT_ALARMS")
    if path:
        with open(path, "a") as fh:
            fh.write(msg + "\n")


def warn(msg, log=print):
    """Something a source has wrong that costs no check and no published number (the NBA's stale team table):
    a line in $SAVANT_WARNINGS, which turns the Control Room light amber and leaves the run green, so the runs
    that wait on it (NBA GM Savant's) still start. With no such file set, it is an alarm: never silent."""
    path = os.environ.get("SAVANT_WARNINGS")
    if not path:
        return alarm(msg, log)
    log(f"::warning::{msg}")
    with open(path, "a") as fh:
        fh.write(msg + "\n")


# what a failed season says on the page (ext_files.season_doc's why), {season: {key: reason}}
WHY = {}
# what the team page says where the block would be, {season: text}, while the NBA's team table is behind
TEAM_WHY = {}
_GATED = {}


def why_text(season):
    return (f"The NBA's {season} ball-screen tables failed one of WCE's consistency checks, so these stats "
            "are left blank until they pass (the Control Room shows which check).")


def gate(bs, season, log=print, games=None):
    """The refresh gate both writers use (ext_engine's player bars and panel, teams_engine's block):
    the season's tables if every check passes, else None, with the alarm raised once and WHY[season]
    set so the season file says why the stats are blank. bs: ext_fetch.ball_screens(season).
    games: a function giving {team id: games played}, asked only when the team table is behind its pairs
    (teams_behind): then the season comes back without its team rows, and a warning says so (warn). A failed
    check is always an alarm."""
    if not bs:
        return None
    if season in _GATED and _GATED[season][0] is bs:
        return _GATED[season][1]
    TEAM_WHY.pop(season, None)
    behind = sorted(set(teams_behind(bs["off"], bs["toff"]) + teams_behind(bs["def"], bs["tdef"])))
    problems = check_season(bs["off"], bs["def"], bs["toff"], bs["tdef"], (games() if games else {}) if behind else None)
    if problems:
        alarm(f"ball screens {season}: {len(problems)} check(s) failed, none published: " + "; ".join(problems[:3]), log)
        WHY[season] = {k: why_text(season) for k in KEYS}
        out = None
    else:
        WHY.pop(season, None)
        out = bs
        if behind:
            warn(f"ball screens {season}: the NBA's team table is behind its own player table for {len(behind)} team(s) "
                 f"({', '.join(behind[:5])}); team numbers withheld, player numbers published", log)
            TEAM_WHY[season] = f"not shown: the NBA's {season} team table is behind its player table"
            out = dict(bs, toff=[], tdef=[])
    _GATED[season] = (bs, out)
    return out


# ------------------------------------------------------------------ players
def role_sums(pair_rows, side):
    """{pid: {role: {col: summed count}}} over the 'All' rows. Offense roles h (ball handler) and
    s (screener); defense roles dh (the handler's defender) and ds (the screener's defender)."""
    ids = OFF_IDS if side == "offense" else DEF_IDS
    roles = ("h", "s") if side == "offense" else ("dh", "ds")
    out = defaultdict(lambda: defaultdict(lambda: defaultdict(float)))
    for r in pair_rows:
        if not is_all(r):
            continue
        for role, col in ((roles[0], ids[0]), (roles[1], ids[2])):
            pid = r.get(col)
            if pid in (None, "") or _n(pid) <= 0:
                continue
            acc = out[int(_n(pid))][role]
            for c in COUNTS:
                acc[c] += _n(r.get(c))
    return out


def _share(a, col):
    s = a.get("BALL_SCREENS") or 0.0
    return (100.0 * a.get(col, 0.0) / s, s) if s else (None, 0)


def _ppp(a):
    p = a.get("POSS") or 0.0
    return (a.get("PTS", 0.0) / p, p) if p else (None, 0)


def player_values(off_pairs, def_pairs, season_poss):
    """{pid: {key: (value, sample)}} for the bars in ext_config (OFF_KEYS, DEF_KEYS). season_poss:
    {pid: his on-court possessions} (NBA Savant's own, for the per-75 bars)."""
    off, dfn = role_sums(off_pairs, "offense"), role_sums(def_pairs, "defense")
    out = defaultdict(dict)
    for pid, roles in off.items():
        poss = season_poss.get(pid)
        h, s = roles.get("h"), roles.get("s")
        if h and h.get("BALL_SCREENS"):
            if poss:
                out[pid]["bsh75"] = (h["BALL_SCREENS"] / poss * 75, poss)
            out[pid]["bshppp"] = _ppp(h)
            out[pid]["bshrej"] = _share(h, "SCREENS_REJECTED")
            out[pid]["bshrs"] = _share(h, "BH_RESCREEN")
        if s and s.get("BALL_SCREENS"):
            if poss:
                out[pid]["bss75"] = (s["BALL_SCREENS"] / poss * 75, poss)
            out[pid]["bssppp"] = _ppp(s)
            for key, col in (("bssroll", "SC_ROLL"), ("bsspop", "SC_POP"), ("bssslip", "SC_SLIP"), ("bssghost", "SC_GHOST")):
                out[pid][key] = _share(s, col)
    for pid, roles in dfn.items():
        dh, ds = roles.get("dh"), roles.get("ds")
        if dh and dh.get("BALL_SCREENS"):
            out[pid]["bsdhppp"] = _ppp(dh)
            for key, col in (("bsdhov", "BH_DEF_OVER"), ("bsdhun", "BH_DEF_UNDER"), ("bsdhsw", "BH_DEF_SWITCH")):
                out[pid][key] = _share(dh, col)
        if ds and ds.get("BALL_SCREENS"):
            out[pid]["bsdsppp"] = _ppp(ds)
            for key, col in (("bsdsdrop", "SC_DEF_DROP"), ("bsdssw", "SC_DEF_SWITCH"), ("bsdsbl", "SC_DEF_BLITZ")):
                out[pid][key] = _share(ds, col)
    return {pid: {k: v for k, v in d.items() if v[0] is not None} for pid, d in out.items()}


# the panel: his partners and the coverages he saw
TOP = 6          # partners listed per role
MIN_PAIR = 10    # a pair under this many screens is left out of the panel (it is still in the bars)


def _pair_line(r, partner_id, partner_name):
    scr = _n(r.get("BALL_SCREENS"))
    poss = _n(r.get("POSS"))
    pct = lambda c: round(100.0 * _n(r.get(c)) / scr, 1) if scr else None
    return [int(_n(partner_id)), str(partner_name or ""), int(scr), int(poss),
            round(_n(r.get("PTS")) / poss, 2) if poss else None,
            pct("SCREENS_REJECTED"), pct("SC_ROLL"), pct("SC_POP"), pct("SC_SLIP"), pct("SC_GHOST")]


def panels(off_pairs):
    """{pid: panel} for the card's "Ball screens" panel:
      h  [partner id, name, screens, poss, PPP, reject %, roll %, pop %, slip %, ghost %] for the
         screeners he used most (he is the ball handler), at most TOP, each MIN_PAIR+ screens
      s  the same for the ball handlers he screened for most (he is the screener)
      cov {coverage: [screens, share of his screens as handler %, PPP]} for the coverages defenses
         played on his screens as the handler (summed over his pairs; PPP as the bars)
      n  [screens as handler, screens as screener] (all pairs, the bars' samples)"""
    by = defaultdict(lambda: {"h": [], "s": [], "cov": defaultdict(lambda: [0.0, 0.0, 0.0])})
    for r in off_pairs:
        bh, sc = r.get(OFF_IDS[0]), r.get(OFF_IDS[2])
        if is_all(r):
            if bh:
                by[int(_n(bh))]["h"].append(_pair_line(r, sc, r.get(OFF_IDS[3])))
            if sc:
                by[int(_n(sc))]["s"].append(_pair_line(r, bh, r.get(OFF_IDS[1])))
        elif bh:
            c = by[int(_n(bh))]["cov"][str(r.get("SC_DEF_COVERAGE"))]
            c[0] += _n(r.get("BALL_SCREENS")); c[1] += _n(r.get("POSS")); c[2] += _n(r.get("PTS"))
    out = {}
    for pid, d in by.items():
        nh, ns = sum(x[2] for x in d["h"]), sum(x[2] for x in d["s"])
        h = sorted([x for x in d["h"] if x[2] >= MIN_PAIR], key=lambda x: -x[2])[:TOP]
        s = sorted([x for x in d["s"] if x[2] >= MIN_PAIR], key=lambda x: -x[2])[:TOP]
        cov = {}
        tot = sum(v[0] for v in d["cov"].values())
        for k, (scr, poss, pts) in d["cov"].items():
            if scr:
                cov[k] = [int(scr), round(100.0 * scr / tot, 1), round(pts / poss, 2) if poss else None]
        if h or s:
            out[pid] = {"h": h, "s": s, "cov": cov, "n": [int(nh), int(ns)]}
    return out


# ------------------------------------------------------------------ teams
def team_block(off_row, def_row):
    """One team's block for savant-teams.json (t.bs). Shares in percent, PPP in points:
      o: per100 (screens per 100 possessions), ppp, rej, rs (re-screen), roll, pop, slip, ghost, n (screens)
      d: per100, ppp (allowed), over, under, swb (switch on the ball), blitz, touch (up to touch), drop,
         show, contain, sws (switch by the screener's defender), n"""
    def sh(r, c):
        s = _n(r.get("BALL_SCREENS"))
        return round(100.0 * _n(r.get(c)) / s, 1) if s else None

    def base(r):
        tp, p = _n(r.get("TEAM_POSS")), _n(r.get("POSS"))
        return dict(per100=round(100.0 * _n(r.get("BALL_SCREENS")) / tp, 1) if tp else None,
                    ppp=round(_n(r.get("PTS")) / p, 3) if p else None, n=int(_n(r.get("BALL_SCREENS"))))
    out = {}
    if off_row:
        o = base(off_row)
        o.update(rej=sh(off_row, "SCREENS_REJECTED"), rs=sh(off_row, "BH_RESCREEN"), roll=sh(off_row, "SC_ROLL"),
                 pop=sh(off_row, "SC_POP"), slip=sh(off_row, "SC_SLIP"), ghost=sh(off_row, "SC_GHOST"))
        out["o"] = o
    if def_row:
        d = base(def_row)
        d.update(over=sh(def_row, "BH_DEF_OVER"), under=sh(def_row, "BH_DEF_UNDER"), swb=sh(def_row, "BH_DEF_SWITCH"),
                 blitz=sh(def_row, "SC_DEF_BLITZ"), touch=sh(def_row, "SC_DEF_UP_TO_TOUCH"), drop=sh(def_row, "SC_DEF_DROP"),
                 show=sh(def_row, "SC_DEF_SHOW"), contain=sh(def_row, "SC_DEF_CONTAIN"), sws=sh(def_row, "SC_DEF_SWITCH"))
        out["d"] = d
    return out or None


def team_blocks(off_teams, def_teams):
    """{team_id: block} for every team in the two team tables."""
    o = {int(_n(r.get("TEAM_ID"))): r for r in off_teams}
    d = {int(_n(r.get("TEAM_ID"))): r for r in def_teams}
    return {tid: team_block(o.get(tid), d.get(tid)) for tid in set(o) | set(d)}
