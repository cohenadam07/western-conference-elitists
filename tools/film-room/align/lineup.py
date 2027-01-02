"""One command: a game video in, a clip for every play out.

    python3 tools/film-room/align/lineup.py VIDEO [PBP.json] [--save readings.json] > clips.json

1. Scoreboard on screen or on the gym wall: read it, prove it is this game, place every play (`read.py`, `fit.py`).
2. No play-by-play: baskets and whistles straight off the scoreboard.
3. No scoreboard, but a play-by-play: the camera's movement and the whistles (`noscore.py`). Far weaker, so most clips come out unsure.
4. Neither: it says so and places nothing.

Only for film we may process: a team's own, with permission, or openly licensed. Never a YouTube video. A team's film, log and clips
stay out of this repo, which is public.
"""
import argparse
import json
import sys

import fit
import read


def lineup(video, pbp=None, save=None, log=lambda *a: None):
    seen = read.read(video, log)
    if save:
        json.dump(seen, open(save, "w"))
    out = fit.fit(seen, pbp) if pbp else fit.tag(seen)
    out["from"] = {"overlay": "score bug", "board": "gym scoreboard"}.get(seen["kind"])
    if not seen["kind"] and pbp:
        import noscore
        out = noscore.align(video, pbp) | {"from": "camera and whistles"}
    return out


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("video")
    a.add_argument("pbp", nargs="?")
    a.add_argument("--save")
    a = a.parse_args()
    got = lineup(a.video, json.load(open(a.pbp)) if a.pbp else None, a.save, lambda *x: print(*x, file=sys.stderr))
    n = sum(p.get("video_time") is not None for p in got["plays"])
    print(f"{'OK' if got['ok'] else 'REFUSED'} {got['why']} {n} placed, {sum(p['sure'] for p in got['plays'])} sure", file=sys.stderr)
    json.dump(got, sys.stdout, indent=0)
