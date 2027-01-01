"""
finishes.py: how each finished season ended for every team (Adam, Jan 1 2027: "for past seasons on the team pages can
we write the team accolades and how they ended up finishing?").

    python3 finishes.py                write public/cbb/finish/<season>.json.gz for every finished season
    python3 finishes.py --check        fail unless those files are what the sources say
    python3 finishes.py pull 2026-27   ask ESPN for a season that has just ended and put it in the seeds, then build

Sources, all in the repo so a build needs no network:
  seed/postseason.json.gz   every late-season game ESPN ties to a tournament: date, teams, score, its note, seeds
  seed/standings_total.json ESPN's own overall records, which the counted ones are checked against
  seed/vacated.json         wins the NCAA later took away: Division I Men's Basketball Records, "Vacated and forfeited games"
  public/cbb/{games,teams}  the season's finals, and conference records from ESPN's standings (confrec.py)

A round is worked out from the bracket, not read from a note: the last game is the final, the game each finalist played
before it is a semifinal, and so on back. ESPN's notes change their words every few years ("1st ROUND" was the First Four
from 2011 to 2015). Where a note does name the round, the two have to agree (audit()).

A team's row: {o:[wins, losses], every game counted, non-D1 too
               c:[conference, wins, losses, place, teams level with it at that place, teams in the league]
               t:[round, opponent, points, theirs, game id]          its league's tournament
               n:[seed, round, opponent, points, theirs, game id]    the NCAA tournament
               p:[[event, round, opponent, points, theirs, game id]] NIT, CBI, CIT and the rest
               v:{left, rs, tr, nit}}                                later vacated by the NCAA
It also writes rounds/<season>.json.gz, what every one of those games was (Adam, Jan 1 2027: "Instead of just saying
postseason in games can it be what exact round?"): {games: {game id: [event, round, game of a series]}}. Event: NCAA, NIT and
the rest by name, or a conference id for a league's tournament. Round: 1 the final, 2 a semifinal and on out as below, 9 a
third-place game, null where nobody says. A season in progress has no bracket to read back from, so the nightly build names
its games by ESPN's note alone (live_rounds, called in build.py); audit() holds the two ways against each other on every
finished season.

Round: 0 won it, 1 lost the final, 2 a semifinal, 3 a quarterfinal, 4 and up further out. In the NCAA tournament 6 is the
First Four. null: no game to go by (called off).
"""
import gzip
import json
import os
import re
import sys
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
CBB = os.environ.get("CBB_PUBLIC") or os.path.join(REPO, "public", "cbb")
OUT = os.path.join(REPO, "public", "cbb", "finish")
ROUNDS = os.path.join(REPO, "public", "cbb", "rounds")
SEED = os.path.join(HERE, "seed")
NCAA, NIT = 22, 21                      # ESPN's tournament ids
# ESPN's team table for these two seasons lists about 20 teams in a league they joined later (Murray State in the MEAC),
# so a team's league is the one most of its league opponents are in. The Great West has no id in our tables.
MISPLACED = ("2009-10", "2010-11")
GREAT_WEST = {"2277", "292", "3084", "2130", "2885", "155", "233"}     # 2009-10 to 2011-12; 2012-13 without the Dakotas
GW = "57"
IVY = "12"
EVENTS = (("CROWN", "College Basketball Crown"), (r"\bCBI\b", "CBI"), (r"\bCIT\b|COLLEGEINSIDER", "CIT"),
          ("BASKETBALL CLASSIC", "The Basketball Classic"), ("VEGAS 16", "Vegas 16"), (r"\bNIT\b", "NIT"))
NCAA_GAMES = {"2009-10": 64, "2019-20": 0, "2020-21": 66}              # 67 in every other season
NIT_GAMES = {"2019-20": 0, "2020-21": 16}                              # 31 in every other season
# In the bracket, never played: VCU's first game in 2021 was called off over COVID tests (seed from the bracket).
NO_GAME = {"2020-21": {"2670": 10}}


# Where our games and ESPN's standings disagree on a whole season's record, settled by hand: each is the count with more
# games in it. Morehead State and Austin Peay (one game not on our file), New Hampshire (one not in the standings), LIU
# (six with no box: espn_cbb.TWO_IDS_SEASONS).
RECORDS = {("2010-11", "2413"): [25, 10], ("2010-11", "2046"): [20, 14], ("2014-15", "160"): [19, 13], ("2018-19", "112358"): [16, 16]}


# ESPN calls five games of this event quarterfinals. Southern Utah won this one and then played another, against Portland:
# this was the round between its first-round game and its quarterfinal.
NOTES = {"401423832": "The Basketball Classic - 2nd Round"}
CBI_CHAMPION = {"2011-12": "221", "2012-13": "2541"}              # Pittsburgh, Santa Clara (as in ncaa_box.py)
# Won, then out without a score on file. "w": withdrew over COVID tests (March 2021). The others lost a game ESPN has no
# score of: the 2011 OVC semifinal, and both semifinals of the 2013 CBI (the opponents are the two finalists).
OUT_HOW = {("2020-21", "2305"): [2, None, "w"], ("2020-21", "258"): [2, None, "w"], ("2020-21", "150"): [3, None, "w"], ("2020-21", "2460"): [3, None, "w"],
           ("2010-11", "2046"): [2, "2413"], ("2012-13", "2750"): [2, "2541"], ("2012-13", "2711"): [2, "2244"]}
# Rounds a bracket alone gets wrong because the opponent after this one withdrew; the note is right.
WALKOVER = {("2020-21", "2390"), ("2020-21", "2641"), ("2020-21", "2428"), ("2012-13", "248"), ("2012-13", "2509"), ("2021-22", "2638")}


# The NCAA's table gives these three a record as played that its own notes, ESPN and our games do not (22-16 for Georgia
# Tech's 21-16, 28-6 for Stephen F. Austin's 28-7, and Memphis's league and NIT games left out). What was taken is as it says.
VACATED_ODD = {("2016-17", "59"), ("2017-18", "2617"), ("2018-19", "235")}


def rd(p):
    with gzip.open(p, "rb") as fh:
        return json.loads(fh.read())


def seed(name):
    p = os.path.join(SEED, name)
    return rd(p) if p.endswith(".gz") else json.load(open(p))


def dump(p, o):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as fh, gzip.GzipFile(filename="", fileobj=fh, mode="wb", mtime=0, compresslevel=9) as z:
        z.write(json.dumps(o, separators=(",", ":"), ensure_ascii=False, sort_keys=True).encode())


def leagues(season, teams, games):
    """{team: conference id} as it was that season."""
    conf = {t["id"]: str(t["conf"]) for t in teams}
    if season in MISPLACED:
        opp = defaultdict(Counter)
        for g in games:
            if g["conf_game"] and not g["postseason"] and g["home"] in conf and g["away"] in conf:
                opp[g["home"]][conf[g["away"]]] += 1
                opp[g["away"]][conf[g["home"]]] += 1
        conf.update({t: c.most_common(1)[0][0] for t, c in opp.items()})
    if season < "2013":
        conf.update({t: GW for t in GREAT_WEST if t in conf and not (season == "2012-13" and t in ("155", "233"))
                     and (season in MISPLACED or conf[t] in ("43", "0", "None", GW))})
    return conf


def bracket(rows, deep=None):
    """{team: [round, opponent, points, theirs, game id]} for one knockout event, from its games alone. A third-place
    game is not on the way to the final and is left out. A best-of-three final counts as one game, its last. deep: a dict to
    fill with {game id: round}."""
    once = {}                                             # ESPN lists some games of 2012-13 twice: one id each
    for r in sorted(rows, key=lambda r: (r[1], int(r[0]))):
        once.setdefault((r[1], frozenset(r[2:4])), r)
    rows = list(once.values())
    if not rows:
        return {}
    last = [r for r in rows if r[1] == rows[-1][1]]
    fin = next((r for r in reversed(last) if re.search(r"\bFINALS?\b|CHAMPIONSHIP (GAME|SERIES)|CHAMPIONSHIP$", r[8].upper()) and "THIRD" not in r[8].upper()), last[-1])
    pair = {fin[2], fin[3]}
    rows = [r for r in rows if {r[2], r[3]} != pair or r is fin]
    out, todo, done = {}, [(fin, 0)], {fin[0]}
    while todo:
        g, depth = todo.pop()
        if deep is not None:
            deep[g[0]] = depth + 1
        home = g[4] > g[5]
        win, lose = (g[2], g[3]) if home else (g[3], g[2])
        w, l_ = max(g[4], g[5]), min(g[4], g[5])
        if depth == 0:
            out[win] = [0, lose, w, l_, g[0]]
        out[lose] = [depth + 1, win, l_, w, g[0]]
        for t in (win, lose):
            prev = [r for r in rows if t in (r[2], r[3]) and (r[1], int(r[0])) < (g[1], int(g[0])) and r[0] not in done]
            if prev:
                done.add(prev[-1][0])
                todo.append((prev[-1], depth + 1))
    return out


def settle(out, rows):
    """bracket(), put right where a game is missing. A team whose opponent withdrew skipped a round, so the men it beat look
    one round closer to the final than they were: a note that names the round wins. And a team that won its last game on
    file and never appears again lost one ESPN has no score of: [round, nobody]."""
    by = {r[0]: r[8] for r in rows}
    for t, x in out.items():
        if x[0]:
            x[0] = said(by[x[4]]) or (11 if x[0] == 4 and len(by) < 16 else x[0])
    for t in {t for r in rows for t in (r[2], r[3])} - set(out):
        last = max((r for r in rows if t in (r[2], r[3])), key=lambda r: (r[1], int(r[0])))
        won = (last[2] == t) == (last[4] > last[5])
        x = said(last[8])
        out[t] = [None] if x is None or won and x > 3 else [x - 1, None] if won else [x, last[3] if last[2] == t else last[2], min(last[4:6]), max(last[4:6]), last[0]]
    return out


def said(note):
    """The round a note names, as bracket() counts them, or None: 2 and 3, and from the other end 11 the first round, 12
    the second and so on, for a league tournament whose early rounds are not a power of two."""
    n = note.upper()
    for rx, d in ((r"SEMIFINAL", 2), (r"QUARTERFINAL", 3), (r"\b1ST ROUND|FIRST ROUND|OPENING ROUND|PLAY-IN|PRELIM", 11), (r"\b2ND ROUND|SECOND ROUND", 12),
                  (r"\b3RD ROUND|THIRD ROUND", 13), (r"\b4TH ROUND", 14)):
        if re.search(rx, n):
            return d
    return None


def off_schedule(season, games, post):
    """The CIT and CBI games of 2011-12 and 2012-13 that ESPN's schedule leaves out (ncaa_box.py adds them from the NCAA's),
    as postseason rows. The CBI is the bracket its champion won. ESPN names no round, so the bracket does: both were played
    by 16 or 32 teams with nobody let through a round."""
    have = {r[0] for r in post}
    new = [[g["gid"], g["date"], g["home"], g["away"], g["home_pts"], g["away_pts"], 3, None, "", 99, 99] for g in games if g["postseason"] and g["gid"] not in have]
    if not new:
        return []
    boss = {}

    def top(x):
        while boss.setdefault(x, x) != x:
            x = boss[x]
        return x
    small = [r for r in post if r[6] == 3 and event(r[8]) in ("CBI", "CIT")]
    for r in new + small:
        boss[top(r[2])] = top(r[3])
    cbi = top(CBI_CHAMPION[season])
    for name, side in (("CBI", True), ("CIT", False)):
        L, deep = [r for r in new + small if (top(r[2]) == cbi) == side], {}
        bracket(L, deep)
        last = max(deep.values())
        if len({t for r in L for t in r[2:4]}) != 2 ** last:
            raise SystemExit(f"{season}: the {name} is no full bracket: {len(L)} games, {last} rounds")
        final = sorted((r for r in L if {r[2], r[3]} == next({x[2], x[3]} for x in L if deep.get(x[0]) == 1)), key=lambda r: r[1])
        for r in L:
            if r in new:
                d = 1 if r in final else deep[r[0]]
                r[8] = f"{name} - " + (f"CHAMPIONSHIP SERIES - GAME {final.index(r) + 1}" if d == 1 and len(final) > 1 else
                                       {1: "CHAMPIONSHIP GAME", 2: "SEMIFINAL", 3: "QUARTERFINAL"}.get(d) or ("1st ROUND" if d == last else "2nd ROUND"))
    return new


def note_round(season, ev, note):
    """[round, game of a series] as ESPN's note has it, or [None]."""
    n = re.sub(r" AT .*$", "", note.upper())
    if ev == "NCAA":
        early = "2010-11" <= season <= "2014-15"           # the NCAA called the First Four its first round in those years
        for rx, d in ((r"NATIONAL CHAMPIONSHIP", 1), (r"FINAL FOUR|NATIONAL SEMI", 2), (r"ELITE", 3), (r"SWEET", 4), (r"FIRST FOUR|OPENING ROUND", 7),
                      (r"1ST ROUND|FIRST ROUND", 7 if early else 6), (r"2ND ROUND|SECOND ROUND", 6 if early else 5), (r"3RD ROUND", 5)):
            if re.search(rx, n):
                return [d]
        return [None]
    if re.search(r"THIRD.PLACE|3RD.PLACE|CONSOLATION", n):
        return [9]
    d = said(n)
    if d:
        return [d]
    game = re.search(r"SERIES.*GAME (\d)", n)
    if game:
        return [1, int(game[1])]
    return [1] if re.search(r"\bFINALS?\b|CHAMPIONSHIP GAME$|- CHAMPIONSHIP$|\bCBI CHAMPIONSHIP$", n) else [None]


def live_rounds(season, games, conf):
    """Rounds for a season in progress. games: (game id, date, home, away, season type, ESPN's note); conf: {team: conference
    id}. Conference tournaments start in the last days of February: two teams of one league in a November event are not in one."""
    out = {}
    for gid, date, home, away, stype, note in games:
        note = note if isinstance(note, str) else ""
        ev = None
        if stype == 3:
            ev = "NCAA" if re.search(r"MEN'S BASKETBALL CHAMPIONSHIP", note.upper()) else event(note)
        elif "02-20" <= str(date)[5:10] < "05" and conf.get(home) and conf.get(home) == conf.get(away) and note_round(season, "", note) != [None]:
            ev = str(conf[home])
        if ev:
            out[str(gid)] = [ev] + note_round(season, ev, note)
    return out


def event(note):
    return next((name for rx, name in EVENTS if re.search(rx, note.upper())), None)


def season_rows(season, post, vacated):
    teams = rd(os.path.join(CBB, "teams", season + ".json.gz"))["teams"]
    G = rd(os.path.join(CBB, "games", season + ".json.gz"))
    games = [dict(zip(G["cols"], r)) for r in G.get("games") or G["rows"]]
    conf, ids = leagues(season, teams, games), {t["id"] for t in teams}
    score = {g["gid"]: (g["home"], g["home_pts"], g["away_pts"]) for g in games}
    post = [r[:4] + list(score[r[0]][1:]) + r[6:] if r[0] in score and score[r[0]][0] == r[2] else r for r in post]      # the scoreboard has some finals of 2012 at 0-0
    post = [r[:8] + [NOTES.get(r[0], r[8])] + r[9:] for r in post]
    post += off_schedule(season, games, post)
    out = {t["id"]: {"o": [0, 0]} for t in teams}
    for g in games:
        h = g["home_pts"] > g["away_pts"]
        for t, won in ((g["home"], h), (g["away"], not h)):
            if t in out:
                out[t]["o"][0 if won else 1] += 1
    for (s, t), o in RECORDS.items():
        if s == season:
            out[t]["o"] = o
    # the league table: by winning percentage, as the leagues themselves rank (they did not all play the same number)
    table = defaultdict(list)
    for t in teams:
        if t["cw"] is not None and t["cw"] + t["cl"] and conf[t["id"]] not in ("43", "0", "None"):
            table[conf[t["id"]]].append((t["cw"] / (t["cw"] + t["cl"]), t))
    for c, L in table.items():
        for pct, t in L:
            out[t["id"]]["c"] = [c, t["cw"], t["cl"], 1 + sum(p > pct + 1e-9 for p, _ in L), sum(abs(p - pct) < 1e-9 for p, _ in L), len(L)]
    ncaa, other, league = [], defaultdict(list), defaultdict(list)
    for r in post:
        if r[6] == 3 and r[7] == NCAA:
            ncaa.append(r)
        elif r[6] == 3:
            ev = "NIT" if r[7] == NIT else event(r[8])
            if ev:
                other[ev].append(r)
        elif r[6] == 2 and conf.get(r[2]) and conf.get(r[2]) == conf.get(r[3]):
            league[conf[r[2]]].append(r)
    for c, L in league.items():
        over = decided(season, L)
        for t, x in (settle(bracket(L), L) if over else {}).items():
            if t in ids:
                out[t]["t"] = x
    if season == "2019-20":                                   # March 2020: in a league with no champion nobody went out and nobody won
        crowned = {c for c, L in league.items() if decided(season, L)}
        for t, x in out.items():
            if "c" in x and x["c"][0] not in crowned:
                x["t"] = [None]
    seeds = {}
    for r in ncaa:
        a, b = (x if x and x <= 16 else None for x in r[9:11])
        if re.search("FIRST FOUR", r[8].upper()):            # two teams on one seed line: one is enough (LIU, 2018)
            a, b = a or b, b or a
        seeds.setdefault(r[2], a)
        seeds.setdefault(r[3], b)
    for t, x in bracket(ncaa).items():
        out[t]["n"] = [seeds[t]] + x
    for t, s in NO_GAME.get(season, {}).items():
        out[t]["n"] = [s, None]
    for ev, L in other.items():
        for t, x in settle(bracket(L), L).items():
            if t in ids:
                out[t].setdefault("p", []).append([ev] + x)
    for (s, t), x in OUT_HOW.items():
        if s == season:
            if "p" in out[t]:
                out[t]["p"][0][1:] = x
            else:
                out[t]["t"] = list(x)
    for t, v in vacated.items():
        out[t]["v"] = v
    rounds, here = {}, {g["gid"] for g in games}
    for ev, L in [("NCAA", ncaa)] + list(other.items()) + list(league.items()):
        deep = {}
        if L and (ev not in league or decided(season, L)):
            bracket(L, deep)
        for r in L:
            x = note_round(season, ev, r[8])
            if ev == "NCAA":
                x = [deep.get(r[0])]
            elif x == [None]:                                # ESPN names the event alone (CIT, 2024): the bracket, as in settle()
                d = deep.get(r[0])
                x = [11 if d == 4 and len(L) < 16 else d if d and d <= 3 else None]
            if r[0] in here:
                rounds[r[0]] = [ev] + x
    return out, dict(ncaa=ncaa, league=league, other=other, conf=conf, rounds=rounds, post=post, flagged={g["gid"] for g in games if g["postseason"]})


def decided(season, L):
    """Whether a league's tournament reached its final. All did but most of 2020's."""
    return season != "2019-20" or any(re.search(r"\bFINALS?\b", r[8].upper()) and not re.search("SEMI|QUARTER", r[8].upper()) for r in L)


NOTE_ROUND = ((r"ELITE|REGIONAL FINAL", 3), (r"SWEET", 4), (r"SEMIFINAL", 2), (r"QUARTERFINAL", 3), (r"FINAL FOUR|NATIONAL SEMI", 2))


def audit(season, out, raw, totals):
    """Everything that has to hold, in words; [] when all of it does."""
    bad, n = [], {t: r["n"] for t, r in out.items() if "n" in r}
    want = NCAA_GAMES.get(season, 67)
    nit = NIT_GAMES.get(season, 31)
    if len(raw["other"].get("NIT", [])) != nit:
        bad.append(f"{len(raw['other'].get('NIT', []))} NIT games, not {nit}")
    if len(raw["ncaa"]) != want:
        bad.append(f"{len(raw['ncaa'])} NCAA tournament games, not {want}")
    if want:
        played = Counter(x[1] for x in n.values())
        need = {0: 1, 1: 1, 2: 2, 3: 4, 4: 8, 5: 16, 6: 32, 7: 1 if season == "2009-10" else 4}
        if season == "2020-21":
            need[6], need[None] = 31, 1
        if dict(played) != need:
            bad.append(f"rounds {dict(played)}")
        main = Counter(x[0] for x in n.values())
        # 64 seeds of 1 to 16, four of each, and one more for every First Four game
        if set(main) != set(range(1, 17)) or any(v < 4 for v in main.values()) or sum(main.values()) != 64 + need[7]:
            bad.append(f"seeds {dict(main)}")
        for r in raw["ncaa"]:                                # a first-round game's seeds add up to 17
            if out[r[2]]["n"][1:2] == [6] or out[r[3]]["n"][1:2] == [6]:
                lose = r[2] if r[4] < r[5] else r[3]
                if out[lose]["n"][1] == 6 and out[lose]["n"][5] == r[0] and r[9] + r[10] != 17:
                    bad.append(f"seeds {r[9]} and {r[10]} met in the round of 64 ({r[0]})")
    for where, x in [(f"conference {c}", L) for c, L in raw["league"].items()] + list(raw["other"].items()) + [("NCAA", raw["ncaa"])]:
        if not where.startswith("NCAA") and where.startswith("conference") and not decided(season, x):
            continue
        br, by = bracket(x), {r[0]: r[8].upper() for r in x}
        if x and sum(v[0] == 0 for v in br.values()) != 1:
            bad.append(f"{where}: no champion")
        for t, v in br.items():
            say = next((d for rx, d in NOTE_ROUND if re.search(rx, by[v[4]])), None)
            if where == "NCAA":
                say = {"SWEET": 4, "ELITE": 3}.get(next((w for w in ("SWEET", "ELITE") if w in by[v[4]]), ""), say)
            if v[0] and say and say != v[0] and (season, t) not in WALKOVER:
                bad.append(f"{where}: {t} out at {v[0]}, the note says {by[v[4]]}")
    # what each game was: every game the site flags has a name, the two ways to name one agree, and a team's last game in an
    # event is the round its row says it went out in
    R, P = raw["rounds"], {r[0]: r for r in raw["post"]}
    bad += [f"{g} is a postseason game with no event" for g in sorted(raw["flagged"] - set(R))]
    live = live_rounds(season, [(r[0], r[1], r[2], r[3], r[6], r[8]) for r in P.values()], raw["conf"])
    for g, x in sorted(R.items()):
        if x[1] is None:
            bad.append(f"{g}: {x[0]}, round unknown ({P[g][8]})")
        elif live.get(g, x) != x and live[g][1] is not None:
            bad.append(f"{g}: {x} from the bracket, {live[g]} from the note {P[g][8]}")
    for t, r in out.items():
        for ev, x in ([("NCAA", r["n"][1:])] if "n" in r else []) + ([(r["c"][0], r["t"])] if "t" in r else []) + [(p[0], p[1:]) for p in r.get("p", [])]:
            if len(x) > 4 and x[4] in R and R[x[4]][:2] != [ev, x[0] or 1]:
                bad.append(f"{t} went out of {ev} in round {x[0]}, and that game is down as {R[x[4]]}")
    for (ev, k), c in Counter((x[0], x[1]) for x in R.values() if len(x) < 3).items():
        if k in (1, 2, 3) and c > 2 ** (k - 1) and not (ev, k) == ("CBI", 1):
            bad.append(f"{c} games of round {k} in {ev}")
    for t, r in out.items():
        for x in [r["t"]] if "t" in r else []:
            if x == [None] and season != "2019-20" or len(x) == 2 and (season, t) not in OUT_HOW:
                bad.append(f"{t} is in its league's tournament with no way out of it: {x}")
        for x in r.get("p", []):
            if len(x) < 6 and (season, t) not in OUT_HOW:
                bad.append(f"{t}: {x}")
        if "v" in r and (season, t) not in VACATED_ODD and r["v"]["rec"] != "%d-%d" % tuple(r["o"]):
            bad.append(f"vacated {t}: the NCAA says {r['v']['rec']} as played, we count {r['o']}")
        x = totals.get(t)
        if x and x != "%d-%d" % tuple(r["o"]) and (season, t) not in RECORDS:
            bad.append(f"record {t}: {r['o']} here, {x} in ESPN's standings")
    return bad


def finished():
    idx = rd(os.path.join(CBB, "index.json.gz"))
    return [s["season"] for s in idx["seasons"] if s["season"] != idx["current"] or s.get("final")]


def build():
    post, vac, tot = seed("postseason.json.gz"), seed("vacated.json")["seasons"], seed("standings_total.json")
    docs, names, probs = {}, {}, {}
    for s in finished():
        if s not in post:
            probs[s] = ["no postseason games on file: python3 pipeline/college/finishes.py pull " + s]
            continue
        rows, raw = season_rows(s, post[s], vac.get(s, {}))
        probs[s] = audit(s, rows, raw, tot.get(s, {}))
        docs[s] = {"season": s, "teams": rows}
        names[s] = {"season": s, "games": raw["rounds"]}
    return docs, names, probs


def pull(season):
    """A season that has just ended, from ESPN, into the seeds."""
    import datetime as dt
    sys.path.insert(0, HERE)
    import confrec as CR
    import espn_cbb as E
    y, rows = E.season_year(season), {}
    d = dt.date(y, 2, 20)
    while d <= dt.date(y, 4, 12):
        for e in E.scoreboard(d).get("events") or []:
            x = E.event_row(e, d.isoformat())
            kind = re.search(r"TOURNAMENT|CHAMPIONSHIP|\bCHAMP\b|PLAYOFF|FINAL|ROUND|CLASSIC|\bCIT\b|\bCBI\b|\bNIT\b", x["note"].upper())
            if x["status"] != E.FINAL or not (x["stype"] == 3 or kind or x["tourn"]):
                continue
            c = {t["homeAway"]: t for t in e["competitions"][0]["competitors"]}
            rows[x["id"]] = [x["id"], x["date"], c["home"]["team"]["id"], c["away"]["team"]["id"], int(c["home"]["score"]), int(c["away"]["score"]), x["stype"], x["tourn"], x["note"]] \
                + [(c[k].get("curatedRank") or {}).get("current") for k in ("home", "away")]
        d += dt.timedelta(1)
    tot = {}

    def walk(n):
        for e in (n.get("standings") or {}).get("entries") or []:
            tot[str(e["team"]["id"])] = next((s.get("summary") or s.get("displayValue") for s in e["stats"] if s.get("type") == "total"), None)
        for c in n.get("children") or []:
            walk(c)
    walk(E.get(CR.URL.format(y)) or {})
    if len(rows) < 300 or len(tot) < CR.MIN_TEAMS:
        raise SystemExit(f"{season}: ESPN gave {len(rows)} games and {len(tot)} teams; nothing written")
    post, st = seed("postseason.json.gz"), seed("standings_total.json")
    post[season], st[season] = sorted(rows.values(), key=lambda r: (r[1], r[0])), tot
    p = os.path.join(SEED, "postseason.json.gz")
    with open(p, "wb") as fh, gzip.GzipFile(filename="", fileobj=fh, mode="wb", mtime=0) as z:
        z.write(json.dumps(post, separators=(",", ":")).encode())
    json.dump(st, open(os.path.join(SEED, "standings_total.json"), "w"), separators=(",", ":"))


def main(argv):
    if argv[:1] == ["pull"]:
        pull(argv[1])
    docs, names, probs = build()
    bad = [f"{s}: {x}" for s, p in probs.items() for x in p]
    if "--check" in argv:
        for folder, s, d in [(OUT, s, d) for s, d in docs.items()] + [(ROUNDS, s, d) for s, d in names.items()]:
            p = os.path.join(folder, s + ".json.gz")
            if not os.path.exists(p) or rd(p) != json.loads(json.dumps(d)):
                bad.append(f"{s}: the published file is not what the sources say. Run python3 pipeline/college/finishes.py")
    if bad:
        print("\n".join(bad))
        return 1
    if "--check" not in argv:
        for s, d in docs.items():
            dump(os.path.join(OUT, s + ".json.gz"), d)
            dump(os.path.join(ROUNDS, s + ".json.gz"), names[s])
    print(f"finishes: {len(docs)} seasons, {sum(len(d['teams']) for d in docs.values())} team-seasons, {sum(len(d['games']) for d in names.values())} games named")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
