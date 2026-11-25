"""taxcheck.py — our computed luxury tax against reported bills (Module 3 check; figures and sources in the reports).

2012-13: Hoops Rumors citing ESPN's official list. 2013-14: ESPN. Also shows each bill recomputed with the other
source's figure on every quiet dispute (ESPN's figure is used by rule), to see which source the reported bills favour."""
import json
import os
import sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from cba_engine import Engine  # noqa: E402
# $M. Reported bills (most are end-of-season estimates by Hoops Rumors / ESPN's Bobby Marks, not the league's audit).
REPORTED = {
    '2012-13': {'LAL': 29.26, 'MIA': 13.35, 'BKN': 12.88, 'NYK': 9.96, 'CHI': 3.93, 'BOS': 1.18},   # Hoops Rumors citing ESPN
    '2013-14': {'NYK': 36.3, 'MIA': 14.4, 'LAL': 8.9, 'BKN': 90.57, 'LAC': 1.3},                    # ESPN
    # https://hoopsrumors.com/2017/04/cavs-clippers-finished-201617-in-tax-territory.html
    '2016-17': {'CLE': 24.8, 'LAC': 3.6},
    # https://hoopsrumors.com/2019/04/recent-history-of-nba-taxpaying-teams.html (and RealGM wiretap 250465)
    '2017-18': {'CLE': 50.7, 'GSW': 32.3, 'OKC': 25.4, 'WAS': 7.0},
    # https://hoopsrumors.com/2019/04/five-teams-finish-201819-season-in-tax-territory.html
    '2018-19': {'OKC': 61.6, 'GSW': 51.5, 'TOR': 21.4, 'POR': 15.1, 'BOS': 3.9},
    # https://hoopsrumors.com/2022/06/warriors-nets-clippers-top-taxpaying-teams-for-2021-22.html (Lakers not in the
    # snippet; seven taxpayers in all)
    '2021-22': {'GSW': 170.33, 'BKN': 97.71, 'LAC': 83.11, 'MIL': 52.04},
    # https://hoopsrumors.com/2024/06/warriors-top-list-of-nbas-2023-24-taxpayers.html (Marks; top three in snippet)
    '2023-24': {'GSW': 176.9, 'LAC': 142.4, 'PHX': 68.2},
}
PARTIAL_LIST = {'2021-22', '2023-24'}   # only the biggest bills are known: other teams are not checked
E = Engine()
T = json.load(open(os.path.join(HERE, 'data', 'team_payroll_history.json')))['teams']
H = json.load(open(os.path.join(HERE, 'data', 'salaries_history.json')))['rows']
alt = {}
for r in H:
    if r['verification'] == 'disputed' and r['marker'] == 'quiet' and r['season'] in REPORTED:
        o = [x for x in r['detail']['values'] if x != r['cap_hit']]
        if o:
            alt[(r['season'], r['team'])] = alt.get((r['season'], r['team']), 0) + o[0] - r['cap_hit']
for s, rep in REPORTED.items():
    print(s)
    for k, v in sorted(T.items()):
        if v['season'] != s:
            continue
        f, tax = v['team'], v['tax_owed'] or 0
        prior = [bool(T.get(f'{int(s[:4]) - j}-{str(int(s[:4]) - j + 1)[2:]}|{f}', {}).get('tax_owed')) for j in range(4, 0, -1)]
        a = E.luxury_tax(s, v['tax_team_salary'] + alt.get((s, f), 0), prior)
        if f in rep or ((tax or (a and a.value)) and s not in PARTIAL_LIST):
            print(f"  {f}  ours {tax / 1e6:6.2f}M  other figure on quiet disputes {(a.value if a else 0) / 1e6:6.2f}M  "
                  f"reported {rep.get(f, 0):6.2f}M")
