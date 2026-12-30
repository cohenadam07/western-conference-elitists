"""flags.py — the league's country codes (IOC-style, as the EuroLeague engine sends them) to ISO
3166 flags from the vendored flag-icons set (MIT, public/intl/flags/LICENSE).

Every mapping carries the country name we expect the source to send with it, and check() compares
the two on every code in the data: a wrong flag is a bug, so a code whose name disagrees, or a code
with no entry, fails the build. Codes for countries that no longer exist (YUG, ZAI) and placeholders
(NAT "No country", FYR "----") get no flag: the page shows the code as text. Zaire's flag is not
the Democratic Republic of the Congo's, so ZAI is deliberately left flagless.
"""
import os

# code -> (flag-icons file stem or None, the name the source sends, lower-cased, prefix-matched)
MAP = {
    "ALB": ("al", "albania"), "ALG": ("dz", "algeria"), "AND": ("ad", "andorra"), "ANG": ("ao", "angola"),
    "ANT": ("ag", "antigua and barbuda"), "ARG": ("ar", "argentina"), "ARM": ("am", "armenia"),
    "AUS": ("au", "australia"), "AUT": ("at", "austria"), "AZE": ("az", "azerbaijan"), "BAH": ("bs", "bahamas"),
    "BAR": ("bb", "barbados"), "BEL": ("be", "belgium"), "BEM": ("bm", "bermuda"), "BEN": ("bj", "benin"),
    "BIH": ("ba", "bosnia and herzegovina"), "BIZ": ("bz", "belize"), "BLR": ("by", "belarus"),
    "BRA": ("br", "brazil"), "BUL": ("bg", "bulgaria"), "BUR": ("bf", "burkina faso"),
    "CAF": ("cf", "central african republic"), "CAM": ("kh", "cambodia"), "CAN": ("ca", "canada"),
    "CAY": ("ky", "cayman islands"), "CGO": ("cg", "congo"), "CHA": ("td", "chad"), "CHI": ("cl", "chile"),
    "CHN": ("cn", "china"), "CIV": ("ci", "cote d"), "CMR": ("cm", "cameroon"),
    "COD": ("cd", "democratic republic of the congo"), "COL": ("co", "colombia"), "CPV": ("cv", "cabo verde"),
    "CRO": ("hr", "croatia"), "CUB": ("cu", "cuba"), "CYP": ("cy", "cyprus"), "CZE": ("cz", "czech"),
    "DEN": ("dk", "denmark"), "DOM": ("do", "dominican republic"), "EGY": ("eg", "egypt"),
    "ENG": ("gb-eng", "england"), "ESP": ("es", "spain"), "EST": ("ee", "estonia"), "FIN": ("fi", "finland"),
    "FRA": ("fr", "france"), "FYR": (None, "----"), "GAB": ("ga", "gabon"), "GAM": ("gm", "gambia"),
    "GBR": ("gb", "united kingdom"), "GBS": ("gw", "guinea bissau"), "GEO": ("ge", "georgia"),
    "GER": ("de", "germany"), "GHA": ("gh", "ghana"), "GRE": ("gr", "greece"), "GUI": ("gn", "guinea"),
    "GUY": ("gy", "guyana"), "HAI": ("ht", "haiti"), "HUN": ("hu", "hungary"), "IND": ("in", "india"),
    "IRI": ("ir", "iran"), "IRL": ("ie", "ireland"), "IRQ": ("iq", "iraq"), "ISL": ("is", "iceland"),
    "ISR": ("il", "israel"), "ISV": ("vi", "virgin islands"), "ITA": ("it", "italy"),
    "IVB": ("vg", "british virgin islands"), "IVO": ("ci", "ivory coast"), "JAM": ("jm", "jamaica"),
    "JPN": ("jp", "japan"), "KAZ": ("kz", "kazakhstan"), "KOS": ("xk", "kosovo"), "LAT": ("lv", "latvia"),
    "LIB": ("lb", "lebanon"), "LTU": ("lt", "lithuania"), "LUX": ("lu", "luxembourg"),
    "MAD": ("mg", "madagascar"), "MAR": ("ma", "morocco"), "MDA": ("md", "moldova"), "MEX": ("mx", "mexico"),
    "MKD": ("mk", "north macedonia"), "MLI": ("ml", "mali"), "MLT": ("mt", "malta"), "MNE": ("me", "montenegro"),
    "MON": ("mc", "monaco"), "MOZ": ("mz", "mozambique"), "NAT": (None, "no country"),
    "NED": ("nl", "netherlands"), "NGR": ("ng", "nigeria"), "NIG": ("ne", "niger"), "NOR": ("no", "norway"),
    "NZL": ("nz", "new zealand"), "PAN": ("pa", "panama"), "PAR": ("py", "paraguay"), "PER": ("pe", "peru"),
    "PHI": ("ph", "philippines"), "POL": ("pl", "poland"), "POR": ("pt", "portugal"),
    "PUR": ("pr", "puerto rico"), "ROU": ("ro", "romania"), "RSA": ("za", "south africa"),
    "RUS": ("ru", "russia"), "RWA": ("rw", "rwanda"), "SCO": ("gb-sct", "scotland"), "SEN": ("sn", "senegal"),
    "SEY": ("sc", "seychelles"), "SKN": ("kn", "saint kitts and nevis"), "SLE": ("sl", "sierra leone"),
    "SLO": ("si", "slovenia"), "SMR": ("sm", "san marino"), "SRB": ("rs", "serbia"), "SSD": ("ss", "south sudan"),
    "SUD": ("sd", "sudan"), "SUI": ("ch", "switzerland"), "SUR": ("sr", "suriname"), "SVK": ("sk", "slovakia"),
    "SWE": ("se", "sweden"), "TRI": ("tt", "trinidad and tobago"), "TUN": ("tn", "tunisia"),
    "TUR": ("tr", "turk"), "UAE": ("ae", "united arab emirates"), "UK": ("gb", "united kingdom"),
    "UKR": ("ua", "ukraine"), "URU": ("uy", "uruguay"), "USA": ("us", "united states"),
    "VEN": ("ve", "venezuela"), "YUG": (None, "yugoslavia"), "ZAI": (None, "democratic republic of the congo (zaire)"),
    "ZIM": ("zw", "zimbabwe"),
}
FLAG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "public", "intl", "flags")


def key(code):
    return (code or "").strip().upper()


def iso(code):
    m = MAP.get(key(code))
    return m[0] if m else None


# ISO 3166 three-letter codes that differ from the EuroLeague engine's, for a source that writes ISO (the ABA League)
ISO3 = {"DZA": "ALG", "AGO": "ANG", "ATG": "ANT", "BHS": "BAH", "BRB": "BAR", "BMU": "BEM", "BLZ": "BIZ", "BGR": "BUL",
        "BFA": "BUR", "KHM": "CAM", "CYM": "CAY", "COG": "CGO", "TCD": "CHA", "CHL": "CHI", "HRV": "CRO", "DNK": "DEN",
        "GMB": "GAM", "GNB": "GBS", "DEU": "GER", "GRC": "GRE", "GIN": "GUI", "HTI": "HAI", "IRN": "IRI", "VIR": "ISV",
        "VGB": "IVB", "XKX": "KOS", "LVA": "LAT", "LBN": "LIB", "MDG": "MAD", "MCO": "MON", "NLD": "NED", "NGA": "NGR",
        "NER": "NIG", "PRY": "PAR", "PHL": "PHI", "PRT": "POR", "PRI": "PUR", "ZAF": "RSA", "SYC": "SEY", "KNA": "SKN",
        "SVN": "SLO", "SDN": "SUD", "CHE": "SUI", "TTO": "TRI", "ARE": "UAE", "ZWE": "ZIM"}


def from_iso3(code):
    """The engine's code for an ISO one. None when there is no flag for it: the build lists those."""
    code = str(code or "").split("/")[0]                       # "USA/NGA", two passports: the one the league lists first
    k = ISO3.get(key(code), key(code))
    return k if k in MAP else None


NAMES = {"USA": "United States of America", "RUS": "Russian Federation", "CZE": "Czech Republic", "TUR": "Turkiye",
         "CIV": "Cote D’Ivoire", "NAT": None, "FYR": None}


def name(code):
    """The country's name as the EuroLeague engine writes it, for a source that sends only the code."""
    k = key(code)
    if k in NAMES or k not in MAP:
        return NAMES.get(k)
    return " ".join(w if w in ("and", "of", "the") else w.capitalize() for w in MAP[k][1].split())


def check(seen):
    """seen: {code: name the source sent}. -> (ok, problems). Every code must be mapped and its name
    must start with the expected name (case-insensitive)."""
    problems = []
    for code, name in sorted(seen.items()):
        m = MAP.get(key(code))
        if not m:
            problems.append(f"{code!r} ({name}) has no mapping")
            continue
        if not (name or "").strip().lower().replace("’", "'").startswith(m[1]):
            problems.append(f"{code!r}: source says {name!r}, map expects {m[1]!r}")
        if m[0] and os.path.isdir(FLAG_DIR) and not os.path.exists(os.path.join(FLAG_DIR, m[0] + ".svg")):
            problems.append(f"{code!r}: flag file {m[0]}.svg not vendored")
    return not problems, problems
