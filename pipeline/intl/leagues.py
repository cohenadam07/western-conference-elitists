"""leagues.py — the league registry. One entry per competition; a league is data, not code.

Adding a league = one source adapter in sources/ + one entry here, then rerun. Nothing outside this
file and the adapters may name a league: the page and the connector read public/intl/index.json,
which build.py writes from this registry.

A "season" here is the WCE season label ("2025-26"). A league maps each label to one or more
source season codes (`source_seasons`). Next Gen plays several tournaments a year; its season is
the tournament year and pools every tournament in it ("same tournament year", spec §1.6).

Rules by season are FIBA's: 4 x 10-minute quarters and 5-minute overtimes since 2000. The
three-point line moved from 6.25 m to 6.75 m in 2010-11 (corners 6.60 m after the move, 6.25 m
before: the old line was an arc that met the sideline cut). Measured coordinate units live in
`court` (fitted by zones.fit(); see INTERNATIONAL-SAVANT.md for the fit).
"""

import os

FIRST_675 = "2010-11"


def label(year):
    """2025 -> '2025-26'."""
    return f"{year}-{str(year + 1)[-2:]}"


def year_of(lbl):
    return int(lbl[:4])


def three_line(lbl):
    """Three-point distance in metres for a season label: (arc, corner)."""
    return (6.75, 6.60) if year_of(lbl) >= year_of(FIRST_675) else (6.25, 6.25)


def rules(lbl):
    return {"period_min": 10, "periods": 4, "ot_min": 5, "three": three_line(lbl)[0],
            "three_corner": three_line(lbl)[1]}


LEAGUES = {
    "euroleague": {
        "key": "euroleague", "name": "EuroLeague", "short": "EL", "region": "Europe",
        "level": "Top European club competition", "tier": 1,
        "adapter": "euroleague", "source_name": "EuroLeague's public data engine", "pir_label": "EuroLeague's PIR", "codes": ["E"],
        "model_family": "europe-pro", "rapm_joint": True, "competition": "E",
        "seasons": {"first": 2000, "last": 2026},
        "box_from": 2000, "pbp_from": 2007, "shots_from": 2007,
        "phases": {"RS": "Regular season", "PI": "Play-in", "PO": "Playoffs", "FF": "Final Four",
                   "TS": "Top 16", "E": "Top 16", "QF": "Quarterfinals", "SF": "Semifinals"},
        "pools": ["position", "raw", "all", "age"], "default_pool": "position",
        "age_band": None, "age_plausible": (14.5, 46.0), "publish": True, "minors": False,
        "sizes": "double round-robin since 2016-17, groups before",
        "terms": "EuroLeague's public API (no key). Derived numbers only; raw data private. "
                 "Not for betting: Sportradar holds EuroLeague betting-data rights through 2031.",
    },
    "eurocup": {
        "key": "eurocup", "name": "EuroCup", "short": "EC", "region": "Europe",
        "level": "Second European club competition", "tier": 2,
        "adapter": "euroleague", "source_name": "EuroLeague's public data engine", "pir_label": "EuroLeague's PIR", "codes": ["U"],
        "model_family": "europe-pro", "rapm_joint": True, "competition": "U",
        "seasons": {"first": 2002, "last": 2026},
        "box_from": 2002, "pbp_from": 2007, "shots_from": 2007,
        "phases": {"RS": "Regular season", "TS": "Top 16", "PO": "Playoffs", "QF": "Quarterfinals",
                   "SF": "Semifinals", "F": "Finals", "FF": "Finals"},
        "pools": ["position", "raw", "all", "age"], "default_pool": "position",
        "age_band": None, "age_plausible": (14.5, 46.0), "publish": True, "minors": False,
        "sizes": "groups, then knockout",
        "terms": "EuroLeague's public API (no key). Derived numbers only; raw data private. Not for betting.",
    },
    "aba": {
        "key": "aba", "name": "ABA League", "short": "ABA", "region": "Adriatic",
        "level": "Top regional league of the former Yugoslavia and its neighbors", "tier": 3,
        "adapter": "aba", "source_name": "the ABA League's public game pages", "pir_label": "ABA League's index rating",
        # a man in the EuroLeague or EuroCup the same season still opens there from a search, as he did before (Dec 30 2026)
        "yields": True,
        "fd_gaps": True,        # many box scores before 2005-06 leave fouls drawn out (aggregate.has_fouls_drawn)
        "codes": ["ABA"], "model_family": "aba", "rapm_joint": False, "competition": "ABA",
        # 2001-02 is on the site too, but its calendar and box scores disagree in 15 of 135 games: not used
        "seasons": {"first": 2002, "last": 2026},
        # no shot locations: the league's robots.txt closes the files behind its shooting chart (read Dec 29 2026)
        "box_from": 2002, "pbp_from": 2017, "shots_from": None,
        "phases": {"RS": "Regular season", "TS": "Top 8", "PT": "Play-out", "PI": "Play-in", "PO": "Preliminary playoffs",
                   "QF": "Quarterfinals",
                   "SF": "Semifinals", "F": "Finals"},
        "pools": ["position", "raw", "all", "age"], "default_pool": "position",
        "age_band": None, "age_plausible": (14.5, 46.0), "publish": True, "minors": False,
        "sizes": "one table or two groups, then playoffs",
        "terms": "Public web pages, no key, no data terms found (Dec 29 2026). robots.txt opens the game pages at one "
                 "request every 2 seconds and closes the shot files. "
                 "Derived numbers only; raw pages private. Not for betting.",
    },
    "nextgen": {
        "key": "nextgen", "name": "Next Gen U18", "short": "NG", "region": "Europe",
        "level": "EuroLeague's under-18 tournaments (ANGT)", "tier": 3,
        "adapter": "euroleague", "source_name": "EuroLeague's public data engine", "pir_label": "EuroLeague's PIR", "codes": ["J"],
        "model_family": "nextgen", "rapm_lam": 250.0, "competition": "J",
        "seasons": {"first": 2002, "last": 2026},
        # play-by-play and shots begin 2007-08: the 58 games of 2002-03 to 2006-07 have none (measured Dec 2)
        "box_from": 2002, "pbp_from": 2007, "shots_from": 2007,
        "phases": {},
        "pools": ["position", "raw", "all"], "default_pool": "position",
        "age_band": [15, 18.99], "age_plausible": (13.5, 19.1), "publish": True, "minors": True,
        "sizes": "several short tournaments a year plus a final; the season pools them",
        "terms": "EuroLeague's public API (no key). Players are under 18: no headshots, no indexable "
                 "player pages, age only. Derived numbers only. Not for betting.",
    },
    "supercup": {
        "key": "supercup", "name": "SuperCup", "short": "SC", "region": "Europe",
        "level": "Pre-season cup", "tier": 9,
        "adapter": "euroleague", "codes": ["SC"], "competition": "SC",
        "seasons": {"first": 2026, "last": 2026},
        "box_from": 2026, "pbp_from": 2026, "shots_from": 2026,
        "phases": {}, "pools": ["raw"], "default_pool": "raw",
        "age_band": None, "publish": False, "minors": False,
        "sizes": "one pre-season weekend: too few games for percentiles; kept for careers later",
        "terms": "EuroLeague's public API. Registered, not published in v1.",
    },
    "fibalivestats-sample": {
        "key": "fibalivestats-sample", "name": "FIBA LiveStats (seam test)", "short": "FL",
        "region": "Various", "level": "Seam test only", "tier": 99,
        "adapter": "fibalivestats", "codes": [], "competition": None,
        "seasons": {"first": 2021, "last": 2023},
        "box_from": None, "pbp_from": None, "shots_from": None,
        "sample_ids": [1881975, 2063457, 2227827],
        "phases": {}, "pools": [], "default_pool": None, "age_band": None,
        "publish": False, "minors": False,
        "sizes": "three sample games",
        "terms": "Genius Sports' per-game files. DORMANT: nothing publishes. Never FIBA national-team "
                 "events or FIBA club competitions. Adam's written OK per league before anything ships.",
    },
}


# INTL_PREVIEW=aba builds a league that is not published yet, into a private folder or a preview. No job sets it.
for _k in filter(None, os.environ.get("INTL_PREVIEW", "").split(",")):
    LEAGUES[_k]["publish"] = True


def family(key):
    """Every published league in `key`'s model family (pooled for box impact, joint RAPM, the movers
    test, borrowed settle points): leagues players move between at the same level of the game."""
    f = LEAGUES[key].get("model_family")
    return [k for k, l in LEAGUES.items() if l["publish"] and f and l.get("model_family") == f]


def pro_leagues():
    """Published leagues that are not youth competitions."""
    return [k for k, l in LEAGUES.items() if l["publish"] and not l.get("minors")]


def published():
    return [l for l in LEAGUES.values() if l["publish"]]


def season_labels(league):
    l = LEAGUES[league]
    return [label(y) for y in range(l["seasons"]["first"], l["seasons"]["last"] + 1)]


def tier(league, lbl, what):
    """'full' if the season has play-by-play and shots, 'box' if box only, None if not covered."""
    l = LEAGUES[league]
    y = year_of(lbl)
    if l["box_from"] is None or y < l["box_from"]:
        return None
    if what == "box":
        return "box"
    start = l["pbp_from"] if what == "pbp" else l["shots_from"]
    return "full" if start is not None and y >= start else "box"
