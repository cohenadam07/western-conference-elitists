"""
espn_alias.py: two ways an ESPN id reaches its NBA id that the name match alone missed (B141, Dec 2026).

NBA Coaching (coaching/process.py) and NBA Savant's play-by-play stats for finished seasons
(espn_history.py) both matched an ESPN id once, on the first team it appeared for that season. Two
kinds of player stayed under a stand-in id ("e<ESPN id>"), split from his NBA Savant record:

  * a player traded in the season whose archive row lists the other team: Flip Murray (ESPN "Ronald
    Murray") 2005-06, 2007-08 and 2009-10, Gigi Datome 2014-15, Marcus Williams 2007-08. A failed
    first-team match now tries his later teams, and takes the one NBA id they agree on. A first-team
    match is kept exactly as before.
  * a name ESPN gives in a form no rule can match: Walter Herrmann ("Walter Herrmann Heinrich"), Hamed
    Haddadi ("Hamed Ehaddadi"), Marcus Vinicius ("Marquinhos Vieira"). seed/espn_aliases.json joins
    each on his games and minutes against the NBA's own game logs, in every team-season he played: the
    games equal in all of them, the minutes within 0.3 in all but Haddadi's 2012-13 Phoenix (17 games
    both, 241.1 minutes in ESPN's play-by-play against the NBA's 234.6).

Measured on the 25 seasons NBA Coaching has, 2002-03 to 2026-27, against main's code with the same
archive and maps: all 12,405 existing matches are unchanged, and 15 player-seasons of these 6 men
are new. 287 ESPN ids had no NBA id, 36 of them with minutes. Of the 9 with regular-season minutes,
3 more (Slava Kravtsov 2013-14, Chris Johnson 2012-13, the Marcus Williams of 2008-09) wait for NBA
Savant's finished-season teams, which list each on a team he did not play for (#185). The rest are
playoff-only players, who have no NBA Savant card for the season.
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(HERE, "seed", "espn_aliases.json")


def aliases(path=PATH):
    """{ESPN id: NBA id}. A missing file is no aliases; a broken one raises."""
    if not os.path.exists(path):
        return {}
    return {str(k): int(v["nba"]) for k, v in json.load(open(path)).items() if not str(k).startswith("_")}


def find_across_teams(matcher, pairs):
    """pairs: his (name, team) in the order the season's games give them. The first team's match, as
    before; when that finds no one, the single NBA id his later teams agree on, else None."""
    if not pairs:
        return None
    first = matcher.find(*pairs[0])
    if first is not None:
        return first
    later = {matcher.find(n, t) for n, t in pairs[1:]} - {None}
    return next(iter(later)) if len(later) == 1 else None
