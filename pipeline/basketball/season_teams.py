"""
season_teams.py — the team each NBA Savant player-season from 1996-97 on is filed under (B117, Dec 18 2026).

The 1996-97 to 2025-26 seasons took a player's team from the NBA's player index (savant_engine.build_one_season,
PlayerIndex TEAM_ABBREVIATION). For a finished season that field is not the season's team: it is the man's team when
the index was read, and for a retired man the team NBA.com files his career under. Michael Jordan's 2001-02 read
Chicago; he played that season for Washington. Of the 14,569 player-seasons of 1996-97 to 2025-26 the NBA's own
season box can check, 973 were under a team other than the box's (60 a season in the late 1990s, none in 2025-26).

The team here is the last team he played for that season, the rule the season in progress already follows (a man
traded in season sits under his new team): the team of his last regular-season game in the NBA's own game logs
(PlayerGameLogs), by his id. A man with no game logged keeps the NBA's season box team (LeagueDashPlayerStats).
Checked a second way (Dec 18 2026), against Basketball-Reference's season page, the last of a traded man's per-team
rows. Where the logs and BR differ, the logs hold: BR lists a man's teams in the order he joined them, so one who
went back to a team reads under the other (Adonal Foyle 2008-09: Orlando, traded to Memphis, waived, back with
Orlando). The NBA's season box is no authority either: it files some traded men under their first team or under one
they joined after the season (JaVale McGee 2014-15 Denver, he finished at Philadelphia; Spencer Dinwiddie 2015-16
Chicago, traded there in June after a season with Detroit).
Before 1996-97 the seasons come from BR (build_historical.py) and keep its own rule, the team of most minutes.

    python3 season_teams.py build [--public P]     on the Mac, from its caches: writes season_teams.json
    python3 season_teams.py archive [--public P]   season_teams.json onto public/savant-data.json (a report on stdout)
    python3 season_teams.py check [--public P]     every listed player-season against season_teams.json; 1 if any differ

Run `build` after build_gap.py and br_value_modern.py, then `archive` after build_page.py writes the archive, as with
`position_labels.py archive`. The table only grows with a finished season; nothing in it is typed.
"""
import collections
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TABLE = os.path.join(HERE, "season_teams.json")
FIRST = "1996-97"
PUBLIC = os.path.join(HERE, "..", "..", "public")


def finished(seasons, current):
    return sorted(s for s in seasons if FIRST <= s < current)


def last_teams(logs):
    """{player id: team of his last game} from one season's PlayerGameLogs rows (dicts with PLAYER_ID, GAME_DATE,
    GAME_ID, TEAM_ABBREVIATION)."""
    last = {}
    for r in logs:
        k = (str(r["GAME_DATE"])[:10], str(r["GAME_ID"]))
        pid = int(r["PLAYER_ID"])
        if pid not in last or k > last[pid][0]:
            last[pid] = (k, r["TEAM_ABBREVIATION"])
    return {pid: t for pid, (_, t) in last.items() if t}


def season_table(players, logs, box_team):
    """-> ({player id: team}, counts) for one finished season: the team of his last game, else the box's team. A man
    in neither is left out (his row keeps what it has)."""
    games = last_teams(logs)
    out, n = {}, collections.Counter()
    for p in players:
        pid = p.get("id")
        if pid in games:
            out[pid], src = games[pid], "games"
        elif box_team.get(pid):
            out[pid], src = box_team[pid], "box"
        else:
            src = "neither"
        n[src] += 1
    return out, n


def cmd_build(public):
    os.chdir(os.path.expanduser("~/Basketball-Savant"))           # the Mac's caches: cache/ (stats.nba.com), cache_br/
    sys.path.insert(0, HERE)
    import savant_config as C
    import savant_engine as E
    from nba_api.stats.endpoints import leaguedashplayerstats as L
    from nba_api.stats.endpoints import playergamelogs as G
    d = json.load(open(os.path.join(public, "savant-data.json")))
    table, total = {}, collections.Counter()
    for season in finished(d["data"], C.SEASONS[0]):
        box = E.call(L.LeagueDashPlayerStats, dict(season=season, season_type_all_star=C.SEASON_TYPE,
                                                    measure_type_detailed_defense="Base", per_mode_detailed="Totals"))
        box_team = {int(i): t for i, t in zip(box["PLAYER_ID"], box["TEAM_ABBREVIATION"]) if t}
        logs = E.call(G.PlayerGameLogs, dict(season_nullable=season, season_type_nullable=C.SEASON_TYPE))   # extras_engine's call
        t, n = season_table(d["data"][season]["players"], logs.to_dict("records"), box_team)
        table[season] = {str(k): v for k, v in sorted(t.items(), key=lambda kv: str(kv[0]))}
        total.update(n)
        print(f"  {season}: {len(t)} teams ({n['games']} from the game logs, {n['box']} the NBA's box, {n['neither']} neither)")
    json.dump({"about": "B117: each finished NBA Savant player-season's team from 1996-97 on, the last team he played "
                        "for that season (season_teams.py)", "seasons": table},
              open(TABLE, "w"), indent=0, sort_keys=True)
    print(f"wrote {TABLE}: {sum(len(v) for v in table.values())} player-seasons; {dict(total)}")


def load_table():
    return json.load(open(TABLE))["seasons"]


def differences(d, table):
    """[(season, id, name, shown, listed)] for every listed player-season whose team differs."""
    out = []
    for season, teams in table.items():
        for p in (d["data"].get(season) or {}).get("players") or ():
            want = teams.get(str(p.get("id")))
            if want is not None and p.get("team") != want:
                out.append((season, p.get("id"), p.get("name"), p.get("team"), want))
    return out


def apply(d, table=None):
    """Put every listed player-season under its team, in place; build_page.py calls this on the archive it writes.
    -> the (season, id, name, shown, listed) rows it moved."""
    table = load_table() if table is None else table
    diff = differences(d, table)
    for season, teams in table.items():
        for p in (d["data"].get(season) or {}).get("players") or ():
            want = teams.get(str(p.get("id")))
            if want is not None:
                p["team"] = want
    return diff


def cmd_archive(public):
    path = os.path.join(public, "savant-data.json")
    d = json.load(open(path))
    diff = apply(d)
    by = collections.Counter(s for s, *_ in diff)
    tmp = path + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(d, fh, separators=(",", ":"))
    os.replace(tmp, path)
    print(f"season teams: {len(diff)} player-seasons moved to the team they finished the season with "
          f"({', '.join(f'{s} {n}' for s, n in sorted(by.items()))})")
    for row in diff:
        if row[2] == "Michael Jordan":
            print(f"  e.g. {row[0]} {row[2]}: {row[3]} -> {row[4]}")


def cmd_check(public):
    d = json.load(open(os.path.join(public, "savant-data.json")))
    table = load_table()
    diff = differences(d, table)
    for row in diff[:20]:
        print(f"::error::NBA Savant season team {row[0]} {row[2]} ({row[1]}): {row[3]}, the season's last team was {row[4]} (B117)")
    n = sum(len(v) for v in table.values())
    print(f"season teams: {n - len(diff)} of {n} finished player-seasons from {FIRST} under the team they finished with")
    return 1 if diff else 0


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "check"
    public = sys.argv[sys.argv.index("--public") + 1] if "--public" in sys.argv else PUBLIC
    sys.path.insert(0, HERE)
    if cmd == "build":
        cmd_build(public)
    elif cmd == "archive":
        cmd_archive(public)
    else:
        sys.exit(cmd_check(public))
