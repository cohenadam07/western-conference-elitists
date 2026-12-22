"""
rapm_live.py — RAPM for the season in progress, fit again on every cloud refresh.

    ext_engine.RAPM_SOURCE = rapm_live.Live(tables, alarm)          (cloud_refresh.py)

The stints come from the ESPN games the refresh has just parsed, through the same code as the finished seasons
(rapm_stints.record), and the fit is the same code too (rapm.doc_for). The two seasons before come from
seed/rapm-stints/. Nothing here reads the NBA Coaching files.

Before anything is shown:
  1. a game counts only if its stints add up to ESPN's final and have no hole in the play-by-play (rapm.gate);
  2. from 20 games on, 9 in 10 must pass, or the feed has changed and no fit can be trusted;
  3. the second calculation (rapm_check.py) must agree on every player.
If one of these fails, or anything raises, the last published RAPM stays up as it was, ranges and breakdown included,
the file says so ("stale" in savant-current.json) and alarm() turns the job and its Control Room light red. With nothing
published yet, the stat is withheld with its reason (ext_config.RAPM_WHY). The rest of the refresh goes on.

When a season ends its stints and fit are saved from the Mac (OPERATIONS.md, "RAPM: when a season ends"). Until that is
done the next season has no 3-year number: it is never fit on fewer seasons than it says, and the light is red.
"""
import br_keep
import rapm as R
import rapm_check as RC
import rapm_stints as RS

MIN_KEPT, FROM_GAMES = 0.9, 20
PARTS = {"season_fit": ("s", "Season RAPM"), "rapm3": ("y3", "3-year RAPM")}


class Live:
    def __init__(self, tables, alarm, log=print, prior=R.read_stint_seed, stale=None):
        self.tables, self.alarm, self.log, self.prior, self.stale = tables, alarm, log, prior, stale

    def records(self):
        """(every game's stints under NBA ids, [games that could not be read])."""
        out, bad = [], []
        for x in self.tables.parsed:
            g = x["g"]
            try:
                r = RS.remap(RS.record(g, x), self.tables.idmap)
                fin = g.get("final") or {}
                r["check"]["espn_final"] = [fin.get(g["home"]), fin.get(g["away"])]
                out.append(r)
            except Exception as e:  # noqa
                bad.append(f"{g.get('gid')}: {repr(e)[:80]}")
        return out, bad

    def __call__(self, season):
        """rapm.py's document for the season, or None: no games yet, or a check failed (alarm raised)."""
        try:
            return self._fit(season)
        except Exception as e:  # noqa
            self.alarm(f"RAPM: tonight's fit failed ({repr(e)[:160]})")
            return None

    def _fit(self, season):
        recs, bad = self.records()
        total = len(recs) + len(bad)
        kept, rep = R.gate(season, recs, live=True)
        if total:
            self.log(f"  RAPM: {len(kept)} of {total} games pass the play-by-play checks ({rep['final']} off the final score, "
                     f"{rep['gap']} with a hole, {len(bad)} unreadable)")
        if total >= FROM_GAMES and len(kept) < MIN_KEPT * total:
            self.alarm(f"RAPM: only {len(kept)} of {total} games pass the play-by-play checks, so it was not fit tonight")
            return None
        if not kept:
            return None
        have = {season: kept}
        doc, _ = R.doc_for(season, lambda s: have.setdefault(s, None if s == season else self.prior(s)))
        problems = RC.check(doc, {s: g for s, g in have.items() if g})
        if problems:
            self.alarm(f"RAPM: the second calculation refused tonight's fit ({len(problems)} problem(s)): {problems[0]}")
            return None
        if season >= R.FIRST_3YR and "rapm3" not in doc:
            gone = [s for s in R.years(season)[1:] if not have.get(s)]
            self.alarm(f"3-year RAPM needs the stints of {', '.join(gone)}, which are not saved in seed/rapm-stints: "
                       "see OPERATIONS.md, RAPM: when a season ends")
        self.log(f"  RAPM: season {len(doc['season_fit']['players'])} players"
                 + (f", 3-year {len(doc['rapm3']['players'])}" if "rapm3" in doc else "") + ", second calculation agrees")
        return doc

    def finish(self, season, players, doc, keys):
        """After the players have tonight's numbers: whatever the fit did not give keeps its last published copy, and every
        qualified player must have a number. keys: ext_engine.RAPM_KEYS."""
        miss = [p for p in PARTS if not (doc or {}).get(p) and self.tables.parsed and not (p == "rapm3" and season < R.FIRST_3YR)]
        if miss:
            last = br_keep.last_good(season)
            for part in miss:
                n = keep(players, last, keys[part], PARTS[part][0])
                self.log(f"  {PARTS[part][1]}: {n} players keep the last published numbers")
                if n and self.stale is not None:
                    self.stale.append(f"{PARTS[part][1]}: {n} players' numbers from the run of {last['generated']}")
        if doc:
            none = [p["name"] for p in players if p.get("qualified") and not p.get("m", {}).get(keys["season_fit"][0])]
            if none:
                self.alarm(f"RAPM: {len(none)} qualified player(s) have no number: {', '.join(none[:8])}")


def keep(players, last, keys, part):
    """One RAPM number as it was last published, for every player: its total, offense, defense, their ranges and its
    half of the breakdown. All or none: a number left over from tonight's failed fit is dropped first."""
    cells = [k + e for k in keys for e in ("", "_moe")]
    n = 0
    for p in players:
        m = p.setdefault("m", {})
        for k in cells:
            m.pop(k, None)
        if part in (p.get("rp") or {}):
            p["rp"] = {k: v for k, v in p["rp"].items() if k != part}
        got = {k: c for k in cells for c in [br_keep._ext_cells(last["s"], p["id"], k)] if c}
        if len(got) == len(cells):
            m.update(got)
            n += 1
            rp = ((last["panels"].get(str(p["id"])) or {}).get("rp") or {}).get(part)
            if rp:
                p.setdefault("rp", {})[part] = rp
        if "rp" in p and not p["rp"]:
            del p["rp"]
    return n
