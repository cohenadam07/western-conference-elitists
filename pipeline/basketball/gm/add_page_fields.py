"""
add_page_fields.py — a one-off: adds the season ranks and the pick ledger to cards already built, without the full
build_page.py run. It calls build_page's own functions; the July 1 books come from the portfolios on the cards, which are
the same numbers. A full build writes the same fields, so this is not part of the update chain.

    python3 add_page_fields.py            # after build_page.py, with the same out/ and GM_ASOF
"""
import gzip, json, os
import build_page as B
import season_ranks

GR, gm5 = B.GR, B.gm5


def main():
    d = os.path.join(B.PUB, 'g')
    files = sorted(f for f in os.listdir(d) if f.endswith('.json.gz'))
    cards = {f: json.load(gzip.open(os.path.join(d, f))) for f in files}
    ours = {B.TCODE.canon(t): t for t in gm5.TEAMS_NOW}              # the page's codes back to the ledger's
    books = {(ours[s['team']], p['date']): p['value'] for g in cards.values() for s in g['spells'] for p in s['portfolio']}
    rows = B.season_ranking(B.season_floor(), books)
    H = gm5.holdings([(GR.TODAY, t) for t in gm5.TEAMS_NOW])
    picks = B.pick_ledger({t: H[(GR.TODAY, t)] for t in gm5.TEAMS_NOW})
    SP = {(r['person_id'], r['team'], B.shown_start(r)): r for r in B.SP}
    for f, g in cards.items():
        for s in g['spells']:
            r = SP[(g['id'], ours[s['team']], s['start'])]
            if s['active']:
                s['pick_ledger'] = picks[r['team']]
            s['season_ranks'] = season_ranks.card(rows, r['team'], B.spell_seasons(r))
        B.dump(g, os.path.join(d, f[:-3]))
    print('cards', len(files), '| team-seasons ranked', len(rows), '| ledger rows', sum(len(v['rows']) for v in picks.values()))


if __name__ == '__main__':
    main()
