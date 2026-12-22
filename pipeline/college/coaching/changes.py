"""
changes.py: head coaches for the season in progress that the registry does not have yet (B110, B111).

registry.py builds who coached every team-season from Wikipedia and ESPN, on the Mac. Between its runs the cloud
carries each team's games to its coach of record (build.carry_current), so a mid-season change never arrived
(Central Michigan, UMass, UTSA in December 2026), and a team no source listed when registry.py last ran had no
coaching season at all (Siena, Nicholls, Lindenwood, Queens, South Carolina Upstate). changes.json holds each
such coach, read by hand from the source it names. apply() puts them in the registry as loaded; carry_current
then gives every game after the change to the new man. registry.py's own rows win once they name him.
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))


def load():
    return json.load(open(os.path.join(HERE, "changes.json")))["rows"]


def apply(reg, rows=None):
    """Adds the rows to reg (coaches, seasons) and returns {(team, season): row} for carry_current."""
    rows = load() if rows is None else rows
    cuts = {}
    for ch in rows:
        key = f"{ch['team']}|{ch['season']}"
        have = reg["seasons"].get(key) or []
        if any(r["coach"] == ch["coach"] for r in have):
            continue                              # the registry already names him: its row stands
        c = reg["coaches"].setdefault(ch["coach"], dict(id=ch["coach"], name=ch["name"], wiki=None, wiki_url=None,
                                                       born=None, birthplace=None, espn=None, teams=[]))
        if ch["team"] not in c["teams"]:
            c["teams"] = sorted(set(c["teams"]) | {ch["team"]})
        new = dict(name=ch["name"], title=None, w=None, l=None, interim=bool(ch.get("interim")), src=list(ch["src"]),
                   confirmed=True, sources=["changes"], coach=ch["coach"], games=None, why=ch["why"])
        if ch.get("before"):
            prev = [r for r in have if r["coach"] == ch["before"]]
            if not prev:
                raise ValueError(f"changes.json {key}: {ch['before']} is not the registry's coach there")
            prev[0]["split"] = new["split"] = True
            reg["seasons"][key] = prev + [new]
        else:
            reg["seasons"][key] = [new]
        cuts[(ch["team"], ch["season"])] = ch
    return cuts
