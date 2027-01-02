#!/usr/bin/env python3
"""
own_title.py: what each player adds to HIS OWN team's chance of this season's title (writes public/contract-value/own.json).

Championship value (title_value.py) asks what a player would do for a contender. This asks about the team he is on, this
season, from tonight: how often does it win the title as things stand, and how often without him?

  1. how good each team is   points a game against an average team, from here on:
                               w x (margin so far, schedule and home court taken out)  +  (1 - w) x TALENT x (its men's ratings last season)
                             w = games / (games + SETTLE), a win or loss by more than BLOWOUT counted as BLOWOUT. Then the men: one who missed games and is back adds what he was missed for; one who
                             is out now is out until the day ESPN expects him; one who is out for the season is out.
  2. what a man is worth     to it in a game: GAME x (points added per game) + MINUTES x (minutes / 48), measured on 50,536 games since
                             2005-06: how far a team's margin dropped when a man sat, by a rating that had not seen those games.
  3. the season, played out  RUNS times: the games left on the schedule, seeds by record (ties at random), the play-in, best-of-7
                             rounds, home court to the better record. Each team is really a little better or worse than it looks (OFF).
  4. the playoffs            KEEP of a team's strength still stands, and its best man counts again: STAR of the points a game he brings. The bench plays
                             less in May, so depth is worth less and a great player more: 401 series since 1997, and it held in each third of them.
                             What he brings here is read off his rating BEFORE this season (reputation): how his team has played already holds this
                             season's. Over 21 seasons stopped after 28, 34 and 55 games, that called conference winners better than this season's rating in
                             16 and champions in 13. Until Jan 1, 2027 the page read this season's and only the tests read last season's (B685).
  5. each team again         with -4 to +16 points a game taken away, the same luck in every run. The page reads a player's number off that curve.
                             A team's best man has a curve of his own (`first`): without him the next best is its best.

No fit, no trades still to come, no tiebreakers. Tested on every season since 2005-06 after 28 and 55 games (own_tests.json).

  python3 pipeline/basketball/contract_value/own_title.py            tonight (gate.py runs it), about 30 seconds
  python3 pipeline/basketball/contract_value/own_title.py schedule   what is left of the schedule, again from ESPN (tonight does it once a week)
  python3 pipeline/basketball/contract_value/own_title.py test       the tests, a minute and a half
"""
import collections
import concurrent.futures
import datetime as dt
import gzip
import json
import math
import multiprocessing
import os
import re
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import forecast as F  # noqa: E402
import injuries  # noqa: E402
import mix  # noqa: E402

OUT = os.path.join(F.ROOT, "public", "contract-value", "own.json")
SCHEDULE = os.path.join(HERE, "schedule.json")
TESTS = os.path.join(HERE, "own_tests.json")
REGULAR, PLAYOFF = (0.5177, 0.1568), (0.5728, 0.1482)      # chance the home team wins: 1 / (1 + e^-(home edge + so much a point)); gm/titles.py's own fits
SETTLE = 22              # games that say as much of a team as its men's ratings do
TALENT = 0.7             # of the points their ratings add up to
NEW = -1.5               # points per 100, for a man with no rating last season
GAME, MINUTES = 0.87, 0.71      # what a team loses when he sits
LEAST = 0.5              # points a game: a best man is taken to bring no less now when his lead is taken away
OFTEN = 15               # minutes a game, to be counted as missed
OFF = 2.5                # points a game a team is really off from this, either way (one standard deviation). Measured: 600 team-seasons since 2006-07
                         # after 28 games were off by 2.5 the rest of the way, luck taken out, and 300 playoff series are called best with 2.5
BLOWOUT = 25             # points; a bigger margin says no more. Better for the rest of the season and for series alike through 35 games
KEEP, STAR = 0.8, 0.6    # in the playoffs: strength x KEEP + the points a game of its best man x STAR. From 360 series since 2002-03 stopped after 20 to 55 games
RUNS = 20000
OFFS = (0.0, 1.5, OFF, 3.5)      # what the tests try
TAKEN = np.arange(-4, 18, 2.0)      # points a game taken away
EAST = set("ATL BOS BKN CHA CHI CLE DET IND MIA MIL NYK ORL PHI TOR WAS".split())
ESPN = {"GS": "GSW", "NO": "NOP", "NY": "NYK", "SA": "SAS", "UTAH": "UTA", "WSH": "WAS"}


def table(kind, y):
    with gzip.open(os.path.join(F.ROOT, "public", "bcs", "data", kind, F.season(y) + ".json.gz"), "rt", encoding="utf-8") as h:
        t = json.load(h)
    return t, {k: i for i, k in enumerate(t["columns"])}


def played(y):
    """[(day, home team, visitors, home margin, neutral, game id)], the regular season so far."""
    t, c = table("games", y)
    return sorted((r[c["date"]], r[c["team"]], r[c["opp"]], r[c["margin"]], bool(r[c["neutral"]]), r[c["gid"]]) for r in t["rows"] if r[c["type"]] == "RS" and r[c["home"]])


def rotation(y, day):
    """{team: {player id: [minutes, games, the last day he played]}} through `day`."""
    t, c = table("rotation", y)
    out = collections.defaultdict(dict)
    for r in t["rows"]:
        if r[c["kind"]] == "RS" and r[c["date"]] <= day and str(r[c["pid"]]).isdigit():
            a = out[r[c["team"]]].setdefault(int(r[c["pid"]]), [0.0, 0, ""])
            a[0] += sum(b - q for q, b in r[c["intervals"]]) / 60
            a[1] += 1
            a[2] = max(a[2], r[c["date"]])
    return out


def rated(y):
    """{player id: points per 100 against the average at his position} as of season y (mix.py's rating)."""
    m, d = F.load("pipeline", "basketball", "contract_value", "mix.json"), mix.everyone()
    d = d[d.y == y].reset_index(drop=True)
    x = mix.ratings(d, m["start"], {q: mix.five(q) for q in range(max(y - mix.SEASONS + 1, mix.FEED), y + 1)})
    return dict(zip(d.id.astype(int), x[list(m["weights"])].values @ np.array(list(m["weights"].values()))))


def reputation(y):
    """{player id: points per 100} before season y: as of last season, or the one before it for a man who missed all of that. What the playoffs' extra credit for
    a team's best man reads, tonight and in the tests alike (B685)."""
    return {**(rated(y - 2) if y - 2 >= mix.FEED else {}), **rated(y - 1)}


def margins(games):
    """{team: points a game better than average}, who it played and where taken out."""
    teams = sorted({g[1] for g in games} | {g[2] for g in games})
    k = {t: i for i, t in enumerate(teams)}
    x = np.zeros((len(games), len(teams) + 1))
    for n, (_, h, a, _, neutral, _) in enumerate(games):
        x[n, k[h]], x[n, k[a]], x[n, -1] = 1, -1, not neutral
    b = np.linalg.solve(x.T @ x + np.diag([1e-3] * len(teams) + [0]), x.T @ np.array([g[3] for g in games], float))
    return {t: b[k[t]] for t in teams}


def missed_for(v, a):
    """Points a game his team loses without him: v per 100, over the minutes he plays when he does."""
    return (GAME * v + MINUTES) * a[0] / a[1] / 48


def moves(men, teams):
    """Who has changed teams, by the team on his card tonight (teams: {player id: team}): ({team: who has left it}, {team: {who has joined it: his line for
    the team he left}}, {player id: team} for those nobody counts yet). A man is counted from his second game for a team, or on the word of the team he
    left; until B623 (Dec 30 2026) a traded man stayed with the old team until his second game for the new one, and his card read the new one's chance."""
    left, came, new = collections.defaultdict(set), collections.defaultdict(dict), {}
    for i, t in teams.items():
        his = [(a[2], q, a) for q, own in men.items() if (a := own.get(i))]
        for _, q, _ in his:
            if q != t and t in men:
                left[q].add(i)
        if men.get(t, {}).get(i, (0, 0))[1] >= 2:
            continue
        a = max((h for h in his if h[1] != t), default=(0, 0, (0, 0)))[2]
        if a[1] >= 2 and t in men:
            came[t][i] = a
        else:
            new[i] = t
    return left, came, new


def strengths(games, men, now, before, back=None, left=None, came=None):
    """({team: points a game with everyone who is playing}, {team: [(day he is due, points a game he brings)]}).
    back: {player id: the day ESPN expects him} for everyone listed out; without it (the tests), a man who missed his team's last three games is out.
    left, came: moves(). Who has left takes along what he brought to the games he played, and who has joined brings it to all of them. In 19 seasons, stopped
    before the week with the most trades, a point moved like this was worth 1.10 of a point a game over the rest of the season (give or take .23), and the 324
    teams it touched were missed by 3.68 points a game instead of 3.80."""
    m, days, base, due = margins([(*g[:3], max(-BLOWOUT, min(BLOWOUT, g[3])), *g[4:]) for g in games]), collections.defaultdict(list), {}, {}
    for d, h, a, *_ in games:
        days[h].append(d)
        days[a].append(d)
    for t, own in men.items():
        n = len(days[t])
        w = n / (n + SETTLE)
        mins = sum(a[0] for a in own.values())
        talent = 5 * sum(a[0] * before.get(i, NEW) for i, a in own.items()) / mins
        s, later = m[t], []
        for i, a in own.items():
            if a[0] / a[1] < OFTEN or a[1] < 2:
                continue
            lost, share = missed_for(now.get(i, NEW), a), min(a[1] / n, 1)
            if i in (left or {}).get(t, ()):
                s -= lost * share
            elif i in (back or {}):
                s -= lost * share
                later.append((back[i], w * lost))
            elif a[2] >= days[t][-3]:
                s += lost * (1 - share)
        for i, a in (came or {}).get(t, {}).items():
            if a[0] / a[1] < OFTEN:
                continue
            lost = missed_for(now.get(i, NEW), a)
            if i in (back or {}):
                later.append((back[i], w * lost))
            else:
                s += lost
        base[t], due[t] = w * s + (1 - w) * TALENT * talent, sorted(later)
    mean = np.mean(list(base.values()))
    return {t: v - mean for t, v in base.items()}, due


def leaders(games, men, known, back=None, end="", left=None, came=None):
    """{team: [(points a game he brings, player id)]}, its best two in the playoffs: everyone who is playing, or due by the day `end`. known: reputation()."""
    days, out = collections.defaultdict(list), {}
    for d, h, a, *_ in games:
        days[h].append(d)
        days[a].append(d)
    for t, own in men.items():
        own = {**{i: a for i, a in own.items() if i not in (left or {}).get(t, ())}, **(came or {}).get(t, {})}
        here = [(missed_for(known.get(i, NEW), a), i) for i, a in own.items() if a[0] / a[1] >= OFTEN and a[1] >= 2 and (back[i] <= end if i in (back or {}) else back is not None or a[2] >= days[t][-3])]
        out[t] = (sorted(here, reverse=True) + [(0.0, None)] * 2)[:2]
    return out


def chance(edge, x):
    return 1 / (1 + np.exp(-(edge[0] + edge[1] * x)))


class Season:
    """What is left of a season, played `runs` times. Every team can be replayed at another strength with the same luck."""
    def __init__(s, teams, won, left, base, due=None, off=OFF, runs=RUNS, play_in=True, seed=7, best=None, keep=KEEP):
        """best: {team: its best man's points a game, the next man's, and what the best one brings now (left out: the same)}; without it nobody counts twice."""
        s.teams, s.k, s.runs, s.play_in = teams, {t: i for i, t in enumerate(teams)}, runs, play_in
        r = np.random.default_rng(seed)
        s.base, s.keep = np.array([base[t] for t in teams], np.float32), keep
        s.best = np.array([(*(best or {}).get(t, (0, 0)), np.inf)[:3] for t in teams], np.float32)
        s.true = (s.base + off * r.standard_normal((runs, len(teams)))).astype(np.float32)
        s.days = [g[0] for g in left]
        s.home, s.away = np.array([s.k[g[1]] for g in left]), np.array([s.k[g[2]] for g in left])
        s.edge = np.array([0 if g[3] else REGULAR[0] for g in left], np.float32)
        s.end = max(s.days)
        s.due = {t: list((due or {}).get(t, ())) for t in teams}
        s.toss = np.clip(r.random((runs, len(left)), np.float32), 1e-6, 1 - 1e-6)
        s.toss = np.log(s.toss / (1 - s.toss))          # home wins when edge + points > this
        s.extra = np.stack([s.plus(t, s.days) for t in teams]).astype(np.float32)      # team x game: who is back by then
        s.late = np.array([sum(p for d, p in s.due[t] if d <= s.after()) for t in teams], np.float32)
        s.tie = r.random((runs, len(teams)), np.float32) / 2
        s.luck = r.random((runs, 15, 7), np.float32)
        s.first = r.random((runs, 6), np.float32)
        s.won = np.tile(np.array([won[t] for t in teams], np.float32), (runs, 1))
        s.wins = s.won.copy()
        s.result = s.edge + REGULAR[1] * (s.true[:, s.home] + s.extra[s.home, np.arange(len(left))] - s.true[:, s.away] - s.extra[s.away, np.arange(len(left))]) > s.toss
        for g in range(len(left)):
            s.wins[:, s.home[g]] += s.result[:, g]
            s.wins[:, s.away[g]] += ~s.result[:, g]
        s.conf = [np.array([i for i, t in enumerate(teams) if (t in EAST) == e]) for e in (True, False)]

    def after(s):
        """The playoffs count a man who is due within two weeks of the last game."""
        return (dt.date.fromisoformat(s.end) + dt.timedelta(14)).isoformat()

    def plus(s, t, days):
        return np.array([sum(p for d, p in s.due[t] if d <= day) for day in days])

    def without(s, t, points, since="", first=False):
        """The title count of every team with `points` a game taken from t, from the day `since`. first: they are its best man's, so the next man is its best."""
        k, wins, true = s.k[t], s.wins, s.true
        late, star = s.late.copy(), s.best[:, 0].copy()
        if first:
            lead = s.best[k, 0] - s.best[k, 1]                  # all of it is gone once all he brings now is, also when he brings less than he was known for
            star[k] -= min(max(points, 0) * max(1, lead / max(s.best[k, 2], LEAST)), lead)
        if points:
            g = np.flatnonzero(((s.home == k) | (s.away == k)) & np.array([d >= since for d in s.days]))
            h, a = s.home[g], s.away[g]
            gap = s.edge[g] + REGULAR[1] * (true[:, h] + s.extra[h, g] - true[:, a] - s.extra[a, g] - points * np.where(h == k, 1, -1).astype(np.float32))
            now, was = gap > s.toss[:, g], s.result[:, g]
            wins, turn = wins.copy(), now.astype(np.int8) - was.astype(np.int8)
            for j in np.flatnonzero(turn.any(0)):
                wins[:, h[j]] += turn[:, j]
                wins[:, a[j]] -= turn[:, j]
            late[k] -= points
        return np.bincount(s.playoffs(wins + s.tie, true - s.base + s.keep * (s.base + late) + STAR * star)[2], minlength=len(s.teams)) / s.runs

    def playoffs(s, rank, true):
        """Who won the East, the West and the title, run by run."""
        n = np.arange(s.runs)

        def one(x, y, j):
            return np.where(s.first[:, j] < chance(PLAYOFF, true[n, x] - true[n, y]), x, y)

        def series(x, y, j):
            a = rank[n, x] >= rank[n, y]
            a, b = np.where(a, x, y), np.where(a, y, x)
            d = true[n, a] - true[n, b]
            at, away = chance(PLAYOFF, d)[:, None], 1 - chance(PLAYOFF, -d)[:, None]
            took = s.luck[:, j] < np.where(np.array([1, 1, 0, 0, 1, 0, 1], bool), at, away)      # all seven, whoever is ahead: four of seven is the same thing
            return np.where(took.sum(1) >= 4, a, b)
        last = []
        for c, who in enumerate(s.conf):
            q = who[np.argsort(-rank[:, who], 1)]
            seven, eight = q[:, 6], q[:, 7]
            if s.play_in:
                seven = one(q[:, 6], q[:, 7], 3 * c)
                eight = one(np.where(seven == q[:, 6], q[:, 7], q[:, 6]), one(q[:, 8], q[:, 9], 3 * c + 1), 3 * c + 2)
            j = 7 * c
            top = series(series(q[:, 0], eight, j), series(q[:, 3], q[:, 4], j + 1), j + 4)
            low = series(series(q[:, 1], seven, j + 2), series(q[:, 2], q[:, 5], j + 3), j + 5)
            last.append(series(top, low, j + 6))
        return (*last, series(*last, 14))


def fetch_schedule(y, done):
    """Every regular-season game not yet played, from ESPN: [[id, day, home, away, 1 at a neutral site]]. The NBA Cup final is not one."""
    root = f"{injuries.ESPN}seasons/{y + 1}/"
    pages = [injuries.fetch(f"{root}types/2/events?limit=1000&page={p}") for p in (1, 2)]
    refs = [i["$ref"] for p in pages for i in p["items"]]
    refs = [r for r in refs if re.search(r"/events/(\d+)", r).group(1) not in done]
    with concurrent.futures.ThreadPoolExecutor(8) as p:
        code = dict(zip(range(1, 31), p.map(lambda i: injuries.fetch(f"{root}teams/{i}")["abbreviation"], range(1, 31))))
        games = list(p.map(injuries.fetch, refs))
    out = []
    for e in games:
        c = e["competitions"][0]
        if any("Cup Championship" in (n.get("headline") or "") for n in c.get("notes") or []):
            continue
        t = {x["homeAway"]: code[int(re.search(r"/teams/(\d+)", x["team"]["$ref"]).group(1))] for x in c["competitors"]}
        day = (dt.datetime.fromisoformat(e["date"].replace("Z", "+00:00")) - dt.timedelta(hours=5)).date().isoformat()
        out.append([str(e["id"]), day, ESPN.get(t["home"], t["home"]), ESPN.get(t["away"], t["away"]), int(bool(c.get("neutralSite")))])
    return sorted(out, key=lambda g: (g[1], g[0]))


def schedule(y, games, again=False, today=None):
    """What is left to play. Read again once a week; between times, and when ESPN can't be read, the file less what has been played."""
    done = {str(g[5]) for g in games}
    old = json.load(open(SCHEDULE, encoding="utf-8")) if os.path.exists(SCHEDULE) else {"season": ""}
    today = today or dt.datetime.now(dt.timezone.utc).date()
    fresh = old["season"] == F.season(y) and (today - dt.date.fromisoformat(old["read"])).days < 7
    if again or not fresh:
        try:
            old = {"note": "Built by pipeline/basketball/contract_value/own_title.py; do not edit by hand. Games not played when it was read: [ESPN id, day, home, away, 1 at a neutral site].",
                   "season": F.season(y), "read": today.isoformat(), "games": fetch_schedule(y, done)}
            with open(SCHEDULE, "w", encoding="utf-8") as f:
                f.write(json.dumps(old, separators=(",", ":")).replace("],[", "],\n[") + "\n")
        except Exception as e:  # noqa: BLE001
            if old["season"] != F.season(y):
                raise
            print(f"own_title: the schedule could not be read again ({repr(e)[:80]}); the one of {old['read']} stands")
    left = [g for g in old["games"] if g[0] not in done]
    count = collections.Counter(t for g in games for t in g[1:3]) + collections.Counter(t for g in left for t in g[2:4])
    if len(count) != 30 or set(count.values()) != {82}:
        raise ValueError(f"the schedule does not give every team 82 games: {[(t, n) for t, n in count.items() if n != 82][:5]}")
    return [(g[1], g[2], g[3], bool(g[4])) for g in left]


def curve(job):
    """One team's title odds at every point of TAKEN, from the day `since`. Reads PLAYED, which each worker is forked with."""
    t, since, first = job
    odds = np.array([PLAYED.without(t, p, since, first)[PLAYED.k[t]] for p in TAKEN])
    # a game lost can dodge a hard bracket in a run or two of 20,000: that is luck, so the line never rises; more than that is a fault
    line = np.minimum.accumulate(odds)
    assert (odds - line).max() < 0.002, f"{t}: a better chance with less"
    return [round(float(v), 5) for v in line]


PLAYED = None


def tonight(today=None):
    global PLAYED
    cards = F.load("public", "savant-current.json")
    y = int(cards["seasons"][0][:4])
    games = played(y)
    day = games[-1][0]
    head = {"season": F.season(y), "through": day}
    count = collections.Counter(t for g in games for t in g[1:3])
    if len(count) < 30 or min(count.values()) < 10:
        return {**head, "wait": "fewer than 10 games"}
    left = schedule(y, games, today=today)
    if not left:
        return {**head, "over": 1}
    men, now, before, known = rotation(y, day), rated(y), rated(y - 1), reputation(y)
    back = {int(i): d for i, d in F.load("pipeline", "basketball", "contract_value", "injuries.json").get("back", {}).items() if d > day}
    gone, came, new = moves(men, {p["id"]: p["team"] for p in cards["data"][F.season(y)]["players"]})
    base, due = strengths(games, men, now, before, back, gone, came)
    won = collections.Counter(g[1] if g[3] > 0 else g[2] for g in games)
    end = (dt.date.fromisoformat(max(g[0] for g in left)) + dt.timedelta(14)).isoformat()
    top = leaders(games, men, known, back, end, gone, came)
    s = Season(sorted(base), won, left, base, due, best={t: [q[0][0], q[1][0], missed_for(now.get(q[0][1], NEW), came[t].get(q[0][1]) or men[t][q[0][1]]) if q[0][1] else 0] for t, q in top.items()})
    odds = s.without(s.teams[0], 0)
    on = {i: t for t in s.teams for i, a in sorted(men[t].items(), key=lambda q: q[1][2]) if a[2] == max(men[q][i][2] for q in men if i in men[q])}
    out = {**head, "left": len(left), "runs": RUNS, "from": float(TAKEN[0]), "step": float(TAKEN[1] - TAKEN[0]), "game": GAME, "minutes": MINUTES, "teams": {}, "back": {},
           "new": {str(i): t for i, t in sorted(new.items())}}
    on |= {i: t for t, q in came.items() for i in q}
    jobs = {(t, "", False) for t in s.teams} | {(t, back.get(q[0][1], ""), True) for t, q in top.items() if q[0][1]}
    for i, d in back.items():
        if i in on:
            gone = d > s.after()
            out["back"][str(i)] = None if gone else d
            if not gone:
                jobs.add((on[i], d, False))
    jobs, PLAYED = sorted(jobs), s
    with concurrent.futures.ProcessPoolExecutor(3, mp_context=multiprocessing.get_context("fork")) as pool:
        curves = list(pool.map(curve, jobs))
    for (t, since, first), line in zip(jobs, curves):
        a = out["teams"].setdefault(t, {"odds": round(float(odds[s.k[t]]), 5), "good": round(float(base[t] + s.late[s.k[t]]), 2), "wins": round(float(s.wins[:, s.k[t]].mean()), 1), "without": {}})
        if first:
            a["first"] = {"id": str(top[t][0][1]), "game": round(float(top[t][0][0]), 3), "next": round(float(top[t][1][0]), 3), "without": {since: line}}
        else:
            a["without"][since] = line
    total = sum(a["odds"] for a in out["teams"].values())
    assert abs(total - 1) < 1e-3, f"the title odds add up to {total}"
    return out


def write(out=None):
    out = out or tonight()
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(json.dumps(out, separators=(",", ":")) + "\n")
    return out


def plain(games, men, before):
    """How good each team is with every point of a blowout counted: what this said until Dec 27 2026, kept so the tests can compare."""
    global BLOWOUT
    was, BLOWOUT = BLOWOUT, 1e3
    try:
        return strengths(games, men, before, before)[0]
    finally:
        BLOWOUT = was


def case(job):
    """One past season stopped after n games: the chance given the team that won, the favorite's, and how the wins came out."""
    y, n = job
    games, champion = played(y), F.load("pipeline", "basketball", "gm", "out", "title_odds.json")["seasons"][F.season(y)]["champion"]
    champion = {"NJN": "BKN", "SEA": "OKC", "NOH": "NOP", "NOK": "NOP"}.get(champion, champion)
    count, day = collections.Counter(), None
    for g in games:                                             # until half the league has played n
        count.update(g[1:3])
        if sum(v >= n for v in count.values()) >= 15:
            day = g[0]
            break
    a, left = [g for g in games if g[0] <= day], [g for g in games if g[0] > day]
    before, known, men = rated(y - 1), reputation(y), rotation(y, day)
    base, _ = strengths(a, men, before, before)
    best = {t: [v for v, _ in q] for t, q in leaders(a, men, known).items()}
    tally = lambda q: collections.Counter(g[1] if g[3] > 0 else g[2] for g in q)  # noqa: E731
    won, final, out = tally(a), tally(games), {}
    t, c = table("games", y)
    met = collections.defaultdict(list)
    for r in sorted((r for r in t["rows"] if r[c["type"]] == "PO" and r[c["home"]]), key=lambda r: r[c["date"]]):
        met[tuple(sorted((r[c["team"]], r[c["opp"]])))].append((r[c["team"]], r[c["margin"]] > 0))
    finals = list(met)[-1]                                      # the two that won their conferences
    for off in (*OFFS, "plain"):                                # plain: every point counted, nobody twice, as it was until Dec 27 2026
        q = plain(a, men, before) if off == "plain" else base
        s = Season(sorted(base), won, [(g[0], g[1], g[2], g[4]) for g in left], q, off=OFF if off == "plain" else off, play_in=y >= 2020,
                   **({"keep": 1.0} if off == "plain" else {"best": best}))
        p = s.without(s.teams[0], 0)
        both = s.playoffs(s.wins + s.tie, s.true - s.base + s.keep * s.base + STAR * s.best[:, 0])
        side = [np.bincount(x, minlength=len(s.teams)) / s.runs for x in both[:2]]
        half = [(x[s.k[z]], x.max(), s.teams[int(x.argmax())] == z) for x, z in zip(side, sorted(finals, key=lambda z: z not in EAST))]
        lo, hi = np.quantile(s.wins, [0.1, 0.9], axis=0)
        real = np.array([final[t] for t in s.teams])
        out[off] = (p[s.k[champion]], p.max(), s.teams[int(p.argmax())] == champion, float(((s.wins.mean(0) - real) ** 2).mean()), float(((lo <= real) & (real <= hi)).mean()), half)
    # the rest of the season, team by team: what was said, what came, over how many games; and every best-of-7 of its playoffs
    rest, over = margins(left), collections.Counter(t for g in left for t in g[1:3])
    mean = sum(base.values()) / len(base)
    said = [(base[t] - mean, rest[t], over[t]) for t in base if over[t] >= 15]
    old, series = plain(a, men, before), []
    for two, q in met.items():
        a = q[0][0]
        b = two[0] if two[1] == a else two[1]
        w = sum(at == (home == a) for home, at in q)
        if max(w, len(q) - w) == 4:
            series.append((KEEP * (base[a] - base[b]) + STAR * (best[a][0] - best[b][0]), w == 4, old[a] - old[b]))
    return y, n, champion, out, said, series


def seven(gap, off):
    """The chance of a best-of-7 with home court and `gap` points a game more, each team really off by `off`."""
    x, w = np.polynomial.hermite_e.hermegauss(31)
    p, q = chance(PLAYOFF, gap + off * math.sqrt(2) * x), 1 - chance(PLAYOFF, -gap - off * math.sqrt(2) * x)
    won = sum(math.comb(4, i) * p ** i * (1 - p) ** (4 - i) * math.comb(3, j) * q ** j * (1 - q) ** (3 - j) for i in range(5) for j in range(4) if i + j >= 4)
    return float((won * w).sum() / w.sum())


def test():
    last = max(int(k[:4]) for k in F.load("public", "savant-data.json")["data"])
    with concurrent.futures.ProcessPoolExecutor(3) as pool:
        r = list(pool.map(case, [(y, n) for n in (28, 55) for y in range(2006, last + 1) if y not in (2011,) or n == 28]))
    out = {"note": "Built by own_title.py test; do not edit by hand. log_score: lower is better; 3.4 is every team at 1 in 30."}
    for n in (28, 55):
        q = [x for x in r if x[1] == n]
        t = {off: np.array([x[3][off][:5] for x in q], float) for off in q[0][3]}
        side = {off: np.array([h for x in q for h in x[3][off][5]], float) for off in q[0][3]}
        out[f"after_{n}_games"] = {"seasons": len(q), "from": F.season(min(x[0] for x in q)), "to": F.season(max(x[0] for x in q)),
                                   "off": {str(off): {"log_score": round(float(-np.log(np.maximum(v[:, 0], 1e-4)).mean()), 3), "favorites_won": int(v[:, 2].sum()), "favorites_expected": round(float(v[:, 1].sum()), 1),
                                                      "wins_miss": round(float(np.sqrt(v[:, 3].mean())), 2), "wins_in_80_range": round(float(v[:, 4].mean()), 3),
                                                      "conferences": {"n": len(side[off]), "log_score": round(float(-np.log(np.maximum(side[off][:, 0], 1e-4)).mean()), 3), "favorites_won": int(side[off][:, 2].sum()),
                                                                      "favorites_expected": round(float(side[off][:, 1].sum()), 1)}} for off, v in t.items()}}
        s, was, over = np.array([v for x in q for v in x[4]], float).T
        luck = 12.5 ** 2 / over                                 # a game's own spread, 12.5 points
        gaps = [v for x in q for v in x[5]]
        call = {off: np.array([seven(g, off) for g, _, _ in gaps]) for off in OFFS} | {"plain": np.array([seven(g, OFF) for _, _, g in gaps])}
        up = np.array([w for _, w, _ in gaps], bool)
        out[f"after_{n}_games"]["teams"] = {"n": len(s), "off": round(float(np.sqrt(((was - s) ** 2 - luck).mean())), 2)}
        out[f"after_{n}_games"]["series"] = {"n": len(gaps), "log_loss": {str(off): round(float(-np.log(np.where(up, p, 1 - p)).mean()), 4) for off, p in call.items()},
                                             "favorites_said": round(float(np.maximum(call[OFF], 1 - call[OFF]).mean()), 3), "favorites_won": round(float(np.where(call[OFF] > 0.5, up, ~up).mean()), 3)}
    out["champions"] = [[F.season(x[0]), x[2], round(float(x[3][OFF][0]), 3)] for x in r if x[1] == 28]
    with open(TESTS, "w", encoding="utf-8") as f:
        f.write(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out))


if __name__ == "__main__":
    if sys.argv[1:] == ["test"]:
        test()
    elif sys.argv[1:] == ["schedule"]:
        y = int(F.load("public", "savant-current.json")["seasons"][0][:4])
        print(len(schedule(y, played(y), again=True)), "games left")
    elif not sys.argv[1:]:
        o = write()
        print("own team's title odds:", o.get("wait") or sorted(((t, a["odds"]) for t, a in o.get("teams", {}).items()), key=lambda q: -q[1])[:10])
    else:
        sys.exit(__doc__)
