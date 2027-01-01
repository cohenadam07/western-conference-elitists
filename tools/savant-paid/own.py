#!/usr/bin/env python3
"""The second calculation of every team's title chance this season (public/contract-value/own.json), and of what is left of it
without its best players.

pipeline/basketball/contract_value/own_title.py plays every series out a game at a time, team by team, on one set of random numbers.
This shares only the published files and the settings: it finds how good each team is by going round and round (each team's margin
less who it has played) where that file solves it in one step, reads his rating from lineups.py's working, works out the chance
of every series exactly, and plays its seasons on other random numbers.

  python3 tools/savant-paid/own.py         one JSON object: {"runs", "teams": {team: [chance now, points a game better than average]}, "without": {"team points": chance}, "first": {team: [its best man, his points a game, the next man's, its chance with 4 points of his gone]}}
"""
import gzip
import json
import math
import os
import sys
from collections import defaultdict
from datetime import date, timedelta

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import second  # noqa: E402

RUNS = 24000
HOME, PLAYOFF = (0.5177, 0.1568), (0.5728, 0.1482)
EAST = "ATL BOS BKN CHA CHI CLE DET IND MIA MIL NYK ORL PHI TOR WAS".split()
SETTLE, TALENT, NEW, OFTEN, OFF, MOST, KEEP, STAR = 22, 0.7, -1.5, 15, 2.5, 25, 0.8, 0.6


def table(kind, season):
    with gzip.open(os.path.join(second.PUB, "bcs", "data", kind, season + ".json.gz"), "rt", encoding="utf-8") as h:
        t = json.load(h)
    return [dict(zip(t["columns"], r)) for r in t["rows"]]


def rated(season):
    """{id: points per 100 against the average at his position}."""
    model = second.read("contract-value", "model.json")
    return second.values(season, model["mix"]["weights"]["starts"], False)[1]


def even(games):
    """{team: margin a game, who it played and where taken out}, round and round until it stops moving."""
    r, edge = defaultdict(float), 0.0
    for _ in range(3000):
        got, by = [], defaultdict(list)
        for g in games:
            e = 0 if g["neutral"] else edge
            m = math.copysign(min(abs(g["margin"]), MOST), g["margin"])
            by[g["team"]].append(m - e + r[g["opp"]])
            by[g["opp"]].append(-m + e + r[g["team"]])
            if not g["neutral"]:
                got.append(m - r[g["team"]] + r[g["opp"]])
        new = {t: sum(v) / len(v) for t, v in by.items()}
        mean = sum(new.values()) / len(new)
        move = max(abs(new[t] - mean - r[t]) for t in new)
        r.update({t: (r[t] + new[t] - mean) / 2 for t in new})
        edge = sum(got) / len(got)
        if move < 1e-7:
            break
    return r


def main():
    H = second.read("contract-value", "own.json")
    season, last = H["season"], H["through"]
    games = sorted((g for g in table("games", season) if g["type"] == "RS" and g["home"]), key=lambda g: g["date"])
    with open(os.path.join(second.HERE, "..", "..", "pipeline", "basketball", "contract_value", "schedule.json"), encoding="utf-8") as h:
        done = {str(g["gid"]) for g in games}
        left = [g for g in json.load(h)["games"] if g[0] not in done]
    end = (date.fromisoformat(max(g[1] for g in left)) + timedelta(14)).isoformat()
    year = int(season[:4])
    now, before = rated(season), rated(f"{year - 1}-{year % 100:02d}")
    older = rated(f"{year - 2}-{(year - 1) % 100:02d}")          # a man who missed all of last season is known for the one before it
    his = defaultdict(lambda: defaultdict(list))
    for r in table("rotation", season):
        if r["kind"] == "RS" and r["date"] <= last:
            his[r["team"]][str(r["pid"])].append((r["date"], sum(b - a for a, b in r["intervals"]) / 60))
    # B623: his team is the one on his card tonight, not the one of his last game. Until his second game there he is counted on the nights he had where he was
    card = {str(p["id"]): p["team"] for p in second.read("savant-current.json")["data"][season]["players"]}
    fresh, unread = defaultdict(dict), {}
    for i, t in card.items():
        if len(his[t].get(i, [])) > 1:
            continue
        nights = max((his[q][i] for q in list(his) if q != t and i in his[q]), key=lambda a: max(d for d, _ in a), default=[])
        if len(nights) > 1:
            fresh[t][i] = nights
        else:
            unread[i] = t
    margin, good, due, stars = even(games), {}, defaultdict(list), defaultdict(list)
    for t in {g["team"] for g in games}:
        days = [g["date"] for g in games if t in (g["team"], g["opp"])]
        n, w = len(days), len(days) / (len(days) + SETTLE)
        total = sum(m for a in his[t].values() for _, m in a)
        known, seen = 5 * sum(m * before.get(i, NEW) for i, a in his[t].items() for _, m in a) / total, margin[t]
        for i, a in [*his[t].items(), *fresh[t].items()]:
            new = fresh[t].get(i) is a
            night = sum(m for _, m in a) / len(a)
            if night < OFTEN or len(a) < 2:
                continue
            cost, played = (H["game"] * now.get(i, NEW) + H["minutes"]) * night / 48, 0 if new else min(1, len(a) / n)
            if card.get(i, t) != t:               # traded away: the games he played for them carried him
                seen -= cost * played
                continue
            if i in H["back"] and H["back"][i] and H["back"][i] <= end or i not in H["back"]:
                # the playoffs' extra credit goes by what he was known for before this season (B685); what he brings now is kept beside it
                stars[t].append(((H["game"] * before.get(i, older.get(i, NEW)) + H["minutes"]) * night / 48, i, cost))
            if i in H["back"]:                    # out now: the games he played carried him
                seen -= cost * played
                if H["back"][i]:
                    due[t].append((H["back"][i], w * cost))
            elif new or max(d for d, _ in a) >= days[-3]:
                seen += cost * (1 - played)
        good[t] = w * seen + (1 - w) * TALENT * known
    teams = sorted(good)
    mean, k = sum(good.values()) / 30, {t: n for n, t in enumerate(teams)}
    rng = np.random.default_rng(2027)
    true = np.array([good[t] - mean for t in teams]) + OFF * rng.standard_normal((RUNS, 30))
    luck, tie = rng.random((RUNS, len(left))), rng.random((RUNS, 30)) / 2
    lot = rng.random((RUNS, 21))
    start = np.zeros(30)
    for g in games:
        start[k[g["team"] if g["margin"] > 0 else g["opp"]]] += 1
    win = lambda e, x: 1 / (1 + np.exp(-e[0] - e[1] * x))  # noqa: E731
    row = np.arange(RUNS)

    for t in teams:
        stars[t] = (sorted(stars[t], reverse=True) + [(0.0, None, 0.0)] * 2)[:2]

    def play(team=None, less=0.0, his=False):
        cut = np.zeros(30)
        if team:
            cut[k[team]] = less
        wins = np.tile(start, (RUNS, 1))
        for n, (_, day, h, a, neutral) in enumerate(left):
            back = {t: sum(p for d, p in due[t] if d <= day) - cut[k[t]] for t in (h, a)}
            took = luck[:, n] < win((0 if neutral else HOME[0], HOME[1]), true[:, k[h]] + back[h] - true[:, k[a]] - back[a])
            wins[:, k[h]] += took
            wins[:, k[a]] += ~took
        lead = [stars[t][0][0] for t in teams]
        if his:                                   # his lead over the next man goes as he does: all of it, by the time all he brings now is gone
            gap = stars[team][0][0] - stars[team][1][0]
            lead[k[team]] -= min(gap, less) if stars[team][0][2] >= gap else gap * min(1, less / max(stars[team][0][2], 0.5))
        there = np.array([good[t] - mean + sum(p for d, p in due[t] if d <= end) for t in teams]) - cut
        s = KEEP * there + STAR * np.array(lead) + true - np.array([good[t] - mean for t in teams])      # the playoffs: less of depth, more of the best man
        rank = wins + tie

        def one(a, b, n):
            return np.where(lot[:, n] < win(PLAYOFF, s[row, a] - s[row, b]), a, b)

        def seven(a, b, n):
            """The team with the better record wins with the exact chance of four games before the other has four: four at home, three away."""
            a, b = np.where(rank[row, a] >= rank[row, b], a, b), np.where(rank[row, a] >= rank[row, b], b, a)
            p, q = win(PLAYOFF, s[row, a] - s[row, b]), 1 - win(PLAYOFF, s[row, b] - s[row, a])
            chance = sum(math.comb(4, i) * p ** i * (1 - p) ** (4 - i) * math.comb(3, j) * q ** j * (1 - q) ** (3 - j) for i in range(5) for j in range(4) if i + j >= 4)
            return np.where(lot[:, n] < chance, a, b)
        champs = []
        for c in (0, 1):
            who = np.array([k[t] for t in teams if (t in EAST) == (c == 0)])
            o = who[np.argsort(-rank[:, who], 1)].T
            n = 10 * c
            first = one(o[6], o[7], n)
            second_ = one(np.where(first == o[6], o[7], o[6]), one(o[8], o[9], n + 1), n + 2)
            top = seven(seven(o[0], second_, n + 3), seven(o[3], o[4], n + 4), n + 7)
            low = seven(seven(o[1], first, n + 5), seven(o[2], o[5], n + 6), n + 8)
            champs.append(seven(top, low, n + 9))
        return np.bincount(seven(*champs, 20), minlength=30) / RUNS
    odds = play()
    best = sorted(teams, key=lambda t: -odds[k[t]])[:5]
    out = {"runs": RUNS, "teams": {t: [float(odds[k[t]]), good[t] - mean + sum(p for d, p in due[t] if d <= end)] for t in teams},
           "without": {f"{t} {less}": float(play(t, less)[k[t]]) for t in best for less in (4, 8)},
           "first": {t: [stars[t][0][1], stars[t][0][0], stars[t][1][0], float(play(t, 4, True)[k[t]]) if t in best else None] for t in teams}}
    out["new"] = unread
    print(json.dumps(out))


if __name__ == "__main__":
    main()
