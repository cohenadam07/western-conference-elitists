"""
frozen_rule.py plus two weight tie-breaks for listed forwards, chosen after the freeze (see README, "How sure are we").

A listed forward at 6'8" under 215 lb is a Wing; at 6'7" and 230 lb or more, a Forward. No weight: height only.
HAND holds the players two or more published sources agree on, against the rule. The site's own
copy is pipeline/college/positions.py and position_fixes.json; compare.py checks one against the other.
"""
from frozen_rule import label as frozen

LIGHT, HEAVY = 215, 230
HAND = {  # 2026-27, checked December 24, 2026
    "Alex Condon": "Forward",
    "Alijah Arenas": "Guard",
    "Anthony Thompson": "Wing",
    "Braden Huff": "Forward",
    "Bruce Branch III": "Wing",
    "Ivan Kharchenkov": "Wing",
}


def label(listed, ht, wt, ast, threes):
    out = frozen(listed, ht, ast, threes)
    if listed == "F" and wt is not None:
        if ht == 80 and wt < LIGHT:
            return "Wing"
        if ht == 79 and wt >= HEAVY:
            return "Forward"
    return out
