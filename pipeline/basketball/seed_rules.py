"""seed_rules.py — the fingerprint of the rules seed/ext-pbp was counted under (B43, Dec 2026).

seed/ext-pbp holds the finished seasons' play-by-play counts, made on the Mac from ESPN's games
(tools/b43_from_cache.py, espn_history.py's loop). Nothing rebuilt them when the counting rules changed: the
transition window went to 10 s in Oct 2026 and every past season kept the old one until Dec 19 (B43), and the
December fixes to substitutions, box repeats and name matching (B141, B145, B146, B148) and the 2023 in-season
final (B101) reached only the season in progress. seed/ext-pbp-rules.json records this fingerprint when the seed
is made; tests_b43.py fails when the code's differs, so a change to the counting rules comes with a recount.

The fingerprint covers the code that decides what is counted, for whom: ext_pbp, espn_tables, espn_history,
espn_alias, namematch and coaching/misnamed (B488) whole (their syntax tree, without comments or docstrings, so a comment edit does not
count), espn_source's game filter and box repeats, and seed/espn_aliases.json.

    python3 seed_rules.py          prints the fingerprint
"""
import ast
import hashlib
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
MODULES = ("ext_pbp", "espn_tables", "espn_history", "espn_alias", "namematch", "coaching/misnamed")
SOURCE_FUNCS = ("counts_in_season", "box_repeats", "without_repeats", "nba_abbr")
DATA = (os.path.join("seed", "espn_aliases.json"),)
RULES = os.path.join(HERE, "seed", "ext-pbp-rules.json")


def _strip(tree):
    """The tree without docstrings (comments are not in it)."""
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(getattr(first, "value", None), ast.Constant) \
                    and isinstance(first.value.value, str):
                node.body = node.body[1:] or [ast.Pass()]
    return tree


def _tree(path):
    return ast.dump(_strip(ast.parse(open(path).read())), include_attributes=False)


def parts():
    """{part: sha256} for every piece the fingerprint covers."""
    out = {}
    for m in MODULES:
        out[m] = hashlib.sha256(_tree(os.path.join(HERE, m + ".py")).encode()).hexdigest()
    src = _strip(ast.parse(open(os.path.join(HERE, "espn_source.py")).read()))
    funcs = {n.name: n for n in src.body if isinstance(n, ast.FunctionDef)}
    for f in SOURCE_FUNCS:
        out["espn_source." + f] = hashlib.sha256(ast.dump(funcs[f], include_attributes=False).encode()).hexdigest()
    for d in DATA:
        out[d] = hashlib.sha256(open(os.path.join(HERE, d), "rb").read()).hexdigest()
    return out


def fingerprint(p=None):
    p = p or parts()
    return hashlib.sha256(json.dumps(p, sort_keys=True).encode()).hexdigest()[:16]


def write(made_by, seasons, when):
    """Records the fingerprint of the rules a recount used, with what made it."""
    p = parts()
    json.dump({"about": "the rules seed/ext-pbp was counted under (seed_rules.py, tests_b43.py)",
               "fingerprint": fingerprint(p), "parts": p, "made_by": made_by, "made": when,
               "seasons": seasons}, open(RULES, "w"), indent=1, sort_keys=True)


if __name__ == "__main__":
    print(fingerprint())
