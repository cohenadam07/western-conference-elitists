"""
espn_cbb.py — ESPN's men's college feed: the scoreboard sweep and the raw archive.

Rung 0 and rung 1 of the fallback ladder. This module only FETCHES and FILES what ESPN says; the
college parser (normalize.py) reads the archive, so a parser change never spends a request.

    python3 espn_cbb.py sweep 2025-26          every day of a season -> days.json
    python3 espn_cbb.py pull 2025-26 2024-25   sweep, then every final's summary into raw/
    python3 espn_cbb.py missed 2016-17         only the finals ESPN's scoreboard leaves out (MISSED), into days.json and raw/

On disk, under ESPN_CBB_CACHE (default ~/Basketball-Savant/espn-cache/cbb):
    <season>/days.json            {"YYYY-MM-DD": [event rows]}
    <season>/conferences.json     {team id: conference id} for every D1 team, refreshed daily
    <season>/raw/<event id>.json.gz    the summary response, byte for byte
    <season>/raw-meta.json        every copy's fingerprint and when it was fetched (copies.py)
    <season>/raw-replaced/        on the Mac only: each copy a re-fetch replaced, for the record

A final is not fixed (Dec 2026). ESPN revises finals for days, sometimes weeks: a stat moved between two
men, a box filled in, a play-by-play attached late. So a final already on disk is asked for again (due()):
  * every run, while the game is under a week old;
  * daily, up to 45 days, while ESPN has not finished it (no box, no box minutes, a box not "full", no
    play-by-play: copies.provisional) or the last build failed its play-by-play gate;
  * weekly, every other final of the season.
A re-fetch never replaces a copy with one that holds less (copies.less: no longer final, or a whole part
of the game gone), and a re-fetch that fails leaves the copy and its time alone, so a missed one shows up
as overdue (overdue(): cloud_cbb.py refuses to publish then). Both machines run the same rule.

Three things the NBA module does not have to do:
  * ESPN's college JSON carries raw control characters, so every parse is strict=False
    (json.load fails on the scoreboard for Feb 14, 2026, at byte 573,390).
  * groups=50 lists a D1 team's games against non-D1 opponents too. They are kept: the box score
    counts for the D1 player. The opponent has no conference, which is the `non_d1` flag.
  * Since Nov 2026 the scoreboard sends no team.conferenceId and sets conferenceCompetition on every
    game, so the conference comes from the core API's D1 list (conferences(), <season>/conferences.json)
    and a conference game is ESPN's flag AND the same conference (conf_game()).
  * At most 6 requests in parallel, always (WORKERS; ESPN_CBB_WORKERS can only lower it).
"""
import concurrent.futures as cf
import datetime as dt
import gzip
import json
import os
import sys
import time
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import copies as CP  # noqa: E402

SITE = "https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball"
CORE = "https://sports.core.api.espn.com/v2/sports/basketball/leagues/mens-college-basketball"
UA = {"User-Agent": "Mozilla/5.0"}
WORKERS = max(1, min(6, int(os.environ.get("ESPN_CBB_WORKERS") or 6)))
ROOT = os.environ.get("ESPN_CBB_CACHE") or os.path.expanduser("~/Basketball-Savant/espn-cache/cbb")
LOCK = os.path.expanduser("~/Basketball-Savant/logs/.publish.lock")

FINAL = "STATUS_FINAL"
# a game in one of these states will not change; any other state on a past day keeps that day asked
SETTLED = {FINAL, "STATUS_POSTPONED", "STATUS_CANCELED", "STATUS_SUSPENDED", "STATUS_FORFEIT", "STATUS_ABANDONED"}

# The re-fetch rule (due()), in hours. A re-fetch later than its interval plus OVERDUE_H is overdue.
RECENT_DAYS = 7               # a final this young is asked again on every run
PROVISIONAL_DAYS = 45         # an unfinished one (copies.provisional, or failing the gate), daily, this long
PROVISIONAL_EVERY_H = 20
WEEKLY_H = 7 * 24             # every other final of the season
OVERDUE_H = 36


class Refused(RuntimeError):
    """ESPN answered 403 or 429: the sign rung 2 watches for."""


def fetch(url, tries=5, timeout=30):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            last = e
            if e.code == 404:
                return None
            if e.code in (403, 429) and i == tries - 1:
                raise Refused(f"ESPN {e.code}: {url}") from None
        except Exception as e:  # noqa
            last = e
        time.sleep(min(2 ** i, 20))
    raise RuntimeError(f"ESPN fetch failed after {tries} tries: {url}: {last}")


def loads(raw):
    return json.loads(raw.decode("utf8", "replace"), strict=False)


def get(url, **kw):
    raw = fetch(url, **kw)
    return None if raw is None else loads(raw)


def season_year(season):
    return int(season[:4]) + 1


def season_label(end_year):
    return f"{end_year - 1}-{str(end_year)[2:]}"


def season_days(season):
    y = int(season[:4])
    return dt.date(y, 10, 28), dt.date(y + 1, 4, 12)


# One school under two ESPN ids. LIU's games came under 6446, "LIU Brooklyn Liu Brooklyn", with no conference, in 30
# games of 2013-14 to 2018-19, so LIU was short of them and each read as a game against a non-D1 team (B331, Dec 22
# 2026). Every one is a game its own id does not hold. In 2011-12 and 2012-13 it is nine games, eight of them also
# there under 112358 (SAME_GAME).
TWO_IDS = {"6446": dict(id="112358", abbr="LIU", name="Long Island University Sharks", loc="Long Island University", color="50c9f7", alt="ffbf00", conf="19")}
# 2018-19 is left as published: ESPN has no box for LIU in the six, and with them counted 97.91% of that season's games
# have a box that adds up, under the 98% it needs to be on the site (config.BOX_GATE; 98.02% without them).
TWO_IDS_SEASONS = {f"{y}-{str(y + 1)[2:]}" for y in range(2011, 2018)}
# One game ESPN lists twice, under two event ids: {the copy left out: the one kept}. All of 2011-12 and 2012-13 (Jan 1
# 2027): the same two teams on the same day, and the NCAA has one game. Kept: the one with the full record, or the lower id.
SAME_GAME = {
    # 2011-12
    "400207381": "313150043", "400191303": "313230238", "400194836": "313232341", "400208221": "313272539",
    "313292572": "313282572", "400210981": "313290201", "313570062": "313560062", "400244536": "320612341",
    "400246323": "320642341", "400246922": "320672341", "400248320": "320692540", "400249179": "320700166",
    # 2012-13
    "400415451": "323142415", "400410588": "323142341", "400419037": "323142277", "400407374": "323140062",
    "400415453": "323160107", "400415426": "323172029", "400407101": "323210087", "400417376": "323210233",
    "400418739": "323220292", "400407900": "323220202", "400408151": "323232350", "400409227": "323232653",
    "400410622": "323242634", "400409230": "323250098", "400411653": "323253084", "400433038": "323260221",
    "400422764": "323262649", "400407414": "323260027", "400410635": "323260001", "400422923": "323272460",
    "400408525": "323270135", "400409458": "323270326", "400413338": "323280156", "400406444": "323282908",
    "400421642": "323280009", "400434594": "323280025", "400434699": "323292429", "400411142": "323500084",
    "400413111": "323500277", "400421236": "323562567", "400407214": "323570183", "400426560": "323570290",
    "400411408": "323572244", "400407992": "323572655", "400422055": "323572363", "400417339": "323572934",
    "400407221": "323572550", "400408397": "323572501", "400419108": "323580068", "400419060": "330402443",
    "400448735": "330652341", "400449922": "330712341", "400450082": "330720021",
}


def own_ids(season, e):
    """A schedule row with a school's second id (TWO_IDS) read as its own."""
    if season not in TWO_IDS_SEASONS or not any(t["id"] in TWO_IDS for t in e["teams"]):
        return e
    return dict(e, teams=[dict(t, **{k: TWO_IDS[t["id"]][k] for k in ("id", "abbr", "name", "conf")}) if t["id"] in TWO_IDS else t for t in e["teams"]])


# Each team's conference as it was, for the seasons where ESPN's own list is short (304 and 332 teams of 345 and 347)
# and its scoreboard gives some teams the conference they joined later (Eastern Kentucky in the WAC, the Great West's six schools elsewhere).
AS_PLAYED = os.path.join(os.path.dirname(os.path.abspath(__file__)), "seed", "conferences_as_played.json")


def as_played(season):
    with open(AS_PLAYED) as fh:
        return json.load(fh)["seasons"].get(season) or {}


def one_id(season, summary):
    """The summary with a school's second id (TWO_IDS) read as its own, in place. {id: its record} for the teams changed."""
    if season not in TWO_IDS_SEASONS:
        return {}
    comp = summary["header"]["competitions"][0]
    box = summary.get("boxscore") or {}
    hit = {}
    for x in comp["competitors"] + (box.get("players") or []) + (box.get("teams") or []) + (summary.get("plays") or []):
        t = x.get("team") or {}
        if t.get("id") in TWO_IDS:
            to = TWO_IDS[t["id"]]
            t["id"] = to["id"]
            hit[to["id"]] = to
    return hit


def event_row(e, key, conf=None):
    """One scoreboard event. `conf` is the season's team -> conference map (conferences()), used where
    the scoreboard leaves a team's conferenceId out (ESPN stopped sending it in Nov 2026)."""
    c = (e.get("competitions") or [{}])[0]
    status = e.get("status") or c.get("status") or {}
    teams = []
    for t in c.get("competitors") or []:
        tm = t.get("team") or {}
        teams.append({"id": tm.get("id"), "abbr": tm.get("abbreviation"), "name": tm.get("displayName"),
                      "conf": tm.get("conferenceId") or (conf or {}).get(tm.get("id")), "side": t.get("homeAway"), "score": t.get("score")})
    notes = " ".join(n.get("headline") or "" for n in c.get("notes") or [])
    row = {"id": e.get("id"), "date": key, "start": e.get("date"), "status": (status.get("type") or {}).get("name"),
           "stype": (e.get("season") or {}).get("type"), "neutral": bool(c.get("neutralSite")),
           "cflag": bool(c.get("conferenceCompetition")), "tourn": c.get("tournamentId"),
           "note": notes, "venue": (c.get("venue") or {}).get("id"), "pbp": c.get("playByPlayAvailable"), "teams": teams}
    row["confgame"] = conf_game(row["cflag"], teams)
    return row


FLAG_ALONE_UNTIL = "2025-26"


def conf_game(flag, teams, season=None):
    """A conference game: ESPN's flag, and both teams in the same conference. In 2024-25 and 2025-26 the
    flag never once marked two teams of different conferences (0 of 7,306 flagged finals), so the second
    half changes nothing there; since Nov 2026 ESPN sets the flag on every game, and it is what keeps
    Duke-Army a non-conference game. Through 2025-26 the flag stands alone: ESPN lists some teams of 2009-10
    and 2010-11 in a conference they joined later, and asking for one conference dropped 735 real conference
    games of those two seasons (Austin Peay read 1-1 in the OVC, not 11-7; the B319 gate caught it Dec 22 2026)."""
    if season and season <= FLAG_ALONE_UNTIL:
        return bool(flag) and len(teams) == 2
    cs = [t.get("conf") for t in teams]
    return bool(flag) and len(cs) == 2 and bool(cs[0]) and cs[0] == cs[1]


def conferences(season, seen=None, log=print, max_age_hours=20):
    """Every Division I team's conference for a season, {team id: conference id}, from ESPN's core API
    (one call for the conferences, one per conference for its teams: 33 calls, about 4 seconds).
    Kept in <season>/conferences.json and asked again after max_age_hours. The scoreboard used to carry
    it as team.conferenceId and stopped in Nov 2026; without it every game reads as two non-D1 teams
    and falls out of the stats. If ESPN can't be reached: the last copy, else what earlier rows recorded."""
    import re
    if as_played(season):
        return as_played(season)
    path = os.path.join(ROOT, season, "conferences.json")
    have = json.load(open(path)) if os.path.exists(path) else None
    if have and time.time() - have.get("fetched", 0) < max_age_hours * 3600:
        return have["teams"]
    base = f"{CORE}/seasons/{season_year(season)}/types/2/groups/50"
    try:
        kids = get(f"{base}/children?limit=100") or {}
        cids = [re.search(r"/groups/(\d+)", it["$ref"]).group(1) for it in kids.get("items") or []]
        teams = {}
        for cid in cids:
            for it in (get(f"{CORE}/seasons/{season_year(season)}/types/2/groups/{cid}/teams?limit=100") or {}).get("items") or []:
                teams[re.search(r"/teams/(\d+)", it["$ref"]).group(1)] = cid
        if len(teams) < 300:                  # D1 has had 347 to 365 teams since 2013-14
            raise RuntimeError(f"only {len(teams)} teams in {len(cids)} conferences")
    except Exception as ex:  # noqa
        log(f"::warning::ESPN's conference list for {season} failed ({type(ex).__name__}: {ex}); using the last copy")
        if have:
            return have["teams"]
        return {t["id"]: t["conf"] for d in sorted(seen or {}) for e in (seen or {})[d] for t in e["teams"] if t.get("conf")}
    os.makedirs(os.path.dirname(path), exist_ok=True)
    json.dump({"fetched": time.time(), "season": season, "teams": teams}, open(path + ".tmp", "w"), separators=(",", ":"))
    os.replace(path + ".tmp", path)
    log(f"{season}: {len(teams)} D1 teams in {len(set(teams.values()))} conferences")
    return teams


def repair(seen, conf, sure=False):
    """Rows already on disk that were swept while the scoreboard left out conferenceId: fill each D1
    team's conference from the map and work the conference-game flag out again. Rows that have their
    conference keep it, unless the map is that season's own list (sure: as_played()). Returns how many rows changed."""
    n = 0
    for evs in seen.values():
        for e in evs:
            before = ([t.get("conf") for t in e["teams"]], e.get("confgame"))
            for t in e["teams"]:
                if sure:
                    t["conf"] = conf.get(t.get("id"))
                elif not t.get("conf") and conf.get(t.get("id")):
                    t["conf"] = conf[t["id"]]
            e.setdefault("cflag", bool(e.get("confgame")))
            e["confgame"] = conf_game(e["cflag"], e["teams"])
            n += before != ([t.get("conf") for t in e["teams"]], e["confgame"])
    return n


# Finals ESPN has and its scoreboard leaves out (B332, Dec 22 2026). On March 14, 2017 groups=50 lists four games; the
# two First Four games are only in the NCAA tournament's own list (groups=100) and the eight NIT games in none, so all
# 20 teams were a game short. Each answers by id.
MISSED = {"2016-17": {"2017-03-14": ["400946444", "400946453", "400946457", "400946458", "400946461", "400946463", "400946466", "400946468", "400946471", "400946473"]}}
# NCAA tournament and NIT finals of the finished seasons, by ESPN's tournament id (22 and 21): season.py stops on fewer.
# 2020 had neither; in 2021 VCU-Oregon was not played and the NIT had 16 teams.
POSTSEASON = {f"{y}-{str(y + 1)[2:]}": (67, 31) for y in range(2010, 2026)}
POSTSEASON.update({"2009-10": (64, 31), "2019-20": (0, 0), "2020-21": (66, 16)})


def short_of(season, fin):
    """What a finished season's finals lack of the NCAA tournament and the NIT, in words; "" when they are all there."""
    n = [sum(str(e.get("tourn")) == t for e in fin) for t in ("22", "21")]
    return ", ".join(f"{have} of {want} {name} games" for have, want, name in zip(n, POSTSEASON.get(season, (0, 0)), ("NCAA tournament", "NIT")) if have < want)


def scoreboard(day):
    out = get(f"{SITE}/scoreboard?groups=50&limit=400&dates={day:%Y%m%d}") or {}
    if (3, 10) <= (day.month, day.day) <= (4, 12):         # the NCAA tournament's own list too
        have = {e.get("id") for e in out.get("events") or []}
        more = get(f"{SITE}/scoreboard?groups=100&limit=400&dates={day:%Y%m%d}") or {}
        out["events"] = (out.get("events") or []) + [e for e in more.get("events") or [] if e.get("id") not in have]
    return out


def add_missed(season, seen, log=print, ask=True):
    """Put MISSED's games into the season's days, each row read from the game's own summary. ask: file a summary not on
    disk yet; without it only those on disk are read (season.py, so an older days.json needs no rewriting)."""
    todo = [(d, g) for d, gs in MISSED.get(season, {}).items() for g in gs if g not in {e["id"] for e in seen.get(d, [])}]
    if not todo:
        return 0
    conf = {t["id"]: t["conf"] for d in sorted(seen) for e in seen[d] for t in e["teams"] if t.get("conf")}
    os.makedirs(os.path.join(ROOT, season, "raw"), exist_ok=True)
    meta, n = CP.load_meta(season_dir(season)), 0
    for day, gid in todo:
        p = raw_path(season, gid)
        raw = summary(gid) if ask and not os.path.exists(p) else None
        if raw is not None:
            _write(p, raw)
            CP.record(meta, gid, loads(raw), p)
        elif not os.path.exists(p):
            log(f"::warning::{season}: no summary of {gid} ({day}) on disk" + (" and ESPN did not answer" if ask else ""))
            continue
        s = read_raw(season, gid)
        h, c = s["header"], s["header"]["competitions"][0]
        e = {"id": gid, "date": c.get("date"), "season": h.get("season"),
             "competitions": [dict(c, notes=[{"headline": h.get("gameNote")}], venue=(s.get("gameInfo") or {}).get("venue"))]}
        seen.setdefault(day, []).append(event_row(e, day, conf))
        n += 1
    if ask:
        CP.save_meta(season_dir(season), meta)
    log(f"{season}: {n} of {len(todo)} games ESPN's scoreboard leaves out added")
    return n


def sweep(season, through=None, refetch_days=3, log=print):
    """Every event of a season, by US Eastern game date. A day is asked again while it is under
    refetch_days old, or while it is empty or any of its games is not settled (final, postponed, canceled...), up to
    PROVISIONAL_DAYS: Nov 19 2026 was stored with every game SCHEDULED after two failed pulls, and the
    Mac never asked for it again until Dec 2."""
    sdir = os.path.join(ROOT, season)
    os.makedirs(sdir, exist_ok=True)
    path = os.path.join(sdir, "days.json")
    seen = json.load(open(path)) if os.path.exists(path) else {}
    start, end = season_days(season)
    today = through or dt.date.today()
    end = min(end, today)
    days = [start + dt.timedelta(n) for n in range((end - start).days + 1)]
    # A day with no games at all is asked again too: ESPN answered Nov 30 to Dec 2 2026 with nothing, the Mac took that as
    # settled, and 151 games were missing from its copy until Dec 29. A real day off costs one small request a run.
    open_ = {k for k, evs in seen.items() if not evs or any(e["status"] not in SETTLED for e in evs)}
    todo = [d for d in days if d.isoformat() not in seen or (today - d).days < refetch_days
            or (d.isoformat() in open_ and (today - d).days < PROVISIONAL_DAYS)]

    conf = conferences(season, seen, log)

    def one(d):
        evs = [event_row(e, d.isoformat(), conf) for e in scoreboard(d).get("events", []) if e.get("id")]
        return d.isoformat(), evs

    with cf.ThreadPoolExecutor(WORKERS) as ex:
        for key, evs in ex.map(one, todo):
            seen[key] = evs
    add_missed(season, seen, log)
    fixed = repair(seen, conf, sure=bool(as_played(season)))
    if fixed:
        log(f"{season}: {fixed} stored rows given their conference back")
    tmp = path + ".tmp"
    json.dump(seen, open(tmp, "w"), separators=(",", ":"))
    os.replace(tmp, path)
    n = sum(len(v) for v in seen.values())
    log(f"{season}: {len(seen)} days, {n} events ({len(todo)} days asked)")
    return seen


def raw_path(season, gid):
    return os.path.join(ROOT, season, "raw", f"{gid}.json.gz")


def read_raw(season, gid):
    with gzip.open(raw_path(season, gid), "rb") as fh:
        return loads(fh.read())


def finals(seen):
    return [e for d in sorted(seen) for e in seen[d] if e["status"] == FINAL and e["id"] not in SAME_GAME]


def season_dir(season):
    return os.path.join(ROOT, season)


def _t(iso):
    return dt.datetime.fromisoformat(iso)


def failing_games(season):
    """Games the last build of this season failed on the play-by-play gate (its games table), if there is one."""
    home = os.environ.get("COLLEGE_HOME") or os.path.expanduser("~/Basketball-Savant/out/cbb")
    try:
        import pandas as pd
        G = pd.read_pickle(os.path.join(home, "rebuilt", season, "games.pkl"))
        return set(G.loc[~G["pbp_ok"].astype(bool), "gid"].astype(str))
    except Exception:  # noqa
        return set()


def schedule(e, m, failing, today):
    """(why, interval in hours) of the re-fetch rule for a final held, or None past every window."""
    age = (today - dt.date.fromisoformat(e["date"])).days
    if age < RECENT_DAYS:
        return "recent", 0
    if age < PROVISIONAL_DAYS and (CP.provisional(m.get("holds") or {}) or e["id"] in failing):
        return "unfinished", PROVISIONAL_EVERY_H
    return "weekly", WEEKLY_H


def due(season, seen, meta=None, now=None, failing=None, wanted=()):
    """{gid: why} for every final held here that the rule says to ask ESPN for again now. `wanted`: ids
    asked for by name (the Mac's check, a workflow input), always due."""
    now = now or dt.datetime.now(dt.timezone.utc)
    today = now.astimezone(_ET).date() if _ET else now.date()
    meta = load_known(season) if meta is None else meta
    failing = failing_games(season) if failing is None else failing
    out = {}
    for e in finals(seen):
        p = raw_path(season, e["id"])
        if not os.path.exists(p):
            continue
        if e["id"] in wanted:
            out[e["id"]] = "asked for"
            continue
        m = CP.known(meta, e["id"], p)
        why, every = schedule(e, m, failing, today)
        if now - _t(m["fetched"]) >= dt.timedelta(hours=every):
            out[e["id"]] = why
    return out


def overdue(season, seen, meta=None, now=None, failing=None):
    """[(gid, why, hours since it was fetched or asked for)] for every final whose re-fetch is more than OVERDUE_H past its interval,
    or that was asked for by name (raw-meta "wanted") and not fetched since."""
    now = now or dt.datetime.now(dt.timezone.utc)
    today = now.astimezone(_ET).date() if _ET else now.date()
    meta = load_known(season) if meta is None else meta
    failing = failing_games(season) if failing is None else failing
    late = []
    for e in finals(seen):
        p = raw_path(season, e["id"])
        if not os.path.exists(p):
            continue
        m = CP.known(meta, e["id"], p)
        last = _t(m["fetched"])
        if m.get("wanted") and _t(m["wanted"]) > last and now - _t(m["wanted"]) > dt.timedelta(hours=OVERDUE_H):
            late.append((e["id"], "asked for", round((now - _t(m["wanted"])).total_seconds() / 3600, 1)))
            continue
        why, every = schedule(e, m, failing, today)
        if now - last > dt.timedelta(hours=every + OVERDUE_H):
            late.append((e["id"], why, round((now - last).total_seconds() / 3600, 1)))
    return late


try:
    from zoneinfo import ZoneInfo
    _ET = ZoneInfo("America/New_York")
except Exception:  # noqa
    _ET = None


def load_known(season):
    return CP.load_meta(season_dir(season))


def keep(season, meta, gid, raw, log=print):
    """ESPN's copy `raw` of a final already held: kept if it differs and does not hold less. Returns
    "same", "changed" or "kept, held less". On the Mac the replaced copy goes to raw-replaced/."""
    p, sd = raw_path(season, gid), season_dir(season)
    s = loads(raw)
    old = CP.known(meta, gid, p)
    fp, _ = CP.fingerprint(s)
    if fp == old["fp"]:
        old["fetched"] = CP.now_iso()
        old.pop("kept", None)
        return "same"
    why = CP.less(CP.holds(s), old["holds"])
    if why:
        old["fetched"] = CP.now_iso()
        old["kept"] = why
        log(f"{season} {gid}: ESPN's copy holds less ({why}); ours kept")
        return "kept, held less"
    if not os.environ.get("GITHUB_ACTIONS"):
        os.makedirs(os.path.join(sd, "raw-replaced"), exist_ok=True)
        os.replace(p, os.path.join(sd, "raw-replaced", f"{gid}.{old['fp']}.json.gz"))
    _write(p, raw)
    CP.record(meta, gid, s, p)
    meta[gid].pop("kept", None)
    return "changed"


def _write(p, raw):
    with open(p + ".tmp", "wb") as fh:
        fh.write(gzip.compress(raw, 6, mtime=0))
    os.replace(p + ".tmp", p)


def summary(gid):
    """ESPN's summary of one game, or None if it failed (Refused is raised: rung 2 watches for it)."""
    try:
        return fetch(f"{SITE}/summary?event={gid}")
    except Refused:
        raise
    except RuntimeError:
        return None


def pull_summaries(season, seen, log=print, wanted=(), refetch=True):
    """Every final not yet on disk, then every final the re-fetch rule says is due (due()), through keep().
    A failed re-fetch keeps the copy and its time. Returns (fetched new, missing)."""
    os.makedirs(os.path.join(ROOT, season, "raw"), exist_ok=True)
    sd = season_dir(season)
    meta = CP.load_meta(sd)
    wanted = set(map(str, wanted))
    new = [e["id"] for e in finals(seen) if not os.path.exists(raw_path(season, e["id"]))]
    again = due(season, seen, meta, wanted=wanted) if refetch else {}
    asked = CP.now_iso()
    for g in wanted & set(again):
        meta[g]["wanted"] = asked
    log(f"{season}: {len(new)} summaries to fetch, {len(again)} to ask again ({', '.join(f'{v} {n}' for v, n in sorted(_count(again.values()).items()))})")
    t0, done, missing = time.time(), 0, 0
    stats = {"same": 0, "changed": 0, "kept, held less": 0, "failed": 0}
    todo = new + sorted(again)
    for i in range(0, len(todo), 300):
        while os.path.exists(LOCK):           # NBA Savant's Mac jobs come first
            log("publish lock held; waiting")
            time.sleep(60)
        with cf.ThreadPoolExecutor(WORKERS) as ex:
            for gid, raw in zip(todo[i:i + 300], ex.map(summary, todo[i:i + 300])):
                if gid not in again:                       # a final not on disk yet
                    if raw is None:
                        missing += 1
                        continue
                    p = raw_path(season, gid)
                    _write(p, raw)
                    CP.record(meta, gid, loads(raw), p)
                    done += 1
                elif raw is None:
                    stats["failed"] += 1
                else:
                    stats[keep(season, meta, gid, raw, log)] += 1
        CP.save_meta(sd, meta)
        log(f"{season}: {done}/{len(new)} new ({time.time() - t0:.0f}s, {missing} missing); asked again: "
            + ", ".join(f"{k} {v}" for k, v in stats.items()))
    CP.save_meta(sd, meta)
    return done, missing


def _count(xs):
    c = {}
    for x in xs:
        c[x] = c.get(x, 0) + 1
    return c


def manifest(season, seen=None):
    """{gid: fingerprint} of every final held here, from raw-meta.json (filled in from the files)."""
    sd = season_dir(season)
    seen = seen if seen is not None else json.load(open(os.path.join(sd, "days.json")))
    meta, out = CP.load_meta(sd), {}
    n = len(meta)
    for e in finals(seen):
        p = raw_path(season, e["id"])
        if os.path.exists(p):
            out[e["id"]] = CP.known(meta, e["id"], p)["fp"]
    if len(meta) != n or any(meta[g].get("mtime") is None for g in out):
        CP.save_meta(sd, meta)
    return out


def write_manifest(path, season, games):
    """One game a line, sorted, so a day's commit of it is a small diff."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    body = ",\n".join(f'  "{g}": "{games[g]}"' for g in sorted(games))
    tmp = path + ".tmp"
    with open(tmp, "w") as fh:
        fh.write('{"season": "%s", "generated": "%s", "games": {\n%s\n}}\n' % (season, CP.now_iso(), body))
    os.replace(tmp, path)


if __name__ == "__main__":
    cmd = sys.argv[1]
    logf = lambda m: print(time.strftime("%H:%M:%S"), m, flush=True)  # noqa: E731
    # CBB_REFETCH: game ids to ask ESPN for again whatever the rule says (the Mac's check, a workflow input)
    wanted = (os.environ.get("CBB_REFETCH") or "").replace(",", " ").split()
    for s in sys.argv[2:]:
        if cmd == "missed":
            days = os.path.join(season_dir(s), "days.json")
            seen = json.load(open(days))
            if add_missed(s, seen, logf):
                json.dump(seen, open(days + ".tmp", "w"), separators=(",", ":"))
                os.replace(days + ".tmp", days)
            continue
        seen = sweep(s, log=logf)
        if cmd == "pull":
            pull_summaries(s, seen, log=logf, wanted=wanted)
