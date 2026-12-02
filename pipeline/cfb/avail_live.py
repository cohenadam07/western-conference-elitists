"""CFB 1.4.0: who is out before kickoff (BUILD-1.2-AVAILABILITY.md section 3), the signals that need no report.

    python -m pipeline.cfb.avail_live notes        # in-game injury notes -> P(misses the next game), fit by group
    python -m pipeline.cfb.avail_live carry        # carry-over: missed the last game -> P(misses this one)

In-game injury notes (Adam, Dec 2 2026, for every conference): from 2025 week 9 ESPN's charted play text ends
"#52 W.Echoles injured on the play". A man noted injured who is not named again in that game may miss the next one.
How often he does is fit from history, by position group and by whether he came back in the same game.

The outcome is measured only for men whose presence we can see (avail.participation's groups: passers, rushers,
receivers, specialists, and defenders from 2024): "absent" or "played" in the team's next game. A lineman cannot
be measured this way and gets the pooled rate, flagged.
"""
import re
import sys
import json
import numpy as np
import pandas as pd
from scipy.stats import beta as Beta
from .paths import RAW, WORK, OUT
from .charting import Roster, _last

NOTE_SEASONS = [2025, 2026]
RE_INJ_NAME = re.compile(r"#(\d{1,2})\s+([A-Za-z][A-Za-z.'\- ]*?)\s+injured on the play", re.I)


def _interval(k, n, a=0.5, b=0.5):
    """Jeffreys 90% interval for k of n."""
    if n == 0:
        return (np.nan, np.nan)
    return (float(Beta.ppf(0.05, k + a, n - k + b)), float(Beta.ppf(0.95, k + a, n - k + b)))


def notes_table():
    """One row per injury note: season, game, team, pid, group, whether he was named again in that game, and his
    status in the team's next game."""
    P = pd.read_parquet(WORK / "avail_participation.parquet", columns=["season", "team", "game_id", "group", "pid", "status", "date"])
    sched = (pd.read_parquet(WORK / "pg_team_all.parquet", columns=["season", "game_id", "team", "date"])
             .drop_duplicates(["game_id", "team"]).sort_values(["date", "game_id"]))
    sched["next_gid"] = sched.groupby(["season", "team"]).game_id.shift(-1)
    rows, unresolved = [], 0
    for y in NOTE_SEASONS:
        p = pd.read_parquet(WORK / f"plays_{y}.parquet", columns=["game_id", "play_id", "off", "deff"])
        x = pd.read_parquet(WORK / f"xtra_{y}.parquet", columns=["play_id", "text"])
        d = p.merge(x, on="play_id", how="left").dropna(subset=["off", "deff"])
        d["text"] = d.text.fillna("")
        d = d.sort_values(["game_id", "play_id"])
        ro = Roster(y)
        for gid, g in d.groupby("game_id", sort=False):
            texts = g.text.tolist()
            for i, t in enumerate(texts):
                for j, name in RE_INJ_NAME.findall(t):
                    j = int(j)
                    name = name.strip().rstrip(".")
                    ln = _last(name)
                    # the surname must match (the roster resolver's jersey-only fallback matches both teams); a match
                    # on jersey AND surname outranks a surname-only match on the other team
                    found = {}
                    for team in (int(g.off.iloc[i]), int(g.deff.iloc[i])):
                        rws = ro.by.get(team, [])
                        for lvl, m in ((2, {r[2] for r in rws if r[0] == j and r[1] == ln and ln}),
                                       (1, {r[2] for r in rws if r[1] == ln and ln})):
                            if len(m) > 1:
                                m = {v for v in m if v in ro.boxed}
                            if len(m) == 1:
                                found[team] = (lvl, int(next(iter(m))))
                                break
                    top = max((v[0] for v in found.values()), default=0)
                    cands = {t: v[1] for t, v in found.items() if v[0] == top}
                    if len(cands) != 1:
                        unresolved += 1
                        if unresolved <= 12:
                            print("  unresolved:", y, gid, f"#{j} {name}", "matches on", len(cands), "teams")
                        rows.append((y, gid, None, None, j, name, None))
                        continue
                    team, pid = next(iter(cands.items()))
                    tag = f"#{j} {name}"
                    later = " ".join(texts[i + 1:])
                    # named again: as a ball carrier, target, passer or tackler, but not in another injury note
                    back = bool(re.search(re.escape(tag) + r"(?!\s+injured)", later))
                    rows.append((y, gid, team, pid, j, name, back))
    N = pd.DataFrame(rows, columns=["season", "game_id", "team", "pid", "jersey", "name", "returned"])
    print("injury notes:", len(N), "| resolved to one man:", int(N.pid.notna().sum()), f"({N.pid.notna().mean():.1%})")
    N = N.dropna(subset=["pid"]).astype({"team": "int64", "pid": "int64"})
    N = N.drop_duplicates(["game_id", "pid"])      # a man noted twice in one game counts once (returned if either says so)
    N = N.merge(sched[["game_id", "team", "next_gid"]], on=["game_id", "team"], how="left")
    st = P.rename(columns={"game_id": "next_gid"})[["next_gid", "team", "pid", "group", "status"]]
    st = st.sort_values("status").drop_duplicates(["next_gid", "team", "pid"])   # absent < played < unknown
    N = N.merge(st, on=["next_gid", "team", "pid"], how="left")
    return N


def notes():
    N = notes_table()
    N.to_parquet(WORK / "avail_injury_notes.parquet", index=False)
    M = N[N.status.isin(["absent", "played"])].copy()
    M["missed"] = (M.status == "absent").astype(int)
    M["wg"] = M.group.map(lambda g: {"QRUSH": "QB"}.get(g, g))
    side = M.wg.map(lambda g: "defense" if g in ("EDGE", "IDL", "LB", "CB", "S") else "special" if g in ("K", "P", "RET") else "offense")
    M["side"] = side
    out = []
    for keys, x in [(("ALL", "all"), M)] + [((r, "all"), x) for r, x in M.groupby("returned")] + \
            [((s, r), x) for (s, r), x in M.groupby(["side", "returned"])]:
        k, n = int(x.missed.sum()), len(x)
        lo, hi = _interval(k, n)
        out.append(dict(cell=str(keys[0]), returned=str(keys[1]), notes=n, missed_next=k, rate=k / n if n else np.nan, lo90=lo, hi90=hi))
    T = pd.DataFrame(out)
    no_next = int(N.next_gid.isna().sum())
    unmeasured = int((~N.status.isin(["absent", "played"])).sum())
    T.to_csv(OUT / "avail_injury_notes.csv", index=False)
    print(f"next game not yet played or season over: {no_next}; outcome not measurable (linemen, unknown): {unmeasured}")
    print(T.round(3).to_string(index=False))


SIDE_OF = {"QB": "QB", "QRUSH": None, "RUSH": "offense", "REC": "offense", "K": "special", "P": "special", "RET": "special",
           "EDGE": "defense", "IDL": "defense", "LB": "defense", "CB": "defense", "S": "defense"}


def carry_table():
    """Every time a listed man was absent and his team played again: did he miss that next game too? With how many
    games in a row he had missed (1, 2, 3, 4+). Only games whose outcome we can see (absent or played).
    QB runs (QRUSH) repeat the QB rows and are left out."""
    P = pd.read_parquet(WORK / "avail_participation.parquet", columns=["season", "team", "game_id", "group", "pid", "rank", "status", "date"])
    P = P[P.group != "QRUSH"].sort_values(["season", "team", "group", "pid", "date"])
    sched = (pd.read_parquet(WORK / "pg_team_all.parquet", columns=["season", "game_id", "team", "date"])
             .drop_duplicates(["game_id", "team"]).sort_values(["date", "game_id"]))
    sched["next_gid"] = sched.groupby(["season", "team"]).game_id.shift(-1)
    P = P.merge(sched[["game_id", "team", "next_gid"]], on=["game_id", "team"], how="left")
    rows = []
    for (y, team, grp, pid), x in P.groupby(["season", "team", "group", "pid"], sort=False):
        st = dict(zip(x.game_id, x.status))
        run = 0
        for g, s_, ng, rk in zip(x.game_id, x.status, x.next_gid, x["rank"]):
            run = run + 1 if s_ == "absent" else 0
            if s_ == "absent" and ng == ng:
                nxt = st.get(ng)
                if nxt in ("absent", "played"):
                    rows.append((y, team, grp, pid, int(rk), run, nxt == "absent"))
    return pd.DataFrame(rows, columns=["season", "team", "group", "pid", "rank", "run", "missed_next"])


def carry():
    C = carry_table()
    C["side"] = C.group.map(SIDE_OF)
    C["runc"] = C.run.clip(upper=4)
    out = []
    for (side, r), x in C.groupby(["side", "runc"]):
        k, n = int(x.missed_next.sum()), len(x)
        lo, hi = _interval(k, n)
        out.append(dict(side=side, games_missed=f"{r}+" if r == 4 else str(r), cases=n, missed_next=k, rate=k / n, lo90=lo, hi90=hi))
    T = pd.DataFrame(out)
    T.to_csv(OUT / "avail_carry.csv", index=False)
    print(T.round(3).to_string(index=False))


def _nm(s):
    s = re.sub(r"\b(jr|sr|ii|iii|iv|v)\.?$", "", str(s).strip().lower()).strip()
    return re.sub(r"[^a-z]", "", s)


def portal_table():
    """Bowl and playoff games 2021-2025: every listed man whose name is in the CFBD transfer portal (the next
    season's file, cached; no new calls) with an entry date before the game, and whether he played it."""
    P = pd.read_parquet(WORK / "avail_participation.parquet", columns=["season", "team", "game_id", "group", "pid", "rank", "status", "date"])
    g = pd.read_parquet(WORK / "games.parquet", columns=["game_id", "season", "season_type", "date", "home", "away", "home_team", "away_team"])
    bowls = g[(g.season_type == 3) & g.season.between(2021, 2025)]
    names = {}
    for y in range(2021, 2026):
        r = pd.read_parquet(RAW / "espn_cfb_rosters" / f"cfb_rosters_{y}.parquet", columns=["team_id", "athlete_id", "athlete_display_name"])
        for t, a, n in zip(r.team_id, r.athlete_id, r.athlete_display_name):
            try:
                names[(y, int(t), int(a))] = _nm(n)
            except (TypeError, ValueError):
                pass
    tname = dict(zip(g.home, g.home_team)) | dict(zip(g.away, g.away_team))
    rows, miss = [], 0
    for y in range(2021, 2026):
        pj = json.loads((RAW / "cfbd" / f"player_portal__year-{y + 1}.json").read_text())
        B = bowls[bowls.season == y]
        teams = set(B.home) | set(B.away)
        idx = {}
        for t in teams:
            for (yy, tt, a), n in names.items():
                if yy == y and tt == t:
                    idx.setdefault((t, n), []).append(a)
        for e in pj:
            org = e.get("origin") or ""
            cand = [t for t in teams if str(tname.get(t, "")).startswith(org + " ")]
            if len(cand) > 1:          # "Miami" also opens "Miami (OH)": the longest location that fits wins
                cand = [t for t in cand if not str(tname[t])[len(org) + 1:].startswith("(")]
            if len(cand) != 1:
                continue
            t = cand[0]
            ids = idx.get((t, _nm(f"{e['firstName']} {e['lastName']}")), [])
            if len(ids) != 1:
                miss += 1
                continue
            gm = B[(B.home == t) | (B.away == t)]
            for gid, gd in zip(gm.game_id, gm.date):
                when = pd.Timestamp(e["transferDate"]) if e.get("transferDate") else None
                rows.append((y, gid, t, ids[0], when is not None and when < gd, e.get("position")))
    T = pd.DataFrame(rows, columns=["season", "game_id", "team", "pid", "entered_before", "pos"])
    print("portal entries from bowl teams matched to a man:", len(T), "| unmatched names on those teams:", miss)
    st = P[["game_id", "team", "pid", "group", "rank", "status"]].sort_values("status").drop_duplicates(["game_id", "team", "pid"])
    return T.merge(st, on=["game_id", "team", "pid"], how="inner")


def portal():
    T = portal_table()
    M = T[T.status.isin(["absent", "played"])].copy()
    M["missed"] = (M.status == "absent").astype(int)
    M["starter"] = M["rank"] <= M.group.map(lambda g: {"QB": 1, "RUSH": 1, "QRUSH": 1, "REC": 3, "K": 1, "P": 1, "RET": 2}.get(g, 2))
    M = M[M.group != "QRUSH"]
    out = []
    for (eb, stt), x in M.groupby(["entered_before", "starter"]):
        k, n = int(x.missed.sum()), len(x)
        lo, hi = _interval(k, n)
        out.append(dict(entered_portal_before_bowl=eb, listed_starter=stt, men=n, missed_bowl=k, rate=k / n, lo90=lo, hi90=hi))
    T2 = pd.DataFrame(out)
    T2.to_csv(OUT / "avail_portal.csv", index=False)
    print(T2.round(3).to_string(index=False))


STATUSES = {"out", "doubtful", "questionable", "probable", "available", "game time decision"}


def manual_overrides():
    """pipeline/cfb/manual/availability_overrides.csv: documented facts no feed carries (bowl opt-outs, draft
    declarations, suspensions) and statuses a person copied from an official report. Every row must carry the
    source URL; the page labels these "manual". The file never holds weights or adjustments: a row with an
    unknown status or no source is refused, loudly."""
    from .paths import REPO
    f = REPO / "pipeline" / "cfb" / "manual" / "availability_overrides.csv"
    M = pd.read_csv(f, dtype=str).fillna("")
    bad = M[(M.source_url.str.strip() == "") | ~M.source_url.str.startswith("http") | ~M.status.str.lower().isin(STATUSES)]
    if len(bad):
        raise ValueError(f"availability_overrides.csv: {len(bad)} row(s) without a source URL or with an unknown status:\n{bad}")
    M["status"] = M.status.str.lower()
    M["label"] = "manual"
    return M


_LAST_HIT = {}


def polite_get(url, kind="default"):
    """The only way this module fetches a conference or CFP page (Adam's rules, Dec 2 2026):
      - never secsports.com, in any form
      - only inside the robots Visit-time window, read as UTC (01:00-06:45)
      - the robots crawl delay between hits to one host (5 s; 30 s for the CFP)
      - HTML pages only, never anything under /documents/
    Returns the page text, or raises."""
    import time
    import datetime as dt
    import urllib.parse
    import urllib.request
    from .paths import REPO
    cfg = json.loads((REPO / "pipeline" / "cfb" / "avail_config.json").read_text())
    u = urllib.parse.urlparse(url)
    host = u.netloc.lower()
    if "secsports.com" in host:
        raise PermissionError("secsports.com is never fetched")
    if "/documents/" in u.path.lower() or u.path.lower().endswith((".pdf", ".doc", ".docx", ".xls", ".xlsx")):
        raise PermissionError(f"not an HTML page: {url}")
    lo, hi = cfg["visit_window_utc"]
    now = dt.datetime.now(dt.timezone.utc).strftime("%H:%M")
    if not (lo <= now <= hi):
        raise PermissionError(f"outside the Visit-time window {lo}-{hi} UTC (now {now})")
    delay = cfg["crawl_delay_s"].get(kind, cfg["crawl_delay_s"]["default"])
    wait = _LAST_HIT.get(host, 0) + delay - time.time()
    if wait > 0:
        time.sleep(wait)
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; availability-report-reader/1.0)"})
    with urllib.request.urlopen(req, timeout=30) as r:
        _LAST_HIT[host] = time.time()
        ctype = r.headers.get("Content-Type", "")
        if "html" not in ctype.lower():
            raise PermissionError(f"not HTML ({ctype}): {url}")
        return r.read().decode("utf-8", "replace")


def sec_reports():
    """The SEC's availability reports, built behind a switch that stays off (Adam, Dec 2 2026): secsports.com's
    robots rules block our crawlers, so this never fetches anything unless the SEC grants permission and
    avail_config.json's sec_reports_enabled is set true by a person."""
    from .paths import REPO
    cfg = json.loads((REPO / "pipeline" / "cfb" / "avail_config.json").read_text())
    if not cfg.get("sec_reports_enabled"):
        return pd.DataFrame(columns=["team", "player", "status", "source_url", "source_label", "published"])
    raise RuntimeError("SEC reports were switched on, but there is no permission on record: set it back to false")


def main(argv):
    {"notes": notes, "carry": carry, "portal": portal}[argv[0]]()


if __name__ == "__main__":
    main(sys.argv[1:])
