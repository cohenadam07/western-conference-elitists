"""team_codes.py — the NBA's thirty team codes, the one mapping every table is written in (B41, Dec 2026).

GM Savant's tables were written in Basketball-Reference's codes (BRK, CHO, PHO) while the coaching, salary and payroll
tables use the NBA's (BKN, CHA, PHX), so a join across them dropped three teams without a word. Every table now writes
CANON; tools still accept the old codes as input (canon()). Era codes, for display only, come from the same place
(B39: Bob Whitsitt ran the Seattle SuperSonics, not "OKC"), keyed by the franchise's NBA code and the date.

    from team_codes import canon, era, era_span, check
"""
import re

CANON = ('ATL', 'BKN', 'BOS', 'CHA', 'CHI', 'CLE', 'DAL', 'DEN', 'DET', 'GSW', 'HOU', 'IND', 'LAC', 'LAL', 'MEM', 'MIA',
         'MIL', 'MIN', 'NOP', 'NYK', 'OKC', 'ORL', 'PHI', 'PHX', 'POR', 'SAC', 'SAS', 'TOR', 'UTA', 'WAS')

# Input accepted for a franchise, mapped to its code: Basketball-Reference's, ESPN's and the old cities'. Charlotte's
# 1988-2002 Hornets (CHH) are left out on purpose: GM Savant follows the front office to New Orleans (NOP) while the
# NBA's record gives that history to Charlotte, so CHH means a different franchise to different tables.
ALIASES = {
    'BRK': 'BKN', 'NJN': 'BKN', 'NJ': 'BKN', 'BK': 'BKN',
    'CHO': 'CHA',
    'PHO': 'PHX',
    'SEA': 'OKC', 'VAN': 'MEM', 'NOH': 'NOP', 'NOK': 'NOP', 'NO': 'NOP', 'KCK': 'SAC', 'SDC': 'LAC', 'WSB': 'WAS',
    'GS': 'GSW', 'NY': 'NYK', 'SA': 'SAS', 'UTAH': 'UTA', 'WSH': 'WAS',
}

# A franchise's code in each era, from the first day it applies (season start, July 1). Display only.
ERAS = {
    'BKN': [('1900-01-01', 'NJN'), ('2012-05-01', 'BKN')],          # Brooklyn from April 30, 2012 (its 2012 draft)
    'OKC': [('1900-01-01', 'SEA'), ('2008-07-01', 'OKC')],
    'MEM': [('1900-01-01', 'VAN'), ('2001-07-01', 'MEM')],
    'NOP': [('1900-01-01', 'CHH'), ('2002-06-01', 'NOH'), ('2005-07-01', 'NOK'), ('2007-07-01', 'NOH'), ('2013-07-01', 'NOP')],
    'SAC': [('1900-01-01', 'KCK'), ('1985-07-01', 'SAC')],
    'LAC': [('1900-01-01', 'SDC'), ('1984-07-01', 'LAC')],
    'WAS': [('1900-01-01', 'WSB'), ('1997-07-01', 'WAS')],
}


def canon(code):
    """The NBA code for any code a tool or a source uses for a franchise (None stays None)."""
    if code is None:
        return None
    c = str(code).strip().upper()
    return ALIASES.get(c, c)


def era(code, day):
    """The code the franchise played under on `day` (YYYY-MM-DD)."""
    c = canon(code)
    out = c
    for start, e in ERAS.get(c, []):
        if day >= start:
            out = e
    return out


def era_span(code, start, end):
    """The era codes over a spell, in order: 'SEA/OKC' for one that crossed the move."""
    c = canon(code)
    codes = [era(c, start)]
    for d, e in ERAS.get(c, []):
        if start < d <= (end or '9999-12-31') and e not in codes:
            codes.append(e)
    return '/'.join(codes)


# Basketball-Reference's own spellings of three current teams. They never meant anything else (BRK is only Brooklyn,
# CHO only the Hornets from 2014, PHO only Phoenix), so in text a reader sees they always become the NBA's code. An id
# keeps them: a code after a colon (pick:2017:2:CHO, kerrst01x:PHO:2007) is part of a key, not a label (B41, Dec 2026).
BR_ONLY = {'BRK': 'BKN', 'CHO': 'CHA', 'PHO': 'PHX'}
_BR_ONLY_RE = re.compile(r'(?<![:\w])(BRK|CHO|PHO)(?![\w:])')


def text(s):
    """A display string with Basketball-Reference's BRK, CHO and PHO in the NBA's codes; ids inside it are left alone."""
    return _BR_ONLY_RE.sub(lambda m: BR_ONLY[m.group(1)], s) if isinstance(s, str) else s


def stray(s):
    """The BRK, CHO or PHO a display string still carries (for the gate and the checks)."""
    return _BR_ONLY_RE.findall(s) if isinstance(s, str) else []


def pick_code(code, year):
    """A pick's team as its draft knew it (the 2005 pick of Seattle, not of "OKC"): the era code on draft day."""
    return era(code, f'{year}-06-15') if year else canon(code)


def check(codes):
    """The codes outside the thirty (a table's gate: every team column must pass)."""
    return sorted({c for c in codes if c is not None and c not in CANON})
