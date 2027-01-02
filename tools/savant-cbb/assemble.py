"""
assemble.py — CBB Savant's page from its sources.

    python3 tools/savant-cbb/assemble.py                 -> public/college-basketball-savant.html
    python3 tools/savant-cbb/assemble.py --out <file>    -> anywhere else (the check writes to a temp file)

The page is the files in ORDER (page-src/, and tools/themes/ for a 'theme:' entry) concatenated, byte for byte, nothing added. Until Nov 6, 2026 the assembler built the CSS from
design/college-basketball-savant-prototype.html and an excerpt of public/basketball-savant.html, and 1.3.0 and 1.4.0
were edited straight into the published page; page-src was cut from the published page then (README).
Edit page-src/, then run this. Never edit public/college-basketball-savant.html directly: `npm run check:page-src` fails
when the published page and this assembler's output differ by a single byte (page-src/README.md).
"""
import argparse
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
# 'theme:<path>' reads tools/themes/<path>: the college theme's tokens and the shared frame, which
# CBB Coaching Savant reads too (tools/themes/README.md). The rest is this page's own. Its sidebar no longer collapses
# (Dec 29, 2026), so shared/sidebar.js is CBB Coaching Savant's alone.
ORDER = ['00a-head.html', 'theme:college/fonts.html', '00b-head.html', '01a-prototype.css', 'theme:college/tokens.css', 'theme:shared/base.css', 'theme:shared/frame.css', '01c-blocks.css',
         '03-extra.css', '03b-predictions.css', '03c-ratings.css', '03d-accuracy.css', '03e-why.css', '03f-lists.css', '03g-next.css', '03h-stakes.css', '03i-profile.css', '03j-notes.css', '03k-review.css',
         '04-body.html', '05a-page.js', '05c-predictions.js', '05d-ratings.js', '05e-accuracy.js', '05f-why.js', '05g-seasons.js', '05h-lists.js', '05i-teams.js', '05j-next.js', '05k-stakes.js', '05l-game.js', '05m-explain.js', '05n-career.js', '05o-compare.js', '05p-back.js', '05q-statpick.js', '05r-games.js', '05s-teampick.js', '05t-night.js', '05v-past.js', '05u-ahead.js', '05b-page.js', '06-tail.html']
THEMES = os.path.join(HERE, "..", "themes")
PAGE = os.path.join(HERE, "..", "..", "public", "college-basketball-savant.html")


def names(text):
    """The names a script gives the whole page: `function x` and `var x=…,y=…` that start a line."""
    for line in text.splitlines():
        m = re.match(r"function ([\w$]+)", line)
        if m:
            yield m[1]
        if not line.startswith("var "):
            continue
        depth, quote, fresh, i = 0, None, True, 4
        while i < len(line):
            c = line[i]
            if quote:
                i += c == "\\"
                quote = None if c == quote else quote
            elif c in "'\"`":
                quote = c
            elif c in "([{":
                depth += 1
            elif c in ")]}":
                depth -= 1
            elif depth == 0 and c == ";":
                break
            elif depth == 0 and c == ",":
                fresh = True
            elif fresh and re.match(r"[\w$]", c):
                m = re.match(r"[\w$]+", line[i:])
                yield m[0]
                fresh, i = False, i + len(m[0]) - 1
            i += 1


def one_owner(files):
    """The scripts share one scope, so a name used twice silently takes the other's value: a second `CLN` emptied every
    class menu on the page (B614, Dec 30, 2026). No page is written while two files (or one file twice) claim a name."""
    seen, bad = {}, []
    for f, text in files:
        for n in names(text):
            if n in seen:
                bad.append(f"{n}: {seen[n]} and {f}")
            seen[n] = f
    if bad:
        raise SystemExit("CBB Savant: two things on the page have one name. Rename one:\n  " + "\n  ".join(bad))


def assemble():
    out = []
    for f in ORDER:
        p = os.path.join(THEMES, f[6:]) if f.startswith("theme:") else os.path.join(HERE, "page-src", f)
        with open(p, encoding="utf-8", newline="") as fh:
            out.append(fh.read())
    one_owner([(f, t) for f, t in zip(ORDER, out) if f.endswith(".js")])
    return "".join(out)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=PAGE)
    a = ap.parse_args()
    html = assemble()
    with open(a.out, "w", encoding="utf-8", newline="") as fh:
        fh.write(html)
    print("wrote", os.path.relpath(a.out), len(html.encode()), "bytes")
