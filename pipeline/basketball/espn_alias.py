"""
espn_alias.py: two ways an ESPN id reaches its NBA id that the name match alone missed (B141, Dec 2026),
and one way it is kept off another man's (B146, below).

NBA Coaching (coaching/process.py) and NBA Savant's play-by-play stats for finished seasons
(espn_history.py) both matched an ESPN id once, on the first team it appeared for that season. Two
kinds of player stayed under a stand-in id ("e<ESPN id>"), split from his NBA Savant record:

  * a player traded in the season whose archive row lists the other team: Flip Murray (ESPN "Ronald
    Murray") 2005-06, 2007-08 and 2009-10, Gigi Datome 2014-15, Marcus Williams 2007-08. A failed
    first-team match now tries his later teams, and takes the one NBA id they agree on if no other
    ESPN id of the season has it. A first-team match is kept exactly as before.
  * a name ESPN gives in a form no rule can match: Walter Herrmann ("Walter Herrmann Heinrich"), Hamed
    Haddadi ("Hamed Ehaddadi"), Marcus Vinicius ("Marquinhos Vieira"). seed/espn_aliases.json joins
    each on his games and minutes against the NBA's own game logs, in every team-season he played: the
    games equal in all of them, the minutes within 0.3 in all but Haddadi's 2012-13 Phoenix (17 games
    both, 241.1 minutes in ESPN's play-by-play against the NBA's 234.6).

Measured on the 25 seasons NBA Coaching has, 2002-03 to 2026-27, against main's code with the same
archive (today's cards) and maps: all 12,405 existing matches are unchanged, and 15 player-seasons of
these 6 men are new. Main's code leaves 275 stand-in player-seasons, 27 of them with minutes and 18
with regular-season minutes (9 men); after this, 260, 12 and 3. The 3 (Slava Kravtsov 2013-14, Chris
Johnson 2012-13, the Marcus Williams of 2008-09) wait for NBA Savant's finished-season cards, which
list each on a team he did not play for (#185). The other 9 with minutes played only in the playoffs,
and there are no playoff cards.

B146 (unmerge): the first-team match can put two ESPN ids of a season on one NBA id, a man and the
teammate with his surname. When one of them has the card's own name (namematch.norm), the others are
sent on to their later teams (resolve), or become stand-ins with nowhere to go. In 25 seasons that parts
ESPN's Steve Smith of 2004-05 from Theron Smith (he is Steven Smith on Miami) and five men with no
minutes. It does not look at teams: a man whose name ESPN spells unlike his card, sharing an id with a
different man who has the card's exact name, would be the one sent on. No such pair exists in the 25
seasons; the 2013-14 Chris Johnsons, two men with the same name on one id, are left together, 0 minutes.
"""
import json
import os

import namematch as NM

HERE = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(HERE, "seed", "espn_aliases.json")
PLAYOFF_PATH = os.path.join(HERE, "seed", "espn_playoff_only.json")


def aliases(path=PATH):
    """{ESPN id: NBA id}. A missing file is no aliases; a broken one raises."""
    if not os.path.exists(path):
        return {}
    return {str(k): int(v["nba"]) for k, v in json.load(open(path)).items() if not str(k).startswith("_")}


def playoff_only(season, idmap, unmapped, path=PLAYOFF_PATH):
    """(idmap, unmapped) with the men who played only in that season's playoffs under their NBA ids (B409).

    The cards are the regular season's, so such a man has none and no rule above can reach him: Ty Lawson's 96
    minutes for Washington in the 2018 playoffs were "e4000", and nba.player_game_onoff gave them no player id.
    Each is listed by hand in seed/espn_playoff_only.json with why the NBA id is his. An entry is used only where
    the season has the ESPN id unmatched and no other ESPN id has the NBA id. A missing file is no entries."""
    if not os.path.exists(path):
        return idmap, unmapped
    idmap, unmapped = dict(idmap), dict(unmapped)
    taken = {str(n) for n in idmap.values()}
    for e, v in json.load(open(path)).get(season, {}).items():
        if e in unmapped and str(v["nba"]) not in taken:
            idmap[e] = int(v["nba"])
            del unmapped[e]
    return idmap, unmapped


def find_across_teams(matcher, pairs, taken=frozenset()):
    """pairs: his (name, team) in the order the season's games give them. The first team's match, as
    before; when that finds no one, later_match."""
    if not pairs:
        return None
    first = matcher.find(*pairs[0])
    if first is not None:
        return first
    return later_match(matcher, pairs, taken)


def later_match(matcher, pairs, taken=frozenset()):
    """The single NBA id his later teams agree on, unless another ESPN id of the season already has it.

    On a later team the name match can only hit on the exact name or on the surname with that team
    (namematch.py), so a card-less man traded to a team with a namesake would take the namesake's id. The
    namesake played too, and his own ESPN id has his NBA id from the first pass: `taken` is those ids
    (str). A reviewer's case: a card-less Cam Thomas traded from Utah to the Lakers would have become
    Isaiah Thomas."""
    later = {matcher.find(n, t) for n, t in pairs[1:]} - {None}
    if len(later) != 1:
        return None
    nid = next(iter(later))
    return None if str(nid) in taken else nid


def unmerge(first, name_of, card_name, keep=frozenset()):
    """B146 (Dec 2026): the first pass can put two men on one NBA id. On his first team the name match takes
    the one teammate with his surname before it tries first names, so ESPN's Steve Smith of 2004-05 (ESPN 781:
    758 minutes in 53 games, 37 for Charlotte and 16 for Miami, 3 of them playoff games; his card is "Steven Smith", Miami) became Theron
    Smith (2604), his Charlotte teammate, who has his own ESPN id (2181): one NBA id on two men, twice in one five
    in 78 stints. ESPN's Charlotte lines are the NBA's for each man: 37 games and 636 minutes against Steven
    Smith's 635.5, 33 games and 510 against Theron's 507.5.

    first: {ESPN id: NBA id or None}. Where two or more ESPN ids share an NBA id and at least one of them has
    the card's name (namematch.norm), each of the others whose name is not the card's is set to None, for
    resolve to try on his later teams. Ids in `keep` (the alias file's, joined on evidence) are never moved,
    and one man ESPN lists under two ids with the card's name (Isaiah Canaan 2018-19) keeps both."""
    by = {}
    for e, n in first.items():
        if n is not None:
            by.setdefault(str(n), []).append(e)
    out = dict(first)
    for n, es in by.items():
        if len(es) < 2:
            continue
        card = NM.norm(card_name.get(n) or "")
        exact = [e for e in es if card and NM.norm(name_of.get(e) or "") == card]
        if not exact:
            continue
        for e in es:
            if e not in exact and e not in keep:
                out[e] = None
    return out


def resolve(order, first, later):
    """Two passes over a season's ESPN ids, in first-appearance order. first: {ESPN id: NBA id or None}
    from the rules that ran before B141 (and the aliases). later(e, taken): his later-team match. An id
    the first pass found stays; for the rest, a later-team id that no first-pass id has and no other
    later-team match shares, else None."""
    taken = {str(n) for n in first.values() if n is not None}
    cand = {e: later(e, taken) for e in order if first[e] is None}
    n = {}
    for v in cand.values():
        if v is not None:
            n[str(v)] = n.get(str(v), 0) + 1
    return {e: first[e] if first[e] is not None else (cand[e] if cand[e] is not None and n[str(cand[e])] == 1 else None)
            for e in order}
