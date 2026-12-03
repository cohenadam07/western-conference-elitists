"""Conference availability reports (CFB 1.4.0): Big 12 and ACC (the Big Ten's were not found). Never the SEC
(avail_live.sec_reports).

    python -m pipeline.cfb.avail_reports robots     # each host's robots.txt: may our reader fetch the pages, and when
    python -m pipeline.cfb.avail_reports probe      # the landing pages, kept; prints the report links they carry
    python -m pipeline.cfb.avail_reports nightly    # the Mac job: guard, the two current reports, the table rebuilt
    python -m pipeline.cfb.avail_reports guard      # robots and terms against the baseline (guard-baseline records it)
    python -m pipeline.cfb.avail_reports off "why"  # switch the source off; delete $CFB_HOME/avail_reports_off.json to undo
    python -m pipeline.cfb.avail_reports build      # WORK/avail_reports.parquet from our own archive (no fetch)
    python -m pipeline.cfb.avail_reports calibrate  # check 7: designations -> how often men missed (and `check`, held out)
    python -m pipeline.cfb.avail_reports fix-tests  # Adam's three tests of the Dec 3 depth fix, before and after

Every fetch goes through avail_live.polite_get (Adam's rules, Dec 2 2026: 01:00-06:45 UTC only, 5 s between hits to
a host, 30 s for the CFP, HTML only, never /documents/, never secsports.com) and every page fetched is archived.
"""
import re
import sys
import json
import urllib.parse
import urllib.robotparser
import numpy as np
import pandas as pd
from .avail_live import polite_get, REPORTS_RAW
from .paths import REPO

from .avail_live import UA
AGENTS = [UA, "*", "ClaudeBot", "Claude-User", "anthropic-ai"]

LANDING = {
    "big12": "https://big12sports.com/sports/2025/8/21/availability-reporting.aspx",
    "acc": "https://theacc.com/sports/2025/8/28/availability-reporting.aspx",
    "bigten": "https://bigten.org/",
    "cfp": "https://collegefootballplayoff.com/",
}


def _cfg():
    return json.loads((REPO / "pipeline" / "cfb" / "avail_config.json").read_text())


def robots():
    out = {}
    for conf, url in LANDING.items():
        u = urllib.parse.urlparse(url)
        r = f"{u.scheme}://{u.netloc}/robots.txt"
        try:
            txt = polite_get(r, kind="cfp" if conf == "cfp" else "default", robots=True)
        except Exception as e:                       # noqa: BLE001 - report it and go on
            out[conf] = {"robots": r, "error": f"{type(e).__name__}: {e}"}
            print(conf, "robots:", out[conf]["error"])
            continue
        rp = urllib.robotparser.RobotFileParser()
        rp.parse(txt.splitlines())
        out[conf] = {"robots": r,
                     "may_fetch_landing": {a: rp.can_fetch(a, url) for a in AGENTS},
                     "crawl_delay": {a: rp.crawl_delay(a) for a in AGENTS},
                     "visit_time": re.findall(r"(?im)^\s*visit-time\s*:\s*(.+)$", txt),
                     "request_rate": re.findall(r"(?im)^\s*request-rate\s*:\s*(.+)$", txt),
                     "lines": len(txt.splitlines())}
        print(conf, json.dumps(out[conf]))
    return out


def links(html, base):
    for href, text in re.findall(r'<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', html, flags=re.S | re.I):
        t = re.sub(r"<[^>]+>|\s+", " ", text).strip()
        h = urllib.parse.urljoin(base, href)
        if re.search(r"availab|injur|report", h + " " + t, re.I):
            yield h, t


def probe(confs=("big12", "acc", "bigten")):
    found = {}
    for conf in confs:
        try:
            html = polite_get(LANDING[conf])
        except Exception as e:                       # noqa: BLE001
            print(conf, "landing:", type(e).__name__, e)
            continue
        found[conf] = sorted(set(links(html, LANDING[conf])))
        print(f"{conf}: {len(html)} bytes, {len(found[conf])} report-like links")
        for h, t in found[conf][:60]:
            print("   ", t[:70], "|", h)
    return found


# ---------------------------------------------------------------------------------------------------------------
# The vendor (Adam, Dec 3 2026): the Big 12 and ACC report pages embed app.hdintelligence.com, which the page fills
# from three public, unauthenticated POSTs (no key, no token, credentials off). Conditions: an honest user agent;
# only those requests; the window and the 5 s delay; the archive pulled once and read from our own copy after;
# robots/terms watched every run (vendor_guard); a format change fails loudly and the model falls back; the page
# shows a status and a source label, never the report.
VENDOR = "https://app.hdintelligence.com"
CONFS = {"B12": "Big 12", "ACC": "ACC"}
DAYS_NEW = ["Initial", "Update 1", "Update 2", "Game Day"]
DAYS_LEGACY = ["Initial", "Thursday", "Friday", "Gameday"]
STATUSES = ["Out", "Out - (1st Half)", "Doubtful", "Questionable", "Probable", "Game Time Decision", "Available", "Exempt"]


class FormatChanged(RuntimeError):
    """The vendor's answer no longer has the shape the parser knows: the source is switched off, loudly."""


def _latest(path_glob):
    from pathlib import Path
    import gzip
    fs = sorted(REPORTS_RAW.glob(path_glob))
    return (json.loads(gzip.decompress(fs[-1].read_bytes()).decode("utf8")), fs[-1].name) if fs else (None, None)


def archive_rows():
    """Every archived report row (both conferences, the current and the legacy archive), from our own copy."""
    rows = []
    for conf in CONFS:
        for ep, days in (("get-archive-public", DAYS_NEW), ("get-archive-legacy-public", DAYS_LEGACY)):
            j, name = _latest(f"app.hdintelligence.com/*__api_{ep}_*organization_{conf}_*")
            if j is None:
                continue
            if not isinstance(j.get("data"), list) or not set(j.get("report_days", [])) <= set(days):
                raise FormatChanged(f"{conf} {ep}: report days {j.get('report_days')}")
            for r in j["data"]:
                need = {"Player", "Number", "Team", "Opponent", "Week"}
                if not need <= set(r):
                    raise FormatChanged(f"{conf} {ep}: a row lacks {sorted(need - set(r))}")
                seq = [r.get(d) for d in j["report_days"]]
                seq = [s for s in seq if s and s != "-"]
                bad = [s for s in seq if s not in STATUSES]
                if bad:
                    raise FormatChanged(f"{conf} {ep}: unknown status {bad[0]!r}")
                gday = r.get(j["report_days"][-1])
                mid = [r.get(d) for d in j["report_days"][:-1]]
                mid = [x for x in mid if x and x != "-"]
                rows.append(dict(conf=conf, team_name=r["Team"], opp=r["Opponent"], week=pd.Timestamp(r["Week"]).date(),
                                 player=r["Player"], number=str(r["Number"]).lstrip("#"),
                                 first=seq[0] if seq else None, last=seq[-1] if seq else None, n_reports=len(seq),
                                 midweek=mid[-1] if mid else None, gameday=gday if gday and gday != "-" else None,
                                 seq=" > ".join(seq), source=f"{CONFS[conf]} availability report"))
    return pd.DataFrame(rows)


def _team_ids(names, season):
    """Report team names to ESPN team ids, through the schedule's display names ("Arizona St." is Arizona State)."""
    from .paths import WORK
    g = pd.read_parquet(WORK / "games.parquet", columns=["season", "home", "away", "home_team", "away_team", "home_fbs", "away_fbs"])
    g = g[g.season == season]
    disp = dict(zip(g.home, g.home_team)) | dict(zip(g.away, g.away_team))
    fbs = {int(t) for t, f in zip(g.home, g.home_fbs) if f} | {int(t) for t, f in zip(g.away, g.away_fbs) if f}
    out = {}
    for n in names:
        k = re.sub(r"\bSt\.$", "State", n).replace("Miami (FL)", "Miami")
        cand = [t for t, d in disp.items() if str(d).startswith(k + " ") and int(t) in fbs]
        if len(cand) > 1:
            cand = [t for t in cand if not str(disp[t])[len(k) + 1:].startswith("(")]
        if len(cand) > 1:              # "Virginia" also opens "Virginia Tech": the shortest name is the plain school
            w = {t: len(str(disp[t]).split()) for t in cand}
            short = [t for t in cand if w[t] == min(w.values())]
            cand = short if len(short) == 1 else cand
        out[n] = int(cand[0]) if len(cand) == 1 else None
    return out


def _clean(n):
    """A report's name as a roster spells it: no quoted nickname ("Joshisa "Jojo" Trader"), no accents (Samè)."""
    import unicodedata
    n = re.sub(r'\s*["\u201c\u201d][^"\u201c\u201d]*["\u201c\u201d]\s*', " ", str(n))
    return unicodedata.normalize("NFKD", n).encode("ascii", "ignore").decode().strip()


def match(R):
    """Team, game and player ids for report rows. Players by name on the team's ESPN roster that season; a name that
    matches nobody, or two men, falls back to jersey number plus last name."""
    from .paths import WORK, RAW
    from .avail_live import _nm
    g = pd.read_parquet(WORK / "games.parquet", columns=["game_id", "season", "date", "home", "away"])
    R = R.copy()
    R["season"] = [w.year if w.month >= 6 else w.year - 1 for w in R.week]
    out = []
    for y, x in R.groupby("season"):
        tid = _team_ids(sorted(set(x.team_name)), y)
        ro = pd.read_parquet(RAW / "espn_cfb_rosters" / f"cfb_rosters_{y}.parquet", columns=["team_id", "athlete_id", "athlete_display_name", "jersey"])
        ro["team_id"] = pd.to_numeric(ro.team_id, errors="coerce")
        by_name, by_num = {}, {}
        for t, a, n, j in zip(ro.team_id, ro.athlete_id, ro.athlete_display_name, ro.jersey):
            if pd.isna(t):
                continue
            n = _clean(n)
            by_name.setdefault((int(t), _nm(n)), set()).add(int(a))
            last = _nm(str(n).split(" ", 1)[-1]) if " " in str(n) else _nm(n)
            by_num.setdefault((int(t), str(j), last), set()).add(int(a))
        gy = g[g.season == y].copy()
        gy["d"] = gy.date.dt.tz_convert("America/New_York").dt.date
        for r in x.itertuples():
            t = tid.get(r.team_name)
            gid = None
            if t is not None:
                gm = gy[((gy.home == t) | (gy.away == t)) & (gy.d >= r.week - pd.Timedelta(days=3)) & (gy.d <= r.week + pd.Timedelta(days=1))]
                gid = int(gm.game_id.iloc[0]) if len(gm) == 1 else None
            nm = _clean(r.player)
            ids = by_name.get((t, _nm(nm)), set()) if t is not None else set()
            how = "name"
            if len(ids) != 1 and t is not None:
                last = _nm(nm.split(" ", 1)[-1])
                ids, how = by_num.get((t, r.number, last), set()), "number and last name"
            out.append(dict(r._asdict(), team=t, game_id=gid, pid=next(iter(ids)) if len(ids) == 1 else None,
                            matched_by=how if len(ids) == 1 else None))
    M = pd.DataFrame(out).drop(columns=["Index"])
    return M


def build():
    """WORK/avail_reports.parquet: every archived report row with its ids. Prints the match rates (BUILD: 98%)."""
    from .paths import WORK
    M = match(all_rows())
    M.to_parquet(WORK / "avail_reports.parquet", index=False)
    n = len(M)
    print(f"report rows {n}: team {M.team.notna().mean():.1%}, game {M.game_id.notna().mean():.1%}, "
          f"player {M.pid.notna().mean():.1%} (by name {(M.matched_by == 'name').mean():.1%})")
    for (c, y), x in M.groupby(["conf", "season"]):
        print(f"  {c} {y}: {len(x)} rows, {x.game_id.nunique()} games, players matched {x.pid.notna().mean():.1%}")
    return M


def outcomes():
    """Report rows joined to what happened: played or absent (the participation table; men it cannot see, no
    measured role, are 'unknown' and left out of the rates)."""
    from .paths import WORK
    from . import avail
    M = pd.read_parquet(WORK / "avail_reports.parquet")
    M = M[M.pid.notna() & M.game_id.notna()].copy()
    M["pid"], M["game_id"], M["team"] = M.pid.astype(int), M.game_id.astype(int), M.team.astype(int)
    tag, avail.TAG = avail.TAG, ""
    P = pd.read_parquet(avail.wpath("avail_participation"), columns=["game_id", "team", "pid", "group", "rank", "status"])
    avail.TAG = tag
    order = {"absent": 0, "played": 1, "unknown": 2, "upcoming": 3}
    P = P.assign(o=P.status.map(order)).sort_values("o").drop_duplicates(["game_id", "team", "pid"])
    M = M.merge(P[["game_id", "team", "pid", "group", "rank", "status"]], on=["game_id", "team", "pid"], how="left")
    M["status"] = M.status.fillna("not listed")
    return M


def calibrate():
    """Check 7: what each designation meant (2025-2026, Big 12 and ACC), by the report it was on. The midweek reports
    (Initial and the updates) use Out, Doubtful, Questionable, Probable; the game-day report, two hours before
    kickoff, uses Out, Out (1st half) and Game Time Decision. A refresh prices a man by the latest report it has,
    which is usually a midweek one. Men listed Available in a midweek report are men who were listed earlier in the
    week; men never listed are not here (they are the model's ordinary case)."""
    from .avail_live import _interval
    from .paths import OUT
    M = outcomes()
    K = M[M.status.isin(["absent", "played"])]
    rows = []
    for stage in ("midweek", "gameday"):
        for st, x in K[K[stage].notna()].groupby(stage):
            k, n = int((x.status == "absent").sum()), len(x)
            lo, hi = _interval(k, n)
            rows.append(dict(stage=stage, status=st.lower(), men=n, missed=k, rate=k / n, lo90=lo, hi90=hi,
                             unseen=int(((M[stage] == st) & ~M.status.isin(["absent", "played"])).sum())))
    T = pd.DataFrame(rows).sort_values(["stage", "rate"], ascending=[False, False])
    T.to_csv(OUT / "avail_designations.csv", index=False)
    print(T.round(3).to_string(index=False))
    return T


def calibration_check():
    """Check 7, held out: rates fit on one season predict the other season's misses, status by status and stage by
    stage. Passes if the statuses jointly agree: chi-square of (missed - expected) / sd over the cells, p > 0.10,
    each way (fit 2025 -> 2026, fit 2026 -> 2025). Cells under 10 men are left out."""
    import numpy as np
    from scipy.stats import chi2
    from .paths import OUT
    M = outcomes()
    M["season"] = M.season.astype(int)
    K = M[M.status.isin(["absent", "played"])]
    out, cells = [], []
    for fit, test in ((2025, 2026), (2026, 2025)):
        stat, df = 0.0, 0
        for stage in ("midweek", "gameday"):
            A, B = K[(K.season == fit) & K[stage].notna()], K[(K.season == test) & K[stage].notna()]
            for st, b in B.groupby(stage):
                a = A[A[stage] == st]
                if len(a) < 10 or len(b) < 10:
                    continue
                p = (int((a.status == "absent").sum()) + 0.5) / (len(a) + 1)
                k, n = int((b.status == "absent").sum()), len(b)
                z = (k - n * p) / np.sqrt(n * p * (1 - p))
                stat += z * z
                df += 1
                cells.append(dict(fit=fit, test=test, stage=stage, status=st.lower(), men=n, predicted=p, actual=k / n, z=z))
        pv = float(chi2.sf(stat, df)) if df else np.nan
        out.append(dict(fit=fit, test=test, cells=df, chi2=stat, p=pv, passes=bool(pv > 0.10)))
    C = pd.DataFrame(cells)
    R = pd.DataFrame(out)
    C.to_csv(OUT / "avail_check_designations_cells.csv", index=False)
    R.to_csv(OUT / "avail_check_designations.csv", index=False)
    print(C.round(3).to_string(index=False))
    print(R.round(4).to_string(index=False))
    return R


# ---------------------------------------------------------------- the injury-known depth fix, tested (Dec 3 2026)
BEFORE = "before_injury_fix"       # WORK/<this>: the tables as they stood before the fix (holdout, terms, ΔG, participation)


def _slope(t):
    t = t[t.x != 0]
    if len(t) < 3:
        return float("nan"), float("nan")
    X = np.column_stack([np.ones(len(t)), t.x])
    b = np.linalg.lstsq(X, t.y.to_numpy(), rcond=None)[0]
    e = t.y.to_numpy() - X @ b
    return float(b[1]), float(np.sqrt((e @ e / (len(t) - 2)) * np.linalg.inv(X.T @ X)[1, 1]))


def _totals(Z):
    from scipy.stats import norm
    t = Z.groupby(["game_id", "team"]).agg(x=("x", "sum"), margin=("margin", "first"), pred_adj=("pred_adj", "first"),
                                            sigma=("sigma", "first")).reset_index()
    t["y"] = t.margin - t.pred_adj + t.x
    p = norm.cdf(t.pred_adj / t.sigma).clip(1e-9, 1 - 1e-9)
    won = (t.margin > 0).astype(float)
    t["ll"] = -(won * np.log(p) + (1 - won) * np.log(1 - p))
    return t


def fix_tests(reps=2000, seed=20261203):
    """Adam's three tests of the injury-known depth fix, before and after, side by side (Dec 3 2026). The rules
    were written down before any after-fix number was seen:
      1. reports era: Big 12 and ACC absences listed out or doubtful (latest midweek) or out (game day), 2025-2026,
         where the problem was found. Passes if the standard bins and the pooled bins both give p > 0.10 and the
         slope's 90% interval contains 1.
      2. confirmation: absences known from an earlier game's injury note (2025-2026) in games with no Big 12 or ACC
         team, which played no part in finding the problem. Passes if the slope moves toward 1 (the paired bootstrap's
         90% interval of |b_before - 1| - |b_after - 1| above 0) and the log-loss of those games is not worse (the
         paired difference's point estimate at or below 0). If the slope's change interval straddles 0: inconclusive,
         not pass. Fails if it is below 0, or if the log-loss is worse with its interval above 0.
      3. diagnostic, 2014-2024 (before reports and notes, so the fix does not touch those absences): starters out
         who came back to at least half their usual share. Does today's model underprice them the same way?
         A check only: the hindsight label never feeds the model.
    Writes OUT/avail_check_fix.csv (one row per test and version) and OUT/avail_check_fix_bins.csv."""
    from . import avail
    from .paths import WORK, OUT
    rng = np.random.default_rng(seed)
    versions = {"before": WORK / BEFORE, "after": WORK}
    frames = {}
    for v, d in versions.items():
        H = pd.read_parquet(d / "avail_holdout.parquet")
        H = H[H.pred_today.notna() & H.pred.notna()]
        TT = pd.read_parquet(d / "avail_holdout_terms.parquet")
        frames[v] = (avail.results_frame(H, TT, avail.team_sides(H, TT)), pd.read_parquet(d / "avail_dg.parquet"))
    # the sets of absences, (game_id, team, pid): from inputs the fix does not change
    src = avail.known_injured_sources()
    g = pd.read_parquet(WORK / "games.parquet", columns=["game_id", "home_conf", "away_conf"])
    inside = set(g.game_id[g.home_conf.isin(list(CONFS.values())) | g.away_conf.isin(list(CONFS.values()))].astype(int))
    sets = {
        "1 reports era (Big 12, ACC, 2025-26)": src["reports"],
        "2 injury notes outside Big 12 and ACC (2025-26)": {k for k in src["notes"] - src["reports"] if k[0] not in inside},
        "3 diagnostic 2014-24: starters out who came back": avail.hindsight_injuries(),
    }
    rows, bins = [], []
    for name, listed in sets.items():
        tots = {}
        for v, (S2, D) in frames.items():
            D = D[D.game_id.isin({k[0] for k in listed}) & (D.n_absent > 0)]
            hit = avail._hit(D, listed)
            Z = S2[[k in hit for k in zip(S2.game_id.astype(int), S2.team.astype(int), S2.wg)]]
            r, b = avail.results_on(Z, name)
            r["version"] = v
            r["absences"] = len(listed)
            rows.append(r)
            bins.append(b.assign(version=v))
            tots[v] = _totals(Z)
        # paired: the same team-games in both versions
        A, B = tots["before"].set_index(["game_id", "team"]), tots["after"].set_index(["game_id", "team"])
        keys = A.index.intersection(B.index)
        A, B = A.loc[keys], B.loc[keys]
        d_ll = float((B.ll - A.ll).mean())
        imp, dll = [], []
        n = len(keys)
        for _ in range(reps):
            i = rng.integers(0, n, n)
            a_, b_ = A.iloc[i], B.iloc[i]
            imp.append(abs(_slope(a_)[0] - 1) - abs(_slope(b_)[0] - 1))
            dll.append(float((b_.ll - a_.ll).mean()))
        imp, dll = np.array(imp), np.array(dll)
        lo, hi = np.nanpercentile(imp, [5, 95])
        llo, lhi = np.percentile(dll, [5, 95])
        point = abs(_slope(A)[0] - 1) - abs(_slope(B)[0] - 1)
        if lo > 0 and d_ll <= 0:
            verdict = "pass"
        elif hi < 0 or llo > 0:
            verdict = "fail"
        else:
            verdict = "inconclusive"
        rows.append(dict(test=name, version="after vs before (paired)", team_games=n, slope_toward_1=point,
                         slope_toward_1_lo90=lo, slope_toward_1_hi90=hi, logloss_change=d_ll, logloss_change_lo90=llo,
                         logloss_change_hi90=lhi, verdict=verdict))
    T = pd.DataFrame(rows)

    def _reports_verdict(r):
        if not str(r.test).startswith("1 ") or r.version not in ("before", "after"):
            return None
        ok = (r.p_standard > 0.10) and (r.p_pooled > 0.10) and (r.slope_lo90 <= 1 <= r.slope_hi90)
        return "pass" if ok else "fail"
    T["reports_era_verdict"] = [_reports_verdict(r) for r in T.itertuples()]
    T.to_csv(OUT / "avail_check_fix.csv", index=False)
    pd.concat(bins).to_csv(OUT / "avail_check_fix_bins.csv", index=False)
    show = ["test", "version", "absences", "team_games", "p_standard", "p_pooled", "slope", "slope_lo90", "slope_hi90", "logloss",
            "slope_toward_1", "slope_toward_1_lo90", "slope_toward_1_hi90", "logloss_change", "logloss_change_lo90",
            "logloss_change_hi90", "verdict", "reports_era_verdict"]
    with pd.option_context("display.width", 250, "display.max_columns", 40):
        print(T[[c for c in show if c in T.columns]].round(4).to_string(index=False))
        print(pd.concat(bins).round(3).to_string(index=False))
    return T


def known_injury_test():
    """Adam, Dec 3 2026: after the known-injury multiplier (avail.known_injury_fit, fit on 2014-2024 hindsight labels
    only), the reports-era test ONCE on 2025-26, reported whatever it says, nothing adjusted after. The rule is the
    one fix_tests wrote down before any number: Big 12 and ACC absences listed out or doubtful (latest midweek) or out
    (game day); pass if the standard bins and the pooled bins both give p > 0.10 and the slope's 90% interval contains
    1. Beside it, the same test on the depth-fix version (WORK/after_depth_fix) and the running game's results test
    at the cap-bound bin (Adam: report it again; the cap is not changed). Writes OUT/avail_check_known_injury.csv."""
    from . import avail
    from .paths import WORK, OUT
    src = avail.known_injured_sources()
    listed = src["reports"]
    rows, bins = [], []
    for v, d in (("depth fix", WORK / "after_depth_fix"), ("depth fix + known-injury weight", WORK)):
        H = pd.read_parquet(d / "avail_holdout.parquet")
        H = H[H.pred_today.notna() & H.pred.notna()]
        TT = pd.read_parquet(d / "avail_holdout_terms.parquet")
        S2 = avail.results_frame(H, TT, avail.team_sides(H, TT))
        D = pd.read_parquet(d / "avail_dg.parquet")
        D = D[D.game_id.isin({k[0] for k in listed}) & (D.n_absent > 0)]
        hit = avail._hit(D, listed)
        Z = S2[[k in hit for k in zip(S2.game_id.astype(int), S2.team.astype(int), S2.wg)]]
        r, b = avail.results_on(Z, "reports era (Big 12, ACC, 2025-26)")
        r["version"] = v
        r["verdict"] = "pass" if (r["p_standard"] > 0.10 and r["p_pooled"] > 0.10 and r["slope_lo90"] <= 1 <= r["slope_hi90"]) else "fail"
        rows.append(r)
        bins.append(b.assign(version=v))
        # the running game, every absence: the standard results test and its cap-bound bin (raw > 0, priced 0)
        z = S2[S2.wg == "RUSH"]
        bt, _, pv = avail.results_table(z, "x", "r", "y")
        capb = bt[bt.bin.astype(str).str.startswith("(1e-09")]
        rows.append(dict(test="running game, all absences (results test)", version=v, team_games=int((z.r != 0).sum()), p_standard=pv,
                         cap_bin_team_games=int(capb.team_games.sum()) if len(capb) else 0,
                         cap_bin_actual=float(capb.actual.iloc[0]) if len(capb) else np.nan,
                         cap_bin_se=float(capb.se.iloc[0]) if len(capb) else np.nan))
        bins.append(bt.assign(test="running game, all absences", bins="standard", version=v))
    T = pd.DataFrame(rows)
    T.to_csv(OUT / "avail_check_known_injury.csv", index=False)
    pd.concat(bins).to_csv(OUT / "avail_check_known_injury_bins.csv", index=False)
    with pd.option_context("display.width", 250, "display.max_columns", 40):
        print(T.round(4).to_string(index=False))
        print(pd.concat(bins).round(3).to_string(index=False))
    return T


LAMS = (0.0, 10.0, 30.0, 100.0, 300.0, 1000.0, 3000.0, 1e4, 1e5)


def report_correction_test():
    """Adam, Dec 3 2026: the last pre-declared step, run once. A reported-absence correction: ONE multiplier r on the
    groups where a man absent is listed on a report (out or doubtful, latest midweek; out, game day), on top of the
    known-injury weight. Fit, shrunk toward r = 1 (no correction), on the held-out predictions' errors:
        per game, y = margin - pred_adj (home), z = home's reported priced term - away's; y = (r - 1) z; r >= 0;
        ridge on (r - 1) toward 0, its strength from leave-one-week-out cross-validation inside the training season.
    Cross-season: fit on 2025, test on 2026; fit on 2026, test on 2025. On the held-out season, the reports-era test
    (standard bins, pooled bins, slope) with the correction applied, and beside it the same season without it.
    The rule, declared before the run: PASS only if both held-out seasons pass all three (standard p > 0.10, pooled
    p > 0.10, slope's 90% interval contains 1). Adam: pass, the correction ships; fail, it is left out and the gate is
    waived with a line on the page. No further changes either way. Writes OUT/avail_check_report_correction.csv."""
    from . import avail
    from .paths import WORK, OUT
    H = pd.read_parquet(WORK / "avail_holdout.parquet")
    H = H[H.pred_today.notna() & H.pred.notna()]
    TT = pd.read_parquet(WORK / "avail_holdout_terms.parquet")
    S2 = avail.results_frame(H, TT, avail.team_sides(H, TT))
    listed = avail.known_injured_sources()["reports"]
    D = pd.read_parquet(WORK / "avail_dg.parquet")
    D = D[D.game_id.isin({k[0] for k in listed}) & (D.n_absent > 0)]
    hit = avail._hit(D, listed)
    S2["rep"] = [k in hit for k in zip(S2.game_id.astype(int), S2.team.astype(int), S2.wg)]
    S2["season"] = S2.game_id.map(dict(zip(H.game_id, H.season)))     # the merge leaves season_x / season_y
    zt = S2[S2.rep].groupby(["game_id", "team"]).x.sum().to_dict()
    g = pd.read_parquet(WORK / "games.parquet", columns=["game_id", "date"])
    wk = dict(zip(g.game_id, g.date.dt.tz_convert("America/New_York").dt.strftime("%G-%V")))
    G = H[["game_id", "home", "away", "margin", "pred_adj", "season"]].copy()
    G["z"] = [zt.get((gi, h), 0.0) - zt.get((gi, a), 0.0) for gi, h, a in zip(G.game_id, G.home, G.away)]
    G["y"] = G.margin - G.pred_adj
    G["week"] = G.game_id.map(wk)

    def fit_c(T, lam):
        return max(-1.0, float((T.z * T.y).sum() / ((T.z ** 2).sum() + lam)))

    rows, bins = [], []
    for train, test in ((2025, 2026), (2026, 2025)):
        tr = G[(G.season == train) & (G.z != 0)]
        cv = {}
        for lam in LAMS:
            e = 0.0
            for w_ in sorted(set(tr.week)):
                c = fit_c(tr[tr.week != w_], lam)
                te = tr[tr.week == w_]
                e += float(((te.y - c * te.z) ** 2).sum())
            cv[lam] = e / len(tr)
        lam = min(cv, key=cv.get)
        c = fit_c(tr, lam)
        r = 1.0 + c
        side = S2[S2.season == test].copy()
        own = [zt.get((gi, t), 0.0) for gi, t in zip(side.game_id, side.team)]
        opp_of = dict(zip(zip(G.game_id, G.home), G.away)) | dict(zip(zip(G.game_id, G.away), G.home))
        opp = [zt.get((gi, opp_of.get((gi, t))), 0.0) for gi, t in zip(side.game_id, side.team)]
        for label, cc in (("without the correction", 0.0), ("with the correction", c)):
            Z = side.copy()
            Z["pred_adj"] = Z.pred_adj + cc * (np.array(own) - np.array(opp))
            Z["x"] = np.where(Z.rep, Z.x * (1.0 + cc), Z.x)
            res, b = avail.results_on(Z[Z.rep], f"reports era, held-out {test}")
            res.update(version=label, fit_on=train, tested_on=test, r=1.0 + cc, lam=lam, train_games=int(len(tr)))
            res["passes"] = bool(res["p_standard"] > 0.10 and res["p_pooled"] > 0.10 and res["slope_lo90"] <= 1 <= res["slope_hi90"])
            rows.append(res)
            bins.append(b.assign(version=label, tested_on=test))
    T = pd.DataFrame(rows)
    corr = T[T.version == "with the correction"]
    T["verdict"] = "PASS" if bool(corr.passes.all()) else "FAIL"
    T.to_csv(OUT / "avail_check_report_correction.csv", index=False)
    pd.concat(bins).to_csv(OUT / "avail_check_report_correction_bins.csv", index=False)
    with pd.option_context("display.width", 250, "display.max_columns", 40):
        print(T[["tested_on", "fit_on", "version", "r", "lam", "train_games", "team_games", "p_standard", "p_pooled", "slope",
                 "slope_lo90", "slope_hi90", "logloss", "passes", "verdict"]].round(4).to_string(index=False))
        print(pd.concat(bins).round(3).to_string(index=False))
    return T


# ---------------------------------------------------------------- reports in the cloud (Adam, Dec 3 2026: option a)
# The repo is public. The cloud gets a DERIVED file only (ids and statuses, no names, no report pages), encrypted
# with a key the Mac holds (~/.config/wce/cfb-reports.key) and GitHub keeps as the repository secret CFB_REPORTS_KEY.
# The Mac pushes it to the data branch cfb-reports (avail_reports.sh); the refresh fetches and opens it
# (cloud_run.sh). The raw report archive stays on the Mac and is never committed.
DERIVED_COLS = ["game_id", "team", "pid", "midweek", "gameday", "source", "reported"]
KEY_ENV = "CFB_REPORTS_KEY"
OPENSSL = ["openssl", "enc", "-aes-256-cbc", "-pbkdf2", "-iter", "200000", "-md", "sha256"]


def _key():
    import os
    from pathlib import Path
    k = os.environ.get(KEY_ENV, "").strip()
    if not k:
        f = Path.home() / ".config" / "wce" / "cfb-reports.key"
        k = f.read_text().strip() if f.exists() else ""
    if not k:
        raise SystemExit(f"no key: set {KEY_ENV} or write ~/.config/wce/cfb-reports.key")
    return k


def derived(season=None):
    """The rows the cloud needs, the season being played only: player id, team, the game, his midweek and game-day
    status, the source label and the vendor's own posting time where it gives one (the archive gives none)."""
    import hashlib
    from . import config as C
    from .paths import WORK
    y = C.CURRENT if season is None else season
    R = pd.read_parquet(WORK / "avail_reports.parquet")
    R = R[R.pid.notna() & (R.season == y)].copy()
    if "reported" not in R:
        R["reported"] = None
    R["pid"] = R.pid.astype(int)
    R = R[DERIVED_COLS].sort_values(["game_id", "team", "pid"]).reset_index(drop=True)
    rows = [[None if (isinstance(v, float) and v != v) else (int(v) if isinstance(v, (np.integer,)) else v) for v in t]
            for t in R.itertuples(index=False)]
    body = json.dumps({"season": int(y), "cols": DERIVED_COLS, "rows": rows}, sort_keys=True, separators=(",", ":"))
    return {"season": int(y), "built": pd.Timestamp.now(tz="UTC").isoformat(timespec="seconds"), "body": body,
            "sha256": hashlib.sha256(body.encode()).hexdigest()}


def seal(path):
    """The derived file, encrypted (AES-256-CBC, key from PBKDF2-SHA256, 200,000 rounds; LibreSSL and OpenSSL 3 read
    each other's), to `path`."""
    import os
    import subprocess
    d = derived()
    plain = json.dumps(d, separators=(",", ":")).encode()
    out = subprocess.run(OPENSSL + ["-salt", "-pass", f"env:{KEY_ENV}"], input=plain, capture_output=True,
                         env={**os.environ, KEY_ENV: _key()}, check=True).stdout
    from pathlib import Path
    Path(path).write_bytes(out)
    print(f"sealed {len(json.loads(d['body'])['rows'])} rows, season {d['season']}, {len(out)} bytes -> {path}")


def unseal(path, out=None):
    """The cloud's side: open the derived file and write it where the model reads reports (WORK/avail_reports.parquet).
    A wrong key or a damaged file fails loudly and writes nothing: the model then runs on its other signals."""
    import hashlib
    import os
    import subprocess
    from .paths import WORK
    from pathlib import Path
    raw = Path(path).read_bytes()
    try:
        plain = subprocess.run(OPENSSL + ["-d", "-pass", f"env:{KEY_ENV}"], input=raw, capture_output=True,
                               env={**os.environ, KEY_ENV: _key()}, check=True).stdout
        d = json.loads(plain)
    except (subprocess.CalledProcessError, ValueError) as e:
        raise SystemExit(f"reports: the derived file would not open ({type(e).__name__}): the other signals stand")
    if hashlib.sha256(d["body"].encode()).hexdigest() != d["sha256"]:
        raise SystemExit("reports: the derived file's checksum does not match: the other signals stand")
    b = json.loads(d["body"])
    R = pd.DataFrame(b["rows"], columns=b["cols"])
    R["pid"] = R.pid.astype(float)                   # as the Mac's table holds it
    R["season"] = b["season"]
    dest = Path(out) if out else WORK / "avail_reports.parquet"
    dest.parent.mkdir(parents=True, exist_ok=True)
    R.to_parquet(dest, index=False)
    print(f"reports: {len(R)} rows for {b['season']} (built {d['built']}) -> {dest.name}")


# ---------------------------------------------------------------- the standing source: guard, fetch, switch (Dec 3 2026)
# Adam's conditions 4 and 5: every run first checks the vendor and both conference sites for a new robots.txt or new
# terms; a new one, a 403 or 429, or anyone asking us to stop switches the source off (persisted, a person turns it
# back on) and raises the Control Room alarm. A format change fails loudly and the model falls back to its other
# signals for the run.
def _home():
    from .paths import HOME
    return HOME


GUARD_FILE = "avail_reports_guard.json"      # HOME/: the baseline the guard compares against
OFF_FILE = "avail_reports_off.json"          # HOME/: present = the source is off, with the reason; only a person removes it
GUARD_ROBOTS = ["https://big12sports.com/robots.txt", "https://theacc.com/robots.txt", "https://app.hdintelligence.com/robots.txt"]
GUARD_PAGES = {"B12": "https://big12sports.com/sports/2025/8/14/FBreporting.aspx",
               "ACC": "https://theacc.com/sports/2025/8/28/availability-reporting-football.aspx"}


class SourceOff(RuntimeError):
    """The report source is switched off (OFF_FILE): nothing is fetched until a person turns it back on."""


def is_off():
    f = _home() / OFF_FILE
    return json.loads(f.read_text()) if f.exists() else None


def switch_off(reason):
    """Turn the source off and say why. Kept until a person deletes HOME/avail_reports_off.json (Adam decides)."""
    import datetime as dt
    rec = {"off": True, "reason": reason, "when": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    (_home() / OFF_FILE).write_text(json.dumps(rec, indent=1))
    print(f"REPORT SOURCE SWITCHED OFF: {reason}", file=sys.stderr)
    return rec


def _fetch(url, **k):
    """polite_get with the guard's rules on top: 403 and 429 switch the source off; 404 is 'not there'."""
    import urllib.error
    try:
        return polite_get(url, **k)
    except urllib.error.HTTPError as e:
        if e.code in (403, 429):
            switch_off(f"HTTP {e.code} from {url}")
            raise SourceOff(f"HTTP {e.code} from {url}") from e
        if e.code == 404:
            return None
        raise


def _norm_text(html):
    """A page's words, without scripts, styles, tags, digits and runs of space: what a reader would call the terms."""
    t = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", html)
    t = re.sub(r"<[^>]+>", " ", t)
    t = re.sub(r"[0-9]+", "", t)
    return re.sub(r"\s+", " ", t).strip()


def _sha(s):
    import hashlib
    return hashlib.sha256((s or "").encode()).hexdigest()[:16] if s is not None else None


def guard_state():
    """What the guard compares: each host's robots.txt (or its absence), the terms link in each conference report
    page's footer and the words of the terms it points to, and whether the vendor's app links any terms."""
    st = {"robots": {}, "terms_links": {}, "terms_text": {}, "vendor_terms": None}
    for r in GUARD_ROBOTS:
        txt = _fetch(r, robots=True)
        st["robots"][r] = _sha(txt) if txt is not None else "absent"
    links_ = set()
    for conf, url in GUARD_PAGES.items():
        html = _fetch(url)
        found = sorted(set(re.findall(r'href="([^"]+)"[^>]*>\s*(?:Terms[^<]*|Privacy[^<]*)<', html or "", flags=re.I)))
        st["terms_links"][conf] = found
        links_ |= {h for h in found if re.search(r"terms", h, re.I)}
    for h in sorted(links_):
        u = urllib.parse.urlparse(h)
        rb = _fetch(f"https://{u.netloc}/robots.txt", robots=True)
        rp = urllib.robotparser.RobotFileParser()
        rp.parse((rb or "").splitlines())
        if rb is not None and not rp.can_fetch(UA, "https://" + u.netloc + u.path):
            st["terms_text"][h] = "robots disallow: not read"
            continue
        st["terms_text"][h] = _sha(_norm_text(_fetch("https://" + u.netloc + u.path) or ""))
    idx = _fetch(VENDOR + "/", vendor=True) or ""
    st["vendor_terms"] = sorted(set(re.findall(r'(?i)href="([^"]*(?:terms|privacy|legal)[^"]*)"', idx)))
    return st


def guard(baseline=False):
    """Condition 4, run first by every fetch. baseline=True records today's state (Dec 3 2026, once, by hand)."""
    off = is_off()
    if off:
        raise SourceOff(f"the report source is off since {off['when']}: {off['reason']}")
    st = guard_state()
    f = _home() / GUARD_FILE
    if baseline or not f.exists():
        if not baseline:
            switch_off("no guard baseline: record one by hand (avail_reports guard-baseline) before the source runs")
            raise SourceOff("no guard baseline")
        f.write_text(json.dumps(st, indent=1))
        print("guard baseline recorded:", json.dumps(st))
        return st
    base = json.loads(f.read_text())
    diffs = []
    for k in ("robots", "terms_links", "terms_text"):
        for key in sorted(set(base[k]) | set(st[k])):
            if base[k].get(key) != st[k].get(key):
                diffs.append(f"{k} {key}: {base[k].get(key)} -> {st[k].get(key)}")
    if base.get("vendor_terms") != st["vendor_terms"]:
        diffs.append(f"vendor terms links: {base.get('vendor_terms')} -> {st['vendor_terms']}")
    if diffs:
        switch_off("new robots.txt or terms: " + "; ".join(diffs))
        raise SourceOff("; ".join(diffs))
    print("guard: robots and terms unchanged on", len(st["robots"]), "hosts and", len(st["terms_text"]), "terms page(s)")
    return st


RE_LIVE_NAME = re.compile(r"^\s*(\S+)\s+#(\d+)\s+(.+?)\s*$")


def fetch_current():
    """The current report of each conference: one public POST each (get-publish-public, what the page itself sends),
    after the guard. Archived like every page; parsed into live rows (current_rows). Returns the rows."""
    guard()
    rows = []
    for conf in CONFS:
        body = _fetch(f"{VENDOR}/api/get-publish-public", vendor=True,
                      post={"sport": "Football", "organization": conf, "conference": conf})
        rows += current_rows(json.loads(body) if body else {}, conf)
    return pd.DataFrame(rows)


def current_rows(j, conf):
    """One get-publish-public answer to rows (conf, team_name, opp_name, report, published, player, number, status).
    Anything not the shape known on Dec 3 2026 raises FormatChanged."""
    if not isinstance(j, dict):
        raise FormatChanged(f"{conf} get-publish-public: not an object")
    out = []
    for key, v in j.items():
        need = {"ReportType", "games", "publishDate", "postedTime", "conferenceTimeZone"}
        if not isinstance(v, dict) or not need <= set(v):
            raise FormatChanged(f"{conf} publish {key}: lacks {sorted(need - set(v or {}))}")
        if v["ReportType"] not in DAYS_NEW:
            raise FormatChanged(f"{conf} publish {key}: report type {v['ReportType']!r}")
        g = v["games"]
        if not isinstance(g, list) or len(g) != 2 or any("rows" not in t or "teamName" not in t for t in g):
            raise FormatChanged(f"{conf} publish {key}: games is not two teams with rows")
        for i, t in enumerate(g):
            for r in t["rows"]:
                m = RE_LIVE_NAME.match(str(r.get("name", "")))
                if not m or "status" not in r:
                    raise FormatChanged(f"{conf} publish {key}: a row {str(r)[:80]!r}")
                if r["status"] not in STATUSES and r["status"] not in ("-", ""):
                    raise FormatChanged(f"{conf} publish {key}: unknown status {r['status']!r}")
                out.append(dict(conf=conf, publish=key, report=v["ReportType"], published=f"{v['publishDate']} {v['postedTime']} {v['conferenceTimeZone']}",
                                team_name=t["teamName"], opp_name=g[1 - i]["teamName"], pos=m.group(1), number=m.group(2),
                                player=m.group(3), status=r["status"] if r["status"] not in ("-", "") else None,
                                source=f"{CONFS[conf]} availability report"))
    return out


def live_archive_rows():
    """Every current report fetched and kept (raw/avail_reports/app.hdintelligence.com/*get-publish-public*), read back
    from our own copy, latest publication of each report kept. Rows in archive_rows()'s shape, for games the schedule
    knows (the two teams' next game on or after the publish date)."""
    import gzip
    from .paths import WORK
    fs = sorted(REPORTS_RAW.glob("app.hdintelligence.com/*__api_get-publish-public_*"))
    L = []
    for f in fs:
        conf = re.search(r"organization_([A-Z0-9]+)_", f.name).group(1)
        L += current_rows(json.loads(gzip.decompress(f.read_bytes()).decode("utf8")), conf)
    if not L:
        return pd.DataFrame()
    L = pd.DataFrame(L).drop_duplicates(["conf", "team_name", "player", "number", "report", "published"], keep="last")
    L["pdate"] = pd.to_datetime(L.published.str.slice(0, 10))
    g = pd.read_parquet(WORK / "games.parquet", columns=["game_id", "season", "date", "home", "away"])
    g["d"] = g.date.dt.tz_convert("America/New_York").dt.tz_localize(None).dt.normalize()
    rank = {d: i for i, d in enumerate(DAYS_NEW)}
    rows = []
    for (conf, tn, on), x in L.groupby(["conf", "team_name", "opp_name"]):
        p0 = x.pdate.min()
        ids = _team_ids([tn, on], p0.year if p0.month >= 6 else p0.year - 1)
        t, o = ids.get(tn), ids.get(on)
        hit = g[(g.d >= p0) & (((g.home == t) & (g.away == o)) | ((g.home == o) & (g.away == t)))].sort_values("d")
        if t is None or o is None or hit.empty:
            print(f"live report {conf} {tn} vs {on}: no scheduled game found, left out")
            continue
        wk = hit.d.iloc[0].date()
        for (pl, nb), y in x.groupby(["player", "number"]):
            y = y.assign(k=y.report.map(rank)).sort_values(["pdate", "k"])
            seq = [s_ for s_ in y.status if s_]
            mid = [s_ for s_, r in zip(y.status, y.report) if s_ and r != "Game Day"]
            gd = [s_ for s_, r in zip(y.status, y.report) if s_ and r == "Game Day"]
            rows.append(dict(conf=conf, team_name=tn, opp=on, week=wk, player=pl, number=nb, first=seq[0] if seq else None,
                             last=seq[-1] if seq else None, n_reports=len(seq), midweek=mid[-1] if mid else None,
                             gameday=gd[-1] if gd else None, seq=" > ".join(seq), source=f"{CONFS[conf]} availability report",
                             reported=y.published.iloc[-1]))
    return pd.DataFrame(rows)


def all_rows():
    """The archive (pulled once, Dec 3 2026) and every current report fetched since, as one table. Where both hold a
    team's game, the current reports win (fetched later) and the archive fills what they lack."""
    A, L = archive_rows(), live_archive_rows()
    if L.empty:
        return A
    key = ["conf", "team_name", "week", "player", "number"]
    both = A.merge(L[key], on=key, how="inner")[key]
    Aw = A.set_index(key)
    L = L.set_index(key)
    for c in ("midweek", "gameday", "first"):
        L[c] = L[c].where(L[c].notna(), Aw[c].reindex(L.index))
    tw = set(zip(L.reset_index().conf, L.reset_index().team_name, L.reset_index().week))
    A = A[[k not in tw for k in zip(A.conf, A.team_name, A.week)]]
    print(f"current reports: {len(L)} rows for {len(tw)} team-games ({len(both)} also in the archive: the current ones kept)")
    return pd.concat([A, L.reset_index()], ignore_index=True)


def _nm(s):
    import unicodedata
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z]", "", s.replace("st.", "state"))


def nightly():
    """What the Mac's job runs (avail_reports.sh, 11:40pm ET): the guard, the two current reports, the table rebuilt.
    A switched-off source or an unknown format ends the run with a line the job turns into a Control Room failure;
    the model then runs on its other signals (the report table keeps what it had)."""
    try:
        R = fetch_current()
    except SourceOff as e:
        print(f"SOURCE OFF: {e}")
        raise SystemExit(2)
    except FormatChanged as e:
        print(f"FORMAT CHANGED: {e} (the reports are left out of the model until the parser is fixed)")
        raise SystemExit(3)
    print(f"current reports: {len(R)} rows, {R.groupby(['conf', 'team_name']).ngroups if len(R) else 0} teams")
    try:
        build()
    except FormatChanged as e:
        print(f"FORMAT CHANGED: {e}")
        raise SystemExit(3)


def main(argv):
    cmds = {"robots": robots, "probe": probe, "build": build, "calibrate": calibrate, "check": calibration_check,
            "fix-tests": fix_tests, "known-injury-test": known_injury_test, "report-correction-test": report_correction_test, "guard": guard, "nightly": nightly,
            "seal": lambda: seal(sys.argv[2]), "unseal": lambda: unseal(sys.argv[2]), "guard-baseline": lambda: guard(baseline=True), "fetch": fetch_current,
            "off": lambda: switch_off(" ".join(argv[1:]) or "switched off by hand")}
    r = cmds[argv[0]]()
    if isinstance(r, pd.DataFrame) and argv[0] not in ("build", "nightly"):
        print(r.to_string(index=False) if len(r) < 80 else r.head(80).to_string(index=False))


if __name__ == "__main__":
    main(sys.argv[1:])
