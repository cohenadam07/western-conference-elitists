"""
position_labels.py — Guard / Wing / Big from the position estimate.

    python3 position_labels.py archive [--public ../../public] [--report ../../out]
    python3 position_labels.py current [--public ../../public]

The label used to be `savant_config.position_bucket` of PlayerIndex's one career string, which
never looks at what a player does: Adem Bona played 96% of his minutes at center and was a Wing,
because the NBA lists him as a forward. Basketball Reference's play-by-play table already says
how each player's minutes split across the five positions (seed/ext-br/, the card's Position
estimate panel), so the label now comes from that, per season, and the two cannot disagree.

The rule, on the shares of his minutes:

    Guard    PG + SG >= 60
    Big      PF + C  >= 60, and C >= a third
    forward  PF + C  >= 60, C under a third: today's label stands if it is Wing or Big, a Guard
             becomes a Wing. The estimate can't tell a stretch four from a power forward.
    Wing     SF + PF >= 60
    else     a true combo: he keeps today's label and goes on the review list

The obvious version is PF + C >= 60 -> Big and SF alone -> Wing. Measured on 14,556 player-seasons
(1996-97 to 2025-26) it moves 3,342 of them and takes the labels from 43/33/24 (Guard/Wing/Big) to
37/15/41, with Banchero, Anunoby, Siakam and Dillon Brooks as bigs. The reason is what the site's
Wing has always meant: today's Wings play 39% SF and 41% PF, today's Bigs 74% C, and the All-Savant
Team is 2 guards, 2 wings and 1 big. So PF minutes alone do not make a big. A third of his minutes
at center is the floor where Big's share of minutes lands on today's (21.6% against 22.8%; 15%
gives 26.6, 50% gives 18.9), and it is near the 20% of all minutes that center is by construction.

The forward zone is there because the floor alone turned 547 bigs into wings, Tim Duncan's 1997-98
(PF 80, C 12) among them. Nothing in the estimate says that label was wrong, so it stays; the rule
only moves a player when the estimate rules his label out. Setting BIG_MIN_C = 0 and
WING_SLOTS = (2,) gives the obvious version back.

60 is the example in the brief, and it holds up: 3.9% of player-seasons are left over as combos,
against 1.0 at 50 and 16.5 at 70 on the group shares.

A season's own estimate needs 400 minutes. Under that it names the same group as his next full
season about 77% of the time, over it 81-85%; below 400 there is no further decay (73-81% at any
size), so the floor is about the step, not the slope. A young season is pooled, weighted by minutes,
with his prior seasons until it reaches 400. A player with no prior seasons uses what he has: even
a thin estimate agrees with next year far more often than a career string does, and it is what the
panel beside the label shows. Today's label is only for a player with no estimate at all, which
means 1979-80 to 1995-96 (Basketball Reference's table starts in 1996-97) and a few rows since.

The panel shows the same numbers the label was read from: when a label comes from a pool, the row
carries `posx` {pe, mp, from} and the card and connector show that. Rows keep today's label in
`pos0` when the two differ, which also makes the archive pass safe to run twice.

Four labels (Guard, Wing, Forward, Center), Dec 2026. Wing above holds everyone from a small
forward to a power forward: Banchero, Siakam, Tatum and Giannis are all Wings. The four-label rule
splits that on the same estimate:

    Guard    the three-label rule's Guard, unchanged (PG + SG >= 60; an SG/SF combo keeps his label)
    else, by his average slot on the 1-5 scale (PG 1, SG 2, SF 3, PF 4, C 5):
    Wing     under 3.5
    Forward  3.5 to under 4.5
    Center   4.5 and up

Nobody moves between Guard and Wing, and nobody goes from Big to Wing: today's Wings split into
Wing and Forward, today's Bigs into Forward and Center. On qualified player-seasons since 1996-97
the split is 41/20/20/19 (Guard/Wing/Forward/Center) and every season has 42+ qualified players in
each label (35+ back to 1979-80), so each position pool stays a real pool. A season without an estimate (before 1996-97) takes Basketball
Reference's own season position (SF a Wing, PF a Forward): seed/br-season-pos.json, read from
BR's 1979-80 to 1995-96 season Totals pages by br_id (5,981 player-seasons, every archive row; on
all of them it agrees with today's three labels). A row can also carry it as `brpos`. Without
either, Guard stays Guard, Big becomes Center, and a Wing stays a Wing, because the three labels
can't say whether he was a three or a four.

On by default (WCE_FOUR_POSITIONS=0 goes back to three). Rows keep the three-label answer in `pos3`
for what still reads three labels (GM Savant's draft-style and contract models, learned on them).
"""
import argparse
import csv
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SEED = os.path.join(HERE, "seed", "ext-br")

SLOTS = ["PG", "SG", "SF", "PF", "C"]
GROUP_MIN = 60.0
BIG_MIN_C = 100 / 3
WING_SLOTS = (2, 3)        # SF, PF
MIN_MINUTES = 400          # a season's own estimate stands from here (see the docstring)
COMBO_KEEP = 30.0          # a combo keeps today's label only if that group holds this much of him

FOUR = os.environ.get("WCE_FOUR_POSITIONS", "1") == "1"   # on; WCE_FOUR_POSITIONS=0 goes back to three
LABELS4 = ("Guard", "Wing", "Forward", "Center")
WING_AVG, CENTER_AVG = 3.5, 4.5     # average-slot edges (see the docstring)
BR_POS = {"PG": "Guard", "SG": "Guard", "G": "Guard", "SF": "Wing", "PF": "Forward", "C": "Center"}
BR_SEASON_POS = os.path.join(HERE, "seed", "br-season-pos.json")
_br_pos = None


def br_season_pos(season, br_id):
    """Basketball Reference's season position for a pre-1996-97 row, or None."""
    global _br_pos
    if _br_pos is None:
        _br_pos = json.load(open(BR_SEASON_POS)) if os.path.exists(BR_SEASON_POS) else {}
    return (_br_pos.get(season) or {}).get(br_id) if br_id else None


FROM_THREE = {"Guard": "Guard", "Big": "Center", "Wing": "Wing", "Forward": "Forward", "Center": "Center"}


def groups(pe):
    """The three group shares of a five-slot estimate, as percentages."""
    t = sum(pe) or 1.0
    p = [100.0 * x / t for x in pe]
    return dict(Guard=p[0] + p[1], Wing=sum(p[i] for i in WING_SLOTS), Big=p[3] + p[4], C=p[4])


def classify(pe, today=None):
    """Guard / Wing / Big, or None for a true combo."""
    g = groups(pe)
    if g["Guard"] >= GROUP_MIN:
        return "Guard"
    if g["Big"] >= GROUP_MIN:
        return "Big" if g["C"] >= BIG_MIN_C or today == "Big" else "Wing"
    if g["Wing"] >= GROUP_MIN:
        return "Wing"
    return None


def avg_slot(pe):
    """His average position on the 1-5 scale, PG 1 to C 5."""
    t = sum(pe) or 1.0
    return sum(pe[i] * (i + 1) for i in range(5)) / t


def classify4(pe, today=None):
    """Guard / Wing / Forward / Center. Every estimate gets one. Guard is the three-label rule's
    Guard unchanged (SG/SF combos keep their label), so only today's Wings and Bigs are re-cut."""
    if (classify(pe, today) or combo_label(pe, today)) == "Guard":
        return "Guard"
    a = avg_slot(pe)
    if a < WING_AVG:
        return "Wing"
    return "Forward" if a < CENTER_AVG else "Center"


def label_without_estimate(today, brpos=None):
    """Four labels for a row with no estimate: Basketball Reference's season position when the row
    has it (its first listed slot), else today's label carried over."""
    first = (brpos or "").upper().split("-")[0].strip()
    return BR_POS.get(first) or FROM_THREE.get(today, today)


def combo_label(pe, today):
    """A combo keeps today's label unless the estimate rules it out; then his largest group,
    with Big counted on center minutes, since PF minutes are already in Wing."""
    g = groups(pe)
    g["Big"] = g["C"]
    if today in ("Guard", "Wing", "Big") and g[today] >= COMBO_KEEP:
        return today
    return max(("Guard", "Wing", "Big"), key=lambda k: g[k])


def _row_est(b):
    pe = [float(str(b.get(f"pct_{i}") or 0).replace("%", "") or 0) for i in range(1, 6)]
    mp = float(str(b.get("mp") or "0").replace(",", "") or 0)
    return (pe, mp) if sum(pe) > 0 else None


def history(seed=SEED):
    """{pid: {season: (pe, minutes)}} from the Basketball Reference rows in the seed."""
    out = {}
    for f in sorted(glob.glob(os.path.join(seed, "*.json"))):
        season = os.path.basename(f)[:-5]
        for pid, b in json.load(open(f)).items():
            e = _row_est(b)
            if e:
                out.setdefault(int(pid), {})[season] = e
    return out


def resolve(hist_rows, season, own=None):
    """(pe, minutes, from_season, seasons used) for one player-season, or None without an
    estimate. `own` is this season's (pe, minutes) where it isn't in the history yet."""
    rows = dict(hist_rows or {})
    if own:
        rows[season] = own
    use, mp = [], 0.0
    for s in sorted((s for s in rows if s <= season), reverse=True):
        use.append(s)
        mp += rows[s][1]
        if mp >= MIN_MINUTES:
            break
    if not use:
        return None
    if len(use) == 1:
        return rows[use[0]][0], rows[use[0]][1], use[0], 1
    if mp <= 0:
        pe = rows[use[0]][0]
    else:
        pe = [sum(rows[s][0][i] * rows[s][1] for s in use) / mp for i in range(5)]
    return pe, mp, use[-1], len(use)


def label_row(p, hist_rows, season, own=None, four=None):
    """Set p["pos"] from the estimate, in place. Returns what happened, for the reports."""
    four = FOUR if four is None else four
    today = p.get("pos0") or p.get("pos")
    p.pop("pos0", None)
    p.pop("posx", None)
    p.pop("pos3", None)
    r = resolve(hist_rows, season, own)
    if r is None:
        brpos = p.get("brpos") or br_season_pos(season, p.get("br_id"))
        lab = label_without_estimate(today, brpos) if four else today
        p["pos"] = lab
        if lab != today:
            p["pos0"] = today
        if four:
            p["pos3"] = today
        src = "brpos" if four and brpos else "today"
        return dict(today=today, pos=lab, src=src, combo=False, pe=None, mp=0)
    pe, mp, first, n = r
    if four:
        lab, combo = classify4(pe, today), False
        p["pos3"] = classify(pe, today) or combo_label(pe, today)
    else:
        lab = classify(pe, today)
        combo = lab is None
        if combo:
            lab = combo_label(pe, today)
    p["pos"] = lab
    if lab != today:
        p["pos0"] = today
    if n > 1:
        # a pool, so the panel has to show the pool
        p["posx"] = dict(pe=[round(x) for x in pe], mp=round(mp), **{"from": first})
    return dict(today=today, pos=lab, src="pooled" if n > 1 else "season", combo=combo, pe=pe, mp=mp)


def apply_season(season, players, seed=SEED, hist=None, four=None, used=None):
    """The season in progress (refresh_current.py). `pe` is what ext_engine.br_pass left on the
    rows; a night Basketball Reference doesn't answer falls back to prior seasons. `used`, when
    given, is filled with the estimate each label came from, for position_check's gate."""
    hist = hist if hist is not None else history(seed)
    changed = 0
    for p in players:
        pe = p.get("pe")
        mp = (((p.get("m") or {}).get("minshare") or {}).get("season") or {}).get("n")
        own = (pe, float(mp or 0)) if pe and sum(pe) > 0 else None
        res = label_row(p, hist.get(p["id"]), season, own, four)
        if used is not None:
            used[p["id"]] = res["pe"]
        if res["pos"] != p.get("pos0", p["pos"]):
            changed += 1
    return changed


def relabel_prior(season, universe, seed=SEED):
    """Before the engine runs: labels from prior seasons alone, so what the engine derives from
    position (the Guardometer, defensive role) doesn't start from the career string."""
    hist = history(seed)
    for pid, p in universe.items():
        h = {s: v for s, v in (hist.get(pid) or {}).items() if s < season}
        if h:
            label_row(p, h, season)
    return universe


# ------------------------------------------------------------------ the archive
def _minutes(hist_rows, season):
    e = (hist_rows or {}).get(season)
    return round(e[1]) if e else 0


def cmd_archive(public, report, four=None, dry_run=False):
    path = os.path.join(public, "savant-data.json")
    d = json.load(open(path))
    hist = history()
    before, after, q_before, q_after = {}, {}, {}, {}
    changes, combos = [], []
    for season, blk in d["data"].items():
        for p in blk["players"]:
            own = hist.get(p["id"]) if isinstance(p.get("id"), int) else None
            shown = p.get("pos")   # what the site shows now; res["today"] is the career-string label
            res = label_row(p, own, season, four=four)
            for tally, q, lab in ((before, q_before, shown), (after, q_after, res["pos"])):
                tally[lab] = tally.get(lab, 0) + 1
                if p.get("qualified"):
                    q[lab] = q.get(lab, 0) + 1
            row = dict(season=season, id=p["id"], name=p["name"], team=p.get("team"),
                       minutes=_minutes(own, season),
                       qualified=bool(p.get("qualified")), today=shown, new=res["pos"],
                       source=res["src"], pe=[round(x) for x in res["pe"]] if res["pe"] else None)
            if res["pos"] != shown:
                changes.append(row)
            if res["combo"]:
                combos.append(row)

    if not dry_run:
        with open(path, "w") as fh:
            json.dump(d, fh, separators=(",", ":"))

    os.makedirs(report, exist_ok=True)
    head = ["rank", "season", "player", "id", "team", "minutes", "qualified", "today", "new",
            "source", *SLOTS]
    for name, rows in (("position-changes.csv", changes), ("position-review.csv", combos)):
        rows.sort(key=lambda r: (-r["minutes"], r["season"], str(r["id"])))
        with open(os.path.join(report, name), "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(head)
            for i, r in enumerate(rows, 1):
                w.writerow([i, r["season"], r["name"], r["id"], r["team"], r["minutes"], r["qualified"],
                            r["today"], r["new"], r["source"], *(r["pe"] or [""] * 5)])

    def shares(t):
        n = sum(t.values())
        return {k: round(100 * v / n, 1) for k, v in sorted(t.items())}
    print(f"changed {len(changes):,}, combos {len(combos):,}")
    print("all seasons     ", shares(before), "->", shares(after))
    print("qualified       ", shares(q_before), "->", shares(q_after))
    return 0


def cmd_current(public, four=None):
    """savant-current.json as published, with its panels' estimates. The cloud does this itself
    after every slate; this is for rewriting the file by hand."""
    path = os.path.join(public, "savant-current.json")
    d = json.load(open(path))
    season = d["seasons"][0]
    players = d["data"][season]["players"]
    panels = json.load(open(os.path.join(public, "savant-ext", "panels", f"{season}.json")))["players"]
    for p in players:
        pe = (panels.get(str(p["id"])) or {}).get("pe")
        if pe:
            p["pe"] = pe
    n = apply_season(season, players, four=four)
    for p in players:
        p.pop("pe", None)
    with open(path, "w") as fh:
        json.dump(d, fh, separators=(",", ":"))
    print(f"{season}: {n} of {len(players)} labels moved")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["archive", "current"])
    ap.add_argument("--public", default=os.path.join(HERE, "..", "..", "public"))
    ap.add_argument("--report", default=os.path.join(HERE, "..", "..", "out"))
    ap.add_argument("--four", action="store_true", help="Guard/Wing/Forward/Center (see the docstring)")
    ap.add_argument("--dry-run", action="store_true", help="write the reports, leave savant-data.json")
    a = ap.parse_args()
    four = True if a.four else None
    if a.cmd == "archive":
        return cmd_archive(a.public, a.report, four, a.dry_run)
    return cmd_current(a.public, four)


if __name__ == "__main__":
    sys.exit(main())
