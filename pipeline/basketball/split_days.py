"""
split_days.py: the shot splits come from two places, and can stop on different days (B588, Dec 2026).

NBA.com answers the four shot splits (dribbles, touch time, shot clock, closest defender) from one table, but it
blocks cloud servers. Adam's Mac uploads all four; the public mirror carries closest defender only. When the Mac is
off the first three stay where its last upload left them while closest defender moves on every day. Found Dec 29:
the Mac's copy stopped at Dec 25, so
  - John Ukomadu, whose first shots of the season came Dec 26, had closest defender and nothing else, and the
    blank-window check read that as a split lost on the way (it would have been a new man most days);
  - "defn", the count of shots with no defender distance, was his newer defender shots taken from his older dribble
    shots: 249 men had more of the first than of the second, and 146 others carried a note with a wrong number;
  - nothing on the card said the splits end on different days.

What tells the two cases apart is the box score. shots_through() writes every man's field goal attempts through the
last day the Mac's upload covers, public/savant-ext/shots-through.json:
    {"schema", "season", "through", "shots": {player id: FGA}}
blank_windows.panels() then holds the three older splits to it: a man with FEW or more shots by that day must be in
them, and each must hold SHARE of the league's shots through that day and no more than all of them.

    python3 pipeline/basketball/split_days.py <player_games.json.gz>
rebuilds the file from the Data Room's player_games table of the season in progress, for the day in savant-current.json.
"""
import gzip
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCHEMA = 1
OLDER = ("drib", "touch", "clock")      # the splits no public mirror carries


def path(public):
    return os.path.join(public, "savant-ext", "shots-through.json")


def total(bands):
    return sum(x[2] or 0 for x in bands.values())


def newer_defender(splits):
    """Do the closest-defender bands hold games the dribble split does not? True when any man has more shots with a
    defender distance than shots at all. None does in the 13 finished seasons, whose splits all cover one day."""
    return any(total(s["def"]) > total(s["drib"]) for s in splits if s and s.get("def") and s.get("drib"))


def behind(doc):
    """The last day the Mac's upload covers, when the season's games have moved past it, else None."""
    day, now = ((doc or {}).get("tracking") or {}).get("through"), (doc or {}).get("through")
    return day if day and now and day < now else None


def shots_through(season, through, rows):
    """rows: (player id, "YYYY-MM-DD", FGA), one per player per game."""
    out = {}
    for pid, day, fga in rows:
        if str(day)[:10] <= through and fga:
            out[str(int(pid))] = out.get(str(int(pid)), 0) + int(fga)
    return {"schema": SCHEMA, "season": season, "through": through, "shots": dict(sorted(out.items(), key=lambda x: int(x[0])))}


def box_for(savant_doc, season, shots_doc):
    """The box-score shots to hold the older splits to: only while they are behind, and only for the very day they
    stop. None means the four splits are held to each other, as in every finished season."""
    day = behind(savant_doc)
    d = shots_doc or {}
    return d["shots"] if day and d.get("season") == season and d.get("through") == day else None


def main(table):
    import ext_files as XFL
    public = os.path.join(HERE, "..", "..", "public")
    doc = json.load(open(os.path.join(public, "savant-current.json")))
    d = json.load(gzip.open(table))
    day, i = behind(doc), {c: n for n, c in enumerate(d["columns"])}
    if not day or d["season"] != doc["seasons"][0] or d["through"] < day:
        sys.exit(f"nothing to write: the upload covers {day or 'every game'}, the table is {d['season']} through {d['through']}")
    XFL.write(path(public), shots_through(d["season"], day, ((r[i["player_id"]], r[i["date"]], r[i["fga"]]) for r in d["rows"])))
    print(f"wrote {path(public)}: shots through {day}")


if __name__ == "__main__":
    main(sys.argv[1])
