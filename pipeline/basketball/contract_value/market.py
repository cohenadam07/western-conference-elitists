"""
market.py: the betting markets' chance of the title for each team, shown beside ours (own_title.py).

Adam, Dec 27 2026: show the market's odds next to ours, so a gap reads as a view we can explain.
Adam, Dec 28 2026, on 20% for Boston: "it seems pretty bold". So the title chance a reader sees first is the plain average of ours and this one
(savant-paid.js titleNow), with both beside it. That figure is the only thing that reads this file: what a player adds to his team, his worth and
every grade are ours alone.

Source: The Odds API (the-odds-api.com), free plan, whose terms allow showing its odds, and figures worked out from them, on a website. Its key is the GitHub
secret ODDS_API_KEY. One request a day, one credit of the 500 a month. Only the figure below is kept and published, never a
book's own prices: their terms bar passing the prices on as data.

For each sportsbook: 1 / decimal odds for every team, then divided by their sum, so the book's cut comes off everybody in
proportion. For each team: the middle of the books, then divided by the sum again so the 30 add to 100%.

public/contract-value/market.json: {season, day, source, url, books, teams}. savant-paid.js marketOdds() stops showing it
FRESH days after `day`, so a feed that dies takes its number off the page by itself.

  python3 pipeline/basketball/contract_value/market.py        gate.py runs it after the title chances
"""
import datetime as dt
import json
import os
import statistics
import subprocess
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
OUT = os.path.join(ROOT, "public", "contract-value", "market.json")
BOOKS = ("draftkings", "fanduel", "betmgm", "betrivers")      # licensed in the US and on the free plan
URL = "https://api.the-odds-api.com/v4/sports/basketball_nba_championship_winner/odds?markets=outrights&oddsFormat=decimal&bookmakers=" + ",".join(BOOKS)
FRESH = 3                # days a figure may be shown
LATE = 2                 # days without a new one before the job turns red: a day before it leaves the page
LEAST = 2                # books
NAMES = {"Atlanta Hawks": "ATL", "Boston Celtics": "BOS", "Brooklyn Nets": "BKN", "Charlotte Hornets": "CHA", "Chicago Bulls": "CHI", "Cleveland Cavaliers": "CLE", "Dallas Mavericks": "DAL",
         "Denver Nuggets": "DEN", "Detroit Pistons": "DET", "Golden State Warriors": "GSW", "Houston Rockets": "HOU", "Indiana Pacers": "IND", "Los Angeles Clippers": "LAC", "LA Clippers": "LAC",
         "Los Angeles Lakers": "LAL", "Memphis Grizzlies": "MEM", "Miami Heat": "MIA", "Milwaukee Bucks": "MIL", "Minnesota Timberwolves": "MIN", "New Orleans Pelicans": "NOP", "New York Knicks": "NYK",
         "Oklahoma City Thunder": "OKC", "Orlando Magic": "ORL", "Philadelphia 76ers": "PHI", "Phoenix Suns": "PHX", "Portland Trail Blazers": "POR", "Sacramento Kings": "SAC", "San Antonio Spurs": "SAS",
         "Toronto Raptors": "TOR", "Utah Jazz": "UTA", "Washington Wizards": "WAS"}


def fetch(key):
    """The key goes in a header, so it is in no address and no log."""
    with urllib.request.urlopen(urllib.request.Request(URL, headers={"x-api-key": key, "accept": "application/json"}), timeout=30) as r:
        return json.load(r)


def read(events, now):
    """({team: chance}, [book]) from the feed's answer; raises on anything that is not a full, current board."""
    boards, skipped = {}, []
    for b in (b for e in events for b in e.get("bookmakers", [])):
        for m in b.get("markets", []):
            if m.get("key") != "outrights" or b["key"] not in BOOKS:
                continue
            seen = dt.datetime.fromisoformat((m.get("last_update") or b.get("last_update")).replace("Z", "+00:00"))
            one = {}
            for o in m["outcomes"]:
                if o["name"] not in NAMES:
                    raise ValueError(f"{b['title']} has a team called {o['name']!r}")
                if NAMES[o["name"]] in one or not o["price"] > 1:
                    raise ValueError(f"{b['title']}: {o['name']} twice, or at {o['price']}")
                one[NAMES[o["name"]]] = 1 / o["price"]
            total = sum(one.values())
            if now - seen > dt.timedelta(days=1) or len(one) < 25 or not 1 < total < 1.6:      # old, half a board, or not a title board
                skipped.append(f"{b['title']} ({len(one)} teams, {total:.2f}, {seen:%b %d})")
                continue
            boards[b["title"]] = {t: v / total for t, v in one.items()}
    if len(boards) < LEAST:
        raise ValueError(f"{len(boards)} usable sportsbooks" + (": left out " + ", ".join(skipped) if skipped else ""))
    mid = {t: statistics.median([q.get(t, 0.0) for q in boards.values()]) for t in sorted(set(NAMES.values()))}
    total = sum(mid.values())
    return {t: round(v / total, 5) for t, v in mid.items()}, sorted(boards)


def again(events, now, teams):
    """The same board worked out by other code (tools/savant-paid/market-second.mjs)."""
    p = subprocess.run(["node", os.path.join(ROOT, "tools", "savant-paid", "market-second.mjs")], input=json.dumps({"events": events, "now": now.isoformat()}), capture_output=True, text=True, timeout=60)
    if p.returncode:
        raise ValueError("the second calculation did not run: " + p.stderr[-200:])
    other = json.loads(p.stdout)
    bad = [f"{t} {teams.get(t)} against {other.get(t)}" for t in sorted(set(teams) | set(other)) if abs(teams.get(t, 9) - other.get(t, -9)) > 2e-5]
    if bad:
        raise ValueError("the second calculation differs: " + "; ".join(bad[:4]))


def last():
    try:
        with open(OUT, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def tonight(season, fetch=fetch, now=None, key=None):
    """What went wrong, in a line, or None. The last good board stands until the page stops showing it."""
    now, key = now or dt.datetime.now(dt.timezone.utc), os.environ.get("ODDS_API_KEY", "") if key is None else key
    have = last()
    if have and have.get("season") != season:
        have = None
    if have and have["day"] == now.date().isoformat():
        return None                             # one request a day
    if not key and not have:
        print("::notice::no ODDS_API_KEY, so no market title odds are shown")
        return None
    tried = os.path.join(os.environ["RUNNER_TEMP"], "market-tried") if os.environ.get("RUNNER_TEMP") else None
    if tried and os.path.exists(tried):         # one request a run too: a night of ten passes over a broken feed would burn the month's credits
        with open(tried, encoding="utf-8") as f:
            return f.read() or None
    why = attempt(season, fetch, now, key, have)
    if tried:
        with open(tried, "w", encoding="utf-8") as f:
            f.write(why or "")
    return why


def attempt(season, fetch, now, key, have):
    try:
        if not key:
            raise ValueError("no ODDS_API_KEY")
        events = fetch(key)
        teams, books = read(events, now)
        again(events, now, teams)
    except Exception as e:                      # noqa: BLE001: whatever it was, there is no new board
        why = f"{type(e).__name__}: {str(e)[:200]}"
        if key:
            why = why.replace(key, "(key)")
        old = (now.date() - dt.date.fromisoformat(have["day"])).days if have else LATE
        print(f"::warning::market title odds not brought up to date: {why}")
        return why if old >= LATE else None
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(json.dumps({"season": season, "day": now.date().isoformat(), "source": "The Odds API", "url": "https://the-odds-api.com/", "books": books, "teams": teams}, separators=(",", ":")) + "\n")
    return None


if __name__ == "__main__":
    with open(os.path.join(ROOT, "public", "contract-value", "own.json"), encoding="utf-8") as f:
        bad = tonight(json.load(f)["season"])
    got = last() or {}
    print(bad or ", ".join(f"{t} {100 * v:.1f}%" for t, v in sorted(got.get("teams", {}).items(), key=lambda q: -q[1])) + f" ({', '.join(got.get('books', []))}, {got.get('day')})")
    sys.exit(1 if bad or not got else 0)
