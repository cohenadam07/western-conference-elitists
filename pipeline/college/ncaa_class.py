"""
ncaa_class.py — every player's class (Fr, So, Jr, Sr) as the NCAA's rosters list it, in all seasons on the site.

Ours was counted back from the latest class ESPN has for a man, so one who sat out a year read a class too high, and most men who went pro had none
(B674, B680). Adam, Jan 1 2027, asked whether to go by the NCAA's class wherever we have their roster: "Yes".

    Data: SportsDataverse (sportsdataverse.org), CC BY 4.0, release ncaa_mbb_team_rosters, a file a season from 2009-10 on.

    python3 ncaa_class.py DIR          all seasons; DIR keeps the files. Once a year in December with class_years.py, when the rosters are set
    python3 ncaa_class.py DIR 2026-27  that season again, the others as they are

Writes seed/classes_ncaa.json.gz: {season: {"now": {ESPN id: class}, "was": {ESPN id: the class we had, where it was another one or none}}}.

  * A team is matched by the names on its roster, a man by his name on that team, and only where one man on each side fits.
  * The NCAA's own lists contradict each other in about one season of 120: a junior listed as a freshman for a year, or a man going back a class. A class that
    cannot stand beside his other seasons (lower than one before it, or up by more years than have passed) gives way to ours: of the two seasons that
    clash, the one further from our count (or the one we had none for, which is then left blank). Staying in a class is fine: that is a redshirt, or the extra year everybody got for 2020-21.
  * A man is a freshman for one full season. In 2021-22 the NCAA listed about 130 second-year men as freshmen again, because 2020-21 did not count against
    anybody, and here and there a school's list is a year old. Who had already played more than FULL of his team's games as a freshman is a sophomore.
  * The NCAA has no class past Senior. Who is in his fifth year stays with class_years.py, which needs proof (Adam, Dec 30 2026), and a man on its list keeps
    his class and his label. The NCAA lists 95% of them as seniors and the rest, who lost two seasons, as juniors.

build.py lays it over the identity table, so the season files, rosters, careers and the freshman team all show one class. What was fitted or graded on the old
count goes on reading that (`counted`) until it is fitted again: the game forecast, CBB Coaching, the rating's proof and class_years.py itself.
"""
import functools
import gzip
import json
import os
import sys
import urllib.request
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))

SEED = os.path.join(HERE, "seed", "classes_ncaa.json.gz")
CBB = os.path.join(HERE, "..", "..", "public", "cbb")
WORD = {"Fr.": "Fr", "So.": "So", "Jr.": "Jr", "Sr.": "Sr"}
FULL = .3                 # the NCAA's own line: a season of up to 30% of the games can be given back to a man who was hurt
YEAR = {"Fr": 1, "So": 2, "Jr": 3, "Sr": 4, "Gr": 4}


@functools.lru_cache(None)
def seed():
    with gzip.open(SEED, "rt") as fh:
        return json.load(fh)["seasons"]


def now(season):
    """{ESPN id: class} on the NCAA's rosters"""
    return seed().get(season, {}).get("now", {})


def counted(season, e, cls):
    """The class we had before the NCAA's, for what was fitted on it. cls: what the site shows."""
    was = seed().get(season, {}).get("was", {})
    return was[str(e)] if str(e) in was else cls


# ---------------------------------------------------------------- once a year

def rosters(season, folder):
    """{NCAA team: [(name, class)]}"""
    import config as C
    import ncaa_box as NB
    import pandas as pd
    f = os.path.join(folder, f"ncaa_mbb_team_rosters_{int(season[:4]) + 1}.parquet")
    if not os.path.exists(f) or season == C.CURRENT:
        with urllib.request.urlopen(f"{NB.RELEASE}/ncaa_mbb_team_rosters/{os.path.basename(f)}", timeout=120) as r, open(f + ".tmp", "wb") as fh:
            fh.write(r.read())
        os.replace(f + ".tmp", f)
    d, out = pd.read_parquet(f), defaultdict(list)
    for t, a, b, c in zip(d.team, d.clean_name, d.name, d["class"]):
        out[t].append((a or b, WORD.get(c)))
    return out


def match(theirs, ours):
    """theirs: {NCAA team: [(name, class)]}, ours: {ESPN team: [(id, name)]} -> {id: class}"""
    import ncaa_box as NB
    keys, out, took = {t: {NB.key(n) for _, n in v} for t, v in ours.items()}, {}, Counter()
    at = {}
    for t, v in theirs.items():
        mine = {NB.key(n) for n, _ in v}
        best = sorted(((len(mine & k), e) for e, k in keys.items()), reverse=True)[:2]
        if best[0][0] >= 4 and (len(best) < 2 or best[0][0] >= 2 * best[1][0] + 1):
            at[t] = best[0][1]
            took[best[0][1]] += 1
    for t, e in at.items():
        if took[e] > 1:
            continue
        left, rows = dict(ours[e]), list(theirs[t])
        for same in (lambda a, b: NB.key(a) == NB.key(b), lambda a, b: NB.alike(a, b) >= .9):
            for r in list(rows):
                hit = [i for i, n in left.items() if same(n, r[0])]
                if len(hit) == 1 and sum(same(left[hit[0]], q[0]) for q in rows) == 1:
                    out[hit[0]] = r[1]
                    rows.remove(r)
                    del left[hit[0]]
    return {i: c for i, c in out.items() if c}


def settle(men):
    """men: {id: {year: [NCAA's class or None, ours or None]}}. Puts ours back where the NCAA's seasons contradict each other; returns how many."""
    n = 0
    for S in men.values():
        while True:
            ys = [y for y in sorted(S) if S[y][0]]
            bad = [(a, b) for k, a in enumerate(ys) for b in ys[k + 1:] if not 0 <= YEAR[S[b][0]] - YEAR[S[a][0]] <= b - a]
            off = {y: abs(YEAR[S[y][0]] - YEAR[S[y][1]]) for p in bad for y in p if S[y][1]}
            if not off or not max(off.values()):
                off = {y: 1 for p in bad for y in p if not S[y][1]}       # our count agrees with the one it has, so the one we had no class for is the wrong one
            if not off:
                break
            y = max(sorted(off), key=lambda k: (off[k], sum(k in p for p in bad)))
            S[y][0], n = None, n + 1
        ys = [y for y in sorted(S) if S[y][0] or S[y][1]]
        for a, y, b in zip(ys, ys[1:], ys[2:]):                         # left blank between two seasons in the same class: it was that one
            if not S[y][0] and S[a][0] and S[a][0] == S[b][0] == S[a][1]:
                S[y][0] = S[a][0]
        while True:                                                     # and what is shown, theirs or ours, never goes back a class
            say = [(y, YEAR[S[y][0] or S[y][1]]) for y in ys]
            back = {y for (a, i), (b, j) in zip(say, say[1:]) if i > j for y in (a, b) if S[y][0] and S[y][1] and S[y][0] != S[y][1]}
            if not back:
                break
            S[max(sorted(back), key=lambda y: abs(YEAR[S[y][0]] - YEAR[S[y][1]]))][0], n = None, n + 1
    return n


def once(men, played):
    """One freshman year: who was a freshman for more than FULL of his team's games is a sophomore at least from then on, whatever the list says."""
    hit = []
    for e, S in men.items():
        full = False
        for y in sorted(S):
            if full and (S[y][0] or S[y][1]) == "Fr":
                S[y][0] = "So"
                hit.append((e, y))
            full = full or (S[y][0] or S[y][1]) == "Fr" and played.get((e, y), 0) > FULL
    return hit


def shares(season):
    """{(ESPN id, year): share of his team's games he got into}"""
    out, folder = {}, os.path.join(CBB, "t", season)
    for f in os.listdir(folder):
        with gzip.open(os.path.join(folder, f), "rt") as fh:
            t = json.load(fh)
        for i, log in t["log"].items():
            k = str(t["roster"][int(i)][0]), int(season[:4])
            out[k] = max(out.get(k, 0), sum(1 for g in log if g[7]) / max(1, len(t["results"])))
    return out


def make(folder, only=(), log=print):
    import config as C          # here and not above: CBB Coaching reads this file and has a config of its own
    os.makedirs(folder, exist_ok=True)
    old = seed() if os.path.exists(SEED) else {}
    men, held = defaultdict(dict), {}
    for s in C.SEASONS:
        with gzip.open(os.path.join(CBB, "s", f"{s}.json.gz"), "rt") as fh:
            d = json.load(fh)
        i, n, t, c = (d["cols"].index(k) for k in ("id", "name", "team", "cls"))
        ours, show = defaultdict(list), {}
        for p in d["players"]:
            ours[str(p[t])].append((str(p[i]), p[n]))
            show[str(p[i])] = old[s]["was"].get(str(p[i]), p[c]) if s in old else p[c]
        got = old[s]["now"] if only and s not in only else match(rosters(s, folder), ours)
        with gzip.open(os.path.join(CBB, "years", f"{s}.json.gz"), "rt") as fh:
            fifth = json.load(fh)["men"]
        held[s] = show
        for e, cl in show.items():
            men[e][int(s[:4])] = [got.get(e) if e not in fifth or got.get(e) == "Sr" else None, cl]
        log(f"{s}: {len(got)} of {len(show)} men on the NCAA's rosters")
        if len(got) < .93 * len(show):
            raise SystemExit(f"{s}: under 93% of the men were found; nothing written")
    log(f"{settle(men)} seasons where the NCAA's lists contradict each other: ours kept")
    played = {}
    for s in C.SEASONS[:-1]:
        played |= shares(s)
    hit = once(men, played)
    log(f"{len(hit)} freshmen a second time after a full season, made sophomores: {dict(sorted(Counter(y for _, y in hit).items()))}")
    out = {}
    for s in C.SEASONS:
        y = int(s[:4])
        new = {e: men[e][y][0] for e in held[s] if men[e][y][0]}
        out[s] = {"now": dict(sorted(new.items())), "was": {e: held[s][e] for e in sorted(new) if held[s][e] != new[e]}}
    doc = {"about": "ncaa_class.py: classes on the NCAA's rosters, from SportsDataverse (sportsdataverse.org), CC BY 4.0", "seasons": out}
    with open(SEED + ".tmp", "wb") as fh:
        fh.write(gzip.compress(json.dumps(doc, separators=(",", ":")).encode(), 9, mtime=0))
    os.replace(SEED + ".tmp", SEED)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    sys.path.insert(0, HERE)
    make(sys.argv[1], sys.argv[2:])
