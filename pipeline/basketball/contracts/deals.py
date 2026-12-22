"""deals.py: four small rules the Contract tab reads, kept apart from build_tab.py so they run without its data
(B376 to B378 and B380, Dec 22 2026).
"""


def ranks(order):
    """[(key, salary)] from the highest down -> {key: rank}. Equal salaries share the best rank and the next one
    counts everybody ahead of it: 1, 2, 2, 4 (B378)."""
    out, best, last = {}, 0, None
    for k, (i, v) in enumerate(order, 1):
        if v != last:
            best, last = k, v
        out[i] = best
    return out
