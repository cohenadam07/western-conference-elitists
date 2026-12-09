"""
ordinal.py — one rule for 1st, 2nd, 3rd, 4th, 11th, 12th, 13th, 21st, 22nd, 101st, 111th on every
Savant's Python side. The JavaScript twin is api/_core.js ordinal(); the bug-squash tests hold both to
the same table.

Why (B04, Dec 2026): NBA Coaching Savant wrote "{p}th" by hand, so its scouting report and arrival
lines read "2th", "1th", "3th", "22th", "92th"; CBB Coaching Savant's "Did more with less" board, CFB
Savant's award notes and the news desk's percentile facts did the same.

    from ordinal import ordinal
    ordinal(22)    # '22nd'
    ordinal(None)  # '—'
"""


def ordinal(n):
    if n is None:
        return "—"
    n = int(round(n))
    if 11 <= n % 100 <= 13:
        return f"{n}th"
    return f"{n}{ {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th') }"
