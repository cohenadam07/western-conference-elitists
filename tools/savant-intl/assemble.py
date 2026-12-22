"""
assemble.py — International Savant's page from its sources.

    python3 tools/savant-intl/assemble.py                 -> public/international-savant.html
    python3 tools/savant-intl/assemble.py --out <file>    -> anywhere else (the check writes to a temp file)

The page is the files in ORDER (page-src/, and tools/themes/ for a 'theme:' entry) concatenated, byte for
byte, nothing added: the same rule as tools/savant-cbb/assemble.py. Edit page-src/ (or the intl theme), then
run this. Never edit public/international-savant.html directly: `npm run check:page-src` fails when the
published page and this assembler's output differ by a single byte.
"""
import argparse
import os

HERE = os.path.dirname(os.path.abspath(__file__))
# 'theme:<path>' reads tools/themes/<path>: the intl theme (tokens, fonts, chrome) and the shared base rules.
ORDER = ['00a-head.html', 'theme:intl/fonts.html', '00b-head.html', 'theme:intl/tokens.css', 'theme:shared/base.css',
         'theme:intl/chrome.css', '02-page.css', '04-body.html', '05a-core.js', '05b-front.js', '05c-player.js',
         '05d-lists.js', '05e-boot.js', '06-tail.html']
THEMES = os.path.join(HERE, "..", "themes")
PAGE = os.path.join(HERE, "..", "..", "public", "international-savant.html")


def assemble():
    out = []
    for f in ORDER:
        p = os.path.join(THEMES, f[6:]) if f.startswith("theme:") else os.path.join(HERE, "page-src", f)
        with open(p, encoding="utf-8", newline="") as fh:
            out.append(fh.read())
    return "".join(out)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=PAGE)
    a = ap.parse_args()
    html = assemble()
    with open(a.out, "w", encoding="utf-8", newline="") as fh:
        fh.write(html)
    print("wrote", os.path.relpath(a.out), len(html.encode()), "bytes")
