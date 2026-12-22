"""
patch_b213_b217.py: one-time repair of the finished seasons' files for two faults (Dec 2026), without rebuilding them.

  fouls    B213  the stats a season's source does not cover (ext_config.tracked: fouls drawn before 2005-06, offensive
                 fouls drawn before then except 1999-00) lose their published zeros in savant-ext/s/<season>.json.
  shares   B217  a traded player's play-type shares become shares of ALL his possessions (playtype_shares.py), and a
                 type he ran for two teams loses the first team's percentile: p["pt"] in savant-data.json, "dpt" in
                 savant-ext/panels/<season>.json. 2015-16 on, only for players with rows for two teams.
  then     the career files, withheld.json and the age pools are remade from the season files, by their own builders.

    git fetch --depth 1 origin ext-seed && mkdir -p /tmp/ext-seed && git archive FETCH_HEAD | tar -x -C /tmp/ext-seed
    cd pipeline/basketball && python3 patch_b213_b217.py --public ../../public --seed /tmp/ext-seed [--dry]

--seed is the ext-seed branch: the NBA tables the Mac pulled. Nothing else is touched: a traded player's possessions
and points per possession must come out as published (within rounding), or his cell is left alone and listed. Without
--seed only the fouls are patched. Safe to run twice.
"""
import argparse
import json
import os
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_ext as BE  # noqa: E402
import ext_config as XC  # noqa: E402
import ext_fetch as F  # noqa: E402
import ext_files as XFL  # noqa: E402
import extras_engine as XE  # noqa: E402
import playtype_shares as PS  # noqa: E402
import safe_io  # noqa: E402
import savant_config as C  # noqa: E402
import savant_engine as E  # noqa: E402

FIRST_SYN = "2015-16"


def blank_untracked(doc):
    """Drop every value of a stat the season does not track. -> {key: players}."""
    gone, idx = {}, [(i, k) for i, k in enumerate(doc["keys"]) if not XC.tracked(k, doc["season"])]
    for i, k in idx:
        for wins in doc["players"].values():
            for row in wins.values():
                if row[i] is not None:
                    row[i] = None
                    gone[k] = gone.get(k, 0) + 1
    for pid in [p for p, wins in doc["players"].items() if not any(c for row in wins.values() for c in row)]:
        del doc["players"][pid]
    return gone


def synergy_rows(season):
    """({player: rows}, {player: rows}, types found) for the offense and defense tables, as the engines read them."""
    from nba_api.stats.endpoints import synergyplaytypes as S
    import synergy_ids
    off, dfn, n = defaultdict(list), defaultdict(list), 0
    for t in XE.PLAY_TYPES:
        try:
            df = E.call(S.SynergyPlayTypes, dict(season=season, season_type_all_star=C.SEASON_TYPE, play_type_nullable=t,
                                                 player_or_team_abbreviation="P", per_mode_simple="Totals",
                                                 type_grouping_nullable="offensive"))
        except LookupError:
            continue
        n += len(df) > 0
        for _, r in synergy_ids.fix(df, season).iterrows():
            off[int(r["PLAYER_ID"])].append(tuple(r.get(c) for c in ("TEAM_ID",)) + (t,) + tuple(r.get(c) for c in ("POSS", "POSS_PCT", "PPP", "PERCENTILE")))
    for t in F.SYN_DEF:
        for _, r in F.synergy(t, "defensive", season).iterrows():
            dfn[int(r["PLAYER_ID"])].append((r.get("TEAM_ID"), t, r.get("POSS"), r.get("POSS_PCT"), r.get("PPP"), r.get("PERCENTILE")))
    return off, dfn, n


def fix_shares(old, rows, n_types=None):
    """A traded player's published block and his rows -> (new block, [why a type was left alone]). None: not traded."""
    if not old or len({r[0] for r in rows if PS._n(r[2]) > 0}) < 2:
        return None, []
    new, out, left = PS.player_shares(rows, n_types), {}, []
    for t, was in old.items():
        now = new.get(t)
        if now is None or now[3] != was[3] or abs((now[1] or 0) - (was[1] or 0)) > 0.002:
            left.append(f"{t}: published {was[1:]}, tables say {now and now[1:]}")
            out[t] = was
        else:
            out[t] = [now[0], was[1], now[2], was[3]]
    return out, left


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--public", required=True)
    ap.add_argument("--seed", help="ext-seed checkout; without it only the fouls are patched")
    ap.add_argument("--dry", action="store_true", help="say what would change, write nothing")
    a = ap.parse_args(argv)
    public = os.path.abspath(a.public)
    apath = os.path.join(public, "savant-data.json")
    archive = json.load(open(apath))
    live = ((BE._load_json(os.path.join(public, "savant-current.json")) or {}).get("seasons") or [None])[0]
    wrote = 0
    for season in sorted(s for s in archive["seasons"] if s != live):
        p = XFL.season_path(public, season)
        doc = BE._load_json(p)
        gone = blank_untracked(doc) if doc else {}
        if gone:
            print(f"  {season}: blanked {', '.join(f'{k} ({n} players)' for k, n in sorted(gone.items()))}")
            wrote += 1
            if not a.dry:
                XFL.write(p, doc)
    if a.seed:
        BE.install_seed(os.path.join(a.seed, "tables"))
        changed = False
        for season in sorted(s for s in archive["seasons"] if s >= FIRST_SYN and s != live):
            off, dfn, n = synergy_rows(season)
            ppath = XFL.panels_path(public, season)
            pdoc = BE._load_json(ppath) or {"players": {}}
            done, left, touched = [0, 0], [], False
            for p in archive["data"][season]["players"]:
                new, why = fix_shares(p.get("pt"), off.get(p["id"], []), n if n == len(XE.PLAY_TYPES) else None)
                left += [f"{p['name']} offense {w}" for w in why]
                if new and new != p["pt"]:
                    p["pt"], changed = new, True
                    done[0] += 1
                pan = pdoc["players"].get(str(p["id"])) or {}
                new, why = fix_shares(pan.get("dpt"), dfn.get(p["id"], []))
                left += [f"{p['name']} defense {w}" for w in why]
                if new and new != pan["dpt"]:
                    pan["dpt"], touched = new, True
                    done[1] += 1
            over = PS.check_players([(p["name"], p.get("pt")) for p in archive["data"][season]["players"]], "offense")
            print(f"  {season}: {done[0]} traded players' offense and {done[1]} players' defense shares; left alone: "
                  f"{len(left)} {left[:3] if left else ''}; still wrong: {len(over)} {over[:3] if over else ''}")
            if touched and not a.dry:
                XFL.write(ppath, pdoc)
        if changed and not a.dry:
            safe_io.write_text(apath, json.dumps(archive, separators=(",", ":")))
    if wrote and not a.dry:
        n = BE.build_players(public, archive["data"], live)
        XFL.write_withheld(public, live)
        import age_pools
        age_pools.build(public)
        print(f"  career files remade: {n}")
    print("dry run, nothing written" if a.dry else "done")


if __name__ == "__main__":
    main()
