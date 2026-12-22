"""Parse Patricia Bender's season salary files (cached) in all their layouts.
parse(file_code) -> {norm_name: [{'team','salary','paid','note','url'}]}; 'paid' is the second,
parenthesised figure some seasons carry (the lockout years)."""
import re

from fetch import get

NICK = ('Hawks Celtics Celtis Nets Hornets Bobcats Bulls Cavaliers Mavericks Nuggets Pistons Warriors Rockets '
        'Pacers Clippers Lakers Grizzlies Heat Bucks Timberwolves Pelicans Knicks Thunder Magic 76ers Sixers Suns '
        'Blazers Trailblazers Kings Spurs SuperSonics Supersonics Sonics Raptors Jazz Bullets Wizards').split()
FILES = ['89'] + [f'{y:02d}' for y in list(range(91, 100)) + list(range(0, 17))]


def season(code):
    y = 1900 + int(code) if int(code) > 50 else 2000 + int(code)
    return f'{y-1}-{str(y)[2:]}'


def url_of(code):
    return f'https://www.eskimo.com/~pbender/misc/salaries{code}.txt'


TEAM = re.compile(r'^\s{0,3}((?:[A-Z][\w.]*\s){1,3}(?:' + '|'.join(NICK) + r'))\b', re.I)
PLAYER = re.compile(r"^\s{0,4}([A-Z][A-Za-z.'`\- ]+?[A-Za-z.])\s*\.{2,}\s*\$?\s*([\d,]{5,})\s*(\(\s*\$?([\d,]{5,})\))?\s*(.*)$")


def parse(code, norm):
    c, b = get(url_of(code), delay=6, offline=True)
    if c != 200:
        return {}
    out, team = {}, None
    for line in b.decode('latin1').splitlines():
        if re.match(r'^\s*\d+\.', line):          # ranked lists: "  67. Stephen Curry (GS) ..."
            continue
        tm = TEAM.match(line)
        if tm and tm.group(1).split()[-1] in NICK:
            team = tm.group(1).strip()
            continue
        pm = PLAYER.match(line)
        if pm and team and pm.group(1).split()[-1] not in NICK:
            out.setdefault(norm(pm.group(1)), []).append({
                'team': team, 'salary': int(pm.group(2).replace(',', '')),
                'paid': int(pm.group(4).replace(',', '')) if pm.group(4) else None,
                'note': pm.group(5).strip()[:60], 'url': url_of(code)})
    return out
