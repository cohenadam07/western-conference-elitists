"""
registry.py — who the head coaches are, and who coached every D1 game (spec §4 J, build step 1).

    python3 registry.py          -> <CBCS_OUT>/registry.json, registry-check.json

Three sources, each row keeping its own URL:
  infobox   Wikipedia's team-season article, `Infobox NCAA team season`: head coach, an (Interim)
            tag, the season record, the assistants (wiki_seasons.py)
  program   Wikipedia's program history: yearly records with W-L per coach-season, coach lists by
            tenure (wiki.py; tenure expansions the page does not confirm season by season are tagged
            unconfirmed there)
  espn      ESPN's season coaches (espn_coaches.py): a stable coach id, a birthdate for some, the
            team and W-L. Teams are mapped from 2013-14 on (measured); an entry at 0-0 next to one with
            games is the off-season hire, and is dropped for that season.

One head coach per team-season unless the season was split. Order of trust: the infobox, then a
yearly-record or table row, then ESPN, then a tenure expansion. A season is `confirmed` when a
season-specific source names him (infobox or yearly record) or two sources agree; otherwise it is
`unconfirmed` and listed for review.

Split seasons: when the sources name two coaches with W-L for each, the season's games are cut
where the running record first equals the first man's (NBA Coaching Savant's rule). Without
both records the cut is unknown: every game goes to the infobox's coach and the season is listed,
unconfirmed. An interim who coached the whole season (Louisville 2017-18) is that season's coach. Where none of the
three covers a team-season, a coach biography's head-coaching stint at that program fills it, unconfirmed.

Records reconcile with the games: each coach-team-season's W-L against the games ESPN has (exact, and
within 1, since ESPN lacks a few games against non-D1 teams); vacated records on Wikipedia are told apart (fewer
wins than played, losses equal: Syracuse 2004-05 and 2006-07, Arizona 2017-18).

Coach ids: the Wikipedia title's slug where there is a linked article, otherwise the name's slug with
the team id. ESPN's coach id is carried as `espn`.
"""
import gzip
import json
import os
import re
import sys
import unicodedata
import urllib.parse
from collections import Counter, defaultdict

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import espn_coaches as EC  # noqa: E402
import games as GM  # noqa: E402
import rosters as RS  # noqa: E402
import wiki as W  # noqa: E402

OUT = RS.OUT
CBB = RS.CBB
SEASONS = [RS.season_label(y) for y in range(2003, 2028)]
HIST_FROM = 1900
CURRENT_END = int(SEASONS[-1][:4]) + 1        # a stint "to present" ends with the season in progress, as in wiki.py


def slug(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def nkey(name):
    """A name key for matching across sources: letters only, no suffix, no middle initial."""
    s = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\b(jr|sr|ii|iii|iv)\b\.?", "", s)
    parts = [p for p in re.split(r"[^a-z]+", s) if p and len(p) > 1]
    return (parts[0], parts[-1]) if len(parts) >= 2 else tuple(parts)


BAD = {"first", "second", "third", "tbd", "tba", "vacant", "none", "interim", "head coach", "coach"}


def valid_name(name):
    """A person's name: two words or more, no digits, not a heading or a program title (the table
    parser has returned "First", "Second" and a program article's title as coaches)."""
    n = (name or "").strip()
    if not n or n.lower() in BAD or re.search(r"\d", n) or "basketball" in n.lower() or "season" in n.lower():
        return False
    return len([w for w in re.split(r"\s+", n) if w]) >= 2


#  B128 (Dec 2026): a program list's cell that names no person. "No coach" stood as one man, 499-390 over 28 seasons
#  at 42 programs; "No Team", "Team captains", "student coaches", "---Program Suspended---", "No varsity team due to
#  World War I" and a division heading ("South Dakota (Division II)") the same.
NOT_PERSON = re.compile(r"^\W*(no|none|vacant|unknown)\b|program suspended|student coach|team captain|\(division i+\)", re.I)
#  B167 (Dec 2026): a school's own name, or a link's leftover brackets, stood as a coach: "Niagara University Purple
#  Eagles" for 31 Niagara seasons (439-463, in the career tables), "South Park Junior College" for Lamar 1924-27, and
#  "Normal School ]]", "College ]]" and "University ]]" at Western Kentucky, whose list names the school's old names.
#  Read on the name without a bracketed part at its end, so a man's own college there ("Duane Klueh (Indiana State)") is
#  not one.
SCHOOL = re.compile(r"\b(university|college|school|institute|academy|seminary|normal)\b|\[\[|\]\]", re.I)


def drop_school(name):
    """'Duane Klueh (Indiana State)' -> 'Duane Klueh' (B128): Indiana State's and a few other coach lists follow each
    name with his own college, which the registry kept as part of the name (24 coaches)."""
    n = (name or "").strip()
    m = re.match(r"^(.*?\S)\s*\((.*)\)$", n)      # from the first "(" to a closing one at the end: "Bill Hodges (Purdue / Marian, (Ind.)"
    return m.group(1).strip() if m and valid_name(m.group(1)) else n


def not_a_person(name, team=None):
    """True for a cell that names no person: a placeholder, a heading, or the program itself ("Lamar Cardinals" stood
    as Lamar's coach for 54 seasons, 751-741 and in the career rankings; "South Dakota" for 2010-11 and 2011-12).
    team is the team's {name, full} from registry.json's names."""
    n = (name or "").strip()
    if not n or NOT_PERSON.search(n) or SCHOOL.search(re.sub(r"\s*\(.*\)$", "", n)):
        return True
    base = re.sub(r"\s*\([^()]*\)$", "", n).strip().lower()
    if not team:
        return False
    short, full = (team.get("name") or "").lower(), (team.get("full") or "").lower()
    nick = full[len(short):].strip() if short and full.startswith(short + " ") else ""
    # B167: the program under a longer form of its name ("Niagara University Purple Eagles" for "Niagara Purple Eagles")
    return base in {short, full} or bool(nick) and base.startswith(short + " ") and base.endswith(" " + nick)


MAX_SEASON_GAMES = 45
JOIN = re.compile(r"\s*/\s*|\s+(?:&|and)\s+", re.I)


def joined(name, comma=True):
    """The two men of 'Chris Holtmann/Jake Diebler' (B128): a program list that gives one cell to a season's two
    coaches. B166: 'A & B' and 'A and B' too, which stood as one man in 7 cells ("Fred McCall & Danny Roberts" with
    Campbell's 20-10 of 1968-69, "Shawn Forrest and Al Grushkin" at Arkansas State). -> [names] or None."""
    n = drop_school(name)
    parts = [p.strip() for p in JOIN.split(n)]
    if comma and len(parts) < 2 and "," in n:
        # B172: a comma between two full names (Drexel's 1907-08 "Walter S. Brokaw, F. Bennett" and 1908-09
        # "F. Bennett, G. Doughty" stood as two men who never existed), not before a suffix ("Joe Dean, Jr.")
        cp = [p.strip() for p in n.split(",")]
        if all(len(p.split()) >= 2 for p in cp):
            parts = cp
    return parts if len(parts) >= 2 and all(parts) else None


SUFFIX = re.compile(r"^(jr|sr|ii|iii|iv)\.?$", re.I)


def unreverse(name):
    """'Mitchell, Frederick' -> 'Frederick Mitchell' (B172: Oakland's list gives its 1978-79 coach surname first)."""
    m = re.fullmatch(r"([A-Z][A-Za-z'\-]+),\s*([A-Z][A-Za-z'\-]+\.?)", (name or "").strip())
    return f"{m.group(2)} {m.group(1)}" if m and not SUFFIX.match(m.group(2)) else name


def linked_name(c):
    """The name a coach's own Wikipedia title gives ('Charles F. Miller (coach)' -> 'Charles F. Miller'), or ''."""
    return re.sub(r"\s*\([^()]*\)$", "", (c or {}).get("wiki") or "").strip()


def clean(reg):
    """The registry with B128's rows put right, in place, for every build (the cloud's nightly one too, which does
    not run this module's build()). -> reg, with reg["uncoached"] {team|season: [rows naming no person, W-L kept]},
    reg["removed"] {id: {name, why}} and reg["cleaned"] (counts).

    1. A row that names no person (not_a_person) leaves the coaches: its team-season keeps its record with no head
       coach on record (the programs table).
    2. A row that joins two men ('A/B') becomes one row each for the men it names, each a coach the registry
       already has at that team under that name, split with the record unknown (split_unknown, as for the 43
       team-seasons the registry already splits that way). The whole season's record had gone to one of them
       or to a man who never existed ('Chris Holtmann/Jake Diebler', 22-14). A name with no such coach is left
       out; when neither half has one, the season has no coach on record.
    3. One coach twice in one team-season (75: Indiana State's list once with his college and once without,
       Elon's "Graham "Doc" Mathis" and "Doc Mathis") is one row: the one with a record, then more sources.
    4. A display name loses a trailing college (drop_school); one that still names no person takes the name his
       own rows give him most.
    5. A coach left with no row whose name names no person or two men is removed (reg["removed"])."""
    co, names = reg["coaches"], reg.get("names") or {}
    at_team = defaultdict(set)                     # (clean name, team) -> coach ids with a row under that name there
    for k, rs in reg["seasons"].items():
        t = k.split("|", 1)[0]
        for r in rs:
            n = r.get("name") or ""
            if not not_a_person(n, names.get(t)) and not joined(n):
                at_team[(drop_school(n).lower(), t)].add(r["coach"])
    had = {r["coach"] for rs in reg["seasons"].values() for r in rs}
    uncoached, n_split, n_dup, n_left = {}, 0, 0, 0
    n_long = 0
    for k in sorted(reg["seasons"]):
        for r in reg["seasons"][k]:
            # B175: a record over MAX_SEASON_GAMES games is no one season's. Belmont's list gives each coach's tenure on
            # one line (Don Purdy's 1978-79 read 116-138), Florida State's 1971-72 was counted twice (54-12), and
            # Xavier's list gives Ned Wulk's 1952-53 as 161-12. The most a team has played in the registry's real
            # seasons is 45 (Oregon 1944-45, 30-15); in its seasons since 1946, 41.
            if r.get("w") is not None and r.get("l") is not None and r["w"] + r["l"] > MAX_SEASON_GAMES:
                r.update(w=None, l=None, games_over=r["w"] + r["l"])
                n_long += 1
        t = k.split("|", 1)[0]
        out = []
        for r in reg["seasons"][k]:
            n = r.get("name") or (co.get(r["coach"]) or {}).get("name") or ""
            # B172: not a season with its games on record ("Mark Price, Houston Fancher", Charlotte 2017-18): split, its
            # games would lose their coach, as Ohio State's 2023-24 did (B162); the games' own coaches settle those
            parts = None if not_a_person(n, names.get(t)) else joined(n, comma=r.get("games") is None)
            if parts is None and not not_a_person(n, names.get(t)):
                out.append(dict(r, name=unreverse(r["name"])) if r.get("name") and unreverse(r["name"]) != r["name"] else r)
                continue
            men = []
            own = linked_name(co.get(r["coach"])).lower()
            for p in parts or []:
                ids = at_team.get((p.lower(), t), set())
                ids = {r["coach"]} if r["coach"] in ids else ids       # the man the row is already his (Greg Jackson, two ids at Delaware State)
                if not ids and own and own == p.lower():                 # B166: the man the cell links to, with no other row there
                    ids = {r["coach"]}                                   # ("Shawn Forrest and Al Grushkin" links Shawn Forrest)
                if len(ids) == 1 and next(iter(ids)) not in {m for _, m in men}:
                    men.append((p, next(iter(ids))))
            if men:
                n_split += 1
                n_left += len(parts) - len(men)
                for p, cid in men:
                    out.append(dict(r, name=p, coach=cid, w=None, l=None, games=None, split_unknown=True, joined=n))
            else:
                uncoached.setdefault(k, []).append(dict(name=n, w=r.get("w"), l=r.get("l"), games=r.get("games"), interim=r.get("interim"),
                                                        confirmed=r.get("confirmed"), src=r.get("src") or [], why="two men in one name" if parts else "names no person"))
        seen = {}
        for r in out:
            c = r["coach"]
            if c in seen:
                n_dup += 1
                a = seen[c]
                rank = lambda x: (x.get("w") is not None, x.get("games") is not None, len(x.get("sources") or []), drop_school(x.get("name")) == (x.get("name") or ""))
                if rank(r) > rank(a):
                    seen[c] = r
            else:
                seen[c] = r
        if seen:
            reg["seasons"][k] = list(seen.values())
            uncoached.pop(k, None)        # B166: a cell that names no one beside a coach of the season adds no season without one
        else:
            del reg["seasons"][k]
            if len(uncoached.get(k) or []) > 1:   # B166: two pages' cells for one season, both naming no one: one season
                one = {}
                for u in uncoached[k]:
                    key = (u["w"], u["l"], json.dumps(u["games"]))
                    if key in one:
                        one[key]["src"] = one[key]["src"] + [x for x in u["src"] if x not in one[key]["src"]]
                    else:
                        one[key] = u
                if any(u["w"] is not None for u in one.values()):
                    one = {k_: u for k_, u in one.items() if u["w"] is not None}
                uncoached[k] = list(one.values())
    has = defaultdict(list)
    for k, rs in reg["seasons"].items():
        for r in rs:
            has[r["coach"]].append(r.get("name") or "")
    removed, renamed = {}, 0
    for cid in sorted(co):
        c = co[cid]
        bad = not_a_person(c["name"]) or joined(c["name"]) or any(not_a_person(c["name"], names.get(t)) for t in c.get("teams") or [])
        if cid in had and cid not in has and bad:
            removed[cid] = dict(name=c["name"], why="two men in one name" if joined(c["name"]) else "names no person")
            del co[cid]
            continue
        new = unreverse(drop_school(c["name"]))
        if bad and has.get(cid):
            good = [drop_school(x) for x in has[cid] if not not_a_person(x) and not joined(x)]
            new = max(sorted(set(good)), key=good.count) if good else new
        if new != c["name"]:
            c["name"] = new
            renamed += 1
    reg["uncoached"], reg["removed"] = uncoached, removed
    reg["cleaned"] = dict(uncoached_rows=sum(len(v) for v in uncoached.values()), split=n_split, left_out=n_left, duplicates=n_dup,
                          removed=len(removed), renamed=renamed, too_many_games=n_long)
    return reg


#  B336 (Dec 2026): Wikipedia links a school once in a biography's infobox, so of "Gonzaga (GA)" and "Gonzaga
#  (assistant)" only the first has a title, and "Indiana (assistant)" after "Indiana" as a player none; and one program
#  article has two titles in use, "Arkansas Razorbacks basketball" and "Arkansas Razorbacks men's basketball". Counting
#  only a stint linked by the exact title, 231 head coaches' staff seasons came up short: Mark Few read 1 season before
#  his first head job (10), and Dan Dakich had no mentor for twelve seasons under Bob Knight.
ROLE_WORD = re.compile(r"assist|asst|assoc|asso\.|\bahc\b|\bga\b|g\.a\.|graduate|\bvol|interim|acting|\bhc\b|head coach|^men's$|^$|"
                       r"\bdir\b|director|operations|\bdo?bo\b|video|special|student|manager|staff|analyst|\bsa\b|\bvc\b|\bqca\b", re.I)
OTHER_SPORT = re.compile(r"football|baseball|track|hockey|softball|soccer|lacrosse|tennis|golf|wrestling|volleyball|swimming|cross country|\bline\b|backfield|\bends\b", re.I)


def biographies(path=None):
    """wiki/coaches.json, each stint's role read again from its own text: the file may be from a parse before the short
    forms were known (B341)."""
    path = path or os.path.join(OUT, "wiki", "coaches.json")
    BIO = json.load(open(path)) if os.path.exists(path) else {}
    for b in BIO.values():
        for st in b.get("stints") or []:
            if st.get("team"):
                st["role"] = W.stint_role(st["team"])
    return BIO


def program_titles(P):
    """{article title: team id}, with and without "men's": one article, two titles."""
    art = {}
    for tid, x in P.items():
        a = x.get("article")
        for v in ((a, a.replace(" men's basketball", " basketball"), re.sub(r"(?<!men's) basketball$", " men's basketball", a)) if a else ()):
            art.setdefault(v, tid)
    return art


def school_key(team):
    """A stint's school without the role: "Gonzaga (assistant)" -> "gonzaga"; "Miami (OH) (assistant)" -> "miami (oh)"."""
    t = re.sub(r"\s*\(([^()]*)\)", lambda m: " " if ROLE_WORD.search(m.group(1).strip()) else m.group(0), team or "")
    t = unicodedata.normalize("NFKD", t.replace("\u2013", "-").replace("\u2014", "-")).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", t).strip().lower()


def schools_by_name(names):
    """{school_key: {team id}} from the registry's names."""
    out = defaultdict(set)
    for t, n in (names or {}).items():
        out[school_key(n.get("name"))].add(t)
    return out


def stint_teams(b, art, byname):
    """[(stint, team id)] for a biography's stints at D1 programs (B336). A linked stint is the program its title names.
    One with no link is the program another stint or playing line of the same biography links under the same school,
    else the one program of exactly that name; never in a biography with a job in another sport, at a school the
    biography links to something else, or on a women's staff."""
    stints = b.get("stints") or []
    linked, other = defaultdict(set), set()
    for st in stints + (b.get("playing") or []):
        if art.get(st.get("team_title") or ""):
            linked[school_key(st.get("team"))].add(art[st["team_title"]])
    for st in stints:
        if st.get("team_title") and not art.get(st["team_title"]):
            other.add(school_key(st.get("team")))
    mixed = any(OTHER_SPORT.search(f"{st.get('team_title') or ''} {st.get('team') or ''}") for st in stints)
    out = []
    for st in stints:
        if art.get(st.get("team_title") or ""):
            out.append((st, art[st["team_title"]]))
            continue
        k = school_key(st.get("team"))
        if st.get("team_title") or st.get("level") or mixed or k in other or "women" in (st.get("team") or "").lower():
            continue
        ids = linked.get(k) or byname.get(k) or set()
        if len(ids) == 1:
            out.append((st, next(iter(ids))))
    return out


def bio_heads(BIO, P, names=None, by_school=None):
    """{(team id, season): [(name, title, source url)]} from coach biographies' head stints at the program: the
    fallback for team-seasons no other source covers. B339: a stint with no link counts too, by its school
    (stint_teams), so a second tenure at a school does. Not an interim one, which is part of a season; not a season D1
    did not list the team; and not a season the article's own season table leaves out between two it has (no team). by_school: a set that takes the (team id,
    season) only an unlinked stint gives."""
    art, byname, listed = program_titles(P), schools_by_name(names), d1_lists()
    was = {v for x in P.values() if x.get("article") for v in (x["article"], x["article"].replace(" men's basketball", " basketball"))}
    joined_d1 = {}                       # a school D1's first list lacks: its first listed season, less 2020-21's odd games
    for s in sorted(listed)[1:]:
        for t in listed[s] - listed[min(listed)]:
            if s != "2020-21":
                joined_d1.setdefault(t, s)
    out, read = defaultdict(list), set()
    for title, b in BIO.items():
        page = b.get("resolved_title") or title
        if page in read:                 # two titles that redirect to one article: its stints once
            continue
        read.add(page)
        table = {x[0] for x in b.get("records") or []}
        for st, tid in stint_teams(b, art, byname):
            if st.get("role") != "head" or st.get("from") is None:
                continue
            if not st.get("team_title") and (st.get("interim") or "(" in school_key(st["team"])):
                continue
            for y in range(st["from"], st.get("to") or CURRENT_END):
                s = f"{y}-{str(y + 1)[2:]}"
                if st.get("team_title") not in was:
                    if tid not in listed.get(s, {tid}) or s < joined_d1.get(tid, ""):
                        continue
                    if s not in table and any(x < s for x in table) and any(x > s for x in table):
                        continue
                    if by_school is not None:
                        by_school.add((tid, s))
                out[(tid, s)].append((b.get("name") or title, page, b.get("source_url")))
    return out


def said_vacated(rows, article, coaches):
    """Does a page behind these rows, the program's article or the man's own say wins were vacated or forfeited? None
    when none of them is in the cache. B341: a listed record short of the games' wins was tagged vacated on its own, so
    ESPN's stale 15-17 for Prairie View's 2025-26 (19-18) put "vacated on record" on a season where nothing was."""
    urls = [u for r in rows for u in r.get("src") or [] if "/wiki/" in u]
    titles = [urllib.parse.unquote(u.split("/wiki/", 1)[1]).replace("_", " ") for u in urls] + [article] + [(coaches.get(r["coach"]) or {}).get("wiki") for r in rows]
    texts = [(W.cached_title(t.split("#")[0]) or {}).get("wikitext") for t in dict.fromkeys(t for t in titles if t)]
    texts = [x for x in texts if x]
    return any(re.search(r"vacat|forfeit", x, re.I) for x in texts) if texts else None


def article_doubt(b, season, gl, listed=False):
    """Why a season with no source but the man's own article is left without a coach, or None (B339). A record his
    article gives for it must be the one his games give (Delaware State's 2017-18: Keith Walker's article has 3-25, the
    games are 4-28); two lines for the season, or
    under half the games of his nearest season there, say he coached part of it (Georgia 1949-50, 4-2). listed: the
    program's own coach list has him that season, a second source, and a record a game apart is then no doubt."""
    own = [x for x in (b or {}).get("records") or [] if x[0] == season]
    if len(own) > 1:
        return "his article gives the season two lines"
    if not own or season == SEASONS[-1]:
        return None
    n = own[0][2] + own[0][3]
    near = sorted((x for x in b["records"] if x[0] != season and x[1] == own[0][1]), key=lambda x: (abs(int(x[0][:4]) - int(season[:4])), x[0]))
    if near and 2 * n < near[0][2] + near[0][3]:
        return "his article's record is part of a season"
    won = sum(1 for g in gl or [] if g[2])
    if gl and not listed and (won, len(gl) - won) != tuple(own[0][2:]):
        return "his article's record is not the games'"
    return None


def team_names():
    out = {}
    d = os.path.join(RS.PUBLIC, "cbb", "teams")
    for f in sorted(os.listdir(d)):
        for t in json.loads(gzip.open(os.path.join(d, f)).read())["teams"]:
            out[t["id"]] = dict(name=t.get("name"), full=t.get("full"), abbr=t.get("abbr"), color=t.get("color"), alt=t.get("alt"))
    return out


OLD_ID = re.compile(r"[23]\d{8}$")            # ESPN's early game ids: year, day of the year, home team (323270135)


def one_id_a_game(rows):
    """B333: ESPN keeps some games under two ids, the early one (323270135) and a later one (400408525), both Duke 89,
    Minnesota 71 on 2012-11-22. Counted twice they gave 77 team-seasons an extra win or loss, 75 of them in 2011-12 and
    2012-13 (Duke's 2012-13 read 31-6, not 30-6). A second id for the same day and the same two teams is the same game
    when the score is the same, or when one id is an early one and the other is not (LSU New Orleans at Boise State
    2012-12-23, 49-67 and 51-67): the later id's score stands. Two real games on one day stay two: Kansas City and
    Mid-America's 98-42 and 95-36 (2020-12-19), Indiana State's and USC's of 2004-12-21. An unplayed 0-0 row is no
    game. rows: [(date, gid, home, away, home points, away points)]. -> the rows, one a game"""
    out, at = [], defaultdict(list)
    for r in sorted(rows, key=lambda r: (bool(OLD_ID.match(str(r[1]))), str(r[1]))):
        date, gid, h, a, hs, as_ = r
        if hs == as_:
            continue
        old = bool(OLD_ID.match(str(gid)))
        score = {h: hs, a: as_}
        if any(score == sc or old != o for sc, o in at[(date, frozenset((h, a)))]):
            continue
        at[(date, frozenset((h, a)))].append((score, old))
        out.append(r)
    return sorted(out, key=lambda r: (r[0], str(r[1])))


def season_games():
    """{season: {team: [(date, gid, won)]}} in date order, every game on file (2002-03 on), each once (one_id_a_game)."""
    out = {}
    for s in SEASONS:
        p = os.path.join(OUT, "games", f"{s}.json.gz")
        rows = []
        if os.path.exists(p):
            for g in GM.load(s):
                rows.append((g["date"], g["gid"], g["home"], g["away"], g["hs"], g["as_"]))
        else:
            q = os.path.join(CBB, "rebuilt", s, "games.pkl")      # College Savant's own table, written on this Mac
            if not os.path.exists(q):
                continue
            G = pd.read_pickle(q)
            rows = [(r.date, r.gid, r.home, r.away, r.hs, r.as_) for r in G.itertuples()]
        by = defaultdict(list)
        for date, gid, h, a, hs, as_ in one_id_a_game(rows):
            by[h].append((date, gid, hs > as_))
            by[a].append((date, gid, as_ > hs))
        for t in by:
            by[t].sort()
        out[s] = dict(by)
    return out


def espn_by_ts():
    out = defaultdict(list)
    for y in range(2014, 2028):
        s = RS.season_label(y)
        for c in EC.load_year(y):
            if c["team"]:
                out[(s, c["team"])].append(c)
    # drop the off-season hire listed at 0-0 beside a man with games
    for k, v in out.items():
        if len(v) > 1 and any((c["w"] or 0) + (c["l"] or 0) > 0 for c in v):
            out[k] = [c for c in v if (c["w"] or 0) + (c["l"] or 0) > 0]
    return out


def running_cut(gl, first):
    """How many of the season's games, [(date, gid, won)] in order, make the first coach's record; None when none do."""
    w = l = 0
    for i, (_, _, won) in enumerate(gl):
        w += won; l += not won
        if (w, l) == (first["w"], first["l"]):
            return i + 1
    return None


def closing_cut(gl, first):
    """B334: the first-listed man's record can be the season's last stretch: ESPN lists McNeese's 2023-24 as Will Wade
    22-2 and Brandon Chambers, and Wade was suspended for the first ten games. -> the index his stretch starts at, when
    the season's closing games are exactly his record and there are games before them; else None."""
    n = first["w"] + first["l"]
    if not 0 < n < len(gl):
        return None
    return len(gl) - n if sum(1 for g in gl[-n:] if g[2]) == first["w"] else None


def all_games(gl, rows):
    """The games are the coaches' records added up, all of them. Then a running record that never equals the first
    man's says he did not coach the first stretch: Syracuse 2015-16, Jim Boeheim 19-9 and Mike Hopkins 4-5 over the
    nine games in December and January Boeheim was suspended for. The cut is unknown, as it is without records."""
    won = sum(1 for g in gl if g[2])
    return all(r.get("w") is not None and r.get("l") is not None for r in rows) \
        and (won, len(gl) - won) == (sum(r["w"] for r in rows), sum(r["l"] for r in rows))


# A season with two men that is not two stretches: his record is right and the games under it are not known.
NOT_TWO_STRETCHES = {("97", "2021-22"): "Mike Pegues also had the first six games, while Chris Mack was suspended"}


def two_men(tid, s, ib, pr, es, gl):
    """B163: the season's article names two head coaches, and some source says what one of them did. -> [first, second] with
    each man's record, or None. A record comes from the program's year table, ESPN's coach page or "(First 9 games)" in the
    article, and counts only when the season's games give exactly it at one end; the other man has the rest. Where both men
    have a record on file, the two must add up to the season."""
    who = (ib or {}).get("men") or []
    if len(who) != 2 or not gl or (tid, s) in NOT_TWO_STRETCHES or nkey(who[0]["name"]) == nkey(who[1]["name"]):
        return None
    if ib.get("w") is not None and ib.get("l") is not None and ib["w"] + ib["l"] != len(gl):
        return None                                                 # games missing from one of them: no cut can be trusted
    n, won = len(gl), sum(1 for g in gl if g[2])

    def on_file(m):
        for r in pr:
            if nkey(r["coach"]) == nkey(m["name"]) and r.get("how") in ("yearly_record", "table") and r.get("w") is not None and r.get("l") is not None:
                yield r["w"], r["l"], r["source_url"]
        for c in es:
            if nkey(f"{c['first']} {c['last']}") == nkey(m["name"]) and (c["w"] or 0) + (c["l"] or 0) > 0:
                yield c["w"], c["l"], c["source"]

    recs = [[r for r in on_file(m) if r[0] + r[1] < n] for m in who]
    both = [(a, b) for a in recs[0] for b in recs[1] if (a[0] + b[0], a[1] + b[1]) == (won, n - won)]
    if recs[0] and recs[1] and not both:
        return None
    fits = []                                                       # (games of the first stretch, its man, the source)
    for order in ((0, 1), (1, 0)) if both else ((0, 1),):
        a, b = order
        heads = [x[a] for x in both] or recs[a]
        tails = [x[b] for x in both] or recs[b]
        for w, l, src in heads:
            if sum(1 for g in gl[:w + l] if g[2]) == w:
                fits.append((w + l, a, src))
        for w, l, src in tails:
            # one or two closing games fit too easily: ESPN gives Saah Nimley 0-1 for the season he finished at Charleston Southern
            if (w + l >= 5 or both) and sum(1 for g in gl[n - w - l:] if g[2]) == w:
                fits.append((n - w - l, a, src))
    if len({f[:2] for f in fits}) > 1:
        return None                                                 # the games fit more than one cut
    cut = fits[0] if fits else None
    if not cut and not (recs[0] or recs[1]):
        k = who[0]["first"] or (n - who[1]["last"] if who[1]["last"] else None)
        if k and 0 < k < n and (not who[1]["last"] or n - k == who[1]["last"]):
            cut = (k, 0, ib["source_url"])
    if not cut:
        return None
    k, a, src = cut
    out = []
    for m, part in ((who[a], gl[:k]), (who[1 - a], gl[k:])):
        w = sum(1 for g in part if g[2])
        link = next((r["coach_title"] for r in pr if nkey(r["coach"]) == nkey(m["name"]) and r.get("coach_title")), None) or m["title"]
        tag = m["interim"] or any(r.get("interim") for r in pr if nkey(r["coach"]) == nkey(m["name"]) and m is who[1])
        out.append(dict(name=m["name"], title=link, w=w, l=len(part) - w, interim=bool(tag), both=True, src=list(dict.fromkeys([ib["source_url"], src]))))
    return out


def renamed_ids(old, new, before=None):
    """{id the last registry had: the id its man has now}, for ids this build no longer makes. A coach's id is his
    article's title, so a program page that starts to link him gives him another (Hank Plona, "hank-plona-98" to
    "hank-plona"), and a join made here leaves the id he had with nothing (Donte Jackson, "donte-jackson-2010"): his
    old address, and the stored bundles, still use it. Every season the old id had that is still on record must
    be under one id, of the same name. `before`: the last registry's own renames, carried on."""
    ids = set(new["coaches"])
    rows, out = defaultdict(list), {}
    for k, rs in old["seasons"].items():
        for r in rs:
            if r["coach"] not in ids:
                rows[r["coach"]].append(k)
    for cid, ks in rows.items():
        name = nkey(old["coaches"][cid]["name"])
        to = [{r["coach"] for r in new["seasons"].get(k) or [] if nkey(r["name"]) == name} for k in ks]
        to = [x for x in to if x]
        if to and len(set().union(*to)) == 1:
            out[cid] = next(iter(to[0]))
    for a, b in (before or {}).items():
        b = out.get(b, b)
        if a not in ids and a not in out and b in ids:
            out[a] = b
    return out


def renames(reg):
    """The ids registry.build() renamed (renamed_ids) join load()'s own moves: the page at an old address sends its
    links on, and the stored bundles' stats follow. Last in load(), so each goes where the id it became ended up."""
    moved = reg.setdefault("moved", {})
    for a, b in sorted((reg.get("renamed") or {}).items()):
        b = moved.get(b, b)
        if a not in reg["coaches"] and a not in moved and b in reg["coaches"]:
            moved[a] = b
    return moved


def whole_names(progs):
    """B339: Eastern Michigan's and Holy Cross's season lists give the coach by surname alone ("Boyce", "Kearney"), which
    names nobody to valid_name, so about 80 seasons had no coach though the same school's coach list has the man. Where a
    season has that one line and no other, and exactly one man on the coach list coached that season, by that surname, the
    line is his: his name and link, the line's own record. The record stays blank when he coached that one season and the
    coach list gives it otherwise (M. Everett Dick, 0-4 in one table and 0-2 in the other). -> [(team, season, name)]"""
    letters = lambda x: re.sub(r"[^a-z]", "", (x or "").lower())
    done = []
    for t, p in sorted((progs or {}).items()):
        by = defaultdict(list)
        for r in p.get("seasons") or []:
            by[r.get("season")].append(r)
        for s, rs in sorted(by.items(), key=lambda x: x[0] or ""):
            word = (rs[0].get("coach") or "").strip()
            if len(rs) != 1 or not s or not word or len(word.split()) != 1 or not letters(word):
                continue
            on = [c for c in p.get("coach_list") or [] if None not in (c.get("from"), c.get("to")) and c["from"] <= int(s[:4]) < c["to"]]
            last = [w for w in (on[0].get("coach") or "").split() if letters(w) not in ("jr", "sr", "ii", "iii", "iv")] if len(on) == 1 else []
            if len(last) < 2 or letters(last[-1]) != letters(word):
                continue
            rs[0].update(coach=on[0]["coach"], coach_title=rs[0].get("coach_title") or on[0].get("coach_title"), cell=word)
            if on[0]["to"] - on[0]["from"] == 1 and on[0].get("w") is not None and (on[0]["w"], on[0].get("l")) != (rs[0].get("w"), rs[0].get("l")) \
                    and sum(1 for c in p["coach_list"] if nkey(c.get("coach")) == nkey(on[0]["coach"])) == 1:
                rs[0].update(w=None, l=None)
            done.append((t, s, on[0]["coach"]))
    return done


def build(log=print):
    P = json.load(open(os.path.join(OUT, "wiki", "programs.json")))
    WS = json.load(open(os.path.join(OUT, "wiki", "seasons.json")))
    BIO = biographies()
    ESP = espn_by_ts()
    whole_names(P)
    for tid in P:
        P[tid]["seasons"] = [r for r in (P[tid].get("seasons") or []) if valid_name(r.get("coach"))]
    # B163: a note stuck to the name, "Steve Alford (6th season, fired)", is no name, and valid_name() drops the article below;
    # its list of men is still read, for two_men() alone
    BOTH = {(tid, s): v for tid, by in WS.items() for s, v in by.items() if len(v.get("men") or []) == 2}
    for tid in WS:
        WS[tid] = {k: v for k, v in WS[tid].items() if valid_name(v.get("coach"))}
    names = team_names()
    BS = set()
    BH = bio_heads(BIO, P, names, BS)
    games = season_games()
    coaches = {}
    by_title, by_key = {}, defaultdict(set)

    def coach_id(name, title, team):
        """One id per person: the Wikipedia title if linked, else a match by name key among coaches
        already seen at this team or with this exact name, else the name with the team."""
        if title:
            t = title.split("#")[0]
            if t in by_title:
                return by_title[t]
            cid = slug(t)
            by_title[t] = cid
        else:
            k = nkey(name)
            # B125 (Dec 2026): by_key holds a set, whose order changes from run to run, so with two ids of the name at
            # the team (Henry Bibby's USC 1995-96 row, name only, made henry-bibby-30 before his linked seasons) the
            # pick was a coin toss: a rebuild moved his 2004-05 there. Now the plain id first, then the id itself, so
            # the file repeats and a plain row joins a linked namesake only through plain_moves' checks at load().
            hits = sorted((c for c in by_key.get(k, ()) if team in coaches[c]["teams"]), key=lambda c: (bool(coaches[c]["wiki"]), c))
            if hits:
                return hits[0]
            hits = list(by_key.get(k, ()))
            cid = hits[0] if len(hits) == 1 else slug(name) + "-" + str(team)
        if cid not in coaches:
            bio = BIO.get(title) if title else None
            coaches[cid] = dict(id=cid, name=name, wiki=title, wiki_url=(bio or {}).get("source_url") or (f"https://en.wikipedia.org/wiki/{title.replace(' ', '_')}" if title else None),
                                born=(bio or {}).get("born"), birthplace=(bio or {}).get("birthplace"), espn=None, teams=set())
        coaches[cid]["teams"].add(team)
        by_key[nkey(name)].add(cid)
        return cid

    ts = {}                         # (team, season) -> [rows]
    review = []
    for tid in sorted(set(P) | set(WS) | {k[1] for k in ESP} | {t for t, _ in BH}):
        prog = (P.get(tid) or {}).get("seasons") or []
        by_season = defaultdict(list)
        for r in prog:
            by_season[r["season"]].append(r)
        seasons_here = {s for t, s in BOTH if t == tid} | set(by_season) | set((WS.get(tid) or {}).keys()) | {s for (s, t) in ESP if t == tid} | {s for (t, s) in BH if t == tid}
        for s in sorted(seasons_here):
            if int(s[:4]) < HIST_FROM:
                continue
            ib = (WS.get(tid) or {}).get(s)
            pr = by_season.get(s, [])
            es = ESP.get((s, tid), [])
            # B334: ESPN's 0-0 line in a finished season is the man hired after it (McNeese's 2024-25 read Bill Armstrong,
            # hired in 2025, for Will Wade's 28-7): it names the coach only when nothing else does
            es_games = es if s == SEASONS[-1] else [c for c in es if (c["w"] or 0) + (c["l"] or 0) > 0]
            firm = [r for r in pr if r.get("how") in ("yearly_record", "table") and not r.get("unconfirmed")]
            known = len(firm) >= 2 and all(r.get("w") is not None for r in firm)        # the program's own table splits it already
            rows = [] if known else two_men(tid, s, BOTH.get((tid, s)), pr, es, (games.get(s) or {}).get(tid)) or []
            if rows:
                pass
            elif ib and len(firm) >= 2 and any(nkey(r["coach"]) == nkey(ib["coach"]) for r in firm):
                rows = [dict(name=r["coach"], title=r.get("coach_title"), w=r.get("w"), l=r.get("l"), interim=bool(r.get("interim")), src=[r["source_url"], ib["source_url"]]) for r in firm]
            elif ib:
                agree = [r for r in pr if nkey(r["coach"]) == nkey(ib["coach"])]
                ttl = ib.get("coach_title") or next((r.get("coach_title") for r in agree if r.get("coach_title")), None)
                rows = [dict(name=ib["coach"], title=ttl, w=ib.get("w"), l=ib.get("l"), interim=ib["interim"] or any(r.get("interim") for r in agree),
                             src=[ib["source_url"]] + [r["source_url"] for r in agree][:1])]
                others = [r for r in pr if nkey(r["coach"]) != nkey(ib["coach"]) and r.get("how") in ("yearly_record", "table")]
                if others and ib.get("lead_interim"):
                    review.append(dict(team=tid, season=s, why="infobox names one coach, the program list another, the lead mentions an interim",
                                       infobox=ib["coach"], program=[r["coach"] for r in others], src=ib["source_url"]))
            elif firm:
                rows = [dict(name=r["coach"], title=r.get("coach_title"), w=r.get("w"), l=r.get("l"), interim=bool(r.get("interim")), src=[r["source_url"]]) for r in firm]
            elif es_games or (es and not pr and not BH.get((tid, s))):
                rows = [dict(name=f"{c['first']} {c['last']}", title=None, w=c["w"], l=c["l"], interim=False, src=[c["source"]]) for c in es_games or es]
            elif pr:
                rows = [dict(name=r["coach"], title=r.get("coach_title"), w=r.get("w"), l=r.get("l"), interim=bool(r.get("interim")), src=[r["source_url"]], unconfirmed=True) for r in pr]
            elif BH.get((tid, s)):
                line = {nkey(c["coach"]) for c in (P.get(tid) or {}).get("coach_list") or [] if None not in (c.get("from"), c.get("to")) and c["from"] <= int(s[:4]) < c["to"]}
                why = [(n, article_doubt(next((b for ti, b in BIO.items() if (b.get("resolved_title") or ti) == t_), None), s, (games.get(s) or {}).get(tid), nkey(n) in line))
                       for n, t_, u in BH[(tid, s)][:2] if (tid, s) in BS]
                if any(w for _, w in why):
                    review.append(dict(team=tid, season=s, why="only his own article names the coach, and " + "; ".join(w for _, w in why if w), coaches=[n for n, _ in why], src=BH[(tid, s)][0][2]))
                    continue
                rows = [dict(name=n, title=t_, w=None, l=None, interim=False, src=[u], unconfirmed=True, how="biography") for n, t_, u in BH[(tid, s)][:2]]
            if not rows:
                continue
            # confirmation and the ESPN id
            for r in rows:
                kinds = set()
                if (ib and nkey(ib["coach"]) == nkey(r["name"])) or r.get("both"):
                    kinds.add("infobox")
                if any(nkey(x["coach"]) == nkey(r["name"]) and x.get("how") == "yearly_record" for x in pr):
                    kinds.add("yearly")
                if any(nkey(x["coach"]) == nkey(r["name"]) for x in pr):
                    kinds.add("program")
                match = [c for c in es if nkey(f"{c['first']} {c['last']}") == nkey(r["name"])]
                if match:
                    kinds.add("espn")
                    r["espn"] = match[0]["cid"]
                    r["espn_w"], r["espn_l"] = match[0]["w"], match[0]["l"]
                    if match[0]["source"] not in r["src"]:
                        r["src"].append(match[0]["source"])
                    r["born"] = match[0]["born"]
                    r["birthplace"] = match[0]["birthplace"]
                r["confirmed"] = bool(kinds & {"infobox", "yearly"}) or len(kinds) >= 2
                if r.get("unconfirmed"):
                    r["confirmed"] = len(kinds) >= 2
                r["sources"] = sorted(kinds)
                if es and not match and s >= "2014-15":
                    review.append(dict(team=tid, season=s, why="ESPN names a different coach", ours=r["name"], espn=[f"{c['first']} {c['last']}" for c in es], src=r["src"][0]))
            # dedupe one person twice
            seen, uniq = set(), []
            for r in rows:
                k = nkey(r["name"])
                if k not in seen:
                    seen.add(k); uniq.append(r)
            rows = uniq
            for r in rows:
                r["coach"] = coach_id(r["name"], r.get("title"), tid)
                c = coaches[r["coach"]]
                if r.get("espn"):
                    c["espn"] = c["espn"] or r["espn"]
                    c["born"] = c["born"] or r.get("born")
                    c["birthplace"] = c["birthplace"] or r.get("birthplace")
            ts[(tid, s)] = rows
    # ---------------------------------------------------------------- one person, one id
    # A season row with no linked article gets its own id (name + team) when it comes first: John
    # Calipari's UMass seasons became "john-calipari-113" beside his linked id. Merge such an id into a
    # linked coach of the same name only when that coach's own biography lists a head-coaching stint at
    # the program in that season, so a namesake is never merged.
    merged = {}
    titled = defaultdict(list)
    for cid, c in coaches.items():
        if c.get("wiki"):
            titled[nkey(c["name"])].append(cid)
    rows_of = defaultdict(list)
    for (tid, s), rows in ts.items():
        for r in rows:
            rows_of[r["coach"]].append((tid, s))
    for cid, c in list(coaches.items()):
        if c.get("wiki"):
            continue
        for cand in titled.get(nkey(c["name"]), []):
            ttl = coaches[cand]["wiki"]
            if any(any(t_ == ttl or n_ == ttl for n_, t_, _ in BH.get(k, [])) for k in rows_of[cid]):
                merged[cid] = cand
                break
    for (tid, s), rows in ts.items():
        for r in rows:
            if r["coach"] in merged:
                r["coach"] = merged[r["coach"]]
    for old, new in merged.items():
        c = coaches.pop(old)
        n = coaches[new]
        n["teams"] |= set(c["teams"])
        n["espn"] = n["espn"] or c["espn"]
        n["born"] = n["born"] or c["born"]
    # ---------------------------------------------------------------- one head coach per team-game
    who = defaultdict(dict)          # season -> gid -> team -> coach
    rec = []
    for (tid, s), rows in ts.items():
        gl = games.get(s, {}).get(tid)
        if not gl:
            continue
        if len(rows) == 1:
            for date, gid, won in gl:
                who[s].setdefault(gid, {})[tid] = rows[0]["coach"]
            rows[0]["games"] = [gl[0][0], gl[-1][0], len(gl), sum(1 for x in gl if x[2]), sum(1 for x in gl if not x[2])]
            continue
        first = rows[0]
        both = first.get("w") is not None and first.get("l") is not None and rows[1].get("w") is not None
        cut = running_cut(gl, first) if both else None
        if both and not (cut is None and all_games(gl, rows)):
            late = closing_cut(gl, first) if cut is None and len(rows) == 2 else None
            if late:
                cut = late
                rows.reverse()
            if cut is None:
                cut = min(len(gl), (first["w"] or 0) + (first["l"] or 0))
                review.append(dict(team=tid, season=s, why="split season: the running record never equals the first coach's", first=first["name"], src=first["src"][0]))
                for r in rows:
                    r["confirmed"] = False
            parts = [gl[:cut], gl[cut:]]
            # B334: ESPN gives Brandon Chambers 3-2, and McNeese went 8-2 in the ten games Wade missed: another man had five
            # of them, and which is not known. The ten have no coach and his record stays the listed 3-2.
            won = sum(1 for x in parts[0] if x[2])
            if late:           # all_games() has the seasons whose records add up, so here his never covers them
                review.append(dict(team=tid, season=s, why=f"the first {cut} games are {won}-{cut - won}, not {rows[0]['name']}'s listed {rows[0]['w']}-{rows[0]['l']}: another man had some of them", src=rows[0]["src"][0]))
                parts[0] = []
            for r, part in zip(rows[:2], parts):
                for date, gid, won in part:
                    who[s].setdefault(gid, {})[tid] = r["coach"]
                r["games"] = [part[0][0], part[-1][0], len(part), sum(1 for x in part if x[2]), sum(1 for x in part if not x[2])] if part else None
            for r in rows[2:]:
                r["games"] = None
            rows[0]["split"] = rows[1]["split"] = True
        else:
            # the cut is unknown: the infobox's coach (or the first) gets every game; flagged
            main = next((r for r in rows if "infobox" in r["sources"]), rows[0])
            for date, gid, won in gl:
                who[s].setdefault(gid, {})[tid] = main["coach"]
            main["games"] = [gl[0][0], gl[-1][0], len(gl), sum(1 for x in gl if x[2]), sum(1 for x in gl if not x[2])]
            for r in rows:
                r["confirmed"] = False
                r["split_unknown"] = True
            review.append(dict(team=tid, season=s, why="split season without both records: every game to " + main["name"], coaches=[r["name"] for r in rows], src=main["src"][0]))
    # ---------------------------------------------------------------- the checks
    check = dict(team_seasons=len(ts), coaches=len(coaches), merged_ids=len(merged), merged_examples=sorted(merged.items())[:15])
    two = sum(1 for s, gm in who.items() for gid, tm in gm.items() if len(set(tm.values())) != len(tm))
    covered = Counter()
    missing = []
    for s, by in games.items():
        for tid, gl in by.items():
            if tid not in names:
                continue
            n_ok = sum(1 for d, gid, w in gl if who.get(s, {}).get(gid, {}).get(tid))
            covered[s] += n_ok
            covered[s + "_all"] += len(gl)
            if n_ok < len(gl):
                missing.append([s, tid, names[tid]["full"], len(gl) - n_ok])
    check["team_games_with_one_coach"] = {s: round(covered[s] / max(1, covered[s + "_all"]), 4) for s in SEASONS if covered[s + "_all"]}
    check["team_games_missing_coach"] = len(missing)
    check["missing_examples"] = missing[:40]
    check["one_coach_per_team_game"] = two == 0
    exact = within1 = n = vac = 0
    era = [0, 0, 0]
    bad = []
    for (tid, s), rows in ts.items():
        for r in rows:
            g = r.get("games")
            if not g or r.get("w") is None or r.get("split_unknown"):
                continue
            n += 1
            dw, dl = g[3] - r["w"], g[4] - r["l"]
            if dw == 0 and dl == 0:
                exact += 1
            if s >= "2013-14" and not (r["w"] < g[3] and abs(dl) <= 1):
                era[0] += 1; era[1] += dw == 0 and dl == 0; era[2] += abs(dw) <= 1 and abs(dl) <= 1
            if abs(dw) <= 1 and abs(dl) <= 1:
                within1 += 1
            elif s == SEASONS[-1]:
                continue                    # in progress: the page is behind the games, nothing is vacated
            elif ((r["w"] == 0 and g[3] > 0) or (r["w"] < g[3] and abs(dl) <= 1)) and said_vacated([r], (P.get(tid) or {}).get("article"), coaches) is not False:
                vac += 1
                r["vacated"] = True
            else:
                bad.append([s, tid, r["name"], [r["w"], r["l"]], g[3:5], r["src"][0]])
    check["records"] = dict(n=n, exact=round(exact / max(1, n), 4), within1=round(within1 / max(1, n), 4), vacated=vac, off=len(bad), examples=bad[:30])
    rows_all = [r for rows in ts.values() for r in rows]
    check["records_stats_era"] = dict(n=era[0], exact=round(era[1] / max(1, era[0]), 4), within1=round(era[2] / max(1, era[0]), 4),
                                      passes=era[2] / max(1, era[0]) >= 0.97)
    check["sourced"] = all(r.get("src") for r in rows_all)
    check["unconfirmed"] = sum(1 for r in rows_all if not r["confirmed"])
    check["unconfirmed_stats_era"] = sum(1 for (t, s), rows in ts.items() for r in rows if not r["confirmed"] and s >= "2009-10")
    check["interims"] = sum(1 for r in rows_all if r["interim"])
    log(json.dumps({k: v for k, v in check.items() if k not in ("missing_examples",)})[:3000])
    staff = {}
    for tid, by in WS.items():
        for s, ib in by.items():
            if ib.get("assistants"):
                staff.setdefault(tid, {})[s] = dict(rows=ib["assistants"], src=ib["source_url"])
    for c in coaches.values():
        c["teams"] = sorted(c["teams"])
    out = dict(coaches=coaches, seasons={f"{t}|{s}": rows for (t, s), rows in ts.items()}, who={s: dict(v) for s, v in who.items()},
               staff=staff, review=review, names=names)
    last = os.path.join(OUT, "registry.json")
    if os.path.exists(last):
        was = json.load(open(last))
        out["renamed"] = renamed_ids(was, out, was.get("renamed"))
    json.dump(out, open(last, "w"))
    json.dump(check, open(os.path.join(OUT, "registry-check.json"), "w"), indent=1)
    return out, check


# ---------------------------------------------------------------- one person, one id (B108)
# Two linked ids are one man when their Wikipedia titles resolve to the same article: "Jay Wright
# (basketball)" redirects to "Jay Wright", "Chris Beard (basketball)" to "Chris Beard". The season
# rows came from different team pages that linked him by different titles, so he got two ids, two
# cards and two career ranks (B108, Dec 18 2026: 40 such pairs, Will Wade, Mick Cronin, Mike White
# among them). A pair is merged only when the article is a biography with a birthdate, no member has a
# different birthdate, and the two never share a season (one man, one team a season). Pairs that fail a
# condition stay apart and are listed in moves()' second result: Charlie Woollum, Erv Inniger, Gordon
# Stauffer and J.W. St. Clair hold rows in the same season under both ids, which is a duplicate to
# review, not a merge to make. The merge runs at load, so the cloud (which never runs build()) and every
# finished season's bundle get it too; old ids are kept as `moved` so their links still arrive.
def moves(reg, bio):
    """({old id: kept id}, [held groups]) from the registry and wiki/coaches.json."""
    coaches = reg["coaches"]
    seasons_of = defaultdict(set)
    for k, rows in reg["seasons"].items():
        s = k.split("|", 1)[1]
        for r in rows:
            seasons_of[r["coach"]].add(s)
    groups = defaultdict(list)
    for cid, c in coaches.items():
        t = (c.get("wiki") or "").split("#")[0]
        if t:            # a title with no biography of its own may be the article another title redirects to
            groups[(bio.get(t) or {}).get("resolved_title") or t].append(cid)
    latest = max((s for v in seasons_of.values() for s in v), default=None)
    out, held = {}, []
    for title, ids in sorted(groups.items()):
        if len(ids) < 2:
            continue
        ids = sorted(ids)
        page_born = (bio.get(title) or {}).get("born") or next((b for i in ids if (b := (bio.get(coaches[i]["wiki"]) or {}).get("born"))), None)
        borns = {coaches[i].get("born") for i in ids if coaches[i].get("born")}
        shared = any(seasons_of[a] & seasons_of[b] for n, a in enumerate(ids) for b in ids[n + 1:])
        if not page_born or len(borns) > 1 or shared:
            held.append(dict(article=title, ids=ids, why="shares a season" if shared else "birthdates differ" if len(borns) > 1 else "no birthdate on the article"))
            continue
        cur = [i for i in ids if latest in seasons_of[i]]
        keep = (cur or sorted(ids, key=lambda i: (-len(seasons_of[i]), len(i), i)))[0]
        for i in ids:
            if i != keep:
                out[i] = keep
    plain, plain_held = plain_moves(reg, bio, out)
    out.update(plain)
    twice, twice_held = twice_moves(reg, out, bio)
    out.update(twice)
    out.update(inside_moves(reg, out, bio))
    out.update(born_moves(reg, out))
    return out, held + plain_held + twice_held


def born_moves(reg, done=None):
    """{id: linked id} for one man under his formal first name (B335). ESPN's 2026-27 line is "Anfernee Hardaway", the
    program's list has "Penny Hardaway", and no nickname rule joins the two, so he had a second card for the season in
    progress. A card with no article joins a linked one when both have the same full birthdate and surname, each has a
    season at the same team, they never share a season, and it is the only such card."""
    dn, co = done or {}, reg["coaches"]
    at = defaultdict(set)
    for k, rows in reg["seasons"].items():
        for r in rows:
            at[dn.get(r["coach"], r["coach"])].add(tuple(k.split("|", 1)))
    same = defaultdict(list)
    for cid, c in co.items():
        if cid not in dn and re.fullmatch(r"\d{4}-\d{2}-\d{2}", c.get("born") or ""):
            same[(c["born"], _name_parts(c.get("name"))[1])].append(cid)
    out = {}
    for ids in same.values():
        for a in sorted(i for i in ids if not co[i].get("wiki")):
            to = [b for b in ids if co[b].get("wiki") and {t for t, _ in at[a]} & {t for t, _ in at[b]}
                  and not {s for _, s in at[a]} & {s for _, s in at[b]}]
            if len(to) == 1:
                out[a] = to[0]
    return out


def inside_moves(reg, done=None, bio=None):
    """{id: kept id} (B178): an id whose seasons, all at one program, fall inside another id's run there, under a form
    of his name B164 accepts, neither with a biography and no season shared: High Point's 1963-64 "Thomas Quinn"
    (25-7) stood apart from Tom Quinn's 1962-63, 1964-65 and 1965-66 there. One pair on Dec 20 2026."""
    dn, bio, co = done or {}, bio or {}, reg["coaches"]
    at = defaultdict(lambda: defaultdict(set))
    for k, rows in reg["seasons"].items():
        t, s = k.split("|", 1)
        for r in rows:
            at[dn.get(r["coach"], r["coach"])][t].add(int(s[:4]))
    bysur = defaultdict(list)
    for cid, c in co.items():
        if cid not in dn and c.get("name") and not bio.get((c.get("wiki") or "").split("#")[0]):
            bysur[_name_parts(drop_school(c["name"]))[1]].append(cid)
    out = {}
    for _, ids in sorted(bysur.items()):
        for a in sorted(ids):
            if a in out or len(at[a]) != 1:
                continue
            t, ya = next(iter(at[a].items()))
            cands = [b for b in ids if b != a and b not in out and at[b].get(t) and not ya & at[b][t]
                     and min(at[b][t]) < min(ya) and max(ya) < max(at[b][t]) and same_man_name(co[a]["name"], co[b]["name"])]
            if len(cands) == 1:
                out[a] = cands[0]
    return out


# ---------------------------------------------------------------- a name with no link, one man (B125)
# A program's coach list links a coach in most of its rows and leaves a row or two as plain text: the first season,
# an interim one, the season in progress. A plain row gets the name's own id with the team's (pat-skerry-119), so the
# man had two cards: Pat Skerry's first Towson season and this one on one, the other twelve on the other; Steve
# Fisher's 1988-89 Michigan title apart from his eight seasons there; Greg Gard's interim 2015-16 apart from his
# Wisconsin career. 29 such pairs on Dec 20 2026, all one man. A plain id joins the linked one when it is the only
# linked id of the name key at the team, the two never share a season, and each of its seasons there is within
# PLAIN_GAP seasons of his (or of a plain season that is), or inside a head-coaching stint at the program in his
# biography (Marty Wilson,
# Pepperdine's interim in 1995-96, fifteen years before his own tenure; Henry Swasey, New Hampshire 1922 to 1962).
PLAIN_GAP = 2


def plain_moves(reg, bio, linked_moves=None):
    """({plain id: linked id}, [held]) for ids with no Wikipedia title that are a linked coach of the same name at
    the same team. `linked_moves`: moves() of linked ids already made, so a plain id goes to the id kept."""
    lm = linked_moves or {}
    coaches = reg["coaches"]
    names = reg.get("names") or {}
    at = defaultdict(lambda: defaultdict(set))          # kept id -> team -> seasons
    for k, rows in reg["seasons"].items():
        t, s = k.split("|", 1)
        for r in rows:
            at[lm.get(r["coach"], r["coach"])][t].add(s)
    linked, linked_at = defaultdict(set), defaultdict(set)
    for cid, c in coaches.items():
        if c.get("wiki"):
            # B169: the teams his rows give him as well as his "teams" list, which can miss one (Frosty Cox's lists only
            # Montana, his ten linked Colorado seasons not; Wayne Dobbs's misses George Washington)
            for t in set(c.get("teams") or []) | set(at[lm.get(cid, cid)]):
                linked[(nkey(c.get("name")), t)].add(lm.get(cid, cid))
                linked_at[t].add(lm.get(cid, cid))
    out, held = {}, []
    for cid, c in sorted(coaches.items()):
        # B169: a title with no biography behind it reads as no link ("Brett Reed", two of Lehigh's seasons, beside
        # "Brett Reed (basketball)", Lehigh's head coach since 2007): it joins only a coach whose title has one
        nobio = bool(c.get("wiki")) and c["wiki"].split("#")[0] not in bio
        if (c.get("wiki") and not nobio) or cid in lm or len(at[cid]) != 1:
            continue
        t, mine = next(iter(at[cid].items()))
        # B169: a "Sr." is not the man without one (nkey drops the suffix: Mississippi State's "Kermit Davis Sr" would
        # have joined his son's card); no join made on Dec 20 2026 had two suffixes that differ
        sx = _name_parts(c.get("name"))[3]
        same_sx = lambda k: _name_parts(coaches[k]["name"])[3] == sx or _name_parts(linked_name(coaches[k]))[3] == sx
        cands = sorted(k for k in linked.get((nkey(c.get("name")), t), ())
                       if k != cid and k in coaches and same_sx(k) and (not nobio or (coaches[k].get("wiki") or "").split("#")[0] in bio))
        variant = not cands
        if not cands and nobio:
            continue
        if not cands:
            # B169 (Dec 2026): the name the list gives him is another form of the linked man's: a given name B164 reads
            # as his ("Kenneth" for Kenny Blakeney, Howard 2026-27; "Marcel" for Marc Guley; "Dwayne" for Dwane
            # Morrison), or the name his own article's title gives (Colorado's "Frosty Cox" plain for ten seasons,
            # the linked "Forrest Cox", title "Frosty Cox", for ten more). The same season checks follow.
            cands = sorted(k for k in linked_at[t] if k in coaches and same_sx(k) and (
                nkey(linked_name(coaches[k])) == nkey(c.get("name")) or same_man_name(c.get("name"), coaches[k]["name"])))
        if not cands:
            continue
        if len(cands) > 1:
            held.append(dict(article=None, ids=[cid] + cands, why="two linked coaches of the name at the team"))
            continue
        keep = cands[0]
        his = at[keep].get(t) or set()
        title = coaches.get(keep, {}).get("wiki") or ""
        if not his or any(mine & v for v in at[keep].values()):
            if not variant:       # a variant that shares his season is twice_moves' to weigh (B164), not held here
                held.append(dict(article=title, ids=[cid, keep], why="shares a season" if his else "no season at the team"))
            continue
        b = bio.get(title.split("#")[0]) or {}
        team = ((names.get(t) or {}).get("name") or "").lower()
        stints = [st for st in b.get("stints") or [] if st.get("role") == "head" and st.get("from") is not None
                  and team and team in (st.get("team") or "").lower()]

        # his seasons: inside a biography stint, or within PLAIN_GAP of one of his, counting the plain seasons already
        # his, so an unbroken run of plain rows next to his tenure is his (Savannah State's John Williams, 1990-91 to
        # 1993-94 plain, 1994-95 linked)
        yrs = {int(h[:4]) for h in his}
        todo = {int(x[:4]) for x in mine}
        for y in sorted(todo):
            if any(st["from"] <= y + 1 and (st.get("to") or y + 1) >= y for st in stints):
                yrs.add(y)
        grew = True
        while grew:
            near = {y for y in todo - yrs if min(abs(y - h) for h in yrs) <= PLAIN_GAP}
            grew = bool(near)
            yrs |= near
        if todo <= yrs:
            out[cid] = keep
        else:
            held.append(dict(article=title, ids=[cid, keep], why="seasons far from his, and not in his biography"))
    return out, held


# ---------------------------------------------------------------- one man listed twice in a season (B164)
# A program's coach list and its article each give a season's coach, and when they spell him two ways the registry
# had two coaches in one team-season: "Bob Doak" and "Robert "Bob" Doak" at Elon, "Bill Miller" and "William "Bill"
# Miller" for twenty seasons, "Daniel Meehan" and "Daniel Meenan", "Craig Rasmuson" and "Craig Rasmusson". 31 pairs
# of one surname shared 169 team-seasons on Dec 20 2026. A surname alone is not enough: Charlie and Jay Spoonhour,
# father and son, both coached UNLV in 2003-04. Two ids that share a team-season are one man when (1) the surname is
# the same or one letter apart, (2) no season of theirs has a record for each (that is a season split between two
# men), and (3) either
#   - one has a Wikipedia link and the other none, the given names agree (see SHORT; no two middle initials differ,
#     no "Jr." against "Sr."), and every season of the one without is a season of the other at that program, his
#     only one; or
#   - both are linked, and the two titles lead to one article with one birthdate (B108 held these only because the
#     list and the article each gave the seasons), or the name is the same and only one title has a biography
#     ("Birch Bayh" links the article on his son the senator; "Birch Bayh (basketball)" his own), and the one that goes has no
#     other program.
# Anything else is held and listed in moved_held.
NICK = re.compile(r'["\u201c\u201d]([^"\u201c\u201d]+)["\u201c\u201d]|\(([^()]+)\)')


# a given name and its usual short form: only these, the same name, an initial, a nickname in quotes, one letter's
# difference (Brian, Bryan) or a shortening (Erv, Ervin) count as one man's given names
SHORT = [{a, b} for a, b in (("bill", "william"), ("will", "william"), ("bob", "robert"), ("bobby", "robert"),
                             ("jim", "james"), ("jimmy", "james"), ("joe", "joseph"), ("dave", "david"),
                             ("dan", "daniel"), ("danny", "daniel"), ("mike", "michael"), ("tom", "thomas"),
                             ("tommy", "thomas"), ("dick", "richard"), ("rich", "richard"), ("rick", "richard"),
                             ("ed", "edward"), ("eddie", "edward"), ("ted", "edward"), ("chuck", "charles"),
                             ("charlie", "charles"), ("jack", "john"), ("johnny", "john"), ("ken", "kenneth"),
                             ("larry", "lawrence"), ("tony", "anthony"), ("steve", "stephen"), ("steve", "steven"),
                             ("fred", "frederick"), ("al", "albert"), ("al", "alfred"), ("gene", "eugene"),
                             ("hank", "henry"), ("harry", "henry"), ("ben", "benjamin"), ("sam", "samuel"),
                             ("pat", "patrick"), ("ron", "ronald"), ("don", "donald"), ("doug", "douglas"),
                             ("greg", "gregory"), ("jerry", "gerald"), ("jerry", "jerome"), ("nick", "nicholas"),
                             ("kenny", "kenneth"))]


def _name_parts(name):
    n = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode()
    nicks = {w.lower() for m in NICK.finditer(n) for w in re.findall(r"[A-Za-z]+", m.group(1) or m.group(2) or "")}
    n = NICK.sub(" ", n).lower()
    suffix = set(re.findall(r"\b(jr|sr|ii|iii|iv)\b", n))
    n = re.sub(r"\b(jr|sr|ii|iii|iv)\b\.?", " ", n)
    words = re.findall(r"[a-z][a-z'-]*", n)
    return (words[:-1], words[-1] if words else "", nicks, suffix)


def _one_apart(a, b):
    if a == b:
        return True
    if min(len(a), len(b)) < 3 or abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b)) == 1
    a, b = sorted((a, b), key=len)
    return any(b[:i] + b[i + 1:] == a for i in range(len(b)))


def same_man_name(a, b):
    """True when two spellings can be one man's (B164): see the rule above."""
    ga, sa, na, xa = _name_parts(a)
    gb, sb, nb, xb = _name_parts(b)
    if not (ga and gb and sa and sb) or not _one_apart(sa, sb) or (xa and xb and xa != xb):
        return False
    fa, fb = ga[0], gb[0]
    first = (fa == fb or (min(len(fa), len(fb)) == 1 and fa[0] == fb[0]) or fa in nb or fb in na
             or {fa, fb} in SHORT or (min(len(fa), len(fb)) >= 4 and _one_apart(fa, fb))
             or (min(len(fa), len(fb)) >= 3 and (fa.startswith(fb) or fb.startswith(fa))))
    mids = (ga[1:2] or [""])[0][:1], (gb[1:2] or [""])[0][:1]
    return bool(first) and not (mids[0] and mids[1] and mids[0] != mids[1])


def twice_moves(reg, done=None, bio=None):
    """({id: kept id}, [held]) for one man listed twice in a team-season under two spellings (B164). Two linked ids
    are one man too when their titles lead to one article with a birthdate (B108 held "Erv Inniger" and "Ervin
    Inniger", "J.W." and "James W. St. Clair", "Gordon B." and "Gordon C. Stauffer" only because they share
    seasons: the list and the article each gave the season), or when the name is the same and only one title has
    a biography ("Birch Bayh" linked the senator's article, "Birch Bayh (basketball)" the coach's)."""
    dn = done or {}
    bio = bio or {}
    co = reg["coaches"]
    at = defaultdict(lambda: defaultdict(dict))          # id -> team -> season -> the row
    for k, rows in reg["seasons"].items():
        t, s = k.split("|", 1)
        for r in rows:
            at[dn.get(r["coach"], r["coach"])][t][s] = r
    pairs = set()
    for k, rows in reg["seasons"].items():
        ids = sorted({dn.get(r["coach"], r["coach"]) for r in rows})
        pairs |= {(k.split("|", 1)[0], a, b) for n, a in enumerate(ids) for b in ids[n + 1:]}
    out, held = {}, []
    for t, a, b in sorted(pairs):
        if a in out or b in out or a not in co or b not in co:
            continue
        na, nb = drop_school(co[a].get("name")), drop_school(co[b].get("name"))
        if not _one_apart(_name_parts(na)[1], _name_parts(nb)[1]):
            continue
        wa, wb = bool(co[a].get("wiki")), bool(co[b].get("wiki"))
        if wa and wb:
            # B178: a title with no biography, and no other title's article, reads as no link (B169): Chattanooga's
            # 1915-16 named "John Spiegel" (no article) and "Johnny Spiegel", whose article gives that season
            ta, tb = (co[x]["wiki"].split("#")[0] for x in (a, b))
            res = {(bio.get(x) or {}).get("resolved_title") or x for x in (ta, tb) if bio.get(x)}
            ha, hb = (ta in bio or ta in res), (tb in bio or tb in res)
            if ha != hb:
                wa, wb = ha, hb
        if wa and wb:
            ta, tb = (co[x]["wiki"].split("#")[0] for x in (a, b))
            ba, bb = bio.get(ta) or {}, bio.get(tb) or {}
            ra, rb = ba.get("resolved_title") or ta, bb.get("resolved_title") or tb
            if ra == rb and (ba.get("born") or bb.get("born")) and ba.get("born", bb.get("born")) == bb.get("born", ba.get("born")):
                keep = max((a, b), key=lambda x: (len(at[x][t]), sum(len(v) for v in at[x].values()), x == b))
            elif na.lower() == nb.lower() and bool(ba.get("born")) != bool(bb.get("born")):
                keep = a if ba.get("born") else b
            else:
                held.append(dict(article=None, ids=[a, b], why="both linked, to different articles"))
                continue
        elif not same_man_name(na, nb):
            held.append(dict(article=None, ids=[a, b], why="one surname, given names that don't agree"))
            continue
        elif not (wa or wb):
            # B178: neither linked, and every season of each at the program is the other's, two or more: Albany's
            # coach list's "G. Elliott Hatfield" and its season list's "G. Elliot Hatfield", 1936-37 to 1942-43
            if len(at[a]) == len(at[b]) == 1 and set(at[a][t]) == set(at[b][t]) and len(at[a][t]) >= 2:
                keep = max((a, b), key=lambda x: (sum(r.get("w") is not None for r in at[x][t].values()),
                                                  sum(len(r.get("sources") or []) for r in at[x][t].values()), x == b))
            else:
                held.append(dict(article=None, ids=[a, b], why="neither linked"))
                continue
        else:
            keep = a if wa else b
        go = b if keep == a else a
        theirs, mine = at[keep][t], at[go][t]
        if wa and wb:
            if not set(mine) & set(theirs) or len(at[go]) != 1:
                held.append(dict(article=co[keep].get("wiki"), ids=[go, keep], why="a season of his the other doesn't have"))
                continue
        elif len(at[go]) != 1 or not set(mine) <= set(theirs):
            held.append(dict(article=co[keep].get("wiki"), ids=[go, keep], why="a season of his the other doesn't have"))
            continue
        if any(mine[s].get("w") is not None and theirs[s].get("w") is not None for s in mine):
            held.append(dict(article=co[keep].get("wiki"), ids=[go, keep], why="a season with a record for each"))
            continue
        out[go] = keep
    return out, held


def _merge_pairs(pairs):
    """object_pairs_hook: after the remap a coach id can appear twice as a key; merge the two."""
    d = {}
    for k, v in pairs:
        if k in d and isinstance(d[k], dict) and isinstance(v, dict) and "id" in v and "teams" in v:
            a = d[k]
            for f, x in v.items():
                if f == "teams":
                    a["teams"] = sorted(set(a["teams"]) | set(x))
                elif a.get(f) in (None, "") and x not in (None, ""):
                    a[f] = x
        else:
            d[k] = v
    return d


def remap_text(text, moved):
    """Every old id, as a JSON string or as the coach half of a "team|coach" key, becomes the kept one."""
    for old, new in moved.items():
        text = text.replace(f'"{old}"', f'"{new}"').replace(f'|{old}"', f'|{new}"')
    return text


def apply_moves(reg, moved):
    """The registry with every moved id folded into the one kept. The kept coach's own fields win (name, title,
    links, birthdate); an empty one is filled from the other id's; teams join. Until Dec 18 2026 the two entries
    met as a repeated key after remap_text and whichever came first in the file won, so ten coaches merged that
    day showed the other id's name: Mike White as "Michael White", Monk Younger as "William L. Younger", and a
    staff list lost its link to Ernie Zeigler once his name read "Ernie Ziegler"."""
    co = reg["coaches"]
    for old, new in moved.items():
        a, b = co[new], co.pop(old)
        a["teams"] = sorted(set(a.get("teams") or []) | set(b.get("teams") or []))
        if b.get("wiki") and b["wiki"] != a.get("wiki"):     # a staff list may still link him by the other title
            a["also_wiki"] = sorted(set(a.get("also_wiki") or []) | {b["wiki"]})
        for f, x in b.items():
            if f not in ("id", "teams", "also_wiki") and a.get(f) in (None, "") and x not in (None, ""):
                a[f] = x
    return json.loads(remap_text(json.dumps(reg), moved), object_pairs_hook=_merge_pairs)


def by_title(coaches):
    """{Wikipedia title: coach id}, every title a joined coach was linked by included: a team-season staff
    list that names Joe Dooley as "Joe Dooley (basketball coach)" reaches the coach kept as "Joe Dooley
    (basketball)". Whichever title a merge kept, the other one's links had been dropped (Dec 2026)."""
    out = {}
    for cid, c in coaches.items():
        for t in ([c["wiki"]] if c.get("wiki") else []) + list(c.get("also_wiki") or []):
            out.setdefault(t, cid)
    return out


#  B168 (Dec 2026): a birthdate that makes the man too young for his seasons. Two causes, in the registry's own rows:
#  ESPN's dateOfBirth gives seven of today's head coaches a birth in 2003 or 2004 (Mike Morrell, UNC Asheville from
#  2018-19, showed "first head job at 14.9"; Matt McKillop, Jack Castleberry, Grant Billmeier, Dru Joyce III, Chris
#  Acker, Clint Allard), and a program list's link can lead to a namesake's article (Mississippi State's 1970-71 cell
#  "Kermit Davis Sr" links his son's, born 1959; Vanderbilt's 1903-04 "J. Hamilton" links A. W. Hamilton, born 1980).
#  ESPN's coach records cover 2013-14 on, when no D1 head coach was under 22; the articles cover 1895 on, when a
#  student of 18 to 21 coached some teams, so their bar is lower.
ESPN_YOUNGEST, ARTICLE_YOUNGEST, ARTICLE_OLDEST = 22, 17, 70


def birth_year(born):
    m = re.match(r"\s*(\d{4})", str(born or ""))
    return int(m.group(1)) if m else None


def too_young(reg, bio=None):
    """reg with B168's birthdates put right, in place. -> reg; reg["young"] lists what changed.

    0. B173: his article's birthdate, where it gives one, is his. The registry took a birthdate only when it built
       his entry, and filled an empty one from ESPN: 121 coaches whose articles came later had none, and ESPN's
       placeholder 1900-01-01 made Jim Shaw 123.8 at his first head job (his article: 1980-09-25).
       B174: an article whose man would be past ARTICLE_OLDEST at his first head season and lists no coaching is
       another man's, and the coach loses the link, its birthdate and its birthplace (Kansas State's Frank Root).
    1. A birthdate that is not his article's (ESPN's) and makes him under ESPN_YOUNGEST at his first head season is
       not used: born is None, so the page shows no birthdate and no age at his first job. The birthplace stays.
    2. A head season that starts before his article's man was ARTICLE_YOUNGEST belongs to another man: it moves to the
       one other coach at that team the season's name could be (same name key, not too young for it), or to the
       name's own id with the team's, as any unlinked row of the registry has."""
    co, bio = reg["coaches"], bio or {}
    first = {}
    for k, rs in reg["seasons"].items():
        for r in rs:
            s = k.split("|", 1)[1]
            first[r["coach"]] = min(first.get(r["coach"], s), s)
    young = []
    for cid, c in sorted(co.items()):
        own = (bio.get((c.get("wiki") or "").split("#")[0]) or {}).get("born")
        if own and c.get("born") != own:
            young.append(dict(coach=cid, why="his article's birthdate", born=c.get("born"), article=own))
            c["born"] = own
    for cid, c in sorted(co.items()):
        art = bio.get((c.get("wiki") or "").split("#")[0]) or {}
        y = birth_year(c.get("born"))
        if c.get("wiki") and y and first.get(cid) and int(first[cid][:4]) - y > ARTICLE_OLDEST and not art.get("stints"):
            # B174: an article whose man would be past ARTICLE_OLDEST at this coach's first head season and lists no
            # coaching is another man's: Kansas State's list links "Frank Root" (1933-39), a title that leads to
            # Frank K. Root, born 1856 in Jersey City, and his card said "first head job at 77.4"
            young.append(dict(coach=cid, why="his article is another man's", wiki=c["wiki"], born=c["born"], first=first[cid]))
            c.update(wiki=None, wiki_url=None, born=None, birthplace=None)
    for cid, c in sorted(co.items()):
        y, own = birth_year(c.get("born")), (bio.get(c.get("wiki") or "") or {}).get("born")
        if y and first.get(cid) and c.get("born") != own and int(first[cid][:4]) - y < ESPN_YOUNGEST:
            young.append(dict(coach=cid, why="ESPN's birthdate makes him under 22 at his first head season", born=c["born"], first=first[cid]))
            c["born"] = None

    def later(cid, s):
        b = birth_year((co.get(cid) or {}).get("born"))
        return bool(b) and int(s[:4]) - b < ARTICLE_YOUNGEST

    lost = defaultdict(set)
    for k in sorted(reg["seasons"]):
        t, s = k.split("|", 1)
        for r in reg["seasons"][k]:
            if not later(r["coach"], s):
                continue
            name = r.get("name") or co[r["coach"]]["name"]
            ids = sorted(c for c, x in co.items() if c != r["coach"] and t in (x.get("teams") or []) and nkey(x["name"]) == nkey(name) and not later(c, s))
            new = ids[0] if len(ids) == 1 else slug(name) + "-" + t
            if new not in co:
                co[new] = dict(id=new, name=name, wiki=None, wiki_url=None, born=None, birthplace=None, espn=None, teams=[t])
            elif t not in co[new]["teams"]:
                co[new]["teams"] = list(co[new]["teams"]) + [t]
            young.append(dict(coach=r["coach"], why="a season before his article's man was 17", season=k, name=name, to=new))
            lost[r["coach"]].add(new)
            r["coach"] = new
    left = {r["coach"] for rs in reg["seasons"].values() for r in rs}
    for old, to in sorted(lost.items()):
        if old not in left and len(to) == 1:          # every season of the id went to one man: the old address forwards
            reg.setdefault("moved", {})[old] = next(iter(to))   # (walter-davis-basketball, the NBA player's article)
    reg["young"] = young
    return reg


def _team_key(name):
    """A team's name as a biography's stint gives it and as reg["names"] does: no accents, en dash as a hyphen, no
    parenthesis ("Bethune–Cookman", "Maryland Eastern Shore (interim HC)")."""
    n = (name or "").replace("\u2013", "-").replace("\u2014", "-")
    n = unicodedata.normalize("NFKD", n).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", re.sub(r"\([^()]*\)", " ", n)).strip().lower()


def _his_name(row_name, c):
    """A list's name for a season his own article says he coached: his name in any form B164 accepts, his title's,
    or a given name one letter from his of three letters or more ("John" for Navy's Jon Perry)."""
    for n in (c.get("name"), linked_name(c)):
        if not n:
            continue
        if nkey(row_name) == nkey(n) or same_man_name(row_name, n):
            return True
        ga, sa, _, xa = _name_parts(row_name)
        gb, sb, _, xb = _name_parts(n)
        if ga and gb and sa == sb and not (xa and xb and xa != xb) and min(len(ga[0]), len(gb[0])) >= 3 and _one_apart(ga[0], gb[0]):
            return True
    return False


def stint_rows(reg, bio):
    """B177: a season inside a head-coaching stint his own article gives, at that team, under his name or another
    form of it, is his, when the id the season stands under has no biography of its own. -> ({id: kept id} for an id
    left with none of its own, [(team|season, id, kept id)]). The registry's own (Dec 20 2026): Bethune-Cookman's
    list names "Clifford Reed Jr." for 2002-03 to 2009-10, and those eight seasons stood under the id of Oregon
    State's 1910-11 Clifford Reed (a title with no article) while Clifford Reed's own article, Bethune-Cookman's head
    coach 2002 to 2011, had 2010-11 alone; Navy's 2026-27, ESPN's "John Perry", stood apart from Jon Perry, its head
    coach since 2025 by his article; Eastern Illinois's Don Eddy had twelve seasons on another id."""
    co, names = reg["coaches"], reg.get("names") or {}
    byname = defaultdict(set)
    for t, n in names.items():
        byname[_team_key(n.get("name"))].add(t)
    to = defaultdict(set)                     # (team|season, id) -> the linked men whose article gives them the season
    for yid, y in sorted(co.items()):
        b = bio.get((y.get("wiki") or "").split("#")[0]) or {}
        for st in b.get("stints") or []:
            if st.get("role") != "head" or st.get("from") is None or st.get("level"):
                continue
            # a school under two names is one ("St. Ignatius (CA) / San Francisco", Jimmy Needles 1923 to 1931)
            ts = set().union(*(byname.get(_team_key(p), set()) for p in re.split(r"\s+/\s+", st.get("team") or "")))
            if len(ts) != 1:
                continue
            t = next(iter(ts))
            for yr in range(st["from"], st.get("to") or CURRENT_END):
                k = f"{t}|{yr}-{str(yr + 1)[2:]}"
                rows = reg["seasons"].get(k) or []
                if any(x["coach"] == yid for x in rows):
                    continue
                for x in rows:
                    xc = co.get(x["coach"]) or {}
                    if x["coach"] != yid and not bio.get((xc.get("wiki") or "").split("#")[0]) and _his_name(x.get("name") or xc.get("name"), y):
                        to[(k, x["coach"])].add(yid)
    part = sorted((k, x, next(iter(ys))) for (k, x), ys in to.items() if len(ys) == 1)
    left = defaultdict(set)
    for k, rows in reg["seasons"].items():
        for r in rows:
            left[r["coach"]].add(k)
    for k, x, y in part:
        left[x].discard(k)
    his = defaultdict(set)                    # kept id -> his seasons, with the ones this gives him
    for k, rows in reg["seasons"].items():
        for r in rows:
            his[r["coach"]].add(k)
    for k, x, y in part:
        his[y].add(k)
    whole = {}
    for x in sorted({x for _, x, _ in part}):
        ys = {y for _, x_, y in part if x_ == x}
        if len(ys) != 1:
            continue
        y = next(iter(ys))
        # what the id keeps is his too when it is next to his seasons there, as B125 joins a plain id (Bucknell's
        # "Malcolm Mausser" of 1931-32, a season before the stint Malcolm Musser's article gives)
        near = all(any(t == k.split("|", 1)[0] and abs(int(s[:4]) - int(k.split("|", 1)[1][:4])) <= PLAIN_GAP
                       for k in his[y]) for t, s in (k_.split("|", 1) for k_ in left[x]))
        # but not a season he already has at another school: Iowa's 1906-07 "John Griffith" (5-5) is not John G.
        # Griffith's, whose article has him at Idaho that season (2-2) and at Iowa only from 1908
        clash = any(s == k.split("|", 1)[1] and t != k.split("|", 1)[0] for k in his[y] for t, s in (k_.split("|", 1) for k_ in left[x]))
        if not left[x] or (near and not clash):
            whole[x] = y
    return whole, [p for p in part if p[1] not in whole]


def other_table(reg, progs):
    """B176: a program's season list can hold another team's table. Green Bay's men's list ("List of Green Bay Phoenix
    basketball seasons") gives its women's seasons below the men's, and every men's season from 1973-74 also named
    the women's coach with her record: Carol Hammerle stood as Green Bay's men's coach at 456-226, and 1973-74 to
    1980-81 were hers alone. A coach the program's own coach list never names, who in every season he stands beside a
    man it names has a record the two of them could not share (more than MAX_SEASON_GAMES games), coached another
    team when the list's coaches like him do so in at least three seasons: his rows at the team go, where no game is his and only the program's pages give
    them. A season left with no coach goes to the man the coach list gives it, record unknown, as the registry gives
    any season no season list names (Dave Buss, 1969-1982); a coach left with no season is removed. -> [rows gone]"""
    co, gone = reg["coaches"], []
    removed = reg.setdefault("removed", {})
    for t, p in sorted((progs or {}).items()):
        cl = p.get("coach_list") or []
        named = {nkey(c["coach"]) for c in cl}
        ys = defaultdict(list)
        for r in p.get("seasons") or []:
            if r.get("how") == "yearly_record" and r.get("w") is not None and r.get("l") is not None:
                ys[r["season"]].append(r)
        beside = defaultdict(list)
        for rs in ys.values():
            for a in rs:
                if named and nkey(a["coach"]) not in named:
                    beside[nkey(a["coach"])] += [a["w"] + a["l"] + b["w"] + b["l"] > MAX_SEASON_GAMES for b in rs if nkey(b["coach"]) in named]
        other = {k for k, v in beside.items() if v and all(v)}
        if sum(len(beside[k]) for k in other) < 3:
            continue
        ids = defaultdict(set)                     # a name the coach list gives -> the coach ids with rows under it here
        for k, rs in reg["seasons"].items():
            if k.split("|", 1)[0] == t:
                for r in rs:
                    ids[nkey(r.get("name") or "")].add(r["coach"])
        for k in sorted(reg["seasons"]):
            if k.split("|", 1)[0] != t:
                continue
            rows = reg["seasons"][k]
            his = [r for r in rows if nkey(r.get("name") or (co.get(r["coach"]) or {}).get("name") or "") in other
                   and r.get("games") is None and set(r.get("sources") or []) <= {"program", "yearly"}]
            if not his:
                continue
            gone += [dict(team=t, season=k.split("|", 1)[1], coach=r["coach"], name=r.get("name"), w=r.get("w"), l=r.get("l")) for r in his]
            keep = [r for r in rows if r not in his]
            if len(keep) == 1 and keep[0].get("split"):
                keep[0] = {f: v for f, v in keep[0].items() if f != "split"}
            if not keep:
                y = int(k.split("|", 1)[1][:4])
                for c in cl:
                    cid = ids.get(nkey(c["coach"])) or set()
                    if c.get("from") is not None and c.get("to") is not None and c["from"] <= y < c["to"] and len(cid) == 1:
                        keep.append(dict(name=c["coach"], title=c.get("coach_title"), w=None, l=None, interim=bool(c.get("interim")),
                                         src=[c["source_url"]], confirmed=False, sources=["program"], coach=next(iter(cid))))
                keep = keep[:1] if len(keep) == 1 else []
            if keep:
                reg["seasons"][k] = keep
            else:
                del reg["seasons"][k]
    left = {r["coach"] for rs in reg["seasons"].values() for r in rs}
    for cid in sorted({g["coach"] for g in gone} - left):
        removed[cid] = dict(name=co[cid]["name"], why="a coach of another team on the program's season list")
        del co[cid]
    reg["other_table"] = gone
    return gone


def two_schools(reg, bio, progs):
    """B182: a coach on record at two schools in one season, where his own article gives him one of them. Two ways the
    other comes about, in the registry's own rows (Dec 20 2026):
      - a program's coach list runs his tenure on past the season he left. Fordham's list gives Nick Macarchuk 1987 to
        2003 beside Bob Hill 1999 to 2003; his article and Stony Brook's season list (6-23, 17-11, 6-22, 13-15) have him
        at Stony Brook from 1999. A row the coach list alone gives him (no record, no season list) goes, where his
        article gives him another school that season, he stands there on record, and the season has another coach.
        Its games, if the coach list's row carried them, are the other coach's (who_follows): Fordham's 2002-03, 2-24.
      - a namesake's run filed under his id. UC Davis's 1967-68 to 1988-89 "Bob Hamilton" (no link) stood on Navy's
        Bob Hamilton (born 1941), whose article has him at Wittenberg 1970 to 1976 and Navy 1976 to 1980 and never at
        UC Davis: four of those seasons are on record at both. A school his article never names, where none of the
        program's rows for him link his article, whose seasons under his id are one unbroken run and at least two of
        them fall in seasons his article and the registry give him at another school, is a namesake's: the run moves
        to a plain id for that school. A one-season overlap (Rudy Lavik, Colorado State and Northern Arizona, 1927-28,
        where his article's two stints meet) is not enough. -> dict(dropped=[...], namesake=[...])"""
    co, names, seasons = reg["coaches"], reg.get("names") or {}, reg["seasons"]
    byname = defaultdict(set)
    for t, n in names.items():
        byname[_team_key(n.get("name"))].add(t)

    def place(st):
        ts = set().union(*(byname.get(_team_key(p), set()) for p in re.split(r"\s+/\s+", st.get("team") or "")))
        return next(iter(ts)) if len(ts) == 1 else None

    at = defaultdict(lambda: defaultdict(dict))         # id -> team -> season -> row
    for k, rows in seasons.items():
        t, s = k.split("|", 1)
        for r in rows:
            at[r["coach"]][t][s] = r
    dropped, namesake = [], []
    for cid in sorted(at):
        teams = at[cid]
        b = bio.get((co.get(cid, {}).get("wiki") or "").split("#")[0])
        if len(teams) < 2 or not b:
            continue
        heads = [st for st in b.get("stints") or [] if st.get("role") == "head" and not st.get("level") and st.get("from") is not None]
        named = {place(st) for st in heads}

        def his_there(s):                              # the one school his article gives him in season s, if it maps
            y = int(s[:4])
            ps = {place(st) for st in heads if st["from"] <= y < (st.get("to") or CURRENT_END)}
            return next(iter(ps)) if len(ps) == 1 and None not in ps else None

        def on_record(r):
            return r.get("w") is not None or "yearly" in (r.get("sources") or [])

        for u in sorted(teams):
            ss = teams[u]
            meet = sorted(s for s in ss if (T := his_there(s)) and T != u and T in teams and s in teams[T])
            clash = [s for s in meet if on_record(teams[his_there(s)][s])]
            if not meet:
                continue
            if u not in named:
                clash = meet                    # his article is the proof here: Navy's rows are its coach list's
                ys = sorted(int(s[:4]) for s in ss)
                linked = any(x.get("link") and x["link"].split("#")[0] == co[cid]["wiki"] and nkey(x.get("coach") or "") == nkey(co[cid]["name"])
                             for x in (progs.get(u) or {}).get("seasons", []) + (progs.get(u) or {}).get("coach_list", []))
                if len(clash) >= 2 and ys == list(range(ys[0], ys[-1] + 1)) and not linked:
                    name = next(iter(ss.values())).get("name") or co[cid]["name"]
                    new = slug(name) + "-" + u
                    if new not in co:
                        co[new] = dict(id=new, name=name, wiki=None, wiki_url=None, born=None, birthplace=None, espn=None, teams=[u])
                    for s, r in ss.items():
                        r["coach"] = new
                    co[cid]["teams"] = [t for t in co[cid].get("teams") or [] if t != u]
                    namesake.append(dict(coach=cid, team=u, to=new, seasons=len(ss), first=min(ss), last=max(ss), overlap=clash))
                continue
            for s in clash:
                r, k = ss[s], f"{u}|{s}"
                if r.get("w") is None and set(r.get("sources") or []) <= {"program"} and len(seasons[k]) > 1:
                    rest = [x for x in seasons[k] if x is not r]
                    if r.get("games") and len(rest) == 1 and not rest[0].get("games"):
                        rest[0]["games"] = r["games"]
                    seasons[k] = rest
                    dropped.append(dict(season=k, coach=cid, at=his_there(s), kept=[x["coach"] for x in rest]))
    reg["two_schools"] = dict(dropped=dropped, namesake=namesake)
    return reg["two_schools"]


def doubled_rows(reg, progs):
    """B181: one team-season's record given twice, to its coach and to the man before him. Ole Miss's season list
    gives 1976-77 (11-16) and 1977-78 (10-17) to Bob Weltlich and again to Cob Jarvis. The program's coach list
    settles it when it gives the season to one of the two, and gives the other a tenure that misses the season and
    whose seasons inside it add up to the list's W-L for him exactly: Cob Jarvis 1968 to 1976, 87-117, his eight
    seasons there 87-117. The other's row for the season goes. -> [rows gone]"""
    co, gone = reg["coaches"], []
    for t, p in sorted((progs or {}).items()):
        cl = [c for c in p.get("coach_list") or [] if c.get("from") is not None and c.get("to") is not None]
        if not cl:
            continue
        for k in sorted(x for x in reg["seasons"] if x.split("|", 1)[0] == t):
            rows = reg["seasons"][k]
            if len(rows) < 2:
                continue
            y = int(k.split("|", 1)[1][:4])
            given = {nkey(c["coach"]) for c in cl if c["from"] <= y < c["to"]}
            if len(given) != 1:
                continue
            for a in list(rows):
                b = [x for x in rows if x is not a and x.get("w") is not None and (x.get("w"), x.get("l")) == (a.get("w"), a.get("l"))
                     and nkey(x.get("name") or "") in given]
                if len(b) != 1 or nkey(a.get("name") or "") in given or a.get("games") is not None:
                    continue
                mine = [c for c in cl if nkey(c["coach"]) == nkey(a.get("name") or "")]
                if len(mine) != 1 or mine[0].get("w") is None or mine[0].get("l") is None:
                    continue
                m = mine[0]
                inside = [x for kk, rs in reg["seasons"].items() if kk.split("|", 1)[0] == t and m["from"] <= int(kk.split("|", 1)[1][:4]) < m["to"]
                          for x in rs if x["coach"] == a["coach"]]
                if len(inside) != m["to"] - m["from"] or any(x.get("w") is None for x in inside) \
                        or (sum(x["w"] for x in inside), sum(x["l"] for x in inside)) != (m["w"], m["l"]):
                    continue
                rows.remove(a)
                gone.append(dict(season=k, coach=a["coach"], name=a.get("name"), w=a.get("w"), l=a.get("l"), kept=b[0]["coach"]))
    left = {r["coach"] for rs in reg["seasons"].values() for r in rs}
    removed = reg.setdefault("removed", {})
    for cid in sorted({g["coach"] for g in gone} - left):
        removed[cid] = dict(name=co[cid]["name"], why="a season given twice")
        del co[cid]
    reg["doubled_rows"] = gone
    return gone


def coach_list_fill(reg, progs):
    """B179: a season whose season-list cell names the school, not a man (B167: Niagara's 1979-80 to 2011-12 read
    "Niagara University Purple Eagles"), is the man the program's own coach list gives it, when that list's line for
    him and the season list agree: every season of his tenure there is on record with its record, he is the only man
    of each, and those records add up to the list's own W-L for him. Joe Mihalich, Niagara 1998 to 2013, 265-203 in
    both; W. H. Britton, Tennessee 1926 to 1935, 80-73 in both. The man must be a card the registry already has, with
    rows at the team under that name (no new coach is made here). The season keeps its record and its games.

    B202: a man with no row there yet is the card whose own article the list's line links (Lamar's Mike Newell,
    1990 to 1993, 42-44: his card is Arkansas State's), and one man's stints on one line of the list, which come as a
    line each with that line's one W-L, are one tenure (Billy Tubbs, Lamar 1976 to 1980 and 2003 to 2006, 121-89).
    A man is never given a season he has a row in at another school. -> [(team|season, coach id)]"""
    co, unc, done = reg["coaches"], reg.get("uncoached") or {}, []
    ids = defaultdict(lambda: defaultdict(set))
    where = defaultdict(set)                       # coach id -> the seasons he has a row in, at any team
    for k, rs in reg["seasons"].items():
        for r in rs:
            ids[k.split("|", 1)[0]][nkey(r.get("name") or "")].add(r["coach"])
            where[r["coach"]].add(k.split("|", 1)[1])
    titled = defaultdict(list)
    for i, c in co.items():
        if c.get("wiki"):
            titled[c["wiki"]].append(i)
    for t, p in sorted((progs or {}).items()):
        lines = p.get("coach_list") or []
        same = defaultdict(list)
        for c in lines:
            same[(nkey(c.get("coach") or ""), c.get("coach_title"), c.get("w"), c.get("l"), c.get("source_url"))].append(c)
        for cs in [[c] for c in lines] + [cs for cs in same.values() if len(cs) > 1]:
            c = cs[0]
            if any(x.get("from") is None or x.get("to") is None or x["to"] <= x["from"] for x in cs) \
                    or c.get("w") is None or c.get("l") is None:
                continue
            cid = ids[t].get(nkey(c.get("coach") or "")) or set()
            if not cid and c.get("coach_title") and len(titled.get(c["coach_title"]) or []) == 1:
                cid = set(titled[c["coach_title"]])
            if len(cid) != 1:
                continue
            cid = next(iter(cid))
            keys = [f"{t}|{y}-{str(y + 1)[2:]}" for x in cs for y in range(x["from"], x["to"])]
            if any(len([x for x in (p.get("coach_list") or []) if x.get("from") is not None and x.get("to") is not None
                        and x["from"] <= int(k.split("|", 1)[1][:4]) < x["to"]]) != 1 for k in keys):
                continue                                 # a season the list gives two men (a change mid-season)
            recs, fill = [], []
            for k in keys:
                rows, us = reg["seasons"].get(k) or [], unc.get(k) or []
                if rows and not us and [r["coach"] for r in rows] == [cid]:
                    recs.append((rows[0].get("w"), rows[0].get("l")))
                elif not rows and len(us) == 1 and us[0].get("why") == "names no person" and k.split("|", 1)[1] not in where[cid]:
                    recs.append((us[0].get("w"), us[0].get("l")))
                    fill.append(k)
                else:
                    break
            else:
                if fill and all(w is not None and l is not None for w, l in recs) and all(w + l for w, l in recs) \
                        and (sum(w for w, _ in recs), sum(l for _, l in recs)) == (c["w"], c["l"]):
                    for k in fill:
                        u = unc.pop(k)[0]
                        reg["seasons"][k] = [dict(name=c["coach"], title=c.get("coach_title"), w=u["w"], l=u["l"],
                                                  interim=bool(c.get("interim") or u.get("interim")),
                                                  src=list(dict.fromkeys((u.get("src") or []) + [c["source_url"]])),
                                                  confirmed=u.get("confirmed"), sources=["program", "yearly"], coach=cid,
                                                  named_by="coach_list", cell=u["name"],
                                                  **({"games": u["games"]} if u.get("games") is not None else {}))]
                        done.append((k, cid))
                        where[cid].add(k.split("|", 1)[1])
                    co[cid]["teams"] = sorted(set(co[cid].get("teams") or []) | {t})
    if "cleaned" in reg:
        reg["cleaned"]["uncoached_rows"] = sum(len(v) for v in unc.values())
    reg["coach_list_fill"] = [dict(season=k, id=c) for k, c in done]
    return done


PART_RECORD = re.compile(r"(\d+)\s*[–-]\s*(\d+)")


def shared_lines(reg, progs):
    """B199: a season two men coached, where the season list writes each man's part on one line: Duke's 1994-95,
    "Mike Krzyzewski<br>Pete Gaudet", "9–3<br>4–15", or Kansas's 2022-23, Norm Roberts 4-0 while Bill Self was
    suspended and Self 24-8. The parse (wiki.py before Dec 20 2026) read no record from such a line, so both men's
    records went blank, and where ESPN has the games one man held all of them: Bill Self read 28-8 and Steve Alford
    UCLA's 17-16 of 2018-19 (Murry Bartow coached 10-10 of it). Each man takes his part, in the line's order, when
    the line's men and its records are as many, each man has a row there (or, for a man with none, a card whose
    article is the one the line links: Roberts, Bartow), no other man has one, and the parts add up to the games
    ESPN has, when it has them. The parts the parse did read (since Dec 20 2026; also from the name cell, DePaul's
    2009-10, "Jerry Wainwright (7–8)<br>Tracy Webster (1–15)") are the men's own. Who coached which game is not known from a line, so the games stay where they are
    and the record is the line's (listed_record). -> [(team|season, [(id, w, l)])]"""
    by_title = defaultdict(list)
    for cid, c in reg["coaches"].items():
        if c.get("wiki"):
            by_title[c["wiki"]].append(cid)
    done = []
    for t, p in sorted((progs or {}).items()):
        lines = defaultdict(list)
        for x in p.get("seasons") or []:
            if x.get("how") == "yearly_record" and (x.get("w") is None or x.get("split")) and x.get("season"):
                lines[x["season"]].append(x)
        for s, xs in sorted(lines.items()):
            k = f"{t}|{s}"
            if s == SEASONS[-1] or len(xs) < 2 or len({x.get("record_text") for x in xs}) != 1:
                continue
            if all(x.get("w") is not None and x.get("l") is not None for x in xs):
                parts = [(x["w"], x["l"]) for x in xs]
            else:
                parts = PART_RECORD.findall(xs[0].get("record_text") or "")
            if len(parts) != len(xs):
                continue
            rows = reg["seasons"].get(k) or []
            mine, ok = [], True
            for x in xs:
                r = [y for y in rows if nkey(y.get("name") or "") == nkey(x["coach"])]
                if len(r) == 1:
                    mine.append(r[0])
                    continue
                cid = by_title.get(x.get("coach_title")) if x.get("coach_title") else None
                if r or not cid or len(cid) != 1 or any(y["coach"] == cid[0] for y in rows):
                    ok = False
                    break
                mine.append(dict(coach=cid[0], name=x["coach"], title=x["coach_title"], w=None, l=None, interim=bool(x.get("interim")),
                                 src=[x["source_url"]], confirmed=True, sources=["program", "yearly"], games=None, added_by="shared_lines"))
            if not ok or len({id(y) for y in mine}) != len(mine) or any(all(y is not m for m in mine) for y in rows):
                continue
            if all(y.get("games") and (y["games"][3], y["games"][4]) == (int(a), int(b)) for y, (a, b) in zip(mine, parts)):
                continue                            # the games are already cut where his record ends
            g = [y["games"] for y in mine if y.get("games")]
            w, l = sum(int(a) for a, b in parts), sum(int(b) for a, b in parts)
            if g and (sum(x[3] for x in g), sum(x[4] for x in g)) != (w, l):
                continue
            for y, (a, b), x in zip(mine, parts, xs):
                y.update(w=int(a), l=int(b), confirmed=True, listed_record=True, split=True)
                if y.get("added_by"):
                    reg["coaches"][y["coach"]]["teams"] = sorted(set(reg["coaches"][y["coach"]].get("teams") or []) | {t})
            reg["seasons"][k] = rows + [y for y in mine if y.get("added_by")]
            done.append((k, [(y["coach"], y["w"], y["l"]) for y in mine]))
    reg["shared_lines"] = [dict(season=k, parts=v) for k, v in done]
    return done


GROUP_ARTICLE = re.compile(r"basketball,_\d{4}%E2%80%93\d{4}$")     # a decade's article, "Clemson Tigers men's basketball, 2000–2009"


def article_fill(reg, bio, progs):
    """B340: a season whose season-list cell names the school, not a man (B167), that coach_list_fill could not place, is the
    man whose own article gives him the school's head job that season, when he is the only such man, the program's coach
    list (where it has a line for the season) names him alone, and he has no season elsewhere that year. The season
    keeps its record and its games. A cell marked Division II stays as it is. Lamar's 1951-52 to 1975-76 read "Lamar
    Cardinals": they are Jack Martin's, by his article and the list, and add up to the list's 334-283. -> [(team|season, coach id)]"""
    co, unc, done = reg["coaches"], reg.get("uncoached") or {}, []
    heads = bio_heads(bio, progs, reg.get("names"))
    ids, year_of = defaultdict(set), defaultdict(set)
    for i, c in co.items():
        if c.get("wiki"):
            ids[(bio.get(c["wiki"].split("#")[0]) or {}).get("resolved_title") or c["wiki"].split("#")[0]].add(i)
    for k, rs in reg["seasons"].items():
        for r in rs:
            year_of[r["coach"]].add(k.split("|", 1)[1])
    for k in sorted(unc):
        t, s = k.split("|", 1)
        us = unc[k]
        if reg["seasons"].get(k) or len(us) != 1 or us[0].get("why") != "names no person":
            continue
        cell = us[0]["name"]
        if re.search(r"division ii\b", cell, re.I) or not not_a_person(re.sub(r"\s*\(division i\)", "", cell, flags=re.I), reg["names"].get(t)) \
                or NOT_PERSON.search(re.sub(r"\s*\(division i\)", "", cell, flags=re.I)):
            continue
        men = {page: (n, src) for n, page, src in heads.get((t, s)) or []}
        if len(men) != 1:
            continue
        page, (name, src) = next(iter(men.items()))
        y = int(s[:4])
        line = {nkey(c["coach"]) for c in ((progs.get(t) or {}).get("coach_list") or []) if c.get("from") is not None and c.get("to") is not None and c["from"] <= y < c["to"]}
        if line and line != {nkey(name)}:
            continue
        have = ids.get(page) or set()
        if len(have) > 1:
            continue
        cid = next(iter(have)) if have else slug(page)
        if s in year_of[cid]:
            continue
        if cid not in co:
            b = next(b for ti, b in bio.items() if (b.get("resolved_title") or ti) == page)
            co[cid] = dict(id=cid, name=name, wiki=page, wiki_url=src, born=b.get("born"), birthplace=b.get("birthplace"), espn=None, teams=[])
            ids[page].add(cid)
        u = unc.pop(k)[0]
        reg["seasons"][k] = [dict(name=name, title=page, w=u["w"], l=u["l"], interim=False, src=list(dict.fromkeys((u.get("src") or []) + [src])),
                                  confirmed=bool(line), sources=["biography", "program"] if line else ["biography"], coach=cid, named_by="article", cell=u["name"],
                                  **({"games": u["games"]} if u.get("games") is not None else {}))]
        year_of[cid].add(s)
        co[cid]["teams"] = sorted(set(co[cid].get("teams") or []) | {t})
        done.append((k, cid))
    reg["article_fill"] = [dict(season=k, id=c) for k, c in done]
    return done


def end_year_lists(reg, bio, progs):
    """B198, B338: a coach list that counts seasons by the year they end. Mississippi State's gives "First Year" and "Last
    Year": Kermit Davis Sr. 1971 to 1977 is 1970-71 to 1976-77, and wiki.expand() read 1971-72 to 1977-78
    (seventeen seasons stood under the man before or two men). A list is one when
    five or more of its men's own articles start them at the school exactly a year before it does, and none of the men
    down to the last of those starts in the list's own year. Those men's seasons move back a year, first to last year,
    both in; the men after them (Rick Ray, 2012 to 2015) stay. Only seasons whose rows are the list's alone, with no
    record and no games, are touched, and a season never gets a man without a card. -> [(team|season, was, now)]"""
    heads, done = bio_heads(bio, progs, reg.get("names")), []
    start = {}
    for (t, s), xs in heads.items():
        for n, page, src in xs:
            start[(t, page)] = min(start.get((t, page), 9999), int(s[:4]))
    ids = {}
    for i, c in reg["coaches"].items():
        if c.get("wiki"):
            ids.setdefault(c["wiki"].split("#")[0], i)
    for t, p in sorted((progs or {}).items()):
        cl = [c for c in p.get("coach_list") or [] if c.get("from") is not None and c.get("to") is not None and "head_coaches" in c["source_url"]]
        off = []
        for n, c in enumerate(cl):
            ti = c.get("coach_title")
            a = start.get((t, (bio.get(ti) or {}).get("resolved_title") or ti)) if ti else None
            if a is not None and a - c["from"] in (0, -1):
                off.append((n, a - c["from"]))
        early = [n for n, d in off if d == -1]
        if len(early) < 5 or any(d == 0 and n < early[-1] for n, d in off):
            continue
        want = {}
        for c in cl[:early[-1] + 1]:
            for y in range(c["from"] - 1, c["to"] - 1):
                want.setdefault(y, c)
        rows = reg["seasons"]
        lo, hi = min(want), max(want)
        for y in range(lo, hi + 2):
            k = f"{t}|{y}-{str(y + 1)[2:]}"
            c, had = want.get(y), rows.get(k) or []
            if any(r.get("w") is not None or r.get("games") or set(r.get("sources") or []) - {"program"} for r in had):
                continue
            cid = None
            if c:
                cid = ids.get(c.get("coach_title") or "") or next((r["coach"] for q, rs in rows.items() if q.startswith(t + "|") for r in rs if nkey(r["name"]) == nkey(c["coach"])), None)
            if c and cid and [r["coach"] for r in had] != [cid]:
                rows[k] = [dict(name=c["coach"], title=c.get("coach_title"), w=None, l=None, interim=False, src=[c["source_url"]], unconfirmed=True, confirmed=False, sources=["program"], coach=cid)]
                done.append((k, [r["coach"] for r in had], cid))
    reg["end_year_lists"] = [list(x) for x in done]
    return done


def group_articles(reg, progs):
    """B196: a decade's article ("Clemson Tigers men's basketball, 2000–2009", and The Citadel's and VMI's) stood for
    each season's own article, so its first infobox gave every season its coach and record: Larry Shyatt read Clemson's
    coach to 2006-07 at 10-20 a season, where Oliver Purnell coached from 2003-04, and The Citadel's and VMI's seasons
    stayed with Pat Dennis and Bart Bellairs after Ed Conroy and Duggar Baucom took over. A row from such an article
    takes the program's season list when that list has one line for the season: its man, when he already has a card
    (the row becomes his), and its record. The games stay the team's. -> [(team|season, old id, new id)]"""
    ids = defaultdict(set)
    for rows in reg["seasons"].values():
        for r in rows:
            ids[nkey(r.get("name") or "")].add(r["coach"])
    done = []
    for k, rows in sorted(reg["seasons"].items()):
        t, s = k.split("|", 1)
        if len(rows) != 1 or not any(GROUP_ARTICLE.search(u) for u in rows[0].get("src") or []):
            continue
        r = rows[0]
        lines = [x for x in ((progs or {}).get(t) or {}).get("seasons") or [] if x.get("season") == s]
        if len(lines) != 1 or lines[0].get("w") is None:
            continue
        x = lines[0]
        if nkey(x.get("coach")) != nkey(r.get("name")):
            cid = ids.get(nkey(x.get("coach"))) or set()
            at_team = {c for c in cid if any(c == y["coach"] for kk, rr in reg["seasons"].items() if kk.split("|", 1)[0] == t for y in rr)}
            if len(at_team) != 1:
                continue
            new = next(iter(at_team))
            done.append((k, r["coach"], new))
            r.update(coach=new, name=x["coach"], title=x.get("coach_title") or reg["coaches"].get(new, {}).get("wiki"), sources=["program"] +
                     (["yearly"] if x.get("how") == "yearly_record" else []))
            reg["coaches"][new]["teams"] = sorted(set(reg["coaches"][new].get("teams") or []) | {t})
        r.update(w=x["w"], l=x["l"], src=[x["source_url"]] + [u for u in r["src"] if u != x["source_url"]], named_by="season_list")
    reg["group_articles"] = [dict(season=k, was=a, now=b) for k, a, b in done]
    return done


def article_record(b, season):
    """A coach's own article's (w, l) for a season (wiki.article_records), or None when it gives none or more than one."""
    own = [tuple(x[2:]) for x in (b or {}).get("records") or [] if x[0] == season]
    return own[0] if len(own) == 1 else None


def article_tie(reg, bio, progs):
    """B337: a program's own pages can give one season two records. "List of Duke Blue Devils men's basketball seasons"
    has 1991-92 at 38-2, the program's article 34-2, and the list was read first, so Mike Krzyzewski's career carried
    four wins he does not have. The man's own article breaks the tie: when it gives the season the other page's record,
    that is the record. Only a season with one man, no games on file and a record from the program's pages.
    -> [team|season]"""
    done = []
    for t, p in sorted((progs or {}).items()):
        for x in p.get("seasons") or []:
            k = f"{t}|{x.get('season')}"
            rows = reg["seasons"].get(k) or []
            if not x.get("also") or len(rows) != 1 or rows[0].get("games") or (rows[0].get("w"), rows[0].get("l")) != (x["w"], x["l"]):
                continue
            c = reg["coaches"].get(rows[0]["coach"]) or {}
            if nkey(x["coach"]) != nkey(rows[0].get("name")) or not c.get("wiki"):
                continue
            own = article_record(bio.get(c["wiki"].split("#")[0]), x["season"])
            page = next((u for w, l, u in x["also"] if (w, l) == own), None)
            if page:
                rows[0].update(w=own[0], l=own[1], src=list(dict.fromkeys([page, c.get("wiki_url") or page] + (rows[0].get("src") or []))))
                done.append(k)
    reg["article_tie"] = done
    return done


def article_blanks(reg, bio, progs):
    """B341: a season with a coach and no record takes the one his own article's season table gives (Jack Kraft's Villanova
    years and 2,300 more, most of them 1960s to 1990s). Only a finished season with one man, no games on file and one
    line in his table, inside exactly one head stint of his, at this program; not a line that is part of a season (Dick
    Bennett's 2-1 at Wisconsin in 2000-01); and only when the coach list does not disagree: where it gives his record there, his seasons may not pass it, and once all have a record must equal it.
    -> [team|season]"""
    art, byname = program_titles(progs), schools_by_name(reg.get("names"))
    mine, single = defaultdict(list), {}
    for k, rows in reg["seasons"].items():
        for r in rows:
            mine[(r["coach"], k.split("|", 1)[0])].append((k.split("|", 1)[1], r, len(rows)))
    done = []
    for (cid, t), xs in sorted(mine.items(), key=lambda x: x[0]):
        c = reg["coaches"].get(cid) or {}
        b = bio.get((c.get("wiki") or "").split("#")[0])
        if not (b or {}).get("records") or not any(r.get("w") is None for _, r, _ in xs):
            continue
        if cid not in single:
            at = {id(st): tid for st, tid in stint_teams(b, art, byname)}
            single[cid] = [(st["from"], st.get("to") or CURRENT_END, at.get(id(st))) for st in b.get("stints") or [] if st.get("role") == "head" and st.get("from") is not None]
        fill = []
        for s, r, n in xs:
            own = article_record(b, s)
            if n != 1 or r.get("w") is not None or r.get("l") is not None or r.get("games") or r.get("games_over") or s == SEASONS[-1] or not own or not sum(own):
                continue
            if [tid for a, z, tid in single[cid] if a <= int(s[:4]) < z] == [t] and not article_doubt(b, s, None):
                fill.append((s, r, own))
        if not fill:
            continue
        lines = {(x["w"], x["l"]) for x in (progs.get(t) or {}).get("coach_list") or [] if nkey(x.get("coach")) == nkey(c.get("name")) and None not in (x.get("w"), x.get("l"))}
        got = {s: own for s, _, own in fill}
        recs = [got.get(s) or ((r["games"][3], r["games"][4]) if r.get("games") else (r.get("w"), r.get("l"))) for s, r, _ in xs]
        known = [x for x in recs if None not in x]
        tot = (sum(w for w, _ in known), sum(l for _, l in known))
        if len(lines) == 1:
            w, l = next(iter(lines))
            if tot != (w, l) if len(known) == len(recs) else (tot[0] > w or tot[1] > l):
                continue
        elif lines:
            continue
        for s, r, own in fill:
            r.update(w=own[0], l=own[1], record_by="article", src=list(dict.fromkeys((r.get("src") or []) + [b["source_url"]])))
            done.append(f"{t}|{s}")
    reg["article_blanks"] = sorted(done)
    return done


TEAM_ARTICLE = re.compile(r"/\d{4}%E2%80%93\d{2}_[^/]*_team$")     # a one-season article, "2011–12_Missouri_Tigers_..._team"


def short_games(reg, progs, bio=None):
    """B195: ESPN is missing games in some seasons, 2011-12 and 2012-13 most of all: Missouri's 2011-12 has 34 of its 35
    games there, 29-5 for 30-5, and Illinois's 30 of 32, 15-15 for 17-15. A finished season's record is its listed one,
    not ESPN's count, when two pages give it alike: the season's own team article (the row's record is its infobox's)
    and the program's season list, one line for the same man. That record must hold every win and every loss ESPN has,
    and more games. A season the two pages give apart keeps its games (Evansville's 2011-12: the article says 16-16,
    the list 16-15, ESPN 16-15), and so does a season with more than one man.
    B333: where the season list gives no record for the season (Saint Joseph's 2012-13), the coach's own article is the
    second page. Two of the seasons that counted a game twice were also missing one, so they read right by accident and
    came out a game short once the double went; about 80 others were short all along. -> [team|season]"""
    done = []
    for k, rows in sorted(reg["seasons"].items()):
        t, s = k.split("|", 1)
        if s == SEASONS[-1] or len(rows) != 1:
            continue
        r = rows[0]
        g, w, l_ = r.get("games"), r.get("w"), r.get("l")
        if not g or w is None or l_ is None or r.get("split_unknown") or not any(TEAM_ARTICLE.search(u) for u in r.get("src") or []):
            continue
        if not (w >= g[3] and l_ >= g[4] and w + l_ > g[2]):
            continue
        lines = [x for x in ((progs or {}).get(t) or {}).get("seasons") or [] if x.get("season") == s]
        alike = len(lines) == 1 and nkey(lines[0].get("coach")) == nkey(r.get("name")) and (lines[0].get("w"), lines[0].get("l")) == (w, l_)
        if not alike and all(x.get("w") is None and x.get("l") is None for x in lines):
            title = ((reg.get("coaches") or {}).get(r.get("coach")) or {}).get("wiki") or ""
            alike = article_record((bio or {}).get(title.split("#")[0]), s) == (w, l_)
        if alike:
            r["listed_record"] = True
            done.append(k)
    reg["short_games"] = done
    return done


def non_d1(reg):
    """B185 (Dec 2026): a season at a team the site has no name for is a non-D1 team's, from ESPN's coach list of the
    teams that played a D1 team (the Data Room's games call each of them "Non-D1"): Dave Bliss's Southwestern Christian
    stood on his card as "3238", 2019-20 to 2026-27, 0-1 to 0-3 a season, and Chris Beard's 2013-14 at Angelo State as
    1-1. build.carry_current drops such a team for the season in progress only (B110). Its rows go, and its games' coach;
    a coach left with no season is removed. -> [team|season gone]"""
    names = reg.get("names") or {}
    if not names:
        return []
    gone = sorted(k for k in reg["seasons"] if k.split("|", 1)[0] not in names)
    hit = set()
    for k in gone:
        hit |= {r["coach"] for r in reg["seasons"].pop(k)}
    for gm in reg.get("who", {}).values():
        for tm in gm.values():
            for t in [t for t in tm if t not in names]:
                del tm[t]
    have = {r["coach"] for rows in reg["seasons"].values() for r in rows}
    co, removed = reg["coaches"], reg.setdefault("removed", {})
    for cid in sorted(hit & set(co)):
        if cid not in have:
            removed[cid] = dict(name=co[cid]["name"], why="a non-D1 team's coach")
            del co[cid]
        else:
            co[cid]["teams"] = [t for t in co[cid].get("teams") or [] if t in names]
    reg["non_d1"] = gone
    return gone


SUFFIXES = {"jr", "sr", "ii", "iii", "iv"}


def initials(name):
    """The initials a name gives in place of a first name, or None: "C.I. Freeman" -> "CI", "J. T. C. Wright" -> "JTC";
    "Tubby Graves" and "Charles Best" -> None."""
    parts = (name or "").split()
    if len(parts) > 2 and parts[-1].rstrip(".").lower() in SUFFIXES:
        parts = parts[:-1]
    if len(parts) < 2:
        return None
    toks = [x for x in re.split(r"[\s.]+", " ".join(parts[:-1])) if x]
    return "".join(toks).upper() if toks and all(len(x) == 1 and x.isalpha() for x in toks) else None


def other_initials(reg):
    """B186 (Dec 2026): a card whose name is initials (its linked title's) holds rows at a school whose list names a man
    with other initials: Purdue's 1902-03 "C.I. Freeman" (8-0) stood on O. L. Freeman, Middle Tennessee's 1945-46 coach;
    Illinois's 1910-11 and 1911-12 "T.E. Thompson" (its coach list: Thomas E. Thompson) on H. M. Thompson, Alcorn State
    1944-45; Utah State's 1942-43 "D. D. Young" on H.K. Young. Where both are initials and the first ones differ, the
    lists name two men: that school's rows under the other initials move to a plain id for them there. A nickname is not
    initials ("Tubby Graves", D. V. Graves's Texas A&M). -> [dict(coach, team, name, to, seasons)]"""
    co, out = reg["coaches"], []
    rows_of = defaultdict(lambda: defaultdict(list))        # id -> (team, row name) -> rows
    for k, rows in reg["seasons"].items():
        t = k.split("|", 1)[0]
        for r in rows:
            rows_of[r["coach"]][(t, r.get("name") or "")].append(r)
    for cid in sorted(rows_of):
        mine = initials(co.get(cid, {}).get("name"))
        if not mine:
            continue
        for (t, name), rs in sorted(rows_of[cid].items()):
            theirs = initials(name)
            if not theirs or theirs[0] == mine[0]:
                continue
            ids = sorted(c for c, x in co.items() if c != cid and t in (x.get("teams") or []) and nkey(x["name"]) == nkey(name))
            new = ids[0] if len(ids) == 1 else slug(name) + "-" + t
            if new not in co:
                co[new] = dict(id=new, name=name, wiki=None, wiki_url=None, born=None, birthplace=None, espn=None, teams=[t])
            for r in rs:
                r["coach"] = new
            out.append(dict(coach=cid, team=t, name=name, to=new, seasons=len(rs)))
    for x in out:
        left = any(r["coach"] == x["coach"] and k.split("|", 1)[0] == x["team"] for k, rows in reg["seasons"].items() for r in rows)
        if not left:
            co[x["coach"]]["teams"] = [t for t in co[x["coach"]].get("teams") or [] if t != x["team"]]
    reg["other_initials"] = out
    return out


def d1_lists():
    """{season: {team id}}: the D1 teams College Savant lists each season (public/cbb/teams/<season>.json.gz, a team with
    D1 games that season; 2009-10, 2010-11 and 2013-14 on)."""
    d = os.path.join(RS.PUBLIC, "cbb", "teams")
    if not os.path.isdir(d):
        return {}
    return {f.split(".", 1)[0]: {t["id"] for t in json.loads(gzip.open(os.path.join(d, f)).read())["teams"]}
            for f in sorted(os.listdir(d)) if f.endswith(".json.gz")}


def left_d1(reg, listed=None):
    """B190 (Dec 2026): a school that left D1 is not D1 in the seasons after: Centenary (D1 to 2010-11), Savannah State
    (to 2018-19), Hartford (to 2022-23), St. Francis Brooklyn (to 2022-23). ESPN still lists their coaches, with the odd
    game against a D1 team, and the program articles go on season by season: Centenary's Division III coach stood as
    a D1 coach 0-15 over 11 seasons, Hartford's 2024-25 and 2025-26 as 0-0 seasons with a record. non_d1 (B185) takes
    the schools the site has no name for; these have one, from their D1 years. A school has left when a finished
    season's list (any before the newest, which may be the season in progress and fills as teams play) leaves it out
    after its last listed season; a school back in a later list (2020-21's opt-outs) has not. Its rows after that season
    go, and their games' coach; a coach left with no season is removed. -> [team|season gone]"""
    listed = d1_lists() if listed is None else listed
    done = sorted(listed)[:-1]
    last = {}
    for s in sorted(listed):
        for t in listed[s]:
            last[t] = s
    left = {t: s for t, s in last.items() if any(d > s for d in done)}
    gone = sorted(k for k in reg["seasons"] if k.split("|", 1)[0] in left and k.split("|", 1)[1] > left[k.split("|", 1)[0]])
    hit = set()
    for k in gone:
        hit |= {r["coach"] for r in reg["seasons"].pop(k)}
    for s, gm in (reg.get("who") or {}).items():
        for tm in gm.values():
            for t in [t for t in tm if t in left and s > left[t]]:
                del tm[t]
    have = {r["coach"] for rows in reg["seasons"].values() for r in rows}
    at = defaultdict(set)
    for k, rows in reg["seasons"].items():
        for r in rows:
            at[r["coach"]].add(k.split("|", 1)[0])
    co, removed = reg["coaches"], reg.setdefault("removed", {})
    for cid in sorted(hit & set(co)):
        if cid not in have:
            removed[cid] = dict(name=co[cid]["name"], why="coached only after his school left D1")
            del co[cid]
        else:
            co[cid]["teams"] = [t for t in co[cid].get("teams") or [] if t in at[cid]]
    reg["left_d1"] = {k: left[k.split("|", 1)[0]] for k in gone}
    return gone


def who_follows(reg):
    """B183 (Dec 2026): each game's coach (reg["who"]) is one of its team-season's coaches. The fixes in load() move
    and drop rows; a whole id they fold into another moves in who with remap_text, but a row moved a season at a time
    or taken away left its games with the id it had: Bethune-Cookman's 2002-03 to 2009-10, Clifford Reed's by his
    article (B177), stood under the id of Oregon State's 1910-11 Clifford Reed. A game whose coach no longer coaches
    its team that season goes to the season's one coach when it has one; with two or none it is left as it is (the
    build keeps a removed id's games with no coach on record). -> {team|season: [old id, new id, games]}"""
    fixed = {}
    for s, gm in (reg.get("who") or {}).items():
        for gid, tm in gm.items():
            for t, c in tm.items():
                rows = reg["seasons"].get(f"{t}|{s}") or []
                if len(rows) == 1 and rows[0]["coach"] != c:
                    tm[t] = rows[0]["coach"]
                    f = fixed.setdefault(f"{t}|{s}", [c, rows[0]["coach"], 0])
                    f[2] += 1
    reg["who_follows"] = fixed
    return fixed


TITLE_SUFFIX = re.compile(r",?\s+(?:Jr\.?|Sr\.?|II|III|IV)")


def title_suffix(reg):
    """B187 (Dec 2026): a card's name kept the program list's spelling when its article's title adds the man's
    generational suffix: John Thompson III's card read "John Thompson" beside his father's "John Thompson, Jr.", and
    Jeff Capel III's "Jeff Capel" beside Jeff Capel II's. The title's name, without its "(basketball)", is the name.
    Last in load(), so no fix that matches by name sees it. -> {id: [old name, new name]}"""
    out = {}
    for cid, c in reg["coaches"].items():
        t = re.sub(r"\s*\(.*\)$", "", c.get("wiki") or "").strip()
        if t and t != c["name"] and t.startswith(c["name"]) and TITLE_SUFFIX.fullmatch(t[len(c["name"]):]):
            out[cid] = [c["name"], t]
            c["name"] = t
    reg["title_suffix"] = out
    return out


def repeated_lines(reg, progs):
    """B191: a season-list line Wikipedia gives twice. The parse (wiki.py before Dec 20 2026) added a man's lines of one
    season together, so a line given twice read double: Stony Brook's 1968-69 (Herb Brown 16-9, read 32-18) and
    1984-85 (Joe Castigle 16-11, read 32-22), and SIU Edwardsville's 1978-79 (Jim Dudley 13-14, read 26-28; its next
    line, "1978–80", repeats it). Over 45 games, the three then went blank (B175). A line's record_text is its first
    copy's, so a sum exactly twice it is two copies of one record: the row takes that record once. Stony Brook's list
    gives Herb Brown's 16-9 a third time, as 1969-70, past his years in its coach list (1964 to 1969) and in a season
    the list gives Rollie Massimino alone (18-6 that year): that row goes. wiki.py now reads each line once; this
    corrects the rows already built from the old parse, and does nothing once they are rebuilt. -> (halved, gone)"""
    def one(text):
        m = re.match(r"\s*(\d+)\s*[–\-—]\s*(\d+)", text or "")
        return (int(m.group(1)), int(m.group(2))) if m else None
    co, halved, gone = reg["coaches"], [], []
    for t, p in sorted((progs or {}).items()):
        lines = {(r["season"], nkey(r["coach"])): r for r in p.get("seasons") or []
                 if r.get("how") == "yearly_record" and r.get("w") is not None and r.get("l") is not None}
        for (s, n), r in sorted(lines.items()):
            o = one(r.get("record_text"))
            if not o or sum(o) == 0 or (r["w"], r["l"]) != (2 * o[0], 2 * o[1]):
                continue
            for x in reg["seasons"].get(f"{t}|{s}", []):
                if nkey(x.get("name") or "") == n and (x.get("w"), x.get("l")) == (r["w"], r["l"]):
                    x.update(w=o[0], l=o[1])
                    halved.append(dict(season=f"{t}|{s}", coach=x["coach"], read=[r["w"], r["l"]], now=list(o)))
        cl = [c for c in p.get("coach_list") or [] if c.get("from") is not None and c.get("to") is not None]
        for (s, n), r in sorted(lines.items()):
            y = int(s[:4])
            before = lines.get((f"{y - 1}-{str(y)[2:]}", n))
            o = one(r.get("record_text"))
            if not before or not o or before.get("record_text") != r.get("record_text") or s in (reg.get("who") or {}):
                continue
            mine = [c for c in cl if nkey(c["coach"]) == n]
            given = {nkey(c["coach"]) for c in cl if c["from"] <= y < c["to"]}
            if not mine or any(c["from"] <= y < c["to"] for c in mine) or len(given) != 1:
                continue
            rows = reg["seasons"].get(f"{t}|{s}", [])
            if not any(nkey(x.get("name") or "") in given and x.get("w") is not None for x in rows):
                continue
            for x in list(rows):
                if nkey(x.get("name") or "") == n and (x.get("w"), x.get("l")) == o:
                    rows.remove(x)
                    gone.append(dict(season=f"{t}|{s}", coach=x["coach"], w=o[0], l=o[1]))
    left = {r["coach"] for rs in reg["seasons"].values() for r in rs}
    removed = reg.setdefault("removed", {})
    for cid in sorted({g["coach"] for g in gone} - left):
        if cid in co:
            removed[cid] = dict(name=co[cid]["name"], why="a season-list line given again past his years")
            del co[cid]
    reg["repeated_lines"] = dict(halved=halved, gone=gone)
    return halved, gone


def surname_lines(reg, progs):
    """B192: a season-list line that names its man by his surname alone. Holy Cross's list gives "Julian" 27-3 for 1946-47
    and Western Michigan's "Miller" 25-3 for 1975-76; taken for another man, the line's record never reached Doggie
    Julian's or Eldon Miller's season, which the registry has from the coach list with no record. 149 such seasons, at
    Holy Cross (64), Western Michigan (62), Oakland (22) and UT Arlington (1). When a season has one man and one line,
    and the line's one word is his surname, the season takes the line's record. Holy Cross's coach list adds them up:
    J. Fred Powers 54-33 over 1901 to 1909, the list's own W-L for him. Game seasons keep their games' record.
    wiki.py now reads such a line as its subhead's man where the list has subheads (B192). -> [team|season]"""
    def letters(x):
        return re.sub(r"[^a-z]", "", (x or "").lower())
    done = []
    who = reg.get("who") or {}
    for k, rows in sorted(reg["seasons"].items()):
        t, s = k.split("|", 1)
        if len(rows) != 1 or rows[0].get("w") is not None or rows[0].get("games") is not None or s in who:
            continue
        x = rows[0]
        nm = [p for p in (x.get("name") or "").split() if letters(p) not in ("jr", "sr", "ii", "iii", "iv")]
        lines = [r for r in ((progs or {}).get(t) or {}).get("seasons") or [] if r["season"] == s and r.get("how") == "yearly_record"]
        if len(lines) != 1 or len(nm) < 2:
            continue
        r = lines[0]
        if r.get("w") is None or r.get("l") is None or len((r.get("coach") or "").split()) != 1 or letters(r["coach"]) != letters(nm[-1]):
            continue
        x.update(w=r["w"], l=r["l"], named_by=x.get("named_by") or "surname")
        x["src"] = list(dict.fromkeys((x.get("src") or []) + [r["source_url"]]))
        x["sources"] = sorted(set(x.get("sources") or []) | {"yearly"})
        done.append(k)
    reg["surname_lines"] = done
    return done


def load():
    reg = json.load(open(os.path.join(OUT, "registry.json")))
    bio = biographies()
    moved, held = moves(reg, bio) if bio else ({}, [])
    if moved:
        reg = apply_moves(reg, moved)
    whole, part = stint_rows(reg, bio) if bio else ({}, [])
    for k, x, y in part:
        for r in reg["seasons"][k]:
            if r["coach"] == x:
                r["coach"] = y
        reg["coaches"][y]["teams"] = sorted(set(reg["coaches"][y].get("teams") or []) | {k.split("|", 1)[0]})
    if whole:
        reg = apply_moves(reg, whole)
        moved = {a: whole.get(b, b) for a, b in moved.items()}
        moved.update(whole)
    reg["moved"], reg["moved_held"], reg["stint_rows"] = moved, held, [dict(season=k, id=x, to=y) for k, x, y in part]
    pp = os.path.join(OUT, "wiki", "programs.json")
    progs = json.load(open(pp)) if os.path.exists(pp) else {}
    repeated_lines(reg, progs)
    surname_lines(reg, progs)
    reg = clean(too_young(reg, bio))
    non_d1(reg)
    left_d1(reg)
    other_initials(reg)
    other_table(reg, progs)
    two_schools(reg, bio, progs)
    doubled_rows(reg, progs)
    coach_list_fill(reg, progs)
    end_year_lists(reg, bio, progs)
    article_fill(reg, bio, progs)
    group_articles(reg, progs)
    shared_lines(reg, progs)
    short_games(reg, progs, bio)
    article_tie(reg, bio, progs)
    article_blanks(reg, bio, progs)
    who_follows(reg)
    title_suffix(reg)
    renames(reg)
    return reg


if __name__ == "__main__":
    build()
