"""position_check.py — the refresh gate for the four position labels (Guard, Wing, Forward, Center).

The second calculation is written apart from position_labels.py: it reads only the estimate a row
was labelled from and the three-label answer kept beside it (pos3), and works the cut again from
its definition. refresh_current.py runs check_season after labelling the season in progress and
writes nothing when it finds a problem, so the job fails and the Control Room light turns red.
tests_positions_four.py holds the same code to every player-season in the seed.
"""

LABELS = ("Guard", "Wing", "Forward", "Center")
# What each three-label answer may become: Guard stays Guard, Wings split into Wing or Forward,
# Bigs into Forward or Center. Nobody crosses between Guard and Wing.
ALLOWED = {"Guard": ("Guard",), "Wing": ("Wing", "Forward"), "Big": ("Forward", "Center")}
# Share bounds, only once a pool is big enough to judge (qualified 1996-97 on: 41/20/20/19).
SHARE_MIN_POOL, SHARE_LO, SHARE_HI = 150, 0.10, 0.55


def second_opinion(pe, three):
    """The non-guard cut again, from its definition and nothing in position_labels.py: a minute at
    slot k counts k (PG 1 .. C 5); cut the average at 3.5 and 4.5. `three` is the three-label
    result, whose Guard stands."""
    if three == "Guard":
        return "Guard"
    total = pe[0] + pe[1] + pe[2] + pe[3] + pe[4]
    weighted = 1 * pe[0] + 2 * pe[1] + 3 * pe[2] + 4 * pe[3] + 5 * pe[4]
    average = weighted / total
    for edge, name in ((3.5, "Wing"), (4.5, "Forward")):
        if average < edge:
            return name
    return "Center"


def check_season(season, players, used):
    """Problems with one season's labels, as sentences; empty when it can publish.

    `used` maps a player id to the estimate his label came from (None when there was none)."""
    bad = []
    for p in players:
        who = f"{p.get('name')} ({p.get('id')}) {season}"
        pos, three = p.get("pos"), p.get("pos3")
        if pos not in LABELS:
            bad.append(f"{who}: label {pos!r} is not one of {', '.join(LABELS)}")
            continue
        if three not in ALLOWED:
            bad.append(f"{who}: no three-label answer beside {pos}")
            continue
        if pos not in ALLOWED[three]:
            bad.append(f"{who}: {three} became {pos}")
        pe = used.get(p.get("id"))
        if pe and sum(pe) > 0:
            want = second_opinion(pe, three)
            if want != pos:
                bad.append(f"{who}: labelled {pos}, the second calculation says {want} (estimate {[round(x) for x in pe]})")
    q = [p for p in players if p.get("qualified")]
    if len(q) >= SHARE_MIN_POOL:
        for lab in LABELS:
            share = sum(1 for p in q if p.get("pos") == lab) / len(q)
            if not SHARE_LO <= share <= SHARE_HI:
                bad.append(f"{season}: {lab} is {100 * share:.1f}% of {len(q)} qualified players, outside "
                           f"{100 * SHARE_LO:.0f}-{100 * SHARE_HI:.0f}%")
    return bad


def label_and_check(season, players):
    """What refresh_current.py runs: label the season in progress, then the gate. Returns (rows moved
    off the career string, problems). With four labels off (WCE_FOUR_POSITIONS=0) there is no gate."""
    import position_labels as PL
    used = {}
    moved = PL.apply_season(season, players, used=used)
    return moved, (check_season(season, players, used) if PL.FOUR else [])
