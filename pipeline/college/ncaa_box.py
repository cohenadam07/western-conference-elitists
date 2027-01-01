"""
ncaa_box.py — the NCAA's box scores for 2011-12 and 2012-13, where ESPN's are blank.

ESPN has no player stats for about one Division I game in eight of those two seasons (its box scores add up in 87.2% and
86.6% of games; the site needs 98%, config.BOX_GATE), so the site skipped both. SportsDataverse publishes the NCAA's own
box scores for every game of them as release files, under CC BY 4.0. This module downloads those files and nothing
else: it never asks the NCAA's site for anything. Adam's yes: Jan 1 2027, with credit on the page.

    Data: SportsDataverse (sportsdataverse.org), CC BY 4.0. https://github.com/sportsdataverse/sportsdataverse-data/releases

    python3 espn_cbb.py pull 2011-12       first: the schedule and ESPN's box scores
    python3 ncaa_box.py pull 2011-12       then: the NCAA's, matched to ESPN's games, teams and players
    python3 ncaa_box.py classes 2011-12    after the season is built: Fr, So, Jr or Sr from the NCAA's rosters for men ESPN has none for

Written to <ESPN cache>/<season>/ncaa/: the two files as downloaded, and box.json.gz, the only one normalize.py reads.
The downloads are pinned by SHA-256 (FILES): a file that changed upstream stops the pull.

The rules (fill()):
  * ESPN's box stays wherever it adds up to ESPN's own final for both Division I teams, as in every other season. In 17
    of those games the NCAA's page has another final, never with another winner; one of those pages stops early (Colorado v
    Colorado State, 70-61, where the NCAA's lines are 42-22). ESPN's stands in all of them.
  * Otherwise the NCAA's lines are used for the teams ESPN's box fails, only where they add up to the NCAA's own final and
    to a whole game's minutes, and the game takes that final: ESPN scored some of these games 0-0 and a few others wrong.
  * Where neither adds up the game is left as ESPN has it and fails the box gate, as in every other season.
  * Counting stats are the NCAA's box score. Its minutes come from the play-by-play and run a few seconds short, so each
    team's are scaled to the game's length (200, and 25 more an overtime), in whole minutes as
    ESPN's are. Against ESPN's good boxes 85% are within a minute.
  * ESPN marks no starters in one good box of seven, or four of them. There the five the NCAA's play-by-play opens with are
    the starters, where they hold every man ESPN did mark. Against ESPN's full fives 99% of the men are the same.
  * Games ESPN's schedule leaves out (most of the CollegeInsider.com and CBI tournaments, which it has in the seasons
    around these) are added from the NCAA's schedule, under the NCAA's game number (EXTRA).
  * A few NCAA pages hold men of another team or only shirt numbers. A side is not used where men ESPN never lists on that
    team score over a tenth of its points (OTHERS), or a line that scored has no name; a nameless line that did not score,
    and a man nobody has who did nothing but sit in the minutes, are left out.
  * A player is ESPN's man of that team by the lines the two sources share in games both have, or by name; one nobody can
    place is kept under an id of his own (x<team>-<name>, as normalize.fill_missing does) and never guessed at.
"""
import concurrent.futures as cf
import datetime as dt
import gzip
import hashlib
import json
import os
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from difflib import SequenceMatcher

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import espn_cbb as E  # noqa: E402

RELEASE = "https://github.com/sportsdataverse/sportsdataverse-data/releases/download"
SOURCE = "SportsDataverse"            # what the page credits, in index.json on each of these seasons (build.tracked)
CREDIT = "SportsDataverse (sportsdataverse.org), CC BY 4.0"
SEED = os.path.join(HERE, "seed", "ncaa_box.json")
with open(SEED) as _fh:
    _SEED = json.load(_fh)
FILES = _SEED["files"]         # {season: {release: [file, sha256]}}
SEASONS = tuple(FILES)
ROSTERS = _SEED["rosters"]     # {season: [file, sha256]}
NAMES = _SEED["names"]         # {season: {"<ESPN team>|<NCAA name>": ESPN id or ""}}: the matches made by hand, each with a reason in "why"
STAT = ("pts", "fgm", "fga", "fg3m", "fg3a", "ftm", "fta", "oreb", "dreb", "ast", "tov", "stl", "blk", "pf")
THEIRS = ("pts", "fgm", "fga", "tpm", "tpa", "ftm", "fta", "orb", "drb", "ast", "tov", "stl", "blk", "pf")
COLS = ("name", "min") + STAT + ("starter",)
SAME = tuple(i for i, k in enumerate(STAT) if k != "pf")          # fouls differ between the sources in 1 line of 90
CBI_CHAMPION = {"2011-12": "221", "2012-13": "2541"}              # Pittsburgh, Santa Clara: the CBI is the bracket he won


def folder(season):
    return os.path.join(E.ROOT, season, "ncaa")


def spelled(name, clean):
    """A name to show for a man only the NCAA has."""
    return clean if isinstance(clean, str) and clean.strip() else " ".join(w.capitalize() for w in re.split(r"[. ]+", str(name)) if w)


def _tid(v):
    s = str(v).replace(".0", "")
    return s if s.isdigit() else None


def key(name):
    """A name as both sources can spell it: no accents, suffix, punctuation or case."""
    s = unicodedata.normalize("NFKD", str(name or "")).encode("ascii", "ignore").decode().lower().replace(".", " ").replace(",", " ")
    return re.sub(r"[^a-z]", "", re.sub(r"\b(jr|sr|ii|iii|iv|v)\b", " ", s))


def parts(name):
    s = unicodedata.normalize("NFKD", str(name or "")).encode("ascii", "ignore").decode().lower().replace(".", " ").replace(",", " ")
    w = [re.sub(r"[^a-z]", "", x) for x in re.sub(r"\b(jr|sr|ii|iii|iv|v)\b", " ", s).split()]
    w = [x for x in w if x]
    return (w[0], "".join(w[1:])) if len(w) > 1 else ("", w[0] if w else "")


def alike(a, b):
    """How sure two spellings are one man, 0 to 1: the whole name, or the same surname with a first name that starts alike."""
    ka, kb = key(a), key(b)
    if ka == kb:
        return 1.0
    (fa, la), (fb, lb) = parts(a), parts(b)
    if fa and (fa, la) == (lb, fb):
        return 0.98                         # some of the NCAA's are written surname first
    r = SequenceMatcher(None, ka, kb).ratio()
    if la == lb and la:
        if fa and fb and (fa[0] == fb[0]):
            return max(r, 0.93)
        return max(r, 0.80)
    if fa == fb and fa and (la in lb or lb in la):
        return max(r, 0.90)
    return r


# ---------------------------------------------------------------- pull

def download(season, log=print):
    d = folder(season)
    os.makedirs(d, exist_ok=True)
    out = {}
    for kind, (name, sha) in FILES[season].items():
        p = os.path.join(d, name)
        if not os.path.exists(p):
            raw = E.fetch(f"{RELEASE}/{kind}/{name}", timeout=300)
            if raw is None:
                raise SystemExit(f"{season}: {name} is not in SportsDataverse's release any more")
            with open(p + ".tmp", "wb") as fh:
                fh.write(raw)
            os.replace(p + ".tmp", p)
        h = hashlib.sha256()
        with open(p, "rb") as fh:
            for part in iter(lambda: fh.read(1 << 20), b""):
                h.update(part)
        if h.hexdigest() != sha:
            raise SystemExit(f"{season}: {name} is not the file this was built and checked on ({h.hexdigest()}); nothing written")
        out[kind] = p
    log(f"{season}: {len(out)} files from SportsDataverse, checksums right")
    return out


def read_games(season, files):
    """The NCAA's games from the files: {contest: {date, names, teams, final, ot, lines, shown}}; a side is "home" or "away"."""
    import pandas as pd
    sch = pd.read_parquet(files["ncaa_mbb_schedule"]).drop_duplicates("contest_id")
    box = pd.read_parquet(files["ncaa_mbb_player_box"])
    pbp = pd.read_parquet(files["ncaa_mbb_pbp"], columns=["contest_id", "period", "game_seconds"] + [f"{s}_{i}" for s in ("home", "away") for i in range(1, 6)])
    period = pbp.groupby("contest_id").period.max().to_dict()
    first = pbp[pbp.period == 1].drop_duplicates("contest_id").set_index("contest_id")
    first = {c: {s: {getattr(r, f"{s}_{i}") for i in range(1, 6)} - {None} for s in ("home", "away")} for c, r in zip(first.index, first.itertuples())}
    out = {}
    for r in sch.itertuples():
        out[str(r.contest_id)] = dict(date=dt.datetime.strptime(r.game_date, "%m/%d/%Y").date().isoformat(), names={"home": r.home, "away": r.away},
                                      teams={}, final={"home": int(r.home_score), "away": int(r.away_score)}, ot=max(0, int(period.get(r.contest_id, 2)) - 2),
                                      lines={"home": [], "away": []}, shown={})
    for r in box.itertuples():
        g = out.get(str(r.contest_id))
        if g is None:
            continue
        g["teams"] = {"home": _tid(r.home_espn_team_id), "away": _tid(r.away_espn_team_id)}
        side = "home" if r.team == g["names"]["home"] else "away"
        st = [int(getattr(r, k) or 0) for k in THEIRS]
        mins = float(r.mins or 0)
        if not (mins or any(st)):
            continue
        g["shown"][r.player] = spelled(r.player, r.clean_name)
        g["lines"][side].append([r.player, round(mins, 3)] + st + [int(r.player in (first.get(r.contest_id) or {}).get(side, ()))])
    return out


def match_games(games, fin, d1):
    """{ESPN game id: (contest, {ESPN team id: side})}. A game is the same where its Division I teams are and the dates are
    within a day. Two ESPN rows for one game must be settled in espn_cbb.SAME_GAME first."""
    by = defaultdict(list)
    for c, g in games.items():
        for t in set(g["teams"].values()) - {None}:
            by[t].append(c)
    out, taken, twice = {}, {}, []
    for e in fin:
        ids = [t["id"] for t in e["teams"]]
        ours = [t for t in ids if t in d1]
        day = dt.date.fromisoformat(e["date"])
        if not ours:
            continue
        near = []
        for c in by.get(ours[0], []):
            g = games[c]
            off = abs((dt.date.fromisoformat(g["date"]) - day).days)
            theirs = {t for t in g["teams"].values() if t}
            other = [t for t in ids if t != ours[0]][0]
            rest = theirs - {ours[0]}
            if off <= 1 and (rest == {other} or not rest or (other not in d1 and not rest & d1)):
                near.append((not rest and other in d1, off, c))
        if not near:
            continue
        c = min(near)[2]
        if c in taken:
            twice.append((taken[c], e["id"]))
            continue
        taken[c] = e["id"]
        side = {t: s for s, t in games[c]["teams"].items() if t in ids}
        for t in ids:                       # the side whose ESPN id the files leave out is the other one
            if t not in side:
                side[t] = ({"home", "away"} - set(side.values())).pop()
        out[e["id"]] = (c, side)
    if twice:
        raise SystemExit(f"one game under two ESPN ids, not in espn_cbb.SAME_GAME: {twice[:20]}")
    return out


OTHERS = 0.10


def usable(d, rec, team):
    """Whether the NCAA's lines for a team can stand: they add up to its final, and they are that team's men."""
    lines = rec["lines"].get(team) or []
    if not lines or sum(x[2] for x in lines) != rec["final"][team] or any(x[2] and not key(x[0]) for x in lines):
        return False
    want = 200 + 25 * rec["ot"]
    if abs(sum(x[1] for x in lines) - want) > 0.1 * want:          # a page that stops early, or has no minutes
        return False
    return sum(x[2] for x in lines if f"{team}|{x[0]}" not in d["names"]) <= OTHERS * rec["final"][team]


def adds_up(g, side):
    return bool(g["lines"][side]) and sum(x[2] for x in g["lines"][side]) == g["final"][side]


def espn_rows(season, e):
    """ESPN's own box for a game: {team: [(id, name, played, the line)]}, and its final."""
    import normalize as N
    g = N.normalize(E.read_raw(season, e["id"]), e["id"], e, season, ncaa=False)
    rows = defaultdict(list)
    for p in g["players"]:
        rows[p["team"]].append((p["eid"], p["name"], not p["dnp"], tuple(int(p[k]) for k in STAT)))
    return rows, {t: v["score"] for t, v in g["teams"].items()}


def match_names(season, games, pairs, boxes, log=print):
    """{"<team>|<NCAA name>": ESPN id} for a season. First the lines: in games where both boxes add up, whose whole line is
    his? Then the name. Two NCAA spellings may be one man; two ESPN men are never joined here."""
    on = defaultdict(dict)                  # team -> {ESPN id: name}
    votes, seen = defaultdict(Counter), Counter()
    together = defaultdict(set)
    for gid, (c, side) in pairs.items():
        g, (rows, score) = games[c], boxes[gid]
        for t, s in side.items():
            for i, n, _, _ in rows.get(t, []):
                on[t].setdefault(i, n)
            for x in g["lines"][s]:
                together[(t, x[0])].add(gid)
            played = [r for r in rows.get(t, []) if r[2]]
            if not adds_up(g, s) or sum(r[3][0] for r in played) != score.get(t) or score.get(t) != g["final"][s]:
                continue
            for x in g["lines"][s]:
                line = tuple(x[2:2 + len(STAT)])
                if sum(line) < 4:
                    continue
                hit = [r[0] for r in played if all(r[3][k] == line[k] for k in SAME)]
                seen[(t, x[0])] += 1
                if len(hit) == 1:
                    votes[(t, x[0])][hit[0]] += 1
    out, how, left = {}, Counter(), []
    hand = NAMES.get(season, {})
    for t, n in sorted(together):
        k = f"{t}|{n}"
        names = on.get(t, {})
        if k in hand:
            if hand[k]:
                out[k] = hand[k]
            how["by hand"] += 1
            continue
        v = votes[(t, n)].most_common(2)
        best = v[0] if v else (None, 0)
        sure = best[1] >= 2 and best[1] >= 0.6 * seen[(t, n)] and (len(v) < 2 or best[1] >= 3 * v[1][1])
        by_name = sorted(((alike(n, m), i) for i, m in names.items()), reverse=True)[:2]
        top = by_name[0] if by_name else (0, None)
        clear = len(by_name) < 2 or top[0] - by_name[1][0] >= 0.03
        if sure and alike(n, names[best[0]]) >= 0.5:
            out[k], h = best[0], "his lines and name"
        elif sure and best[1] >= 4:
            out[k], h = best[0], "his lines alone"
            left.append((k, "lines alone", names[best[0]], best[1], seen[(t, n)]))
        elif top[0] >= 0.90 and clear:
            out[k], h = top[1], "name"
        else:
            h = "nobody"
            left.append((k, "nobody", names.get(top[1]), round(top[0], 2), len(together[(t, n)])))
        how[h] += 1
    log(f"{season}: {len(together)} NCAA names matched: " + ", ".join(f"{v} {k}" for k, v in how.most_common()))
    return out, left


def extra_rows(season, games, pairs, seen, d1):
    """The NCAA's Division I games ESPN's schedule leaves out, as schedule rows and as summaries with no box in them."""
    used = {c for c, _ in pairs.values()}
    team, conf = {}, {}
    for day in sorted(seen):
        for e in seen[day]:
            for t in e["teams"]:
                team[t["id"]] = t
                conf[t["id"]] = t.get("conf")
    todo = {c: g for c, g in games.items() if c not in used and set(g["teams"].values()) <= d1}
    boss = {}                               # the two small tournaments: which games connect to which

    def top(x):
        while boss.setdefault(x, x) != x:
            x = boss[x]
        return x
    for g in todo.values():
        a, b = g["teams"].values()
        boss[top(a)] = top(b)
    out = []
    for c, g in sorted(todo.items()):
        h, a = g["teams"]["home"], g["teams"]["away"]
        if g["date"][5:7] not in ("03", "04"):
            raise SystemExit(f"{season}: the NCAA has {g['names']} on {g['date']} and ESPN does not: settle it first")
        note, tourn = ("CBI TOURNAMENT", "11") if top(h) == top(CBI_CHAMPION[season]) else ("CIT", "35")      # as ESPN has them
        head = [dict(team[t], side=s, score=str(g["final"][s])) for t, s in ((h, "home"), (a, "away"))]
        row = {"id": c, "date": g["date"], "start": None, "status": E.FINAL, "stype": 3, "neutral": False, "cflag": False, "tourn": tourn,
               "note": note, "venue": None, "pbp": False, "teams": head, "confgame": False, "src": "ncaa"}
        out.append((row, {"header": {"id": c, "competitions": [{"neutralSite": False, "conferenceCompetition": False, "competitors": [
            {"homeAway": s, "score": str(g["final"][s]), "team": {"id": t}} for t, s in ((h, "home"), (a, "away"))]}]}}))
    return out


def pull(season, log=print):
    d1 = set(E.as_played(season))
    games = read_games(season, download(season, log))
    path = os.path.join(E.ROOT, season, "days.json")
    seen = json.load(open(path))
    for day in seen:                        # our own earlier extras out first, so a second pull is the same as the first
        seen[day] = [e for e in seen[day] if e.get("src") != "ncaa"]
    fin = [E.own_ids(season, e) for e in E.finals(seen) if os.path.exists(E.raw_path(season, e["id"]))]
    pairs = match_games(games, fin, d1)
    team = {}
    extra = extra_rows(season, games, pairs, seen, d1)
    todo = [e for e in fin if e["id"] in pairs]
    with cf.ProcessPoolExecutor() as ex:
        boxes = dict(zip([e["id"] for e in todo], ex.map(espn_rows, [season] * len(todo), todo, chunksize=100)))
    for row, s in extra:
        c = row["id"]
        pairs[c] = (c, {t: sd for sd, t in games[c]["teams"].items()})
        boxes[c] = ({}, {})
        for x in s["header"]["competitions"][0]["competitors"]:
            x["team"].update(_team(season, fin, x["team"]["id"], team))
        seen.setdefault(row["date"], []).append(row)
        E._write(E.raw_path(season, c), json.dumps(s, sort_keys=True).encode())
    names, left = match_names(season, games, pairs, boxes, log)
    shown = {f"{t}|{x[0]}": games[c]["shown"][x[0]] for c, side in pairs.values() for t, s in side.items() for x in games[c]["lines"][s] if f"{t}|{x[0]}" not in names}
    doc = {"season": season, "credit": CREDIT, "cols": list(COLS), "extra": sorted(r["id"] for r, _ in extra), "names": names, "shown": shown, "games": {
        gid: {"contest": c, "ot": games[c]["ot"], "final": {t: games[c]["final"][s] for t, s in side.items()}, "lines": {t: games[c]["lines"][s] for t, s in side.items()}}
        for gid, (c, side) in sorted(pairs.items())}}
    with open(os.path.join(folder(season), "box.json.gz") + ".tmp", "wb") as fh:
        fh.write(gzip.compress(json.dumps(doc, sort_keys=True, separators=(",", ":")).encode(), 6, mtime=0))
    os.replace(os.path.join(folder(season), "box.json.gz") + ".tmp", os.path.join(folder(season), "box.json.gz"))
    json.dump(left, open(os.path.join(folder(season), "unsure.json"), "w"), indent=0)
    with open(path + ".tmp", "w") as fh:
        json.dump(seen, fh, separators=(",", ":"))
    os.replace(path + ".tmp", path)
    log(f"{season}: {len(pairs)} games matched, {len(extra)} of them only the NCAA has; {len([e for e in fin if e['id'] not in pairs])} ESPN finals not in the NCAA's files")
    return doc


def _team(season, fin, tid, memo):
    """A team's names and colors, from ESPN's own summary of any game it played that season."""
    if tid not in memo:
        e = next(e for e in fin if tid in [t["id"] for t in e["teams"]])
        c = E.read_raw(season, e["id"])["header"]["competitions"][0]["competitors"]
        t = next(x["team"] for x in c if E.TWO_IDS.get(x["team"]["id"], {"id": x["team"]["id"]})["id"] == tid)
        memo[tid] = {k: t[k] for k in ("id", "abbreviation", "displayName", "location", "color", "alternateColor") if k in t}
    return memo[tid]


# ---------------------------------------------------------------- what normalize.py asks for

_DOC = {}


def doc(season):
    if season not in _DOC:
        p = os.path.join(folder(season), "box.json.gz")
        if not os.path.exists(p):
            raise SystemExit(f"{season}: no NCAA box scores on file ({p}); python3 ncaa_box.py pull {season}")
        with gzip.open(p, "rt") as fh:
            _DOC[season] = json.load(fh)
    return _DOC[season]


def lines_of(d, rec, team, flags):
    """One team's NCAA lines as normalize.py's player rows. flags: the men ESPN's box marks as starters."""
    rows = [dict(zip(d["cols"], x)) for x in rec["lines"][team]]
    rows = [r for r in rows if key(r["name"]) and (any(r[k] for k in STAT) or f"{team}|{r['name']}" in d["names"])]
    want, have = 200 + 25 * rec["ot"], sum(r["min"] for r in rows)
    k = want / have if have else 0.0
    top = want / 5
    out = []
    for r in rows:
        eid = d["names"].get(f"{team}|{r['name']}") or f"x{team}-{key(r['name'])}"
        out.append(dict({s: float(r[s]) for s in STAT}, eid=eid, name=d["shown"].get(f"{team}|{r['name']}", r["name"]), team=team, starter=eid in flags if flags else bool(r["starter"]), dnp=False, pos=None, jersey=None,
                        min=min(top, r["min"] * k), reb=float(r["oreb"] + r["dreb"]), src="ncaa"))
    return whole(one_each(out), want)


def whole(rows, want):
    """Minutes in whole numbers that still add to the game's, as in ESPN's boxes: the largest fractions are rounded up. The
    page's game logs hold whole minutes, so everything worked out from the logs is what the tables were worked out from."""
    top, left = want / 5, want - sum(int(r["min"]) for r in rows)
    for r in sorted(rows, key=lambda r: int(r["min"]) - r["min"]):
        up = left > 0 and r["min"] + 1e-9 < top and r["min"] > 0
        left -= up
        r["min"] = float(int(r["min"]) + up)
    return rows


def one_each(rows):
    """Two spellings of one man in one box are his one line."""
    at, out = {}, []
    for r in rows:
        q = at.get(r["eid"])
        if q is None:
            at[r["eid"]] = r
            out.append(r)
            continue
        for k in STAT + ("reb", "min"):
            q[k] += r[k]
        q["starter"] = q["starter"] or r["starter"]
    return out


def starters(d, rec, teams, players):
    """Mark the five where ESPN marks fewer. -> sides marked."""
    n = 0
    for t in teams:
        mine = {p["eid"]: p for p in players if p["team"] == t and not p["dnp"]}
        said = {i for i, p in mine.items() if p["starter"]}
        if not teams[t]["conf"] or len(said) >= 5:
            continue
        five = {d["names"].get(f"{t}|{x[0]}") for x in rec["lines"].get(t) or [] if x[-1]}
        if len(five) == 5 and five <= set(mine) and said <= five:
            for i in five:
                mine[i]["starter"] = True
            n += 1
    return n


def fill(season, gid, teams, players):
    """Put the NCAA's lines in, by the rules at the top, in place. -> {team: "ncaa"} for the sides it wrote."""
    if season not in SEASONS:
        return {}
    d = doc(season)
    rec = d["games"].get(str(gid))
    if rec is None:
        return {}
    done = _fill(d, rec, teams, players)
    starters(d, rec, teams, players)
    return done


def _fill(d, rec, teams, players):
    d1 = [t for t in teams if teams[t]["conf"]]
    good = {t: usable(d, rec, t) if teams[t]["conf"] else bool(rec["lines"].get(t)) and sum(x[2] for x in rec["lines"][t]) == rec["final"][t] for t in teams}
    espn = {t: sum(p["pts"] for p in players if p["team"] == t and not p["dnp"]) for t in teams}
    fine = {t: teams[t]["score"] > 0 and espn[t] == teams[t]["score"] for t in teams}
    need = [t for t in d1 if not fine[t]]
    agree = all(teams[t]["score"] == rec["final"][t] for t in teams)
    if not need or not all(good[t] for t in (need if agree else d1)):
        return {}
    if not agree:                           # the final changes, so ESPN's box for the other team goes with it
        fine = {t: fine[t] and teams[t]["score"] == rec["final"][t] for t in teams}
    done = {}
    for t in teams:
        if fine[t] or not good[t]:
            continue
        old = [p for p in players if p["team"] == t]
        flags = {p["eid"] for p in old if p["starter"]}
        new = lines_of(d, rec, t, flags if len(flags) == 5 else set())
        who = {p["eid"]: p for p in old}
        for p in new:
            q = who.get(p["eid"])
            if q:
                p.update(name=q["name"], pos=q["pos"], jersey=q["jersey"])
        on = {p["eid"] for p in new}
        players[:] = [p for p in players if p["team"] != t] + new + [dict(p, dnp=True, starter=False) for p in old if p["eid"] not in on and p["dnp"]]
        done[t] = "ncaa"
    if not agree:
        for t in teams:
            teams[t]["score"] = rec["final"][t]
    return done


def classes(season, log=print):
    """Adds to seed/classes_listed.json (identity.listed_class) each man of the built season who has no class, where the NCAA's roster of his own team
    lists one. A class ESPN gives is never touched: its count is the same in every season, the NCAA's holds back a man who sat out a year."""
    name, sha = ROSTERS[season]
    p = os.path.join(folder(season), name)
    if not os.path.exists(p):
        with open(p + ".tmp", "wb") as fh:
            fh.write(E.fetch(f"{RELEASE}/ncaa_mbb_team_rosters/{name}", timeout=300))
        os.replace(p + ".tmp", p)
    with open(p, "rb") as fh:
        if hashlib.sha256(fh.read()).hexdigest() != sha:
            raise SystemExit(f"{season}: {name} is not the file this was checked on; nothing written")
    import pandas as pd
    cbb = os.path.join(HERE, "..", "..", "public", "cbb")
    load = lambda *q: json.loads(gzip.decompress(open(os.path.join(*q), "rb").read()))  # noqa: E731
    box = pd.read_parquet(os.path.join(folder(season), FILES[season]["ncaa_mbb_player_box"][0]), columns=["team", "team_espn_team_id"]).dropna()
    tid = {t: str(int(v.mode()[0])) for t, v in box.groupby("team").team_espn_team_id}
    who, got = load(folder(season), "box.json.gz")["names"], {}
    r = pd.read_parquet(p)
    for t, man, cl in zip(r.team, r.player, r["class"]):
        e = who.get(f"{tid.get(t)}|{man}")
        if e and cl in ("Fr.", "So.", "Jr.", "Sr."):
            got[e, tid[t]] = cl[:2]
    d, full = load(cbb, "s", f"{season}.json.gz"), {str(t["id"]): t.get("full") or t["name"] for t in load(cbb, "teams", f"{season}.json.gz")["teams"]}
    i, n, t, c = (d["cols"].index(k) for k in ("id", "name", "team", "cls"))
    out = os.path.join(HERE, "seed", "classes_listed.json")
    with open(out, encoding="utf8") as fh:
        doc = json.load(fh)
    blank = [m for m in d["players"] if not m[c]]
    add = {str(m[i]): [got[str(m[i]), str(m[t])], m[n], full[str(m[t])]] for m in blank if (str(m[i]), str(m[t])) in got}
    doc["seasons"][season] = dict(sorted({**doc["seasons"].get(season, {}), **add}.items()))
    with open(out, "w", encoding="utf8") as fh:
        fh.write(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
    log(f"{season}: {len(blank)} men without a class, {len(add)} of them on the NCAA's rosters")


if __name__ == "__main__":
    import time
    if len(sys.argv) < 3 or sys.argv[1] not in ("pull", "classes"):
        raise SystemExit(__doc__)
    for s in sys.argv[2:]:
        {"pull": pull, "classes": classes}[sys.argv[1]](s, log=lambda m: print(time.strftime("%H:%M:%S"), m, flush=True))
