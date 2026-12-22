"""player_ids.py: which NBA id a Basketball-Reference player in the salary history is (B375, Dec 22 2026).

br_crosswalk.canonical_id needs the exact full name, held by one man. "Jimmy Butler" against NBA.com's "Jimmy Butler III",
"J.R. Smith" against "JR Smith", and every shared name found nobody, so those salaries carried no id and showed nowhere a
player id is used. Here a name only proposes: NBA Savant's own record of who played where (season_teams.json: NBA id ->
his last team, every finished season from 1996-97) decides, against his seasons and teams in Basketball-Reference's
season totals. An id FITS a man when at least one of his seasons is on file for it with one of his teams, and no season
on file for both names a team he did not play for.

In order, the first that answers:
  1. moved_player_ids.json (one career, one id: Nov 26 2026);
  2. the crosswalk's exact name, unless the id's seasons are another man's (Jeff Taylor, Charlotte 2012-15, had the id of
     the Jeff Taylor who last played in 1987);
  3. the one id that fits among the names equal to his without accents, dots, apostrophes or a suffix;
  4. the id the current contracts hold for the same Basketball-Reference id (matched on the NBA's season rosters);
  5. the one id with his surname whose seasons are exactly his, on his teams (Ronald Murray is NBA.com's Flip Murray).
Two that fit, or none: no id. Nothing here reads the network or GM Savant's files.
"""
import json
import os
import re
import unicodedata
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
_SUFFIX = re.compile(r'[\s,]+(jr|sr|ii|iii|iv|v)$')
_LETTERS = str.maketrans({'ı': 'i', 'ß': 'ss', 'ø': 'o', 'đ': 'd', 'ł': 'l', 'æ': 'ae'})     # no accent for NFD to take off
FIRST, LAST = '1996-97', '2025-26'                       # season_teams.json's first season; the history's last


def words(name):
    """'Ömer Aşık' -> 'omer asik'; "Johnny O'Bryant III" -> 'johnny obryant'; 'D. J. Stewart' -> 'd j stewart'."""
    s = (name or '').lower().translate(_LETTERS)
    s = ''.join(c for c in unicodedata.normalize('NFD', s) if unicodedata.category(c) != 'Mn')
    s = re.sub(r"[.'’`]", '', s).strip()
    return _SUFFIX.sub('', s).replace('-', ' ').split()


def base(name):
    return ''.join(words(name))


class Matcher:
    """names: [(NBA id, full name)]; season_teams: {season: {NBA id: franchise}}; moved: {br id: NBA id};
    current: {br id: NBA id}; exact(br id, name) -> an NBA id or None."""

    def __init__(self, names, season_teams, moved=None, current=None, exact=None):
        self.moved, self.current, self.exact = moved or {}, current or {}, exact or (lambda b, n: None)
        self.family, self.surname = defaultdict(set), defaultdict(set)
        for i, n in names:
            w = words(n)
            if w:
                self.family[''.join(w)].add(i)
                self.surname[w[-1]].add(i)
        self.teams = defaultdict(dict)
        for s, d in season_teams.items():
            for i, t in d.items():
                if str(i).isdigit():
                    self.teams[int(i)][s] = t

    def fits(self, i, played):
        """played: {season: {franchises}} from Basketball-Reference's totals."""
        his = self.teams.get(i, {})
        both = [s for s in his if s in played]
        return bool(both) and all(his[s] in played[s] for s in both)

    def find(self, b, name, played):
        """-> (NBA id or None, how)"""
        if b in self.moved:
            return self.moved[b], 'moved_player_ids.json'
        mine = {s: t for s, t in played.items() if FIRST <= s <= LAST}
        c = self.exact(b, name)
        if c is not None and (not mine or self.fits(c, mine)):
            return c, 'exact name'
        if not mine:
            return (self.current[b], 'current contracts') if b in self.current else (None, 'no season on file to check a name against')
        fit = sorted(i for i in self.family.get(base(name), ()) if self.fits(i, mine))
        if len(fit) == 1:
            return fit[0], 'name without suffix, dots or accents, one man on his teams'
        if len(fit) > 1:
            return None, f'two men fit: {fit}'
        if b in self.current:
            return self.current[b], 'current contracts'
        w = words(name)
        fit = sorted(i for i in self.surname.get(w[-1] if w else '', ()) if set(self.teams.get(i, {})) == set(mine) and self.fits(i, mine))
        if len(fit) == 1:
            return fit[0], 'surname, with exactly his seasons on his teams'
        return None, f'two men fit: {fit}' if fit else 'no name fits his seasons'


# ---- whose salary a row is, when the list printed a name two men share (B375)
# a man a salary list also prints under another name: Patricia Bender's lists have Hot Rod Williams as "Hot Rod Williams"
# (1990-91, 1992-93, 1999-00) and as "John Williams" (1993-94, 1995-96 to 1998-99); Eugene Jeter is NBA.com's Pooh Jeter
OTHER_NAMES = {'williho01': ['John Williams'], 'jetereu01': ['Pooh Jeter']}


def _short(a, b):
    """'Cliff Robinson' and 'Clifford Robinson': one surname, and one first name cut short (four letters or more)."""
    a, b = words(a), words(b)
    if len(a) < 2 or len(b) < 2 or a[1:] != b[1:]:
        return False
    x, y = sorted((a[0], b[0]), key=len)
    return len(x) >= 4 and y.startswith(x)


def namesakes_rows(rows, played, names):
    """Rows filed under a man who never played for that team, when exactly one man of the same name played for it that
    season and has no salary there: [(row, his Basketball-Reference id)]. A man hurt all season, or waived and still paid,
    has played for the team in some season, or has no namesake on it, so his row stays. A first name cut short counts only
    against another player's record, never for a row kept under a name alone.
    played: {br id: {(season, franchise)}}; names: {br id: name}."""
    there = defaultdict(set)
    for b, st in played.items():
        for k in st:
            there[k].add(b)
    teams = {b: {t for _, t in st} for b, st in played.items()}
    have, out = {(r['br_id'], r['season'], r['team']) for r in rows}, []
    for r in rows:
        b, s, t = str(r['br_id']), r['season'], r['team']
        if r.get('dead_money') or not r['cap_hit'] or t in teams.get(b, ()):
            continue
        alone, n = b.startswith('name:'), r['player'] or ''
        his = [x for x in there[(s, t)] if x != b and (x, s, t) not in have and
               (any(base(n) == base(m) for m in [names.get(x)] * (not alone) + OTHER_NAMES.get(x, []))
                or (not alone and _short(n, names.get(x) or '')))]
        if len(his) == 1:
            out.append((r, his[0]))
    return out


def nba_names():
    from nba_api.stats.static import players as SP
    return [(p['id'], p['full_name']) for p in SP.get_players()]


def season_teams(franchise):
    """season_teams.json with today's franchise codes (it keeps the season's own: NJN, SEA, NOH)."""
    d = json.load(open(os.path.join(HERE, '..', 'season_teams.json')))['seasons']
    return {s: {i: franchise(t) for i, t in x.items()} for s, x in d.items()}


# ---- the gate: a salary over the season's smallest minimum with no id is a man missing from every card and leaderboard
def unlinked(rows, minimum):
    """{key: [seasons]} of rows with no NBA id, over the season's 0-years minimum, that are not dead money.
    minimum: season -> dollars or None (no scale on file: every salary counts)."""
    out = defaultdict(set)
    for r in rows:
        if r.get('nba_id') is None and r['cap_hit'] and not r.get('dead_money') and r['cap_hit'] >= (minimum(r['season']) or 0):
            out[str(r['br_id'])].add(r['season'])
    return {k: sorted(v) for k, v in sorted(out.items())}


def new_unlinked(rows, minimum, known):
    """What data/unlinked_salaries.json does not list: [(key, season)]."""
    return [(k, s) for k, ss in unlinked(rows, minimum).items() for s in ss if s not in known.get(k, {}).get('seasons', [])]
