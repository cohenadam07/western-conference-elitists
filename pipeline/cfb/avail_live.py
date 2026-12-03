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
from . import avail

NOTE_SEASONS = [2025, 2026]
RE_INJ_NAME = re.compile(r"#(\d{1,2})\s+([A-Za-z][A-Za-z.'\- ]*?)\s+injured on the play", re.I)


def _interval(k, n, a=0.5, b=0.5):
    """Jeffreys 90% interval for k of n."""
    if n == 0:
        return (np.nan, np.nan)
    return (float(Beta.ppf(0.05, k + a, n - k + b)), float(Beta.ppf(0.95, k + a, n - k + b)))


def notes_raw(seasons=None, quiet=False):
    """The injury notes themselves, read from the play-by-play text alone (no participation table, so the walk in
    avail.participation can use them): season, game, team, pid, jersey, name, whether he was named again in that
    game. ESPN's play text carries them from 2025 (2014-2024: one, in 2023)."""
    rows, unresolved = [], 0
    for y in (seasons if seasons is not None else (NOTE_SEASONS if avail.SEED is None else [avail.LAST])):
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
                        if unresolved <= 12 and not quiet:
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
    if not quiet:
        print("injury notes:", len(N), "| resolved to one man:", int(N.pid.notna().sum()), f"({N.pid.notna().mean():.1%})")
    N = N.dropna(subset=["pid"]).astype({"team": "int64", "pid": "int64"})
    N = N.drop_duplicates(["game_id", "pid"])      # a man noted twice in one game counts once (the first note's word)
    return N.reset_index(drop=True)


def notes_table():
    """One row per injury note: season, game, team, pid, group, whether he was named again in that game, and his
    status in the team's next game."""
    P = pd.read_parquet(avail.wpath("avail_participation"), columns=["season", "team", "game_id", "group", "pid", "status", "date"])
    sched = (pd.read_parquet(WORK / "pg_team_all.parquet", columns=["season", "game_id", "team", "date"])
             .drop_duplicates(["game_id", "team"]).sort_values(["date", "game_id"]))
    sched["next_gid"] = sched.groupby(["season", "team"]).game_id.shift(-1)
    N = notes_raw()
    N = N.merge(sched[["game_id", "team", "next_gid"]], on=["game_id", "team"], how="left")
    st = P.rename(columns={"game_id": "next_gid"})[["next_gid", "team", "pid", "group", "status"]]
    st = st.sort_values("status").drop_duplicates(["next_gid", "team", "pid"])   # absent < played < unknown
    N = N.merge(st, on=["next_gid", "team", "pid"], how="left")
    return N


def notes():
    N = notes_table()
    N.to_parquet(avail.wpath("avail_injury_notes"), index=False)
    if avail.SEED is not None:          # a refresh needs the notes, not a refit of their rates (avail_injury_notes.csv)
        return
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
    P = pd.read_parquet(avail.wpath("avail_participation"), columns=["season", "team", "game_id", "group", "pid", "rank", "status", "date"])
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
    P = pd.read_parquet(avail.wpath("avail_participation"), columns=["season", "team", "game_id", "group", "pid", "rank", "status", "date"])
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
# Adam, Dec 3 2026: identify honestly, naming WCE with a contact address; never a browser's user agent.
UA = "WCE-availability-reader/1.0 (+https://wcehoops.com; bot@wcehoops.com)"


def polite_get(url, kind="default", robots=False, vendor=False, post=None):
    """The only way this module fetches a conference or CFP page (Adam's rules, Dec 2 2026):
      - never secsports.com, in any form
      - only inside the robots Visit-time window, read as UTC (01:00-06:45)
      - the robots crawl delay between hits to one host (5 s; 30 s for the CFP)
      - HTML pages only, never anything under /documents/
      - vendor=True: the conferences' report vendor (avail_config.json vendor_hosts; Adam, Dec 3 2026: the Big 12 and
        ACC reports load from app.hdintelligence.com's API), JSON or its script, under the same window and delay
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
    if robots and u.path != "/robots.txt":
        raise PermissionError("robots=True is for /robots.txt only")
    if vendor and host not in cfg.get("vendor_hosts", []):
        raise PermissionError(f"{host} is not a report vendor Adam approved")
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
    if post is not None and not vendor:
        raise PermissionError("POST is only for the approved report vendor's public endpoints")
    if post is not None and not u.path.endswith("-public") and u.path != "/api/public-load":
        raise PermissionError(f"only the vendor's public endpoints: {u.path}")
    data = None if post is None else json.dumps(post).encode()
    req = urllib.request.Request(url, data=data, headers={"User-Agent": UA, **({"Content-Type": "application/json", "Accept": "application/json"} if data else {})})
    from .cfbd import _CTX                       # certifi on the Mac (python.org builds ship no CA bundle)
    _LAST_HIT[host] = time.time()                # a hit counts from when it is sent, success or not
    with urllib.request.urlopen(req, timeout=30, context=_CTX) as r:
        _LAST_HIT[host] = time.time()
        ctype = r.headers.get("Content-Type", "")
        ok_vendor = vendor and any(k in ctype.lower() for k in ("json", "javascript"))
        if "html" not in ctype.lower() and not (robots and "text/plain" in ctype.lower()) and not ok_vendor:
            raise PermissionError(f"not HTML ({ctype}): {url}")
        body = r.read()
    _archive_page(url + ("" if post is None else "?" + urllib.parse.urlencode(post)), body)
    return body.decode("utf-8", "replace")


REPORTS_RAW = RAW / "avail_reports"


def _archive_page(url, body):
    """Every report page pulled is kept, as fetched, never overwritten (Adam, Dec 2 2026: so the offensive line,
    kickers and punters can be fit once enough reports exist). raw/avail_reports/<host>/<UTC time>__<path>.html.gz
    (a vendor's JSON is kept under the same name pattern; the POST body is folded into the name),
    packed into the month's archive tar on the Mac like the ESPN responses (archive.py)."""
    import gzip
    import datetime as dt
    import urllib.parse
    u = urllib.parse.urlparse(url)
    slug = re.sub(r"[^A-Za-z0-9._-]+", "_", (u.path + ("?" + u.query if u.query else "")).strip("/"))[:150] or "index"
    d = REPORTS_RAW / u.netloc.lower()
    d.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    (d / f"{stamp}__{slug}.html.gz").write_bytes(gzip.compress(body))


def sec_reports():
    """The SEC's availability reports, built behind a switch that stays off (Adam, Dec 2 2026): secsports.com's
    robots rules block our crawlers, so this never fetches anything unless the SEC grants permission and
    avail_config.json's sec_reports_enabled is set true by a person."""
    from .paths import REPO
    cfg = json.loads((REPO / "pipeline" / "cfb" / "avail_config.json").read_text())
    if not cfg.get("sec_reports_enabled"):
        return pd.DataFrame(columns=["team", "player", "status", "source_url", "source_label", "published"])
    raise RuntimeError("SEC reports were switched on, but there is no permission on record: set it back to false")


def _rates(path, key_cols):
    T = pd.read_csv(OUT / path)
    return {tuple(str(r[c]) for c in key_cols): float(r["rate"]) for _, r in T.iterrows()}


def live_probs(P=None):
    """Every man listed for his team's next game, with the chance he is out and where it came from:
      carry-over   he missed the team's last game (k in a row): the fitted rate for his side and k (avail_carry.csv)
      injury note  noted injured in the last game and not named again in it: the fitted rate (avail_injury_notes.csv)
      report       the Big 12's or ACC's availability report for that game (avail_reports.py): the latest stage's
                   status at its calibrated rate (avail_designations.csv, check 7); it replaces both estimates above
      manual       a row of availability_overrides.csv, its URL as the source
    The largest applies when several do (the signals are not independent: a man noted injured who then misses is
    the carry-over case next week)."""
    P = pd.read_parquet(avail.wpath("avail_participation")) if P is None else P
    U = P[P.status == "upcoming"]
    hist = P[(P.status != "upcoming") & (P.season == U.season.max())].sort_values("date")
    carry = _rates("avail_carry.csv", ["side", "games_missed"])
    notes_ = _rates("avail_injury_notes.csv", ["cell", "returned"])
    N = pd.read_parquet(avail.wpath("avail_injury_notes")) if (avail.wpath("avail_injury_notes")).exists() else None
    rows = []
    for (gid, team), u in U.groupby(["game_id", "team"]):
        h = hist[hist.team == team]
        if not len(h):
            continue
        games = list(dict.fromkeys(h.sort_values("date").game_id))
        last = games[-1]
        for pid, x in u.groupby("pid"):
            best = (0.0, None)
            for grp in x.group:
                side = SIDE_OF.get(grp)
                if side is None:
                    continue
                me = h[(h.pid == pid) & (h.group == grp)].set_index("game_id").status
                k = 0
                for g in reversed(games):
                    if me.get(g) == "absent":
                        k += 1
                    else:
                        break
                if k:
                    r = carry.get((side, "4+" if k >= 4 else str(k)), 0.0)
                    if r > best[0]:
                        best = (r, f"missed the last {k} game{'s' if k > 1 else ''}")
            if N is not None:
                n = N[(N.game_id == last) & (N.pid == pid)]
                if len(n) and not bool(n.returned.iloc[0]):
                    grp = x.group.iloc[0]
                    side = {"QB": "offense", "special": "special"}.get(SIDE_OF.get(grp), SIDE_OF.get(grp)) or "offense"
                    r = notes_.get((side, "False"), notes_.get(("False", "all"), 0.0))
                    if r > best[0]:
                        best = (r, "injured in the last game, did not return")
            if best[0] > 0:
                rows.append((gid, team, pid, " ".join(sorted(set(x.group))), best[0], best[1]))
    L = pd.DataFrame(rows, columns=["game_id", "team", "pid", "groups", "p_out", "source"])
    L = _report_live(U, L)
    L = _portal_live(U, L)
    return _manual_live(U, L)


def _report_live(U, L):
    """The conference availability reports for the coming games (Adam, Dec 3 2026): a listed man's latest status (the
    game-day report if out, else the latest midweek) replaces the other estimates, at the rate men with that
    status and stage actually missed, 2025-2026 (avail_designations.csv), net of the same stage's "available" rate:
    p = (rate - base) / (1 - base). Men listed available were classed absent 6-8% of the time (backups who did not
    get in, the Poisson test's false alarms), which the model prices for no one, so "available" is 0 and every
    other status counts only what it adds over a healthy listed man (probable 10.4% -> 4.6%; out 98.0% -> 97.8%). Shown on the page as the status and a source label, never the report.
    No report table, or a stage the calibration lacks: the other signals stand, and this says so."""
    f = WORK / "avail_reports.parquet"
    dfile = OUT / "avail_designations.csv"
    if not f.exists() or not dfile.exists():
        print("reports: no report table or no calibration: the other signals stand")
        return L
    R = pd.read_parquet(f)
    R = R[R.pid.notna() & R.game_id.isin(set(U.game_id))]
    if not len(R):
        return L
    raw = {(r.stage, r.status): float(r.rate) for r in pd.read_csv(dfile).itertuples()}
    des = {}
    for (stg, st_), v in raw.items():
        base = raw.get((stg, "available"), 0.0)
        des[(stg, st_)] = max(0.0, (v - base) / (1.0 - base))
    grp = _groups_of(U)
    L = L.copy()
    n, add = 0, []
    for r in R.itertuples():
        key = (int(r.game_id), int(r.team), int(r.pid))
        if key not in grp:
            continue                                   # not on the depth list for that game: nothing to price
        stage, st = ("gameday", r.gameday) if isinstance(r.gameday, str) and r.gameday else ("midweek", r.midweek)
        if not isinstance(st, str) or not st:
            continue
        st = st.lower()
        if st == "available":
            p_ = 0.0
        elif (stage, st) in des:
            p_ = des[(stage, st)]
        else:
            print(f"reports: {st} ({stage}) has no calibrated rate: left to the other signals for pid {key[2]}")
            continue
        L = L[~((L.game_id == key[0]) & (L.team == key[1]) & (L.pid == key[2]))]
        n += 1
        if p_ > 0:
            add.append((*key, grp[key], p_, f"{st}: {r.source}"))
    print(f"reports: {n} listed men on the coming games' lists, {len(add)} priced out at a calibrated rate")
    if add:
        L = pd.concat([L, pd.DataFrame(add, columns=L.columns)], ignore_index=True)
    return L.reset_index(drop=True)


def _groups_of(U):
    return U.groupby(["game_id", "team", "pid"]).group.apply(lambda g: " ".join(sorted(set(g)))).to_dict()


def _portal_live(U, L):
    """Bowls and playoff games: a man on the team's list who entered the transfer portal before the game misses it
    at the fitted rate (avail_portal.csv: starters 79%, others 75%). The list is $CFB_HOME/portal.json (ESPN id,
    team, date entered), which the Mac derives from CFBD once a day from Dec 1 to the title game
    (pipeline/cfb/portal_daily.py) and the cloud fetches from the cfb-portal branch. A missed day: the last list is
    used, and this says how old it is. No list at all: the rule is idle, and says so."""
    from .portal_daily import age
    g = pd.read_parquet(WORK / "games.parquet", columns=["game_id", "season", "season_type", "date", "home", "away"])
    B = g[g.game_id.isin(U.game_id) & (g.season_type == 3)]
    if not len(B):
        return L
    y = int(B.season.iloc[0])
    d, days = age()
    if d is None or int(d["season"]) != y:
        print(f"portal rule idle: no portal list for {y} (portal.json; the Mac's cfb-portal job writes it)")
        return L
    when = pd.Timestamp(d["pulled"]).tz_convert("America/New_York")
    print(f"portal rule: list of {when:%b %-d %H:%M} ET, {days} day{'s' if days != 1 else ''} old, {len(d['rows'])} men"
          + ("" if days <= 1 else " (a day or more was missed: using the last list)"))
    rates = {(r.entered_portal_before_bowl, r.listed_starter): float(r.rate) for r in pd.read_csv(OUT / "avail_portal.csv").itertuples()}
    gm = {(int(t), int(gid)): gd for gid, h, a, gd in zip(B.game_id, B.home, B.away, B.date) for t in (h, a)}
    grp = _groups_of(U)
    rank = U.groupby(["game_id", "team", "pid"]).apply(
        lambda x: bool((x["rank"] <= x.group.map(lambda g_: {"QB": 1, "RUSH": 1, "QRUSH": 1, "REC": 3, "K": 1, "P": 1, "RET": 2}.get(g_, 2))).any()),
        include_groups=False).to_dict()
    gid_of = {t: gid for (t, gid) in gm}
    add = []
    for pid, t, entered in d["rows"]:
        if t not in gid_of:
            continue
        gid = gid_of[t]
        key = (gid, t, int(pid))
        if key not in grp or pd.Timestamp(entered).date() >= pd.Timestamp(gm[(t, gid)]).tz_convert("America/New_York").date():
            continue
        add.append((*key, grp[key], rates[(True, rank.get(key, False))], f"entered the transfer portal ({pd.Timestamp(entered):%b %-d})"))
    print(f"portal rule: {len(add)} m{'a' if len(add) == 1 else 'e'}n on a bowl or playoff list priced (entered before the game)")
    if not add:
        return L
    A = pd.DataFrame(add, columns=L.columns)
    return pd.concat([L, A]).sort_values("p_out", ascending=False).drop_duplicates(["game_id", "team", "pid"])


def _manual_live(U, L):
    """availability_overrides.csv: a fact a person copied from an official source (its URL on the row). It replaces
    every estimate for that man and game: out is 1, available is 0 (he is back), and a designation (doubtful,
    questionable, probable, game time decision) takes the calibrated report rate once check 7 has run."""
    try:
        M = manual_overrides()
    except FileNotFoundError:
        return L
    if not len(M):
        return L
    y = int(U.season.max())
    M = M[M.season.astype(int) == y]
    des = {}
    if (OUT / "avail_designations.csv").exists():      # a person copies the latest midweek designation; game time decision is game-day
        D = pd.read_csv(OUT / "avail_designations.csv")
        des = {r.status: float(r.rate) for r in D[D.stage == "midweek"].itertuples()}
        des |= {r.status: float(r.rate) for r in D[(D.stage == "gameday") & ~D.status.isin(list(des))].itertuples()}
    grp = _groups_of(U)
    nxt = U.sort_values("date").drop_duplicates("team").set_index("team")
    ro = pd.read_parquet(RAW / "espn_cfb_rosters" / f"cfb_rosters_{y}.parquet", columns=["team_id", "athlete_id", "athlete_display_name"])
    L = L.copy()
    for r in M.itertuples():
        t = int(r.team)
        if t not in nxt.index:
            continue
        gid = int(nxt.loc[t, "game_id"])
        if r.game_date and str(pd.Timestamp(nxt.loc[t, "date"]).date()) != r.game_date:
            continue                                   # written for another game
        if r.pid:
            pid = int(r.pid)
        else:
            ids = [int(a) for tt, a, n in zip(ro.team_id, ro.athlete_id, ro.athlete_display_name) if str(tt) == str(t) and _nm(n) == _nm(r.player)]
            if len(ids) != 1:
                raise ValueError(f"availability_overrides.csv: {r.player} ({t}) matches {len(ids)} men; give the pid")
            pid = ids[0]
        if (gid, t, pid) not in grp:
            continue                                   # not on the list for that game (no measured role: nothing to price)
        if r.status == "out":
            p_ = 1.0
        elif r.status == "available":
            p_ = 0.0
        elif r.status in des:
            p_ = des[r.status]
        else:
            print(f"manual {r.status} for {r.player or pid}: no calibrated rate yet (check 7), left as estimated")
            continue
        L = L[~((L.game_id == gid) & (L.team == t) & (L.pid == pid))]
        if p_ > 0:
            L = pd.concat([L, pd.DataFrame([(gid, t, pid, grp[(gid, t, pid)], p_, f"manual: {r.source_label or r.source_url}")], columns=L.columns)])
    return L.reset_index(drop=True)


def sim_draws(S, L=None, F=None):
    """The simulator's ΔR draws for every game a team has left (playoff.Live S): the next game from today's
    probabilities; each later game with the chances carried forward on the fitted carry-over rates (a man out k in a
    row stays out with the rate for k+1), so season-ending absences persist and short ones fade."""
    from . import avail
    L = live_probs() if L is None else L
    F = avail.live_frame() if F is None else F
    carry = _rates("avail_carry.csv", ["side", "games_missed"])
    left = pd.concat([S.left[["game_id", "home", "date", "season_type"]].rename(columns={"home": "team"}),
                      S.left[["game_id", "away", "date", "season_type"]].rename(columns={"away": "team"})])
    for c, gid in S.known_gid.items():
        r = S.title_rows[S.title_rows.game_id == gid].iloc[0]
        left = pd.concat([left, pd.DataFrame({"game_id": [gid, gid], "team": [r.home, r.away], "date": [r.date, r.date],
                                              "season_type": [r.season_type] * 2})])
    left = left.drop_duplicates(["game_id", "team"]).sort_values("date")
    out = {}
    for team, x in left.groupby("team"):
        u = F[F.team == team]
        if not len(u):
            continue
        u = u[u.game_id == u.game_id.iloc[0]]
        pr = L[(L.team == team)]
        probs = dict(zip(pr.pid, pr.p_out))
        runs = {p: int(m.group(1)) if (m := re.search(r"last (\d+) game", str(src))) else 0 for p, src in zip(pr.pid, pr.source)}
        side = {p: ("QB" if "QB" in g.split() else SIDE_OF.get(g.split()[0])) for p, g in zip(pr.pid, pr.groups)}
        for k, (gid, st) in enumerate(zip(x.game_id, x.season_type)):
            if k:
                probs = {p: q * carry.get((side[p] or "offense", "4+" if runs[p] + k >= 4 else str(runs[p] + k)), 0.0)
                         for p, q in probs.items()}
            draws, _ = avail.scenario_dr(u, probs, bowl=st == 3, seed=[int(team), k, 20261202]) if probs else (np.zeros(1), {})
            out[(gid, int(team))] = draws
    return out


def dry_run(game_ids=None):
    """Check 10: for the next games (or the ones named), who is listed, ΔR per team and both win chances."""
    from scipy.stats import norm
    from . import avail
    L = live_probs()
    F = avail.live_frame()
    g = pd.read_parquet(WORK / "games.parquet")
    up = F[["game_id", "team"]].drop_duplicates()
    if game_ids:
        up = up[up.game_id.isin(game_ids)]
    wk = pd.read_parquet(WORK / "ratings_weekly_fs.parquet")
    wk = wk[wk.season == avail.LAST]
    fin = wk[wk.fw == wk.fw.max()].set_index("team")
    names = {}
    ro = pd.read_parquet(RAW / "espn_cfb_rosters" / f"cfb_rosters_{avail.LAST}.parquet", columns=["athlete_id", "athlete_display_name"])
    for a, n_ in zip(ro.athlete_id, ro.athlete_display_name):
        try:
            names[int(a)] = n_
        except (TypeError, ValueError):
            pass
    out, lines = [], []
    for gid, x in up.groupby("game_id"):
        r = g[g.game_id == gid].iloc[0]
        res = {}
        for team in (r.home, r.away):
            u = F[(F.game_id == gid) & (F.team == team)]
            pr = L[(L.game_id == gid) & (L.team == team)]
            draws, solo = avail.scenario_dr(u, dict(zip(pr.pid, pr.p_out)), bowl=r.season_type == 3) if len(u) else (np.zeros(avail.N_SCEN), {})
            res[team] = (draws, solo, pr)
        site = 0 if r.neutral_site else 1
        Rh, Ra = fin.rating.get(r.home, np.nan), fin.rating.get(r.away, np.nan)
        hfa, sig = float(fin.hfa.iloc[0]), float(fin.sigma.iloc[0])
        base = Rh - Ra + hfa * site
        dh, da = res[r.home][0], res[r.away][0]
        p_fs = norm.cdf(base / sig)
        p_adj = float(np.mean(norm.cdf((base + dh - da) / sig)))
        lines.append(f"{r.away_team} at {r.home_team} ({str(r.date)[:10]}): full strength {p_fs:.3f} home, with absences {p_adj:.3f}"
                     f" | ΔR home {dh.mean():+.2f}, away {da.mean():+.2f}")
        for team, tn in ((r.home, r.home_team), (r.away, r.away_team)):
            _, solo, pr = res[team]
            for q in pr.sort_values("p_out", ascending=False).itertuples():
                lines.append(f"    {tn}: {names.get(int(q.pid), q.pid)} [{q.groups}] P(out) {q.p_out:.2f} ({q.source}); if out {solo.get(q.pid, 0.0):+.2f}")
        out.append(dict(game_id=gid, home=r.home_team, away=r.away_team, p_home_fs=p_fs, p_home_adj=p_adj,
                        dR_home=float(dh.mean()), dR_away=float(da.mean())))
    print("\n".join(lines))
    return pd.DataFrame(out)


def main(argv):
    {"notes": notes, "carry": carry, "portal": portal, "dry": lambda: dry_run()}[argv[0]]()


if __name__ == "__main__":
    main(sys.argv[1:])
