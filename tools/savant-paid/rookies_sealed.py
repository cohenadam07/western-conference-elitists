#!/usr/bin/env python3
"""Nothing from after the draft reaches a rookie's forecast (pipeline/basketball/contract_value/rookies.py). For each class asked for: its forecasts as they stand,
then again with everything that came later turned to noise (college and overseas seasons, how everyone turned out, the later classes themselves, the class's own
first season too), which has to give the same numbers to the last digit; then with the season before the draft turned to noise, which has to change them, or the
test sees nothing.

    python3 tools/savant-paid/rookies_sealed.py 2016 2026      {"2016": [men, biggest change from the noise after, men moved by the noise before], ...}
"""
import json
import os
import random
import sys
import warnings

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "pipeline", "basketball", "contract_value"))
import rookies as K  # noqa: E402

warnings.filterwarnings("ignore", "Mean of empty slice")
TRUE = {"college": K.college(), "overseas": K.overseas(), "out": K.turned_out()}
PACKED, LOAD = K.packed, K.F.load


def noise(line):
    """A season nobody had: every number in it is wrong."""
    return {k: ({q: random.uniform(1, 900) for q in v} if isinstance(v, dict) else v if k in ("y", "pos") or v is None else random.uniform(1, 90)) for k, v in line.items()}


def forecasts(y, wrong):
    """The class of y with every season `wrong` picks out turned to noise."""
    lines, names = TRUE["college"]
    K.college = lambda: ({k: noise(v) if wrong(k[1]) else v for k, v in lines.items()}, names)
    K.overseas = lambda: {i: [noise(q) if wrong(q["y"]) else q for q in v] for i, v in TRUE["overseas"].items()}
    K.rookies.cache_clear()
    men = [r if r["y"] <= y else {**r, "pick": random.randint(0, 60), "age": random.uniform(18, 35)} for r in K.rookies.__wrapped__()]
    keep, K.rookies = K.rookies, lambda: men
    did = {k: (random.uniform(-90, 90), random.uniform(1, 9000)) if wrong(k[1]) else v for k, v in TRUE["out"].items()}
    try:
        return K.first_year(y, did)
    finally:
        K.rookies = keep


if __name__ == "__main__":
    out = {}
    for y in map(int, sys.argv[1:]):
        random.seed(y)
        real, after, before = (forecasts(y, w) for w in (lambda s: False, lambda s: s >= y, lambda s: s == y - 1))
        assert real.keys() == after.keys() == before.keys()
        out[y] = [len(real), max(abs(real[i] - after[i]) for i in real), sum(abs(real[i] - before[i]) > 0.01 for i in real)]
    print(json.dumps(out))
