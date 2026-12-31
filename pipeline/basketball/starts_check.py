"""
starts_check.py: do the starts behind "Starts %" add up to the games played?

WCE Lab's Role filter (starters or bench) reads them. Every team starts five, so a season has ten starts a game. The
games come from another table (the teams' own records), so one source being short, doubled or stopped shows here.
scripts/lib/lab-roles.mjs asks the same when the site is built and hides the filter; this says so the same night.

`check` returns (alarm, warning), either None:
  alarm    more starts than the games allow, or fewer than the players left out can explain: the numbers are wrong
  warning  the source of starts is more than LATE_GAMES behind: right as far as it goes, and the filter is off
"""
LATE_GAMES = 30        # two full nights; the source posts a night's starts the next morning (lab-roles.mjs NBA_LATE_GAMES)


def check(ext, players, games):
    """ext: the season's savant-ext file; players: the season's list on the page; games: played, from the team table."""
    if "startp" not in ext.get("keys", []):
        return "Starts % is not in the season file, so the Lab's Role filter is off", None
    i = ext["keys"].index("startp")
    starts = hidden = 0
    for p in players:
        gp = ((p.get("m") or {}).get("avail") or {}).get("season") or {}
        gp = int(gp.get("n") or 0)
        row = (ext["players"].get(str(p["id"])) or {}).get("season")
        c = row[i] if row else None
        if not c or c[0] is None or not c[1]:
            hidden += gp
            continue
        starts += round(c[0] * c[1] / 100)
        hidden += max(0, gp - c[1])
    short = 10 * games - starts
    if short < 0 or short > hidden:
        return (f"{starts} starts on file for {games:g} games, where ten a game make {10 * games:g} and the players without "
                f"starts could account for {hidden}: the Lab's Role filter is off until they add up"), None
    if short > 10 * LATE_GAMES:
        return None, f"starts are {short / 10:g} games behind the schedule: the Lab's Role filter is off until they catch up"
    return None, None
