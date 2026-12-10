"""
copies.py — which copy of an ESPN game we hold, and whether it is ESPN's latest (Dec 2026).

ESPN revises a final for days, sometimes weeks, after it ends: a rebound moved from one man to another, a
box filled in that was empty at the buzzer, a play-by-play attached a week late. The Mac and the cloud each
keep their own copy of every summary, fetched at different times, and until Dec 2026 neither asked again
once it held a final (the cloud re-pulled the last three days). On Dec 3 2026, 37 of 1,780 games of 2026-27
differed between the two, and the live site alternated between them
(pipeline/college/audit/espn-copies-2026-27.md).

A copy's fingerprint is a hash of exactly what normalize.py reads from a summary (the competitors and the
game's status, the box score, every play, the venue, attendance and officials, the betting line), so a news
blurb, an odds feed or a win-probability chart changing does not count as a different game. Each part also
gets its own hash, so a difference can be named.

Next to each season's raw/ folder, raw-meta.json records every copy kept: {gid: {"fp", "sections", "holds",
"fetched", "first", "changed", "mtime"}}. espn_cbb.pull_summaries writes it; the re-fetch rule
(espn_cbb.due) reads "fetched" and "holds" from it.

    python3 copies.py fp SEASON [GID...]          this machine's fingerprints
    python3 copies.py manifest SEASON OUT.json    every final's fingerprint, for the other machine
"""
import datetime as dt
import gzip
import hashlib
import json
import os

FINAL = "STATUS_FINAL"


def _h(x):
    return hashlib.sha256(json.dumps(x, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf8")).hexdigest()[:16]


def loads(raw):
    """ESPN's college JSON carries raw control characters (espn_cbb.loads)."""
    return json.loads(raw.decode("utf8", "replace"), strict=False)


def read(path):
    with gzip.open(path, "rb") as fh:
        return loads(fh.read())


def view(s):
    """The parts of a summary the pipeline reads (normalize.normalize, line_of, fill_missing), by part."""
    comp = ((s.get("header") or {}).get("competitions") or [{}])[0]
    st = (comp.get("status") or {}).get("type") or {}
    team = lambda c: c.get("team") or {}  # noqa: E731
    header = {
        "status": {k: st.get(k) for k in ("name", "completed")},
        "period": (comp.get("status") or {}).get("period"),
        "neutral": comp.get("neutralSite"), "conf": comp.get("conferenceCompetition"),
        "pbp_src": comp.get("playByPlaySource"), "box_src": comp.get("boxscoreSource"),
        "competitors": sorted(([team(c).get("id"), c.get("homeAway"), c.get("score"), team(c).get("abbreviation"), team(c).get("displayName"),
                                team(c).get("location"), team(c).get("color"), team(c).get("alternateColor")] for c in comp.get("competitors") or []), key=str),
    }
    box = []
    for tb in (s.get("boxscore") or {}).get("players") or []:
        for st_ in tb.get("statistics") or []:
            box.append([(tb.get("team") or {}).get("id"), st_.get("keys"), st_.get("totals"),
                        [[(a.get("athlete") or {}).get("id"), (a.get("athlete") or {}).get("displayName"),
                          ((a.get("athlete") or {}).get("position") or {}).get("abbreviation"), (a.get("athlete") or {}).get("jersey"),
                          bool(a.get("starter")), bool(a.get("didNotPlay")), a.get("stats")] for a in st_.get("athletes") or []]])
    teams = [[(t.get("team") or {}).get("id"), [[x.get("name"), x.get("displayValue")] for x in t.get("statistics") or []]]
             for t in (s.get("boxscore") or {}).get("teams") or []]
    plays = [[p.get("id"), p.get("sequenceNumber"), (p.get("type") or {}).get("id"), (p.get("type") or {}).get("text"), p.get("text"),
              (p.get("period") or {}).get("number"), (p.get("clock") or {}).get("displayValue"), (p.get("team") or {}).get("id"),
              p.get("homeScore"), p.get("awayScore"), bool(p.get("scoringPlay")), bool(p.get("shootingPlay")), p.get("scoreValue"),
              p.get("pointsAttempted"), (p.get("coordinate") or {}).get("x"), (p.get("coordinate") or {}).get("y"),
              [(x.get("athlete") or {}).get("id") for x in p.get("participants") or []]] for p in s.get("plays") or []]
    gi = s.get("gameInfo") or {}
    info = [(gi.get("venue") or {}).get("id"), (gi.get("venue") or {}).get("fullName"), gi.get("attendance"),
            [o.get("displayName") for o in gi.get("officials") or []]]
    line = None
    for pc in s.get("pickcenter") or []:
        if pc.get("spread") is not None:
            line = [pc.get("spread"), pc.get("overUnder"), (pc.get("homeTeamOdds") or {}).get("favorite"),
                    (pc.get("awayTeamOdds") or {}).get("favorite"), (pc.get("provider") or {}).get("name")]
            break
    return {"header": header, "box": box, "box_teams": teams, "plays": plays, "info": info, "line": line}


def fingerprint(s):
    """(fp, {part: hash}) of a parsed summary."""
    sec = {k: _h(x) for k, x in view(s).items()}
    return _h(sec), sec


def holds(s):
    """What a copy holds, for never replacing a copy with one that holds less and for spotting one that
    ESPN has not finished (provisional)."""
    comp = ((s.get("header") or {}).get("competitions") or [{}])[0]
    st = (comp.get("status") or {}).get("type") or {}
    lines = mins = 0
    for tb in (s.get("boxscore") or {}).get("players") or []:
        st_ = (tb.get("statistics") or [{}])[0]
        keys = st_.get("keys") or []
        for a in st_.get("athletes") or []:
            if a.get("stats"):
                lines += 1
                v = dict(zip(keys, a.get("stats")))
                mins += v.get("minutes") not in (None, "", "--", "0")
    plays = s.get("plays") or []
    return {"final": st.get("name") == FINAL, "box_lines": lines, "minutes": mins, "plays": len(plays),
            "subs": sum(1 for p in plays if (p.get("type") or {}).get("id") == "584"),
            "box_src": comp.get("boxscoreSource"), "pbp_src": comp.get("playByPlaySource")}


def provisional(h):
    """A final ESPN may not have finished: no box, a box without minutes or not "full", or no play-by-play.
    On Dec 3 2026 four of the 37 differing games had been caught like this."""
    return (not h.get("box_lines") or not h.get("minutes") or not h.get("plays")
            or (h.get("box_src") not in (None, "full")) or h.get("pbp_src") == "none")


def less(new, old):
    """Why a new copy holds less than the old one (None if it does not): it stopped being final, or lost a
    whole part of the game (the box, its minutes, the play-by-play or its substitutions; under half counts
    as lost). That is what a fetch made too early or cut short looks like. A revision is taken even when it
    removes a line: on Dec 3 2026 three of ESPN's corrections turned a man credited with a minute into a DNP."""
    if old.get("final") and not new.get("final"):
        return "no longer final"
    for k, what in (("box_lines", "box lines"), ("minutes", "box minutes"), ("plays", "plays")):
        if old.get(k) and new.get(k, 0) < 0.5 * old[k]:
            return f"{what} {old[k]} -> {new.get(k, 0)}"
    if old.get("subs") and not new.get("subs"):
        return "substitutions gone"
    return None


# --- raw-meta.json -------------------------------------------------------------------------------------

def now_iso():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def meta_path(season_dir):
    return os.path.join(season_dir, "raw-meta.json")


def load_meta(season_dir):
    try:
        return json.load(open(meta_path(season_dir)))
    except (OSError, ValueError):
        return {}


def save_meta(season_dir, meta):
    p = meta_path(season_dir)
    tmp = p + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(meta, fh, separators=(",", ":"), sort_keys=True)
    os.replace(tmp, p)


def record(meta, gid, s, path, fetched=None):
    """Note the copy kept at `path` (just fetched, or found on disk: then `fetched` is its file time)."""
    fp, sec = fingerprint(s)
    fetched = fetched or now_iso()
    old = meta.get(gid) or {}
    meta[gid] = {"fp": fp, "sections": sec, "holds": holds(s), "fetched": fetched, "first": old.get("first") or fetched,
                 "changed": fetched if old.get("fp") not in (None, fp) else old.get("changed"), "mtime": int(os.path.getmtime(path))}
    for k in ("kept", "wanted"):
        if k in old:
            meta[gid][k] = old[k]
    return meta[gid]


def file_time(path):
    return dt.datetime.fromtimestamp(os.path.getmtime(path), dt.timezone.utc).isoformat(timespec="seconds")


def known(meta, gid, path):
    """meta's entry for the copy at `path`, recorded from the file when meta lacks it or the file changed
    under it (a copy written before raw-meta.json existed, or by hand)."""
    m = meta.get(gid)
    if not m or m.get("mtime") != int(os.path.getmtime(path)):
        m = record(meta, gid, read(path), path, fetched=file_time(path))
    return m


if __name__ == "__main__":
    import sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import espn_cbb as E
    cmd, season = sys.argv[1], sys.argv[2]
    if cmd == "fp":
        gids = sys.argv[3:] or [e["id"] for e in E.finals(json.load(open(os.path.join(E.ROOT, season, "days.json"))))]
        for g in gids:
            p = E.raw_path(season, g)
            if os.path.exists(p):
                fp, sec = fingerprint(read(p))
                print(g, fp, json.dumps(sec))
    elif cmd == "manifest":
        m = E.manifest(season)
        E.write_manifest(sys.argv[3], season, m)
        print(len(m), "fingerprints")
