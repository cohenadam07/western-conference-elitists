"""A school site's box score page (Sidearm, as most college athletics sites use) in, the play-by-play `fit.py` takes out.

    python3 tools/film-room/align/sidearm.py page.html > PBP.json

The score is always [away, home]. A row with no clock of its own ("--") happened at the clock of the row above it.
"""
import html
import json
import re
import sys

KIND = [("fg", r"^(GOOD|MISS) (JUMPER|LAYUP|DUNK|3PTR|TIPIN|TIP-?IN|HOOK)"), ("ft", r"^(GOOD|MISS) FT"), ("reb", r"^REBOUND"), ("tov", r"^TURNOVER"),
        ("stl", r"^STEAL"), ("blk", r"^BLOCK"), ("foul", r"^FOUL"), ("timeout", r"^TIMEOUT"), ("ast", r"^ASSIST"), ("sub", r"^SUB")]
SHOT = {"JUMPER": "jumper", "LAYUP": "layup", "DUNK": "dunk", "3PTR": "three point jumper", "TIPIN": "tip-in", "HOOK": "hook shot"}
clean = lambda s: re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def name(s):
    last, _, first = s.partition(",")
    return " ".join(w.strip() for w in (first, last) if w.strip()).title()


def parse(page):
    tables = [t for t in re.findall(r"<table.*?</table>", page, re.S) if re.search(r"<caption[^>]*>\s*Play By Play", t)]
    if not tables:
        raise SystemExit("No play-by-play on this page.")
    plays, odd, score = [], set(), [0, 0]
    for p, t in enumerate(tables, 1):
        clock = None
        for row in re.findall(r"<tr>(.*?)</tr>", t, re.S):
            c = [clean(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
            if len(c) < 6:
                continue
            if m := re.fullmatch(r"(\d+):(\d\d)", c[0]):
                clock = int(m[1]) * 60 + int(m[2])
            side = 0 if c[1] else 1
            text = c[1] or c[5]
            for s, v in ((0, c[2]), (1, c[4])):
                if m := re.match(r"\d+", v):                       # "6 (+3)" is the score and the lead
                    score[s] = int(m[0])
            kind = next((k for k, r in KIND if re.match(r, text)), None)
            if not kind:
                odd.add(text)
                continue
            if clock is None or kind in ("sub",):
                continue
            who = name(re.sub(r"\(.*?\)", "", text.partition(" by ")[2]))
            last = plays[-1] if plays else None
            if kind == "ast" and last and last["kind"] == "fg":
                last["text"] += f" ({who} assists)"
                continue
            if kind == "fg":
                word = text.split()[1].replace("-", "")
                says = f"{who} {'makes' if text.startswith('GOOD') else 'misses'} {SHOT[word]}"
            elif kind == "ft":
                good = text.startswith("GOOD")
                if last and last["kind"] == "ft" and last["who"] == who and last["clock"] == clock and last["period"] == p:
                    last["made"], last["shots"], last["score"] = last["made"] + good, last["shots"] + 1, list(score)
                    last["text"] = f"{who} at the line: {last['made']} of {last['shots']}"
                    continue
                says = f"{who} at the line: {int(good)} of 1"
            else:
                says = f"{who} {clean(text.partition(' by ')[0]).lower()}"
            plays.append({"i": len(plays), "period": p, "clock": clock, "score": list(score), "kind": kind, "side": side, "who": who, "text": says}
                         | ({"made": int(good), "shots": 1} if kind == "ft" else {}))
    was = [0, 0]
    for x in plays:                                           # every point must belong to a basket, or the page was misread
        worth = x["made"] if x["kind"] == "ft" else 0 if "makes" not in x["text"] else 3 if "three point" in x["text"] else 2
        if [x["score"][s] - was[s] for s in (0, 1)] != [worth * (x["side"] == s) for s in (0, 1)]:
            raise SystemExit(f"The points do not add up at {x}, after {was}.")
        was = x["score"]
    n = len(tables)
    q = {"count": 4, "seconds": 600, "ot": 300} if n >= 4 and max(x["clock"] for x in plays) <= 600 else {"count": 2, "seconds": 1200, "ot": 300}
    return {"periods": q, "plays": plays}, odd


if __name__ == "__main__":
    log, odd = parse(open(sys.argv[1], encoding="utf8").read())
    for x in odd:
        print("left out:", x, file=sys.stderr)
    json.dump(log, sys.stdout, indent=0)
