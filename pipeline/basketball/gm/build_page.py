"""
build_page.py — Module 7: the files NBA GM Savant's page, connector and Data Room read, under public/gms/.

  index.json            every GM (one row per person, his spells), the headline boards (all-time, active), a board for
                        each skill, the executive tree, the repeatability verdicts, the page notes, model versions
  g/<person>.json       one GM: each spell's card (GM Value Added at 0/5/10/20%, the player-value line, produced,
                        inherited, left, luck, shared credit, the scouting report), the portfolio over time with his
                        big moves marked, inherited vs left behind, the trees of his biggest moves, every decision
                        with both grades, and for active GMs how much of today's roster he built and the picks he holds
  data/<table>/<season>.json + data/dictionary.json   the Data Room: gm_tenures, assets, asset_events, gm_decisions,
                        gm_seasons ("all" for the two without a season)

Percentiles: the headline only, against every ranked spell (anyone in charge for a game or a move, 1979-80 on) and against
active GMs. Skills get no percentile: none repeats (repeat6.py), and re-signing waits for salaries.

    python3 build_page.py      # after grade.py, gm5.py, gm5_detail.py, repeat6.py
"""
import bisect, collections, datetime as dt, gzip, hashlib, json, math, os, re
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'out')
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
PUB = os.path.join(ROOT, 'public', 'gms')
import apron_cost  # noqa: E402  (what the tools a second-apron team loses were worth)
import gm5  # noqa: E402
import gm5_detail  # noqa: E402  (each season's trade deadline)
import class_outlook  # noqa: E402  (how draft classes have played, and what is known of the next)
import context  # noqa: E402  (his market, the team's worth, and whether stars had been signing there)
import habits  # noqa: E402  (what he does more of, and how today's roster arrived)
import ledger_trees as LT  # noqa: E402
import vacancy  # noqa: E402  (a team between GMs)
import page_extras as PX  # noqa: E402  (what the page shows beside the grades: rosters by year, honours, pieces, the books)
import pickledger  # noqa: E402  (every pick a team holds, owes or lost, the next seven drafts)
import season_ranks  # noqa: E402  (each season's value created, ranked among the teams)
import salary_slots as SAL  # noqa: E402  (null until 1.1.0: SALARY_SLOTS.md)
import sys  # noqa: E402
sys.path.insert(0, os.path.dirname(HERE))
import titlecurve as TC  # noqa: E402
import whatif  # noqa: E402  (the score with some of his moves out, or only some of them)
import tradeweb  # noqa: E402  (every trade since 1979, joined by the pieces that moved)
import team_codes as TCODE  # noqa: E402  (B41: every table and page file in the NBA's codes, BKN CHA PHX)
from tenures import shift  # noqa: E402

GR = gm5.GR
LT.A.update({a: x for a, x in GR.A.items() if x.get('own')})      # own picks no move has named: in gm5's assets, not in the ledger's file


PLACES = {'POOL', 'DRAFT', 'OPENING', 'RETIRED'}       # asset_events holders that are not teams
CODE_KEYS = ('team', 'original_owner', 'from', 'to')
# keys whose strings are not display text: verbatim source lines, the code notes themselves, and a table's positional
# rows (table_file rewrites those column by column, keeping its id and source columns)
KEEP_TEXT = {'source_text', 'text', 'says', 'source', 'sources', 'url', 'team_codes', 'team_aliases'}
KEEP_COLS = {'decision_id', 'tenure_id', 'person_id', 'asset_id', 'asset', 'id', 'source', 'sources', 'text'}


def nba_codes(obj, where):
    """B41 (Dec 2026): team codes go out in the NBA's thirty (team_codes.CANON), whatever the sources wrote, so a join
    with the coaching, salary and payroll tables keeps Brooklyn, Charlotte and Phoenix. The gate: a code outside the
    thirty stops the build. Returns a copy: the build's own records keep the sources' codes, which its joins use."""
    if isinstance(obj, dict):
        out = {}
        table = 'columns' in obj and 'rows' in obj            # a Data Room table: table_file did its rows column by column
        for k, v in obj.items():
            if table and k in ('rows', 'columns'):
                out[k] = v
            elif k in CODE_KEYS and isinstance(v, str) and re.fullmatch(r'[A-Z]{2,4}', v):
                v = TCODE.canon(v)
                if v not in TCODE.CANON and v not in PLACES:
                    raise SystemExit(f'team code gate: {k}={obj[k]!r} in {where} is not one of the thirty')
                out[k] = v
            elif k in KEEP_TEXT:
                out[k] = v
            else:
                out[k] = nba_codes(v, where)
        return out
    if isinstance(obj, (list, tuple)):
        return [nba_codes(v, where) for v in obj]
    return TCODE.text(obj)                            # display text: Basketball-Reference's BRK/CHO/PHO -> BKN/CHA/PHX


def dump(obj, path):
    """Every file is served gzipped (vercel.json: /gms/*.json -> *.json.gz with Content-Encoding), like /cbcs/."""
    obj = nba_codes(obj, os.path.basename(path))
    raw = json.dumps(obj, separators=(',', ':'), default=str, ensure_ascii=False, allow_nan=False).encode('utf8')   # NaN is not JSON: a browser would refuse the file
    with open(path + '.gz', 'wb') as f:
        f.write(gzip.compress(raw, 9, mtime=0))
VERSION = '2.0.1'
# the page's changelog (How it works); the site's What's New entry is src/data/updates.json
CHANGELOG = [
    ('1.0.0', '2026-11-24', 'Launch: every NBA GM since 1979-80 on points (GM Value Added) and titles (expected titles added), blended with a slider; every decision graded at the time and as it turned out, with luck and shared credit kept apart; asset trees, the executive tree, the Data Room tables and five connector tools; nightly updates.'),
    ('1.0.1', '2026-11-25', 'Display: wide tables scroll sideways with the GM\'s name pinned and open on their numbers (his teams and years follow them), so no column is cut off on a laptop or a phone; titles won are whole numbers, and a title shared within a season shows to one decimal with a marker that explains shared credit; expected titles to two decimals everywhere on the boards and cards. '
     'Data: moves the source listed twice are counted once. The 2011 Perkins trade (Boston and Oklahoma City) and the 2025 Huff trade (Memphis and Indiana) each appeared twice in the decision log; the 2024 Grimes trade (Dallas and Detroit) counted Miami\'s 2028 second-round pick twice; and eight waivers listed twice put the player back on the books to be waived again (only one grade changes: Rusty LaRue\'s 1999 waiver by Chicago). 32,495 decisions become 32,491. '
     'What changes: Troy Weaver\'s GM Value Added, 1,820.2 to 1,815.1 (-5.1); the Grimes trade at the time, Detroit -9.8 to -46.3 and Dallas +9.8 to +46.3, and as it turned out Detroit -84.0 to -120.1; the Perkins trade as it turned out, Boston +150.7 to +159.8 and Oklahoma City -150.7 to -159.8; LaRue\'s waiver, 1.4 to 3.0; blended values by 0.2 or less (the default blend rate moved 0.1); no top-20 rank. The old ids of the removed and renumbered decisions lead to the new ones. '
     'A daily refresh and a full rebuild now give identical numbers, and a nightly refresh with nothing new writes nothing.'),
    ('1.0.2', '2026-11-26', 'Player matching: a player\'s NBA id is now told by his seasons, not by his name alone. A son the source spells without his suffix had taken his father\'s id (Ron Harper Jr.); '
     'players whose name NBA.com spells differently or shares with another player counted no value at all (Jimmy Butler, J.R. Smith, Mike Dunleavy, Flip Murray, Ike Austin, this season\'s rookies), and where no name fits, a player is matched by season, team and minutes; '
     'careers NBA Savant splits at 1996-97 are one career here (Patrick Ewing, Glen Rice), in value and in the history a projection reads. About 140 players\' ids changed. '
     'Frozen at-the-time grades were re-graded once to fix player matching, with old grades kept beside the new ones: 5,742 points grades changed, 1,078 of them about a re-matched player. '
     'The other 4,664, almost all by under 6 points, changed because the undrafted-rookie baseline (what an undrafted player with no NBA season is projected to produce) was inflated by the split careers: '
     'each one\'s seasons from 1996-97 on had counted as a second, undrafted rookie (Jimmie Hunter\'s 2006 re-signing at the time, 49.5 to 42.0); the pick curves also gain the value they had missed. '
     'All 23,290 at-the-time titles grades were re-graded with them (all but 145 by under 0.01). Every at-the-time grade is frozen again from here. '
     'Same-day signings: when two teams take a player on one day (Greg Foster, Billy Thomas, Malcolm Thomas), the first lets him go when the second takes him. Every team-season from 1980-81 now balances within half a point: the six known gaps are closed. '
     'What changes: Jimmy Butler\'s trades flip: as they turned out, Chicago\'s 2017 trade to Minnesota +1,179 to -896, Minnesota\'s 2018 trade to Philadelphia +733 to -1,318, and Miami\'s side of the 2019 sign-and-trade -520 to +1,450; '
     '24 trade sides flip sign as they turned out and 32 at the time. Brad Stevens (Celtics) -640 GM Value Added and out of the points top 20 (Robert Williams III had been valued as a 27th pick); '
     'Leon Rose (Knicks) +906 (Kevin Knox had been valued as a 9th pick); Eddie Donovan (Knicks 1979-82) -940 (Micheal Ray Richardson\'s seasons now count); Kiki Vandeweghe (Nuggets) +624 and into the top 20. '
     'Sam Presti and Gregg Popovich still lead both boards. '
     'Display: the board\'s top 15 and bottom 15 are stacked, one above the other at the board\'s full width, at every screen width.'),
    ('1.1.0', '2026-11-29', 'Salaries from the Contract tab: value per dollar, cap hits, dead money, tax and apron status, years of control, and a cap outlook for every active GM. Inherited and left behind count each later season by the chance the team still controls the player (expected control), both sides of a handover are valued on one day (an undated one half at its first day and half at its last, like its decisions), and the Inherited and Left behind lists are dated that day: until now they carried his first and last days, which could be years from the day the value was taken (Gregg Popovich: the list was 2019, the value 2002). Players whose careers were split at 1996-97 (Patrick Ewing, Glen Rice, Larry Johnson, Steve Smith and others) now carry their ages, games and draft slots through: Holding, missed games and a few GM Value Added figures change; no decision grade does.'),
    ('1.2.0', '2026-12-22', 'Picks: a team\'s own first- and second-round picks in the next seven drafts now count in what a GM inherited, left behind and owns. Until now a pick counted only once it had been traded, so sending your own picks away cost nothing there and collecting other teams\' looked like a gain. Own picks are valued at what they were expected to bring on the day of the handover, in points and in titles: where the team finishes next, and whom it takes, are the next GM\'s doing. '
     'Picks that never conveyed leave their holder\'s books on draft day (some from as far back as 1989 still counted as owned), and so do the five firsts the league took from the Clippers on September 2, 2026 and the two it took from the Bucks (2031 and 2032) on December 19. Nine trades from 2023 on had a right to swap picks booked as the whole pick; it is now a swap right, which carries no value yet. The June 2024 Brooklyn and Houston trade now ends with Dallas\'s and Phoenix\'s 2029 firsts in Houston. '
     'Draft grades: as it turned out, every pick is graded against what its slot usually produces. Drafts with a consensus board used to be graded against one man, the best still available, so one late star could sink a good pick (Serge Ibaka at No. 24 in 2008, -545 to +557; Anthony Bennett first in 2013, +0.5 to -955). Beside it, a new number: the pick against the average of the next five he could have taken. Grades at the time are unchanged, except both sides of the ten trades above. '
     'What changes: GM Value Added moves by about 380 points on average. Gregg Popovich edges past Sam Presti at the top of both boards (blended, 14,910 to 14,682; it was 15,425 to 16,506). The biggest falls in GM Value Added are for GMs who sent away their own picks: James Jones (Suns) -1,606 and Billy King (Nets) -1,535, then Pat Riley (Heat) -1,155 and Leon Rose (Knicks) -1,139. The biggest rises: Kiki Vandeweghe (Nets) +1,071 and John Nash (Trail Blazers) +1,062.'),
    ('2.0.0', '2026-12-22', 'A new page. The front page is the board of front offices in charge now, with every team a tap away; the full rankings, the points-to-titles slider and the skill boards are under Leaders. A front office\'s page opens on an overview, with Draft, Trades, Roster and cap, Style and Every decision as tabs, each with its own address. '
     'New on it: the team\'s title chance each season beside what the players and picks were worth, with the six biggest moves marked; every draft pick and every trade as a dot, at the time against how it turned out; each skill set against every other GM job; and every GM\'s trades on one chart in Leaders. '
     'Any two front offices can be set side by side, row by row, at an address of their own. Each season in charge has a rank: the value it added among every team that year, on the floor and on the books. And every first and second a team owns or owes in the next seven drafts is listed with what it should bring, whose it is, its terms and how it moved. '
     'Two new descriptions, neither a grade: how today\'s roster was put together (drafted, traded for, signed, picks to come), and how often each GM trades, moves first-round picks, signs, keeps and lets go, against the league in the same seasons. We tested whether those habits follow a GM to the next job. They do not, so read them as what happened there. '
     'Every front office is ranked from its first day, on what it has done so far. '
     'Every past move is graded again, both ways. A trade or a signing now counts a player only until he leaves (as a free agent, on waivers, or in a sign-and-trade); until now a star who walked after one season kept counting for ten, wherever he played. A re-signing shows the value kept, and draft grades do not change. The projections behind the grades at the time now know how much a player had missed, and in-season ones measure him against that season\'s league. '
     'Tested on what happened next, since 1985: trade grades on the day miss by 269 points where they missed by 295, signings by 86 (101), and signings are no longer graded at more than twice what they bring (average on the day 45, now 27; brought 19). The earlier grades are kept on file. '
     'What changes: about 450 of 4,225 trade sides flip sign as they turned out and about 280 at the time, most of them small. Toronto\'s 2018 trade for Kawhi Leonard, +1,096 to -584 (one season of him against three of DeMar DeRozan), with the title it won shown beside it; Minnesota\'s 2018 trade of Jimmy Butler, -1,318 to +527; Miami\'s LeBron James sign-and-trade, +3,478 to +2,103; the Lakers\' trade for Anthony Davis, -1,661 to -779; the Clippers\' trade for Chris Paul, +2,826 to +3,346, now the best on file. '
     'Popovich and Presti still lead both boards. '
     'What each trade meant after pay: beside its grade, what a trade brought beyond what its salaries would have bought. Luxury tax has a line of its own, from the league\'s published bills since 2005-06, with what each trade or signing added. First-round picks from 2014 are priced by who was in that class, a small edge that we show as one. A right to swap picks has a value for the first time. The going rate for a contract is corrected: maximum salaries from 2005-06 to 2016-17 were set 3 to 12 percent too high, so 26 maximum deals had counted as ordinary ones, and Jimmy Butler was among the players whose salaries were not linked to them. '
     'Corrected: about 300 trades had been read as sign-and-trades, among them Leonard\'s to Toronto; trades that were called off or listed twice are out; the Clippers\' December 2026 trade for Aaron Gordon and the picks in Brooklyn\'s Michael Porter Jr. trade are in; and three future firsts were on the wrong team\'s books or misread. '
     'League penalties have their own grade, the picks taken away and cap room with no player for it, beside what the player gave the team: the Clippers\' ruling over Kawhi Leonard (September 2026) and the Bucks\' over Gary Trent Jr. (December 2026). Milwaukee\'s own 2031 and 2032 firsts are off its books, and Trent\'s contract ends this season. '
     'New: the trade web, every trade since 1979 in one picture. Tap a team to bring its trades to the middle, a dot to light up what led to a trade and what came of it, or follow one player from team to team. '
     'The trees are redrawn: under a front office\'s biggest moves, each piece that came back is followed until it left the team, with the points it gave, how it left and what it was traded for; the executive tree is drawn as families, with a name search. Four of its links, to a boss already gone when the hire was made, are removed, and 145 sourced ones are added.'),
    ('2.0.1', '2026-12-23', 'Everything is in wins and titles. Points are gone from the page: 31.7 of them were one win. '
     'Rankings: four changes. Luck in the draft comes out: a GM gets little credit for winning the lottery, or for a first pick any GM would have made, such as Tim Duncan or Victor Wembanyama. A roster handed over counts half as it looked that day and half as it turned out, for every GM; until now a finished job was judged on hindsight alone, and a GM in office was not charged for what the stars he inherited became. And titles count half as won and half as expected, where only the chances counted before. And payroll is charged: from 2005-06, spending above the league\'s average costs a GM the wins that money should buy, and spending below it earns them. Each contract is charged to the GM who signed it, never to the one it was handed to, and a player handed over counts, past the deal he was on, only for what he gives beyond his next pay. '
     'Every GM\'s page now opens on his three best and three worst moves, by what each has brought so far beyond what its salaries would have bought, with the forecast ahead shown apart. A title counts for the players who were there, and no move is charged for a title the team won. '
     'What a salary buys, there and in trades after pay, now comes from the Value tab\'s price of a player, which is what he is worth to a team fitting a contender under the cap. Every salary has to bring more than before to break even, about half again as much for a star. '
     'Contracts: a deal is graded on every season it covers, those still to come too, and an extension from the season it starts, against its pay. Until now an extension that had not started showed the value kept with no pay taken off. Stars now cost more per point than other players in the price a deal is held against, as they do in what teams pay, so the best players\' maximum deals look less like overpays. Options and guarantees reported since a deal was signed are read each night. Eight maximum extensions, Stephen Curry\'s of 2024 among them, had started a season or two too early. '
     'And a deal is now held against every other deal of its summer, where random groups of them had moved a grade by up to 250 points. '
     'Title chances: how much a team\'s preseason projection counts in the playoffs is now an average of every weight tested, by how well each has done, instead of the single best one. The old choice could jump on a small change in the data and take a past season\'s chances with it. Out of sample since 1989-90 the new one rates the champions better (log score 1.79 against 1.83). '
     'Front offices: hirings and firings are read from the news every two hours, and count once two outlets report the same one. Milwaukee let Jon Horst go on December 22, 2026. '
     'Coaches: a coach\'s wins count once, in his own hire. Until now the firing before it counted them too. A hire is held close to zero until the coach has been there for years, a takeover during a season is measured against what such takeovers usually bring, and there is no grade at the time, because a coach\'s record has not predicted his next job. The line is now called results under his coaches. '
     'What if: a new tab on every GM\'s page. Take a move out, or keep only the ones you pick, and see his score, his rank and his title chances without it. His moves are on a timeline, the ones that helped above the line and the ones that hurt below it. '
     'This season: the games played so far had been counted as a full season for a GM in office, on top of the games still to come. Only the games played count now. '
     'Traded picks: a pick is priced as the team\'s it came from, on its own protections year by year, and under the lottery rules approved by that day. From the 2027 draft that is the new lottery: 16 teams, nearly even odds, and no team\'s pick first two years running or in the top five three years running. '
     'A pick traded after the lottery is priced at the slot everyone knew it had. For this season\'s pick and the next, the price reads the team\'s roster that day as well as its record. '
     'Player value: every grade now counts players on the same rating as the Value tab, his box score plus what his lineups did beyond it. Added up by team it goes with results far more closely than before (correlation .97 against .80). '
     'Forecasts: what a player is expected to give now reads his room to grow, how much runs through him, serious injuries, the games he has missed, how little he has played, and what he is giving this season. Values as of today had left out the season being played. '
     'Draft picks: a drafted player\'s first contract is part of the pick, not a second grade. A pick the league has frozen because its team ended a season over the second apron says so. '
     'The rankings now open on how it all aged: what his teams won, and what became of the players he took over and left. A switch ranks every GM at the time (each trade, pick and contract as our models projected it that day, with nothing that came after) or blended (the score, as before). '
     'The pages are redrawn, with charts where there were paragraphs. Draft: pick a year or a stretch of years, see who each man became and the honors he won with the team, and how a GM drafts by position, age and against the boards. A player passed on counts for less the more teams passed on him too. '
     'Trades: what was received and what was sent, piece by piece. Roster: every season\'s roster, payroll against the cap, tax and aprons, and future picks on a timeline. Style: the age of his teams, how many minutes go to young, new and drafted players, and payroll. The executive tree moves one person at a time. '
     'Small samples: a grade that leaned on a player who had barely played says so.'),
]
K = '0.05'
SP = json.load(open(os.path.join(OUT, 'gm_spells.json')))
DET = {(d['person_id'], d['team'], d['start']): d for d in json.load(open(os.path.join(OUT, 'gm_detail.json')))}
REP = json.load(open(os.path.join(OUT, 'gm_repeatability.json')))
TEN = json.load(open(os.path.join(OUT, 'gm_tenures.json')))
CRED = json.load(open(os.path.join(OUT, 'gm_credit.json')))
UNDER = json.load(open(os.path.join(OUT, 'gm_under.json')))
TREE = json.load(open(os.path.join(OUT, 'gm_tree.json')))
D = gm5.D
# decision ids that no longer exist, with the id now holding the same move (decision_ids_moved.json): a saved link or
# query that names an old id keeps working. A target that is missing, or an old id in use again, stops the build.
MOVED = {k: v['to'] for k, v in json.load(open(os.path.join(HERE, 'decision_ids_moved.json')))['moved'].items()}
TID = gm5.TID
# B31 review (Dec 2026): a vacancy credited to the successor widens his credit, not his tenure. Where the rule moved a
# start the sources give to the day, the start shown is the sourced one; the credit's first day is 'credited_from'.
SOURCED_START = {(t['person_id'], t['team'], t['start']): t['start_sourced'] for t in TEN if t.get('start_sourced')}


def shown_start(r):
    x = SOURCED_START.get((r['person_id'], r['team'], r['start']))
    return x['start'] if x else r['start']
# titles (titles.py, titles_dec.py, gm5.blend): each decision's expected titles both ways, and the default exchange rate
TITLES = json.load(open(os.path.join(OUT, 'gm_decision_titles.json')))
TMETA = json.load(open(os.path.join(OUT, 'gm_titles_meta.json')))
LAM = TMETA['lambda']
TODDS = json.load(open(os.path.join(OUT, 'title_odds.json')))
for _d in D:
    _d.update(TITLES.get(_d.get('decision_id'), {}))


def blend(points, titles):
    return None if points is None or titles is None else round(points + LAM * titles, 1)
# which skills repeat, and in how many of the five tests (the notes and explainers say it from this, not typed)
_TESTS = ('date', 'oddeven', 'stakes', 'stake-weighted', 'spell')
REPEAT_PASSES = {k.split('|')[0]: sum(1 for t in _TESTS if (v.get(t) or {}).get('lo', -1) > 0) for k, v in REP['results'].items() if k.endswith('|turned_out')}
REPEATING = sorted(k for k, v in REP['results'].items() if k.endswith('|turned_out') and v.get('verdict', '').startswith('skill'))
REPEATING = [k.split('|')[0] for k in REPEATING]
NUMBER = ('no', 'one', 'two', 'three', 'four', 'five')


def _verdicts(grade):
    return {k.split('|')[0]: v.get('verdict', '') for k, v in REP['results'].items() if k.endswith('|' + grade)}


def _names(xs):
    xs = [{'re-signing and extensions': 're-signing', 'deviation success': 'picks off the board', 'holding': 'holding young players'}.get(x, x) for x in xs]
    return xs[0] if len(xs) == 1 else ', '.join(xs[:-1]) + ' and ' + xs[-1]


def repeat_sentence():
    """From repeat6's verdicts (a skill repeats when both the date split and the alternating split agree), as it
    turned out and at the time; skills that pass only some tests are named as unclear. Never typed."""
    to, at = _verdicts('turned_out'), _verdicts('at_time')
    rep = sorted(k for k, v in to.items() if v.startswith('skill'))
    rep_at = sorted(k for k, v in at.items() if v.startswith('skill') and k not in rep)
    unclear = sorted(k for k, v in to.items() if v.startswith('unclear'))
    out = ('Only ' + _names(rep) + (' repeats' if len(rep) == 1 else ' repeat') + ' as it turned out') if rep else 'No skill repeats as it turned out'
    if rep_at:
        out += '; at the time, ' + _names(rep_at) + (' does' if len(rep_at) == 1 else ' do')
        if 'drafting' in rep_at:
            out += ', which says GMs keep agreeing or disagreeing with the boards, not that their picks keep beating them'
    if unclear:
        out += '; ' + _names(unclear) + (' passes' if len(unclear) == 1 else ' pass') + ' some tests but not both splits'
        if 're-signing and extensions' in unclear:
            out += ', and re-signing likely reflects having stars to re-sign'
    return out


# Teams by their name at the time (Seattle SuperSonics, New Jersey Nets, Charlotte Bobcats): the name the season's
# transaction page links each franchise under, its most common one that season.
def _team_names():
    import html as H, pagefacts
    from tenures import franchise
    c = collections.defaultdict(collections.Counter)
    for y, ab, nm in pagefacts.team_links():
        f = 'CHO' if ab == 'CHA' else franchise(ab)
        if f:
            c[(f, y)][H.unescape(nm)] += 1
    return {k: v.most_common(1)[0][0] for k, v in c.items() if v.most_common(1)[0][1] >= 2}


TEAM_NAMES = _team_names()


def team_name(team, day):
    """The franchise's name in the season of `day` (a season whose pages never link it, like an expansion team's first:
    the nearest season's name, earlier first)."""
    y = GR.season_of(day)
    for k in range(0, 60):
        for yy in (y - k, y + k):
            if (team, yy) in TEAM_NAMES:
                return TEAM_NAMES[(team, yy)]
    return team


def spell_team_name(team, start, end):
    """Its names over a spell, in order ("New Jersey Nets / Brooklyn Nets" for one that crossed the move)."""
    names = []
    for y in range(GR.season_of(start), min(GR.season_of(end or GR.TODAY), GR.NOW_SEASON) + 1):
        n = team_name(team, f'{y - 1}-12-01')
        if n not in names:
            names.append(n)
    return ' / '.join(names) or team


def implied_discount():
    """What trades of one pick for a later pick of the same round imply about the discount teams apply: the team taking
    the later pick gave up the earlier one, so (1 + r) ** years = later's value / earlier's, each as the pick model priced
    it that day (undiscounted, ten seasons). A pick whose owner the source does not state is taken to be the giving
    team's own, as Basketball-Reference writes it. Measured on every build: (median r, how many trades)."""
    rs = []
    for tx, t in GR.TR.items():
        moves = [e for e in GR.BYTX.get(tx, []) if e['kind'] == 'trade']
        if len(moves) != 2 or not all(e['asset'].startswith('pick:') for e in moves):
            continue
        a, b = moves
        if a['from'] != b['to'] or a['to'] != b['from']:
            continue
        pa, pb = GR.A.get(a['asset'], {}), GR.A.get(b['asset'], {})
        if not pa.get('year') or not pb.get('year') or pa['year'] == pb['year'] or pa.get('round') != pb.get('round') or pa.get('round') not in (1, 2):
            continue
        day = t.get('agreed') or t['date']

        def val(p, giver):
            owner, prot = GR.SN.pick_inputs(p, day, GR.DRAFT_DATE.get(p['year']))
            return GR.SN.pick_value(p['year'], p['round'], owner or giver, day, prot)['expected_v10']
        (early, eg), (late, lg) = sorted(((pa, a['from']), (pb, b['from'])), key=lambda x: x[0]['year'])
        ve, vl = val(early, eg), val(late, lg)
        if ve > 0 and vl > 0:
            rs.append((vl / ve) ** (1 / (late['year'] - early['year'])) - 1)
    rs.sort()
    return (rs[len(rs) // 2] if rs else None), len(rs)


DISCOUNT_IMPLIED, DISCOUNT_N = implied_discount()
FIRST_CURVE = json.load(open(os.path.join(OUT, 'models', 'picks_1990.json')))      # the earliest pick curve (drafts before 1990 use it)

def _skill():
    rep = open(os.path.join(OUT, 'title_report.txt')).read()
    m = re.search(r'skill against best record: \+([\d.]+)%', rep)
    return float(m.group(1)) if m else 0.0


def _calib():
    """The title model's calibration buckets as titles.calibration printed them: [{lo, hi, teams, expected, won}]."""
    rep = open(os.path.join(OUT, 'title_report.txt')).read()
    rows = re.findall(r'^\s*(\d+)% to\s+(\d+)%\s+(\d+)\s+([\d.]+)\s+(\d+)\s*$', rep, re.M)
    out = [{'lo': int(a), 'hi': int(b), 'teams': int(n), 'expected': float(e), 'won': int(w)} for a, b, n, e, w in rows]
    assert len(out) == 5, 'title_report.txt calibration table not found'
    return out


NOTES = [
    ('Wins', f'Everything on this page is in wins. Players are valued in points above a freely available player; {GR.POINTS_PER_WIN} points have been worth one win. The connector and the Data Room keep the points, and call wins added GM Value Added.'),
    ('Production', "Production is the team's scoring margin, with opponents' three-point and free-throw shooting moved 30%% of the way to the league average (Basketball-Reference opponent totals; 30%% is the share that best predicts a team's second half from its first, measured out of sample: the rest of opponents' shooting persists, more like defense than luck), at %.1f value points per point of margin, measured. Margin includes coaching." % gm5.ADJ_TO_VALUE),
    ('The player-value line', 'The second line counts production as player value above the league average team instead of margin.'),
    ('Player value', "A player's value is points above a replacement-level player at his position, on the same rating as the Value tab: his box score that season (BPM and Savant value), then what his lineups did beyond it over that season and the five before."),
    ('What we expect of a player', 'What a player is expected to give comes from three seasons of value and minutes, his age, how good he is when healthy, his best recent season (counted more the younger he is), how much of the offense runs through him, how much he has played, and, during a season, how he has played and how much he has missed. A torn ACL, Achilles or knee tendon counts, and so does a whole season sat out. Each past grade uses only what was known that day.'),
    ('What a move counts', 'A trade or a signing counts each player only until he leaves: as a free agent, on waivers, or in a sign-and-trade. Traded on, he still counts, and what came back for him is the next trade. Re-signed, he still counts, and the re-signing gets its own grade beside it, not added. Draft picks are the exception: the first ten seasons count wherever they were played, because the grade is about who was picked. Wins can miss what a title was worth, so titles are shown beside them.'),
    ('Before 2005-06', "Lineups start in 2005-06. Before that a player's value is his box score alone, which undersells defenders."),
    ('League penalties', "When the league punishes a team for breaking the salary cap rules, the ruling gets its own grade: the picks taken away, at what each could be expected to bring on the day, and cap room taken up with no player for it, at what players paid that share of the cap usually give. The fine is dollars, so it has no wins. The picks also leave the team's books that day, so wins added already counts them; the ruling is not added again."),
    ('Expected control', 'A roster handed over counts each later season by the chance the team still controls the player: 1 under contract (through any trade), then the rate at which teams have kept players like him. Both sides of a handover are valued the same day. Contract lengths are the seasons played out, so a later opt-out or waiver shortens them.'),
    ('Re-signing', 'Re-signings are credited with the value of the player kept, so the number may reflect the stars he had. Against cost (from 2005-06) it does not repeat, so it has no percentile.'),
    ('Skills', f"{repeat_sentence()} (repeatability tests on this page), so skills are shown as what happened, without percentiles. Skills overlap, so they don't add up to wins added."),
    ('Early era', 'Before 1985 there were not enough earlier seasons to grade a decision at the time; drafts before 1990 are graded on how they turned out only.'),
    ('Protections', 'Pick protections before 2017 are hand-filled from press coverage for the biggest trades; elsewhere an unknown protection makes the at-the-time grade low confidence.'),
    ('Transactions before 2000', "Moves before 2000 come from Basketball-Reference, checked against who actually played for each team."),
    ('Salaries', "Wins added charges payroll above the league's average, and credits payroll below it, at what players worth that much give. What a team already owed the day a GM took over is charged to the GM who signed it. Beside it, from 2005-06: what each signing and re-signing cost against what the market paid that summer, payroll, luxury tax, dead money, the seasons over the tax and aprons, and a cap outlook for every active GM. Earlier seasons are judged without salaries. Salaries come from the Contract tab, verified there."),
    ('Shared credit', 'Credit is split where two people ran the team at once or the handover date is not known; a No. 2 is shown under his lead and not counted.'),
    ('Titles', f"Expected titles come from simulating every season since 1979-80 on its real schedule, seeding, play-in and bracket, the regular season from the same strength as the wins (30% of opponents' shooting luck taken out), the playoffs from the raw margin blended with each team's preseason projection (it won an out-of-sample test against the luck-adjusted rating and other versions); the chances add up to one each season and beat \"best record wins\" by {_skill():.0f}% on Brier score. Titles added follows the wins: titles above an average team's while he ran it, plus the titles of the roster he left, minus those of the roster he inherited and of his luck in the draft. A season's titles count half as won and half as expected; champions have won again a little more often than their chances said (12 titles against 8.0 expected in the seasons after a title), which supports counting the winning and does not fix how much."),
    ('The blend', f"GMs are ranked on wins added plus {LAM / GR.POINTS_PER_WIN:.0f} wins for each title added: at that rate wins and titles each account for half of the spread across every GM job. The slider on Leaders moves from wins only to titles only. In the connector and the Data Room the same sum is in points ({GR.POINTS_PER_WIN} to a win, {LAM:,.0f} to a title)."),
    ('Decision titles', "A decision's expected titles are with it minus without it, season by season, with the team moved along the measured curve from player value to margin (more value on a strong team buys less margin); a GM's are his teams' titles shared out. The two answer different questions, so decisions' titles do not add up to a GM's."),
    ('Playoff luck', 'Titles won minus expected titles: how much the bounces, injuries and matchups of the playoffs gave or took. Half of it is in titles added, because half of each season counts as won or lost.'),
    ('How it aged', 'A roster handed over counts half as it looked that day and half as it turned out. Judged only on what came later, a GM gets credit for what his successor did with it; judged only on the day, he gets none for seeing what others missed. Tested on 126 people: neither end, nor anything between, predicted their later moves better, so the half is a choice.'),
    ('Luck in the draft', 'Two kinds come out of the score. The lottery: what the slot his pick landed in is worth, less what the record that earned it was worth before the draw (from 1985). And obvious picks: the more certain that any GM would have taken the same man, by the draft boards of the time, the less of what he became above his slot is credited. Where fewer than two boards are on file, only a first pick a source calls certain counts as one: Olajuwon, Ewing, Duncan, LeBron James and Griffin. A pick traded for on draft night has no such luck.'),
    ('Built for the playoffs', 'Tested and not used: neither the share of a team\'s value in its top seven or eight players nor the share in its top two or three stars predicted playoff games beyond its season strength, out of sample.'),
    ('Discount', f'Ten seasons of projected value, 5% a year; 0%, 10% and 20% are shown. Trades of one pick for a later pick in the same round imply about {100 * (DISCOUNT_IMPLIED or 0):.0f}% a year (median of {DISCOUNT_N} trades), so the rate is a choice, not a measurement.'),
]
SKILL_LABEL = {'drafting': 'Drafting (against the slot)', 'second-round finds': 'Second-round finds',
               'deviation success': 'Picks off the board, against the next five on it', 'fit picks': 'Fit picks (inferred from roster needs)',
               'holding': 'Holding young players', 'trades': 'Trades', 'free agency': 'Free agency',
               'role players': 'Role players', 're-signing and extensions': 'Re-signing and extensions', 'coach hiring': 'Results under his coaches',
               'free agency against cost': 'Free agency against cost', 're-signing against cost': 'Re-signing and extensions against cost'}


def season_label(y):
    return f'{y - 1}-{str(y)[2:]}'




def pid_num(aid):
    p = GR.pid_of(aid) if aid and aid.startswith('player:') else None
    return p if isinstance(p, int) else None


def credit_reasons(d):
    """Who is credited, when it is not certain (B31, Dec 2026): a handover date estimated, a vacancy credited to the
    successor, sources that conflict. Shown with the decision's other low-confidence reasons on the page, in the Data
    Room and in the connector; until then the flag stayed in the build's working files."""
    f = (d.get('credit') or {}).get('flag')
    return [f'credit: {f}'] if f else []


REASONS = {'the departure is inferred (no transaction; the Contract tab will date it)': 'no source gives the day he left: it is worked out from where he played next',
           'pending the Contract tab: whether the team could have kept him (a free agent may simply leave)': 'whether the team could have kept him is not on file (a free agent may simply leave)',
           'pending the Contract tab: a sign-and-trade (ESPN), so the player was a free agent the team could not simply keep': 'a sign-and-trade (ESPN): the player was a free agent the team could not simply keep',
           'a repaired ledger event in this transaction': 'one piece of this move was missing from the transaction page and filled in from where the player was next'}


def reason(text):
    """A low-confidence reason in a reader's words: a name for a working id, and no note to ourselves."""
    m = re.fullmatch(r'(\S+) was in an uncertain stretch of the ledger', text)
    return f"part of how {LT.label(m[1]).split(' [')[0]} moved between teams is not on file" if m else REASONS.get(text, text)


for _d in D:                                          # once, so every output (page, Data Room, connector) carries it
    _d['low_confidence'] = [reason(x) for x in _d['low_confidence']] + credit_reasons(_d)


def did(d):
    if d.get('decision_id'):
        return d['decision_id']
    key = '|'.join(str(d.get(k)) for k in ('type', 'team', 'agreed', 'tx', 'asset', 'coach_id', 'slot'))
    return hashlib.sha1(key.encode()).hexdigest()[:12]


def credited(d, pid):
    return sum(p['weight'] for p in d['credit']['people'] if TID.get(p['tenure_id'], {}).get('person_id', p['tenure_id']) == pid)


def short(aid):
    a = GR.A.get(aid, {})
    if a.get('kind') == 'player':
        return a.get('name') or aid
    if a.get('kind') == 'pick':
        r = {1: '1st', 2: '2nd'}.get(a.get('round'), f"round-{a['round']}" if a.get('round') else 'pick')                 # one 1980s trade's source gives neither the year nor the round
        own = f"{TCODE.pick_code(a['original_owner'], a.get('year'))} " if a.get('original_owner') else ''
        s = f"{own}{a.get('year') or 'undated'} {r}"
        return s + (f" ({a['became_name']})" if a.get('became_name') else '')
    if a.get('kind') == 'swap':
        return f"{a.get('year') or 'undated'} pick swap"
    return a.get('kind') or aid


CAREER = {}


def career_value(aid):
    """A player's whole career in player value (the order a trade's assets are named in), cached."""
    if not CAREER:
        for (vid, y), v in GR.VAL.items():
            CAREER[vid] = CAREER.get(vid, 0.0) + (v or 0.0)
    return CAREER.get(GR.vid_of(aid), 0.0)


def listing(aids, n=5):
    # B37 (Dec 2026): assets came in id order (picks before players), so "and 3 more" hid Shai Gilgeous-Alexander in the
    # Paul George trade. Players first, the most valuable career first, then picks and swaps.
    kind = lambda a: 0 if a.startswith('player:') else 1 if a.startswith('pick:') else 2
    order = sorted(aids, key=lambda a: (kind(a), -career_value(a) if kind(a) == 0 else 0))
    xs = [short(a) for a in order]
    return ', '.join(xs[:n]) + (f' and {len(xs) - n} more' if len(xs) > n else '') if xs else 'nothing'


def decision_label(d):
    if d['type'] in ('trade', 'sign-and-trade') and (d.get('in') or d.get('out')):
        return f"Traded {listing(d['out'])} for {listing(d['in'])}" + (' (sign-and-trade)' if d['type'] == 'sign-and-trade' else '')
    if d['type'] == 'draft':
        return f"Drafted {d['player']} at No. {d['slot']}"
    if d['type'] in ('coach hire', 'coach firing'):
        return ('Hired ' if d['type'] == 'coach hire' else 'Fired ') + d['coach'] + (f" (replaced by {d['replacement']})" if d.get('replacement') else '')
    if d.get('text'):
        return d['text']
    verb = {'signing': 'Signed', 're-signing': 'Re-signed', 'extension': 'Extended', 'left in free agency': 'Left in free agency:', 'waiver': 'Waived', 'release': 'Released',
            'waiver claim': 'Claimed'}.get(d['type'], d['type'])
    # a drafted player's first contract: his team held his rights, so it is on file as a re-signing, but nobody re-signed him (B481: no grade of its own)
    if d.get('first_deal'):
        verb = 'Signed draft pick'
    return f"{verb} {d.get('player') or d.get('asset')}"


def move_short(d):
    """A move in a few words, for the What if tab: a trade by the best that came and the best that went, whatever their kind
    (Miami's 2010 sign-and-trade is LeBron James, not the five picks sent for him)."""
    if d['type'] not in whatif.TRADES or not (d.get('in') or d.get('out')):
        return decision_label(d)

    def lead(aids):
        best = lambda a: career_value(f"player:{GR.A[a]['became'].replace('player:', '')}" if GR.A.get(a, {}).get('became') else a) if a.startswith(('player:', 'pick:')) else -1e9
        xs = sorted(aids, key=lambda a: -best(a))
        return short(xs[0]) + (f' and {len(xs) - 1} more' if len(xs) > 1 else '') if xs else 'nothing'
    return f"Traded for {lead(d['in'])}, sending {lead(d['out'])}" if d.get('in') else f"Traded {lead(d['out'])} for nothing"


def asset_label(aid):
    if aid.startswith('owe:'):                                 # a swap right the team owes (gm5.holdings)
        a = GR.A[aid[4:]]
        to = next((e['to'] for _, _, e in reversed(GR.EV[aid[4:]]) if e['kind'] == 'trade'), a['teams'][1])
        return f"{a['year']} {({1: 'first', 2: 'second'}).get(a['round'], 'pick')}: {TCODE.pick_code(to, a['year'])} can swap"
    return LT.label(aid)


def titles_with(d):
    """Championships the team won while a player this trade or signing brought in was still there and had played for it
    that season: [season, his name and a teammate's from the same move], a plain fact beside the grade (points can miss
    what a title was worth). None when there are none."""
    if d['type'] not in ('trade', 'sign-and-trade', 'signing'):
        return None
    won = collections.defaultdict(list)
    for aid in d.get('in') or ([d['asset']] if d.get('asset') else []):
        if not aid.startswith('player:'):
            continue
        ev = [e for _, _, e in GR.EV.get(aid, [])]
        k = next((i for i, e in enumerate(ev) if e['date'] >= d['agreed'] and e['to'] == d['team']), None)
        if k is None:
            continue
        gone = next((e['date'] for e in ev[k + 1:] if e['from'] == d['team'] and e['to'] != d['team'] or e['to'] not in (d['team'], *GR.NON_TEAM)), '9999')
        for y in range(GR.season_of(d['agreed']), GR.NOW_SEASON + 1):
            if (TODDS['seasons'].get(f'{y - 1}-{y % 100:02d}') or {}).get('champion') == d['team'] and ev[k]['date'] < f'{y}-06-01' < gone:
                vid = GR.vid_of(aid)
                if GR.SHARE.get((vid, y), {}).get(d['team'], 0) > 0:
                    won[y].append((-(GR.VAL.get((vid, y)) or 0), GR.A[aid]['name']))
    return [[y, [n for _, n in sorted(v)[:2]]] for y, v in sorted(won.items())] or None


import penalties
PENALTIES = penalties.graded()


def penalty_card(p):
    """One league ruling for the page and the connector: the bill, part by part, and what the player gave the team."""
    vid = GR.vid_of(p['player'])
    return {k: p[k] for k in ('id', 'date', 'label', 'what', 'responsible', 'player_name', 'fine', 'suspended', 'picks_value', 'dead_value', 'grade', 'gave_total', 'sources')} | {
        'picks': [{'label': f"{x['year']} first" + ('' if x['owner'] == p['team'] else f", from the {team_name(x['owner'], p['date'])}"), 'value': x['value']} for x in p['picks']],
        'dead_cap': [{'season': f"{x['season'] - 1}-{x['season'] % 100:02d}", 'pay': x['pay'], 'value': x['value']} for x in p['dead_cap']],
        'gave_seasons': [f"{int(y) - 1}-{int(y) % 100:02d}" for y in p['gave']], 'player_id': vid if isinstance(vid, int) else None}


def penalty_row(p):
    """The same in the list of every decision. The two grades are one: what was taken away, valued on the ruling's day."""
    return {'id': p['id'], 'date': p['date'], 'official': p['date'], 'type': 'league penalty', 'team': p['team'], 'team_name': team_name(p['team'], p['date']), 'label': p['label'], 'weight': 1.0,
            'source_text': p['what'], 'at_time': p['grade'], 'turned_out': p['grade'], 'at_time_note': None, 'low_confidence': [], 'models': [], 'frozen_on': None, 'grade_version': GR.VERSION,
            'player_id': None, 'coach_id': None, 'in': [], 'out': [], 'grade_label': None, 'best_available': None, 'best_available_rank': None, 'consensus_rank': None, 'easy_pick': None,
            'titles_at_time': None, 'titles_turned_out': None, 'blended_at_time': None, 'blended_turned_out': None, **dict.fromkeys(SAL.DECISION_FIELDS)}


def asset_ref(aid):
    a = GR.A.get(aid, {})
    r = {'id': aid, 'label': asset_label(aid), 'kind': 'swap' if aid.startswith('owe:') else a.get('kind')}
    if pid_num(aid):
        r['player_id'] = pid_num(aid)
    if a.get('kind') == 'pick' and a.get('became'):
        b = GR.pid_of('player:' + a['became'])
        if isinstance(b, int):
            r['became_id'] = b
    if a.get('protection_source'):
        r['protection_source'] = a['protection_source']['url']
    return r


# ---------------------------------------------------------------- trees, structured
def tree(node, since, holder, depth=3, seen=None, came_in=None):
    seen = seen if seen is not None else set()
    out = []
    by_tx = collections.defaultdict(list)
    for b, tx, how in LT.fwd.get(node, []):
        if LT.txdate(tx) < since or (node, tx) in seen or tx == came_in:
            continue
        frm, to = LT.giver(node, tx)
        if frm != holder:
            continue
        by_tx[(tx, how)].append(b)
    for (tx, how), kids in sorted(by_tx.items(), key=lambda x: LT.txdate(x[0][0])):
        seen.add((node, tx))
        frm, to = LT.giver(node, tx)
        sent = sorted({a for a, b2, t2, h2 in LT.X if t2 == tx and h2 != 'became' and a != node and LT.giver(a, tx)[0] == holder})
        step = {'date': LT.txdate(tx), 'how': 'became' if how == 'became' else 'traded', 'to': to, 'sent_with': [asset_ref(a) for a in sent], 'got': []}
        for b in sorted(set(kids)):
            g = asset_ref(b)
            if depth > 1:
                g['then'] = tree(b, LT.txdate(tx), holder, depth - 1, seen, came_in=tx)
            step['got'].append(g)
        out.append(step)
    return out


OUT_KINDS = {'waive': 'waived', 'release': 'released', 'retired': 'retired', 'expansion': 'lost in the expansion draft', 'forfeited': 'taken by the league',
             'never conveyed': 'never came', 'swap exercised': 'used', 'swap not exercised': 'not used', 'swap given back': 'given back', 'sale': 'sold'}
SAME_HOLD = 120                                          # days: a free agent his team signs back by then never left
TRAIL_DEPTH = 5


def piece(aid):
    """An asset's name in a trail: a pick by its year and round, whose it was where that is known."""
    a = GR.A.get(aid, {})
    if a.get('kind') == 'pick':
        r = {1: 'first', 2: 'second'}.get(a.get('round'), f"round-{a['round']} pick" if a.get('round') else 'pick')
        return f"{a.get('year') or 'undated'} {r}" + (f" ({TCODE.pick_code(a['original_owner'], a.get('year'))})" if a.get('original_owner') else '')
    if a.get('kind') == 'swap':
        return f"right to swap {a.get('year') or 'undated'} {({1: 'firsts', 2: 'seconds'}).get(a.get('round'), 'picks')}"
    return asset_label(aid)


def stay_points(aid, team, since, until):
    """What a player has produced for the team from the season of `since` to that of `until`, seasons played so far."""
    vid = GR.vid_of(aid)
    return round(sum(GR.VAL.get((vid, y), 0.0) * GR.SHARE.get((vid, y), {}).get(team, 0.0) for y in range(GR.season_of(since), min(GR.season_of(until), GR.NOW_SEASON) + 1)), 1)


def exit_of(aid, pos, team):
    """Where in EV[aid] the stay that began at `pos` ends (None: it has not). A free agent back within SAME_HOLD never left."""
    ev = GR.EV.get(aid, [])
    k = next((k for k in range(pos + 1, len(ev)) if ev[k][2]['from'] == team and ev[k][2]['to'] != team and ev[k][2]['kind'] not in ('repair', 'opening')
              and (pos < 0 or ev[pos][2]['kind'] == 'repair' or ev[k][2]['kind'] == 'swap given back' or ev[k][2].get('tx') != ev[pos][2].get('tx'))), None)
    while k is not None and ev[k][2]['kind'] == 'lapsed (inferred)' and k + 1 < len(ev) and ev[k + 1][2]['to'] == team \
            and (dt.date.fromisoformat(ev[k + 1][0]) - dt.date.fromisoformat(ev[k][0])).days <= SAME_HOLD:
        k = next((j for j in range(k + 2, len(ev)) if ev[j][2]['from'] == team and ev[j][2]['to'] != team and ev[j][2]['kind'] not in ('repair', 'opening')), None)
    return k


def trail(aid, pos, team, seen, depth=TRAIL_DEPTH):
    """What became of an asset the team took in at EV[aid][pos]: how long it stayed, what it gave the team, how it left and,
    in a trade, what came back (each followed the same way). A trade is told once: a second asset in it says so."""
    ev = GR.EV.get(aid, [])
    a = GR.A.get(aid, {})
    n = {'name': piece(aid), 'kind': a.get('kind'), 'from': ev[pos][0]}
    if pid_num(aid):
        n['player_id'] = pid_num(aid)
    k = exit_of(aid, pos, team)
    e = ev[k][2] if k is not None else None
    if e and e['kind'] == 'swap exercised':               # the right was used: the pick it brought takes its place
        b = next((x['asset'] for x in GR.BYTX[e['tx']] if x['to'] == team and x['from'] != team and x['kind'] == 'swap exercised'), None)
        if b:
            g = trail(b, at(b, e['tx'], team), team, seen, depth)
            return g | {'via': f"{n['name']}, used" + (f": {g['via']}" if g.get('via') else '')}
    if e and e['kind'] == 'conveyed':                     # the pick was used: the man taken takes its place
        b = f"player:{a.get('became')}"
        j = next((j for j, x in enumerate(GR.EV.get(b, [])) if x[2]['kind'] == 'drafted' and x[2]['to'] == team), None)
        via = f"{n['name']}, No. {a['overall']}" if a.get('overall') else n['name']
        if j is not None:
            return trail(b, j, team, seen, depth) | {'via': via}
        return n | {'to': e['date'], 'fate': f"used on {a['became_name']}, No. {a['overall']}" if a.get('became_name') else 'used'}
    if a.get('kind') == 'player':
        n['points'] = stay_points(aid, team, ev[pos][0], e['date'] if e else GR.TODAY)
    if not e:
        if a.get('kind') == 'player':                     # a man with no season on file and no exit: the source never said when he went
            on = GR.active(GR.vid_of(aid)) or GR.season_of(ev[pos][0]) >= GR.CUR
            return n | ({'here': True} if on else {'fate': 'left, no date on file'})
        return n | ({'here': True} if a.get('kind') in ('pick', 'swap') and (a.get('year') or 9999) >= GR.CUR else {})
    n['to'] = e['date']
    if e['kind'] != 'trade':
        return n | {'fate': OUT_KINDS.get(e['kind'], 'left as a free agent')}
    tx = e['tx']
    sent = [x['asset'] for x in GR.BYTX[tx] if x['from'] == team and x['to'] != team and x['kind'] == 'trade' and x['asset'] != aid]
    got = [x['asset'] for x in GR.BYTX[tx] if x['to'] == team and x['from'] != team and x['kind'] == 'trade']
    n['trade'] = {'date': e['date'], 'to': team_name(e['to'], e['date']) if (e['to'], GR.season_of(e['date'])) in TEAM_NAMES else e['to'], 'with': [piece(x) for x in sent]}
    if tx in seen:
        n['trade']['told'] = True
    elif depth > 1:
        seen.add(tx)
        n['trade']['got'] = []
        for x in got:                                     # (a trade the source lists again when its terms changed: once)
            j = at(x, tx, team)
            if (x, ev_stay(x, j, team)) not in seen:
                seen.add((x, ev_stay(x, j, team)))
                n['trade']['got'].append(trail(x, j, team, seen, depth - 1))
    else:
        n['trade']['cut'] = [piece(x) for x in got]
    return n


def ev_stay(aid, j, team):
    """The start of the stay an arrival belongs to: an arrival undone and redone within two weeks is one."""
    ev = GR.EV[aid]
    k = next((k for k in range(j) if ev[k][2]['to'] == team and ev[k][2]['from'] != team and (dt.date.fromisoformat(ev[j][0]) - dt.date.fromisoformat(ev[k][0])).days <= 14), j)
    return ev[k][0]


def at(aid, tx, team):
    return next(k for k, x in enumerate(GR.EV[aid]) if x[2].get('tx') == tx and x[2]['to'] == team)


def move_trail(d):
    """The same move for the page: what he gave, and the trail of each thing he got, the biggest first."""
    if d['type'] in ('trade', 'sign-and-trade'):
        seen = {d['tx']}
        got = [trail(a, at(a, d['tx'], d['team']), d['team'], seen) for a in sorted(d['in'], key=lambda a: -(GR.pv_total(a, d['date'], GR.season_of(d['date']))[0] or 0))]
        worth = lambda a: -(GR.pv_total(a, d['date'], GR.season_of(d['date']))[0] or 0)
        gave = [a for a in sorted(d['out'], key=worth) if GR.A.get(a, {}).get('kind') in ('player', 'pick', 'swap')]
        return {'gave': [{'name': piece(a) + (f" (became {GR.A[a]['became_name']})" if GR.A.get(a, {}).get('became_name') else ''), 'player_id': pid_num(a)} for a in gave], 'got': got}
    if d['type'] == 'draft' and d.get('player_id'):
        aid = next((a for a, x in GR.A.items() if x.get('kind') == 'player' and GR.pid_of(a) == d['player_id']), None)
        arrivals = [j for j, x in enumerate(GR.EV.get(aid, [])) if x[2]['to'] == d['team'] and x[2]['from'] != d['team']]
        j = arrivals[0] if arrivals else None             # (his draft; or, where his rights came by trade, that trade)
        return {'gave': [], 'got': [trail(aid, j, d['team'], set())]} if j is not None else None
    return None


def move_tree(d):
    """For a trade: each asset he got, and what the team did with it after. For a draft pick: the player, and after."""
    if d['type'] in ('trade', 'sign-and-trade'):
        return {'gave': [asset_ref(a) for a in d['out']], 'got': [dict(asset_ref(a), then=tree(a, d['date'], d['team'], 3)) for a in d['in']]}
    if d['type'] == 'draft' and d.get('player_id'):
        aid = next((a for a, x in GR.A.items() if x.get('kind') == 'player' and GR.pid_of(a) == d['player_id']), None)
        if aid:
            return {'gave': [], 'got': [dict(asset_ref(aid), then=tree(aid, d['date'], d['team'], 3))]}
    return None


# ---------------------------------------------------------------- portfolio
def portfolio_dates(sp):
    start, end = sp['start'], sp['end'] or GR.TODAY
    ds = {start, end}
    for y in range(int(start[:4]), int(end[:4]) + 1):
        for md in ('-07-01', '-02-01'):
            d = f'{y}{md}'
            if start < d < end:
                ds.add(d)
    return sorted(ds)


def value_of(aids, d, team, whole=False):
    """[(value, asset)] on a day, projected and weighted by expected control (gm5.weighted); past the deal a man is on, beyond his next pay
    (gm5.beyond), as what a GM takes over and leaves is counted. whole: pay aside, what a pick is worth on the market."""
    y0 = GR.season_of(d)
    out = []
    for a in gm5.held(aids, d, team):
        if not a.startswith(('player:', 'pick:', 'swap:', 'owe:')):
            continue
        s = gm5.weighted(a, d, team)[0]
        v = sum(x / 1.05 ** (y - y0) for y, x in (s if whole else gm5.beyond(s, a, d, team)))
        if v > 0.5 or v < -0.5 and a.startswith('owe:'):
            out.append((round(v, 1), a))
    return sorted(out, reverse=True)


def season_floor():
    """{(team, season): what the team did on the floor above an average team, in points}: gm5.produced_margin's number for
    a whole season, or for the part of this one played (B476), every team."""
    return {(t, y): gm5.ADJ[(t, y)] * gm5.ADJ_TO_VALUE * gm5.played_share(t, y) for t, y in gm5.ADJ if y <= GR.NOW_SEASON and gm5.season_games(t, y)}


def season_ranking(floor, books):
    """The payroll of a season is what its front office signed: the season's own, less what was owed for it on July 1, and what it added to the seasons
    after it (payroll.py). A deal signed before that July is not in it."""
    PR, spent = gm5.PR, {}
    for t, y in floor:
        a, b = season_ranks.edges(y, GR.NOW_SEASON, GR.TODAY, gm5.finished)
        spent[(t, y)] = PR.charge(t, y) * gm5.played_share(t, y) + PR.books(t, b) - PR.books(t, a)
    return season_ranks.build(books, floor, GR.NOW_SEASON, GR.TODAY, gm5.finished, spent)


def pick_ledger(held):
    """Every team's picks and swap rights of the next seven drafts (pickledger.py). held: {team: [assets]} today."""
    vals = {a: v for t in held for v, a in value_of(held[t], GR.TODAY, t, whole=True) if a.startswith(('pick:', 'swap:'))}
    forfeits = json.load(open(os.path.join(HERE, 'forfeits.json')))['forfeits']
    ap = json.load(open(os.path.join(ROOT, 'pipeline', 'basketball', 'contracts', 'data', 'gm_feed', 'apron_status.json')))['teams']
    over = {(int(k[:4]) + 1, gm5.franchise(k[8:]) or k[8:]): v['apron_status'] == 'over the second apron' for k, v in ap.items() if v['apron_status'] and int(k[:4]) + 1 < GR.NOW_SEASON}

    def last(year, team, value):
        """What that first would be worth as the last pick of its round: its value today by the ratio of the two over the same ten seasons."""
        worth = lambda by: sum(x / 1.05 ** (k - GR.NOW_SEASON) for k, x in enumerate(by, year + 1) if k < GR.NOW_SEASON + GR.HORIZON)
        own = worth(GR.SN.pick_value(year, 1, team, GR.TODAY)['by_season'])
        end = worth([c[29] for c in GR.SN.cmodel(GR.SN.origin(GR.TODAY))[0]['by_season_after_draft']])
        return value * end / own if value and own else None
    return pickledger.build(GR.A, GR.EV, GR.BYTX, held, vals, piece, lambda a, d: GR.pv_total(a, d, GR.season_of(d))[0] or 0, forfeits, sorted(held), gm5.NEXT_DRAFT, GR.TODAY, over=over, last=last)


def value_to(aids, d, team):
    """value_of, as it turned out: what the team got from each asset (gm5.realized_beyond), the basis of a finished
    tenure's headline."""
    y0 = GR.season_of(d)
    out = []
    for a in aids:
        if not a.startswith(('player:', 'pick:', 'swap:', 'owe:')):
            continue
        v = sum(x / 1.05 ** (y - y0) for y, x in gm5.realized_beyond(a, d, team))
        if abs(v) > 0.5:
            out.append((round(v, 1), a))
    return sorted(out, reverse=True)


def value_counted(aids, d, team):
    """The headline's basis for a roster handed over: gm5.THEN of value_of (as it looked that day), the rest of value_to (as it
    turned out). An asset both agree is worth nothing is left out."""
    v = collections.Counter()
    for part, rows in ((gm5.THEN, value_of(aids, d, team)), (1 - gm5.THEN, value_to(aids, d, team))):
        for x, a in rows:
            v[a] += part * x
    return sorted(((round(x, 1), a) for a, x in v.items() if abs(x) > 0.25), reverse=True)


def inherited_note(name, card, own):
    """One sentence when what he took over drives his number: inherited is at least twice everything else in it combined
    (his production and what he left). Every GM takes over and leaves his team's own future picks, so they are out of
    this test on both sides (own: their value on his first and last day). Names the players who made up most of it, up to three."""
    inh, left, prod = card['inherited']['0.05'] - own['inherited'], card['left']['0.05'] - own['left'], card['produced_margin_adj']
    if inh < 1000 or inh < 2 * (abs(prod) + max(left, 0)):
        return None
    players = [x for x in card['inherited_list'] if x['kind'] == 'player' and x['value'] > 0]
    top, run = [], 0.0
    for x in players[:3]:
        if top and (x['value'] < 0.25 * players[0]['value'] or run >= 0.6 * inh):
            break
        top.append(x['label']); run += x['value']
    if not top:
        return None
    names = top[0] if len(top) == 1 else ', '.join(top[:-1]) + ' and ' + top[-1]
    last = name.split()[-1]
    return f"{last} inherited {names}; this number credits only what he added beyond the roster he took over."


def spans(ys):
    out, run = [], []
    for y in sorted(ys):
        if run and y == run[-1] + 1:
            run.append(y)
        else:
            if run:
                out.append(run)
            run = [y]
    if run:
        out.append(run)
    parts = [str(r[0]) if len(r) == 1 else f'{r[0]}-{r[-1]}' for r in out]
    return parts[0] if len(parts) == 1 else ', '.join(parts[:-1]) + ' and ' + parts[-1]


def board_years():
    import consensus
    return spans(int(y) for y, b in consensus.BOARDS.items() if b['n_sources'] >= 2)


def board_sources():
    import consensus
    n = collections.Counter(s for b in consensus.BOARDS.values() if b['n_sources'] >= 2 for s in b['sources'])
    return ', '.join(f'{s} ({c})' for s, c in n.most_common())


# ---------------------------------------------------------------- active: today's roster and picks
LAST_IN = {}
for e in sorted(GR.E, key=lambda e: e['date']):
    if e['to'] not in ('POOL', 'RETIRED', 'DRAFT', 'OPENING'):
        LAST_IN[(e['asset'], e['to'])] = e['date']


def built_share(sp):
    y = GR.NOW_SEASON
    tot, mine, rows = 0.0, 0.0, []
    for (pid, yy), sh in GR.SHARE.items():
        if yy != y or sp['team'] not in sh:
            continue
        aid = next((a for a in GR.PID2AID.get(pid, [])), None) if hasattr(GR, 'PID2AID') else None
        w = sh[sp['team']]
        tot += w
        came = LAST_IN.get((aid, sp['team'])) if aid else None
        if came and came >= sp['start']:
            mine += w
        rows.append((w, pid, came))
    return (round(mine / tot, 3) if tot else None), len(rows)


def main():
    CONTEXT = context.Context(D)
    os.makedirs(os.path.join(PUB, 'g'), exist_ok=True)
    os.makedirs(os.path.join(PUB, 'whatif'), exist_ok=True)
    os.makedirs(os.path.join(PUB, 'data'), exist_ok=True)
    if not hasattr(GR, 'PID2AID'):
        GR.PID2AID = collections.defaultdict(list)
        for a, x in GR.A.items():
            if x.get('kind') == 'player':
                p = GR.pid_of(a)
                if isinstance(p, int):
                    GR.PID2AID[p].append(a)
    ranked = [r for r in SP if r['ranked']]
    vals_all = sorted(r['gm_value_added'][K] for r in ranked)
    vals_act = sorted(r['gm_value_added'][K] for r in ranked if r['active'])
    vals_blend = sorted(r['blended'] for r in ranked)
    vals_titles = sorted(r['titles_added'] for r in ranked)
    pct = lambda v, xs: round(100 * bisect.bisect_left(xs, v) / max(1, len(xs) - 1))
    by_person = collections.defaultdict(list)
    for r in SP:
        by_person[r['person_id']].append(r)
    # decisions credited, by person
    dec_by = collections.defaultdict(list)
    for d in D:
        for p in d['credit']['people']:
            pid = TID.get(p['tenure_id'], {}).get('person_id', p['tenure_id'])
            dec_by[pid].append((d, p['weight']))
    # habits, finished seasons only (habits.py); and how each player reached the team that holds him
    did_what = {}
    for r in SP:
        n_ = collections.defaultdict(collections.Counter)
        for d, w in dec_by[r['person_id']]:
            if d['team'] == r['team'] and r['start'] <= d['agreed'] <= (r['end'] or GR.TODAY):
                for h, k in habits.counts(d, GR.A).items():
                    n_[GR.season_of(d['agreed'])][h] += k * w
        did_what[(r['person_id'], r['team'], r['start'])] = {'shares': {y: sh for y, sh, _ in spell_seasons(r) if y <= TC.LAST_PLAYED}, 'counts': n_}
    HABITS, n_habits = habits.habits(did_what)
    ARR = habits.arrivals(GR.E, GR.A)
    STYLES = PX.roster_style({k: (k[1], v['shares']) for k, v in did_what.items()}, PX.team_styles(ARR))
    DRAFTED = collections.defaultdict(list)                   # every pick of a draft: his position and age
    for d in D:
        if d['type'] == 'draft':
            DRAFTED[int(d['date'][:4])].append(PX.drafted_as(d.get('player_id'), int(d['date'][:4])))
    CLASSES = PX.draft_classes(D)
    bad = PX.check_honors(PX.HONORS, TC.LAST_PLAYED)
    if bad:
        raise SystemExit(f'the season honours are not whole: {bad[:5]}')
    # portfolio queries, one pass
    q = []
    for r in SP:
        q += [(x, r['team']) for x in portfolio_dates(r)] + [(x, r['team']) for s_ in r['valued_on'].values() for x, _ in s_]
    # every team's books on the two days each season is read (season_ranks.py), and what each holds today (pickledger.py)
    floor = season_floor()
    edge_days = sorted({(d, t) for t, y in floor for d in season_ranks.edges(y, GR.NOW_SEASON, GR.TODAY, gm5.finished)})
    H = gm5.holdings(q + edge_days + [(GR.TODAY, t) for t in gm5.TEAMS_NOW])
    print('portfolio holdings', len(H), flush=True)
    worth_on = {}

    def valued(d, team):                              # value_of, once a day and team: the portfolio and the season ranks share it
        if (d, team) not in worth_on:
            worth_on[(d, team)] = value_of(H[(d, team)], d, team)
        return worth_on[(d, team)]
    SEASON_ROWS = season_ranking(floor, {(t, d): round(sum(v for v, a in valued(d, t)), 1) for d, t in edge_days})
    PICKS = pick_ledger({t: H[(GR.TODAY, t)] for t in gm5.TEAMS_NOW})
    owned = lambda t: [dict(asset_ref(a), value=v) for v, a in value_of(H[(GR.TODAY, t)], GR.TODAY, t, whole=True) if a.startswith('pick:')]
    # all thirty teams' books, for tests_pickledger.py: a team between GMs has no card to carry them (B643, Milwaukee in December 2026)
    json.dump(nba_codes({TCODE.canon(t): {'pick_ledger': v, 'picks_owned': owned(t)} for t, v in PICKS.items()}, 'pick_ledgers.json'), open(os.path.join(OUT, 'pick_ledgers.json'), 'w'), default=str)
    VACANT_NOW = json.load(open(os.path.join(OUT, 'credit_gate.json')))['vacant_now']
    # What if: each move's part of the score (whatif.py); the best and worst of them open his page and his line on the boards
    words = {d['decision_id']: (move_short(d), decision_label(d)) for d in D if d.get('decision_id')}
    what = whatif.pages(words, lambda r: f"{TCODE.canon(r['team'])}|{shown_start(r)}")

    def top_moves(r, side=None):
        w = what.get(r['person_id'], {}).get('jobs', {}).get(f"{TCODE.canon(r['team'])}|{shown_start(r)}")
        full = lambda x: {'date': w['moves'][x[0]]['d'], 'type': w['moves'][x[0]]['t'], 'label': w['moves'][x[0]].get('f') or w['moves'][x[0]]['l'], 'short': w['moves'][x[0]]['l'], 'points': x[1], 'titles': x[2], 'ahead': x[3], 'titles_ahead': x[4]}
        return w and {k: [full(x) for x in w['top'][k]] for k in ('best', 'worst')}

    def view_moves(r):
        """{view: [his best move, his worst]} in a few words, by each way of ranking GMs (whatif.views): his line on the boards."""
        w = what.get(r['person_id'], {}).get('jobs', {}).get(f"{TCODE.canon(r['team'])}|{shown_start(r)}")
        return {v: [None if i is None else w['moves'][i]['l'] for i in x] for v, x in w['views'].items()} if w else {}

    people = []
    for pid, spells in sorted(by_person.items(), key=lambda x: x[1][0]['person']):
        name = spells[0]['person']
        cards = []
        for r in sorted(spells, key=lambda r: r['start']):
            key = (r['person_id'], r['team'], r['start'])
            det = DET.get(key, {})
            ranked_ = r['ranked']
            card = {k: r[k] for k in ('team', 'start', 'end', 'active', 'seasons', 'ranked', 'seasons_counted', 'short', 'rank_note', 'early_era', 'valued_on', 'n_decisions', 'shared', 'gm_value_added', 'gm_value_added_player',
                                      'gm_value_added_per_season', 'produced_margin_adj', 'produced_above_average', 'inherited', 'left', 'luck_gap',
                                      'gm_value_added_turned_out', 'inherited_turned_out', 'left_turned_out', 'headline_basis',
                                      'gm_value_added_at_time', 'inherited_at_time', 'left_at_time', 'on_the_day', 'pick_luck', 'pick_luck_most', 'lottery_luck', 'titles_pick_luck', 'payroll', 'payroll_by_season',
                                      'titles_added', 'titles_added_at_time', 'titles_added_turned_out', 'titles_produced_above_average', 'titles_expected', 'titles_won', 'titles_team_won',
                                      'playoff_luck', 'titles_inherited', 'titles_left', 'titles_inherited_at_time', 'titles_left_at_time', 'blended', 'titles_by_season') if k in r}
            if shown_start(r) != r['start']:
                card['start'], card['credited_from'] = shown_start(r), r['start']
            card['blended_at_time'] = blend(r['gm_value_added_at_time'][K], r['titles_added_at_time'])
            card['pct_blended'] = pct(r['blended'], vals_blend) if ranked_ else None
            card['pct_titles'] = pct(r['titles_added'], vals_titles) if ranked_ else None
            card['pct_all'] = pct(r['gm_value_added'][K], vals_all) if ranked_ else None
            card['pct_active'] = pct(r['gm_value_added'][K], vals_act) if ranked_ and r['active'] else None
            card['detail'] = det
            # shared credit and under records inside the spell
            end = r['end'] or GR.TODAY
            card['team_name'] = spell_team_name(r['team'], r['start'], r['end'])
            card['team_era'] = TCODE.era_span(r['team'], r['start'], r['end'])     # B39: SEA, not OKC, for the Sonics years
            card['splits'] = [{'from': s['from'], 'to': s['to'], 'people': [(p['person'], p['weight']) for p in s['people']], 'why': s.get('split'), 'source': s.get('source')}
                              for s in CRED.get(r['team'], []) if s['to'] >= r['start'] and s['from'] <= end and len(s['people']) > 1]
            card['leads_over'] = sorted({u['person'] for u in UNDER if u['team'] == r['team'] and u['under'] == name and u['to'] >= r['start'] and u['from'] <= end})
            # portfolio
            series = []
            for x in portfolio_dates(r):
                held = valued(x, r['team'])
                series.append({'date': x, 'value': round(sum(v for v, a in held), 1), 'players': round(sum(v for v, a in held if a.startswith('player:')), 1),
                               'picks': round(sum(v for v, a in held if not a.startswith('player:')), 1), 'top': [asset_label(a) for v, a in held[:4]]})
            card['portfolio'] = series
            card['rosters'] = PX.rosters(portfolio_dates(r), H, r['team'], ARR, valued, asset_label, pid_num)
            card['roster_style'] = STYLES.get(key)
            last = portfolio_dates(r)[-1]
            # the lists, on the day the value is taken (his first handover in, his last out) and on the headline's basis:
            # half as it looked that day and half as it turned out, or today's projection for what a GM still in office holds (value_counted)
            card['lists_on'], own = {}, {}
            for side in ('inherited', 'left'):              # the day most of it changed hands (a tie: the last)
                fn = value_of if r['active'] and side == 'left' else value_counted
                ev = sorted(r['valued_on'][side], key=lambda x: (round(x[1], 2), x[0]))[-1:]
                card[f'{side}_list'] = []
                own[side] = sum(w_ * v for d_, w_ in r['valued_on'][side] for v, a in fn(H[(d_, r['team'])], d_, r['team']) if gm5.own_unmoved(a, d_))
                for d_, w_ in ev:
                    card['lists_on'][side] = {'date': d_, 'share': w_, 'others': [x for x in r['valued_on'][side] if x[0] != d_]}
                    vals = fn(H[(d_, r['team'])], d_, r['team'])
                    card[f'{side}_list'] = [dict(asset_ref(a), value=v, years_of_control=gm5.CM.contract(a, r['team'], d_)[0] if a.startswith('player:') else None)
                                            for v, a in vals[:20] + [x for x in vals[20:] if x[0] < 0]]      # what the team owes counts too, so it is always listed
            card['inherited_note'] = inherited_note(name, card, own)
            # how the roster he left (or holds) was put together: every asset held that day, by how the team got it
            if r['valued_on']['left']:
                day = card['lists_on']['left']['date']
                for x in card['left_list']:
                    how = habits.arrival(ARR, x['id'], r['team'], day) if x['kind'] == 'player' else None
                    x['how'], x['since'] = how or (None, None)
                mix = collections.Counter()
                for v, a in fn(H[(day, r['team'])], day, r['team']):
                    if v > 0 or a.startswith('owe:'):       # (a right the team owes comes off its picks)
                        mix['picks' if not a.startswith('player:') else (habits.arrival(ARR, a, r['team'], day) or ('other',))[0]] += v
                card['built'] = {k: round(v, 1) for k, v in mix.items()}
            card['habits'] = HABITS.get(key)
            card['books'] = PX.books(r['team'], [y for y, _, _ in spell_seasons(r) if y <= TC.LAST_PLAYED])
            card['title_seasons'] = [[y, card_e, TODDS['seasons'].get(season_label(y), {}).get('champion') == r['team'], round(sh, 3)] for y, sh, _ in spell_seasons(r) for card_e in [season_titles(r['team'], y, 1.0)[0]] if card_e is not None]
            card['context'] = CONTEXT.of(r['team'], r['start'], r['active'])
            card['penalties'] = [penalty_card(p) for p in PENALTIES if p['person_id'] == pid and p['team'] == r['team'] and r['start'] <= p['date'] <= end]
            card['title_chances'] = {y: round(e, 4) for y, sh, _ in spell_seasons(r) for e in season_titles(r['team'], y, sh)[:1] if e is not None}
            decs = [(d, w) for d, w in dec_by[pid] if d['team'] == r['team'] and r['start'] <= d['agreed'] <= end]
            big = sorted([x for x in decs if x[0]['type'] in ('trade', 'sign-and-trade', 'draft')], key=lambda x: -abs((x[0]['turned_out'] or 0) * x[1]))[:6]
            card['big_moves'] = [{'id': did(d), 'date': d['agreed'], 'label': decision_label(d), 'at_time': d['at_time'], 'turned_out': d['turned_out'], 'turned_out_note': d.get('turned_out_note'), 'weight': w, **after_pay(d),
                                  'titles_at_time': d.get('titles_at_time'), 'titles_turned_out': d.get('titles_turned_out'), 'won': titles_with(d), 'blended': blend(d['turned_out'], d.get('titles_turned_out')),
                                  'tree': move_tree(d), 'trail': move_trail(d)} for d, w in big]
            card['marks'] = [{'date': d['agreed'], 'label': decision_label(d)[:90], 'turned_out': round((d['turned_out'] or 0) * w, 1)} for d, w in
                             sorted(decs, key=lambda x: -abs((x[0]['turned_out'] or 0) * x[1]))[:10]]
            if r['active']:
                share, n = built_share(r)
                card['roster_built'] = share
                today = H.get((last, r['team'])) or []
                card['picks_owned'] = [dict(asset_ref(a), value=v) for v, a in value_of(today, last, r['team'], whole=True) if a.startswith('pick:')]
                card['pick_ledger'] = PICKS[r['team']]
            elif vacancy.just_left(r['team'], r['end'], r['active'], VACANT_NOW):
                card['pick_ledger'] = PICKS[r['team']]                # nobody in charge: the team's picks stay on the last card until there is
            ss = spell_seasons(r)
            card['season_ranks'] = season_ranks.card(SEASON_ROWS, r['team'], ss)
            card.update(SAL.spell(r, {y: sh for y, sh, _ in ss}, ss, decs))      # payroll, tax, dead money, value per dollar, cap management, cap outlook: null until 1.1.0
            card['tax_line'] = tax_line(r, decs)
            if card['tax_line']:
                card['tax_paid'] = card['tax_line']['tax_paid']          # every billed season, not only those whose every salary is on file
            card['top_moves'] = top_moves(r)
            card['report'] = scouting(name, r, card, det, decs)
            card['report_parts'] = report_parts(name, r, card, det, decs)
            card['draft_mix'] = PX.draft_mix([(int(d['date'][:4]), PX.drafted_as(d.get('player_id'), int(d['date'][:4]))) for d, _ in decs if d['type'] == 'draft'], DRAFTED)
            card['draft_classes'] = {y: c for y, c in sorted((int(d['date'][:4]), CLASSES.get((d['team'], int(d['date'][:4])))) for d, _ in decs if d['type'] == 'draft') if c}
            cards.append(card)
        log = [{'id': did(d), 'date': d['agreed'], 'official': d['date'], 'type': d['type'], 'team': d['team'], 'team_name': team_name(d['team'], d['agreed']), 'label': decision_label(d), 'weight': w,
                'source_text': d.get('text'), **beside(d), 'at_time': d['at_time'], 'turned_out': d['turned_out'], 'at_time_note': d.get('at_time_note'), 'low_confidence': d['low_confidence'],
                'models': d.get('models'), 'frozen_on': d.get('frozen_on'), 'grade_version': GR.VERSION, 'player_id': d.get('player_id') or pid_num(d.get('asset') or ''),
                'coach_id': d.get('coach_id'), 'in': deal_side(d, 'in'), 'out': deal_side(d, 'out'),
                'grade_label': d.get('grade_label'), 'best_available': d.get('best_available'), 'best_available_rank': d.get('best_available_rank'),
                **({'class_factor': d['class_factor']} if d.get('class_factor', 1) != 1 else {}),
                'consensus_rank': d.get('consensus_rank'), 'easy_pick': d.get('easy_pick'),
                **({'field_basis': d['field_basis'], 'field_average': d['field_average'], 'turned_out_field': d['turned_out_field'],
                    'slot_expected': d['slot_expected'], 'field': [f['player'] for f in d['field']]} if d.get('turned_out_field') is not None else {}),
                **after_pay(d), **move_tax(d),
                'titles_at_time': d.get('titles_at_time'), 'titles_turned_out': d.get('titles_turned_out'),
                **({'won': won} if (won := titles_with(d)) else {}),
                'blended_at_time': blend(d['at_time'], d.get('titles_at_time')), 'blended_turned_out': blend(d['turned_out'], d.get('titles_turned_out')), **SAL.decision(d)}
               for d, w in sorted(dec_by[pid], key=lambda x: x[0]['agreed'])]
        log = sorted(log + [penalty_row(p) for p in PENALTIES if p['person_id'] == pid], key=lambda x: x['date'])
        coach = next((t.get('coach_id') for t in TEN if t['person_id'] == pid and t.get('coach_id')), None)
        g = {'id': pid, 'name': name, 'coach_id': coach, 'spells': cards, 'decisions': log,
             'under': [dict(u, team_name=spell_team_name(u['team'], u['from'], u.get('to'))) for u in UNDER if u['person'] == name], 'tree': [e for e in TREE if name in (e['junior'], e['senior'])], 'version': VERSION}
        early = {did(d): d['turned_out_note'] for d, w in dec_by[pid] if d.get('turned_out_note')}
        for x in log:                                 # B36: "too early" where a draft class has not finished its first season
            if x['id'] in early:
                x['turned_out_note'] = early[x['id']]
        dump(g, os.path.join(PUB, 'g', f'{safe(pid)}.json'))
        people.append({'id': pid, 'file': safe(pid), 'name': name, 'active': any(c['active'] for c in cards), 'coach_id': coach, 'photo': photo(safe(pid)),
                       'spells': [{k: c[k] for k in ('team', 'team_name', 'team_era', 'start', 'end', 'active', 'seasons', 'ranked', 'pct_all', 'pct_active', 'gm_value_added_per_season', 'early_era', 'shared')}
                                  | {'gva': c['gm_value_added'][K], 'player_line': c['gm_value_added_player'][K], 'titles_added': c['titles_added'], 'blended': c['blended'],
                                     'pct_blended': c['pct_blended'], 'title_chances': c['title_chances']} for c in cards]})
    # boards
    def board(rows):
        rows = sorted(rows, key=lambda r: -r['blended'])       # ranked by the blend at the default
        return [{'id': r['person_id'], 'file': safe(r['person_id']), 'name': r['person'], 'team': r['team'], 'team_name': spell_team_name(r['team'], r['start'], r['end']), 'team_era': TCODE.era_span(r['team'], r['start'], r['end']), 'start': shown_start(r), 'end': r['end'], 'seasons': r['seasons'], 'short': r['short'],
                 'gva': r['gm_value_added'][K], 'per_season': round(r['gm_value_added'][K] / max(r['seasons'], 0.25), 1), 'player_line': r['gm_value_added_player'][K],
                 # [wins added in points, titles added] the other two ways the page ranks by: his moves as projected on the day each was made
                 # (day_grades.py; None with too many from before there are projections), and the score with every roster as it turned out
                 'at_time': [r['on_the_day']['points'], r['on_the_day']['titles']] if r['on_the_day']['ranked'] else None, 'at_by': r['on_the_day']['by'], 'turned_out': [r['gm_value_added_turned_out'][K], r['titles_added_turned_out']],
                 'basis': r['headline_basis'], 'rates': r['gm_value_added'], 'pct_all': pct(r['gm_value_added'][K], vals_all),
                 'active': r['active'], 'titles_added': r['titles_added'], 'titles_won': r['titles_won'], 'titles_expected': r['titles_expected'],
                 'playoff_luck': r['playoff_luck'], 'blended': r['blended'],
                 'moves': view_moves(r)} for r in rows]

    def unranked_board(rows):
        # in charge with no games and no moves: listed apart with no percentile, since there is nothing of his to rank
        return [{'id': r['person_id'], 'file': safe(r['person_id']), 'name': r['person'], 'team': r['team'], 'team_name': spell_team_name(r['team'], r['start'], r['end']),
                 'team_era': TCODE.era_span(r['team'], r['start'], r['end']), 'start': shown_start(r), 'end': r['end'], 'seasons': r['seasons'], 'seasons_counted': r['seasons_counted'],
                 'rank_note': r['rank_note'], 'active': r['active'], 'gva': r['gm_value_added'][K], 'blended': r['blended']}
                for r in sorted(rows, key=lambda r: (not r['active'], -(r['seasons_counted'] or 0), r['person']))]
    skills = {}
    for sk, label in SKILL_LABEL.items():
        rows = []
        for r in ranked:
            det = DET.get((r['person_id'], r['team'], r['start']), {})
            v = skill_total(sk, det)
            if v is not None:
                rows.append({'id': r['person_id'], 'file': safe(r['person_id']), 'name': r['person'], 'team': r['team'], 'team_name': spell_team_name(r['team'], r['start'], r['end']), 'team_era': TCODE.era_span(r['team'], r['start'], r['end']), 'start': shown_start(r), 'end': r['end'], 'active': r['active'], 'value': v}
                            | ({'at_time': det['trades']['at_time'], 'n': det['trades']['n'], 'seasons': r['seasons']} if sk == 'trades' else {}))
        skills[sk] = {'label': label, 'verdict': verdict(sk), 'rows': sorted(rows, key=lambda x: -x['value'])}
    # each skill a season, over every spell of two or more finished seasons: the lines behind a GM's own on his page
    spread = {k: sorted(round(v / max(r['seasons'], 0.5), 1) for r in ranked if not r['short'] for v in [f(DET.get((r['person_id'], r['team'], r['start']), {}))]
                        if v is not None and not (k == 'coach' and (r['end'] or '9') < COACH_FROM)) for k, f in SPREAD.items()}
    # his luck, in all, beside every ranked job's
    luck = {k: sorted(round(v, 3) for r in ranked for v in [f(r, DET.get((r['person_id'], r['team'], r['start']), {}).get('luck') or {})] if v is not None) for k, f in LUCK_OF.items()}
    passes, repeating = REPEAT_PASSES, REPEATING
    live = {did(d) for d in D}
    bad = [f'{o} -> {n}' for o, n in MOVED.items() if n not in live] + [f'{o} is a live id again' for o in MOVED if o in live]
    if bad:
        raise SystemExit('decision_ids_moved.json: ' + '; '.join(bad))
    through = max(d['date'] for d in D)
    games_through = max(d for v in gm5.G.values() for ds in v.values() for d in ds if d <= GR.TODAY)
    for f in os.listdir(os.path.join(PUB, 'g')):       # a card from an earlier build whose GM has a new id is nobody's page
        if f.endswith('.json.gz') and f[:-8] not in {p['file'] for p in people}:
            os.remove(os.path.join(PUB, 'g', f))
    # What if: a file a GM, read when that tab opens
    for pid, w in what.items():
        dump(w, os.path.join(PUB, 'whatif', f'{safe(pid)}.json'))
    for f in os.listdir(os.path.join(PUB, 'whatif')):
        if f.endswith('.json.gz') and f[:-8] not in {safe(x) for x in what}:
            os.remove(os.path.join(PUB, 'whatif', f))
    dump(class_outlook.build(GR), os.path.join(PUB, 'class-outlook.json'))        # beside the future picks, in no grade
    idx = {'meta': {'version': VERSION, 'team_aliases': TCODE.ALIASES, 'generated': dt.datetime.utcnow().isoformat(timespec='seconds') + 'Z', 'through': through, 'games_through': games_through,
                    'grade_version': GR.VERSION, 'moved_ids': MOVED, 'known_gaps': json.load(open(os.path.join(OUT, 'conservation.json'))).get('known', []), 'value_per_margin_point': round(gm5.ADJ_TO_VALUE, 1), 'apron_cost': {k: round(v, 1) for k, v in apron_cost.main().items()}, 'points_per_win': GR.POINTS_PER_WIN,
                    'pool_all': f'every GM spell, 1979-80 to {season_label(GR.NOW_SEASON)} ({len(vals_all)} spells; each on what it has done, or has so far)',
                    'pool_active': f'GMs in office now ({len(vals_act)})',
                    'open_vacancies': VACANT_NOW, 'open_job_picks': True,        # teams between GMs today: no card is in office there, and the checks expect none (B643); its last card carries the picks
                    'headline_rule': 'what the team did, plus what he left less what he took over, each half as it looked that day and half as it has turned out (what a GM in office holds is on projection), less the luck of the lottery and of picks anyone would have made, less what the contracts he signed cost above the league\'s average (from 2005-06)',
                    'discount_implied': None if DISCOUNT_IMPLIED is None else round(DISCOUNT_IMPLIED, 3), 'discount_trades': DISCOUNT_N,
                    'repeating_skills': repeating, 'repeat_tests_passed': passes, 'repeat_sentence': repeat_sentence(), 'min_seasons': gm5.MIN_SEASONS,
                    'first_pick_curve_drafts': '%d-%s' % (FIRST_CURVE['drafts'][0], str(FIRST_CURVE['drafts'][-1])[2:]),
                    'deadlines': {str(y): d for y, d in sorted(gm5_detail.DEADLINE.items())}, 'notes': NOTES,
                    'roster_style': PX.STYLE,
                    'habits': {'kinds': dict(habits.KINDS), 'spells': n_habits, 'min_seasons': habits.MIN_SHARE, 'through': season_label(TC.LAST_PLAYED)},
                    'board_drafts': board_years(), 'board_sources': board_sources(), 'salaries': SAL.meta(), 'changelog': CHANGELOG,
                    'titles': {'lambda': LAM, 'wins_per_title': round(LAM / GR.POINTS_PER_WIN, 1), 'corr_points_titles': TMETA['corr_points_titles'],
                               'rule': TMETA['rule'], 'top_heavy_used': TODDS['top_heavy_used'], 'brier_skill_vs_best_record': _skill(), 'calibration': _calib(),
                               'seasons': f"{min(TODDS['seasons'])} to {max(TODDS['seasons'])}"}},
           'people': people, 'boards': {'all': board(ranked), 'active': board([r for r in ranked if r['active']])},
           # B38: apart from `boards`, which hold ranked spells only (the page, the connector and check:savant-gm rank them)
           'unranked': unranked_board([r for r in SP if not r['ranked']]), 'skills': skills, 'spread': spread, 'luck': luck,
           'repeatability': {k: {kk: vv for kk, vv in v.items()} for k, v in REP['results'].items()}, 'tree': TREE}
    # `generated` is when this content was made: a rebuild that changes nothing else keeps the old stamp, so the file
    # stays byte-identical and a refresh with no news commits nothing (Nov 25, 2026)
    try:
        with gzip.open(os.path.join(PUB, 'index.json.gz'), 'rt', encoding='utf8') as f:
            old = json.load(f)
        new = json.loads(json.dumps(idx, default=str, ensure_ascii=False))      # as it will be written
        new['meta']['generated'] = old['meta']['generated']
        if old['meta'].get('generated') and new == old:
            idx['meta']['generated'] = old['meta']['generated']
    except (OSError, ValueError, KeyError):
        pass
    dump(idx, os.path.join(PUB, 'index.json'))
    dump(tradeweb.build(sys.modules[__name__]), os.path.join(PUB, 'web.json'))
    print('people', len(people), '| through', through, flush=True)
    dataroom(dec_by)


PHOTOS = os.path.join(ROOT, 'public', 'gm-photos')


def photo(file):
    """A photo Adam has added to public/gm-photos/ (<gm id>.jpg/.png/.webp), shown only with its credit line in
    public/gm-photos/credits.json ({"<file name>": "credit"}). Nothing is ever fetched; no file means the monogram."""
    try:
        credits = json.load(open(os.path.join(PHOTOS, 'credits.json')))
    except (OSError, ValueError):
        credits = {}
    for ext in ('jpg', 'jpeg', 'png', 'webp'):
        f = f'{file}.{ext}'
        if os.path.exists(os.path.join(PHOTOS, f)):
            if credits.get(f):
                return {'src': f'/gm-photos/{f}', 'credit': credits[f]}
            print(f'photo {f} has no credit line in gm-photos/credits.json: not shown', flush=True)
    return None


def safe(pid):
    return re.sub(r'[^A-Za-z0-9_-]+', '_', pid)


def skill_total(sk, det):
    if not det:
        return None
    return {'drafting': det['drafting']['over_slot'] if det['drafting']['picks'] else None, 'second-round finds': det['drafting']['second_round_finds'] if det['drafting']['picks'] else None,
            'trades': det['trades']['turned_out'] if det['trades']['n'] else None, 'free agency': det['free_agency']['stars'] + det['free_agency']['role'],
            'role players': det['role_players'], 're-signing and extensions': det['re_signing'], 'coach hiring': det['coach_hiring'],
            'free agency against cost': (det.get('cost') or {}).get('fa'), 're-signing against cost': (det.get('cost') or {}).get('resign'),
            'holding': det['holding']['turned_out'] if det.get('holding', {}).get('holds') else None,
            'deviation success': det['draft_style']['deviation_value'] if (det.get('draft_style') or {}).get('deviations') else None,
            'fit picks': det['draft_style']['fit']['value_vs_field'] if (det.get('draft_style') or {}).get('fit', {}).get('n') else None}.get(sk)


def _in(*path):
    """A reader of one number in a spell's detail; None where the spell has no graded decisions."""
    def f(det):
        for k in path:
            det = (det or {}).get(k)
        return det
    return f


COACH_FROM = '2002-07-01'      # coach hiring is scored from 2002-03: a job over by then has no number, not a zero
SPREAD = {'drafting': _in('drafting', 'over_slot'), 'second_round': _in('drafting', 'second_round_finds'), 'undrafted': _in('undrafted_finds'), 'trades': _in('trades', 'turned_out'),
          'fa': lambda det: det['free_agency']['stars'] + det['free_agency']['role'] if det.get('free_agency') else None, 'role': _in('role_players'),
          'development': _in('development', 'value_over_projection'), 'holding': _in('holding', 'turned_out'), 'coach': _in('coach_hiring'), 'resign': _in('re_signing')}

LUCK_OF = {'playoff': lambda r, L: r['playoff_luck'], 'lottery': lambda r, L: r['lottery_luck'][K] if r.get('lottery_luck') else None,
           'obvious': lambda r, L: r['pick_luck'][K] - r['lottery_luck'][K] if r.get('lottery_luck') else None,
           'missed': lambda r, L: -abs(L['games_missed_value']) if L.get('games_missed_value') is not None else None, 'grades': lambda r, L: L.get('grade_gap')}


def beside(d):
    """What stands beside a trade's or a pick's grade on the page: the piece it is known by, what a drafted man did for the team, his position and age."""
    if d['type'] in ('trade', 'sign-and-trade'):
        v = PX.piece_values(d) or {}
        big = max((a for a in v if PX.player_of(a) and pid_num(PX.player_of(a))), key=lambda a: (abs(v[a]), a), default=None)
        return {'lead': {'player_id': pid_num(PX.player_of(big)), 'name': asset_label(PX.player_of(big))}} if big else {}
    if d['type'] == 'draft' and d.get('player_id'):
        a = f"player:{d['player_br']}"
        h = PX.highlights(a, d['team'], d['agreed'])
        return {**PX.drafted_as(d['player_id'], int(d['date'][:4])), **({'did': h} if h else {})}
    return {}


def deal_side(d, side):
    """The pieces one way in a deal, the ones that came to most first: each with what it was worth in hindsight and what the man did for the team that got him."""
    L = [asset_ref(a) for a in d.get(side, [])]
    if d['type'] not in ('trade', 'sign-and-trade'):
        return L
    v = PX.piece_values(d) or {}
    for x in L:
        if x['id'] in v:
            x['v'] = abs(v[x['id']]) if v[x['id']] == 0 else v[x['id']] * (1 if side == 'in' else -1)        # what the piece itself brought: a man sent off who did well is plus here
        p = PX.player_of(x['id'])
        if p and side == 'in' and (h := PX.highlights(p, d['team'], d['agreed'])):
            x['did'] = h
        if p and p != x['id']:
            x['became'] = asset_label(p)
    return sorted(L, key=lambda x: -abs(x.get('v') or 0))


def verdict(sk):
    r = REP['results'].get(f'{sk}|turned_out', {})
    v = r.get('verdict', 'not testable')
    if sk == 're-signing and extensions':
        n = sum(1 for t in ('date', 'oddeven', 'stakes', 'stake-weighted', 'spell') if (r.get(t) or {}).get('lo', -1) > 0)
        return f"repeats in {('no', 'one', 'two', 'three', 'four', 'five')[n]} of five tests, which likely reflects having stars to re-sign: no percentile: " + ("against cost it repeats" if (REP['results'].get('re-signing against cost|turned_out') or {}).get('verdict', '').startswith('skill') else "against cost it does not repeat")
    return 'describes what happened (does not repeat)' if not v.startswith('skill') else v


def rnd(v):
    """Rounded as the page and the connector round (JavaScript's Math.round: halves up). Python's half-to-even printed
    Presti's trades (-385.5) as -386 in this report and -385 beside it (B37, Dec 2026)."""
    return math.floor(v + 0.5)


def wins(v, sign='+'):
    """Points as wins, the way the page prints them (app.js, sgn): one decimal under ten."""
    w = abs(v) / GR.POINTS_PER_WIN
    t = f'{rnd(w):,d}' if w >= 9.95 else f'{rnd(w * 10) / 10:.1f}'
    return t if not sign or t == '0.0' else ('+' if v > 0 else '-') + t


def spell_seasons(r):
    """[(season, his share of its games, production in points: luck-adjusted margin x value per point x share, and the part of the season played so far)]"""
    segs = sorted((sg['from'], sg['to'], p['weight']) for sg in CRED.get(r['team'], []) for p in sg['people']
                  if TID.get(p['tenure_id'], {}).get('person_id', p['tenure_id']) == r['person_id'] and sg['to'] >= r['start'] and sg['from'] <= (r['end'] or GR.TODAY))
    out = []
    for y in range(GR.season_of(r['start']), min(GR.season_of(r['end'] or GR.TODAY), GR.NOW_SEASON) + 1):
        dates = gm5.season_games(r['team'], y)
        if not dates or not segs:
            continue
        share = sum(gm5.weight_on(segs, x) for x in dates) / len(dates)
        if share > 0:
            out.append((y, share, gm5.ADJ.get((r['team'], y), 0) * gm5.ADJ_TO_VALUE * gm5.played_share(r['team'], y) * share))
    return out


def worst_stretch(seasons):
    """The longest run (two or more) of consecutive seasons with negative production, and what it cost."""
    best, cur = None, []
    for y, sh, pm in seasons + [(None, 0, 1)]:
        if pm < 0 and (not cur or y == cur[-1][0] + 1):
            cur.append((y, pm))
            continue
        if len(cur) >= 2 and (best is None or sum(p for _, p in cur) < sum(p for _, p in best)):
            best = cur
        cur = [(y, pm)] if pm < 0 else []
    return best


def scouting(name, r, card, det, decs):
    """A short report written from the numbers, rebuilt with every refresh."""
    last = name.split()[-1]
    s = []
    gva, ps = r['gm_value_added'][K], r['gm_value_added_per_season']
    span = f"{r['start'][:4]}–{(r['end'] or 'today')[:4] if r['end'] else 'today'}"
    ran = TCODE.era_span(r['team'], r['start'], r['end'])             # B39: "ran SEA 1986–1994", not "ran OKC"
    if r['ranked']:
        pool = [x for x in SP if x['ranked']]
        rank = 1 + sum(1 for x in pool if x['blended'] > r['blended'])
        s.append(f"{name} ran {ran} {span} and added {wins(gva)} wins ({wins(ps)} a season) and {r['titles_added']:+z.2f} titles against an average GM in his seat, "
                 f"{ordinal(rank)} of {len(pool)} GM jobs on the two together.")
    else:
        s.append(f"{name} ran {ran} {span}: {r['rank_note']}, so there is nothing of his to rank.")
    prod, net = r['produced_margin_adj'], r['left'][K] - r['inherited'][K]
    if abs(prod) > abs(net):
        s.append(f"Most of it is what the team did on the floor while he ran it ({wins(prod)} wins on luck-adjusted margin); what he {'holds today' if r['active'] else 'left'} against what he inherited adds {wins(net)}.")
    else:
        s.append(f"Most of it is the roster: {wins(r['left'][K], '')} wins {'on the books today' if r['active'] else 'left'} against {wins(r['inherited'][K], '')} inherited ({wins(net)}), with {wins(prod)} from the team's luck-adjusted margin.")
    lk = r['pick_luck'][K]
    if abs(lk) >= 3 * GR.POINTS_PER_WIN:
        s.append(f"The lottery and picks any GM would have made {'brought him' if lk > 0 else 'cost him'} {wins(abs(lk), '')} wins{f", mostly {r['pick_luck_most']['player']}" if r.get('pick_luck_most') else ''}, which are {'taken out' if lk > 0 else 'given back'}.")
    pay = r['payroll']
    if abs(pay) >= 3 * GR.POINTS_PER_WIN:
        s.append(f"The contracts he signed cost {'more' if pay > 0 else 'less'} than the league's average by what {wins(abs(pay), '')} wins cost, which {'come off' if pay > 0 else 'are added to'} his score.")
    won, exp = r.get('titles_won', 0), r.get('titles_expected', 0)
    if won >= 0.5 or exp >= 0.05:
        wn = f"{won:.0f}" if abs(won - round(won)) < 0.05 else f"{won:.1f}"
        tw = r.get('titles_team_won') or 0
        # B37 (Dec 2026): "His teams won 3 titles" for Popovich, whose Spurs won 5: 3 is his credited share (shared credit)
        won_s = (f"His teams won {tw} title{'s' if tw != 1 else ''}; he is credited with {wn} of them (shared credit)" if tw > won + 0.05
                 else f"His teams won {wn} title{'s' if wn != '1' else ''}")
        s.append(f"{won_s}, against {exp:.1f} expected (playoff luck {r['playoff_luck']:+.1f}).")
    if r['ranked'] and (card['pct_blended'] or 0) <= 25 and won >= 1:
        il = card.get('inherited_list', [])
        inh = [a['label'] for a in il[:3] if il and a['value'] >= max(500, 0.2 * il[0]['value'])]
        ws = worst_stretch(spell_seasons(r))
        why = []
        if inh and r['inherited'][K] > 2000:
            why.append(f"he inherited {' and '.join(inh)}, which counts against him ({wins(r['inherited'][K], '')} wins in all)")
        if ws:
            why.append(f"his teams from {season_label(ws[0][0])} to {season_label(ws[-1][0])} played below average ({wins(sum(p for _, p in ws))} wins)")
        if why:
            s.append(f"The low rank despite the title{'s' if won >= 1.5 else ''}: {'; and '.join(why)}.")
    if det:
        dr, tr = det['drafting'], det['trades']
        if dr['picks'] >= 5:
            s.append(f"His {dr['picks']} picks came out {wins(dr['over_slot'])} wins against their slots" + (f"; the one that got away was {dr['passed_on'][0]['passed_on']}, taken {ordinal(dr['passed_on'][0]['their_slot'])}, after {last} chose {dr['passed_on'][0]['took']}." if dr.get('passed_on') else '.'))
        if tr['n'] >= 5:
            s.append(f"His {tr['n']} trades graded {wins(tr['at_time'])} wins at the time and {wins(tr['turned_out'])} as they turned out.")
    for k, head in (('best', 'Best move'), ('worst', 'Costliest')):
        m = ((card.get('top_moves') or {}).get(k) or [None])[0]
        if m and abs(m['points'] + LAM * m['titles']) > 300:
            s.append(f"{head} ({m['date'][:4]}, {wins(m['points'])} wins and {m['titles']:+z.2f} titles so far): {m['label'].rstrip('.')}.")
    if card['splits']:
        # B37: "listed below" pointed at nothing wherever the report is read without the page (the connector): name them
        sp = card['splits']
        s.append('Part of the spell is shared credit: ' + '; '.join(
            f"{x['from'][:4]}–{x['to'][:4]}, " + ', '.join(f"{p} {rnd(w * 100)}%" for p, w in x['people']) for x in sp[:3])
            + (f'; and {len(sp) - 3} more' if len(sp) > 3 else '') + '.')
    if r['early_era']:
        s.append('Early era: some decisions here have no at-the-time grade.')
    s.append("This is the model's view, not a verdict.")
    return ' '.join(s)


def report_parts(name, r, card, det, decs):
    """The same report for the page, in short parts [[heading, text]], on the page's first view (how it aged)."""
    last, P = name.split()[-1], []
    add = lambda h, t: P.append([h, t])
    ran = spell_team_name(r['team'], r['start'], r['end'])
    span = f"{r['start'][:4]} to {(r['end'] or 'today')[:4] if r['end'] else 'today'}"
    if r['ranked']:
        hind = lambda x: x['gm_value_added_turned_out'][K] + LAM * x['titles_added_turned_out']
        order = sorted(sorted((x for x in SP if x['ranked']), key=lambda x: -x['blended']), key=lambda x: -hind(x))      # the page's order, level scores by the blend
        g = r['gm_value_added_turned_out'][K]
        add('In short', f"{ran}, {span}. {wins(g)} wins and {r['titles_added_turned_out']:+z.2f} titles against an average GM in the same seat: {ordinal(1 + next(i for i, x in enumerate(order) if x is r))} of {len(order)} GM jobs since 1979-80.")
    else:
        add('In short', f"{ran}, {span}: {r['rank_note']}, so there is nothing to rank.")
    prod, lef, inh = r['produced_margin_adj'], r['left_turned_out'][K], r['inherited_turned_out'][K]
    add('Where it came from', f"{wins(prod)} wins on the floor against an average team. Took over players and picks worth {wins(inh, '')} wins and {'holds' if r['active'] else 'left'} {wins(lef, '')}.")
    won, exp, team_won = r.get('titles_won') or 0, r.get('titles_expected') or 0, r.get('titles_team_won') or 0
    if won >= 0.5 or exp >= 0.05:
        w_ = f"{won:.0f}" if abs(won - round(won)) < 0.05 else f"{won:.1f}"
        add('Titles', (f"The team won {team_won}; {w_} of that is credited to {last}" if team_won > won + 0.05 else f"Won {w_}") + f", against {exp:.1f} expected.")
    lk, pay = r['pick_luck'][K], r['payroll']
    if abs(lk) >= 3 * GR.POINTS_PER_WIN:
        add('Draft luck', f"The lottery and picks any GM would have made {'brought' if lk > 0 else 'cost'} {wins(abs(lk), '')} wins{f", mostly {r['pick_luck_most']['player'].rstrip('.')}" if r.get('pick_luck_most') else ''}. That is {'taken out of' if lk > 0 else 'given back to'} the score.")
    if abs(pay) >= 3 * GR.POINTS_PER_WIN:
        add('Payroll', f"The contracts {last} signed cost {'more' if pay > 0 else 'less'} than the league's average, by what {wins(abs(pay), '')} wins cost. That {'comes off' if pay > 0 else 'is added to'} the score.")
    if r['ranked'] and (card['pct_blended'] or 0) <= 25 and won >= 1:
        ws, il = worst_stretch(spell_seasons(r)), card.get('inherited_list', [])
        men = [a['label'] for a in il[:3] if a['value'] >= max(500, 0.2 * il[0]['value'])]
        why = ([f"{' and '.join(men)} were already there, which counts against {last}" if len(men) > 1 else f"{men[0]} was already there, which counts against {last}"] if men and inh > 2000 else []) + \
              ([f"the teams from {season_label(ws[0][0])} to {season_label(ws[-1][0])} played below average ({wins(sum(p for _, p in ws))} wins)"] if ws else [])
        if why:
            t = '; and '.join(why)
            add('Why the rank is low', t[0].upper() + t[1:] + '.')
    if det:
        dr, tr = det['drafting'], det['trades']
        if dr['picks'] >= 5:
            q = (dr.get('passed_on') or [None])[0]
            add('Drafting', f"{dr['picks']} picks, {wins(dr['over_slot'])} wins against what their slots usually bring." + (f" The one that got away: {q['passed_on']}, taken {ordinal(q['their_slot'])} after {last} chose {q['took']} {ordinal(q['slot'])}." if q else ''))
        if tr['n'] >= 5:
            add('Trades', f"{tr['n']} trades: {wins(tr['at_time'])} wins as they looked on the day, {wins(tr['turned_out'])} on how they aged.")
    for k, head in (('best', 'Best move'), ('worst', 'Costliest move')):
        m = ((card.get('top_moves') or {}).get(k) or [None])[0]
        if m and abs(m['points'] + LAM * m['titles']) > 300:
            add(head, f"{m['date'][:4]}: {m['short'].rstrip('.')}. {wins(m['points'])} wins and {m['titles']:+z.2f} titles so far.")
    if card['splits']:
        sp = card['splits']
        add('Shared credit', '; '.join(f"{x['from'][:4]} to {x['to'][:4]}: " + ', '.join(f"{p} {rnd(w * 100)}%" for p, w in x['people']) for x in sp[:3]) + (f'; and {len(sp) - 3} more' if len(sp) > 3 else '') + '.')
    if r['early_era']:
        add('Early era', 'Some decisions here have no grade for how they looked at the time.')
    return P


PAY = json.load(open(os.path.join(OUT, 'trade_pay.json')))['trades'] if os.path.exists(os.path.join(OUT, 'trade_pay.json')) else {}


TAX = json.load(open(os.path.join(OUT, 'taxline.json'))) if os.path.exists(os.path.join(OUT, 'taxline.json')) else {'spells': {}, 'moves': {}}


def tax_line(r, decs):
    """A GM job's luxury tax and aprons (taxline.py): beside GM Value Added, never in it. None before 2005-06."""
    c = TAX['spells'].get(f"{r['person_id']}|{r['team']}|{r['start']}")
    if not c:
        return None
    by = {d['decision_id']: d for d, _ in decs}
    return {**c, 'moves': [{'id': did(by[i]), 'date': by[i]['agreed'], 'label': decision_label(by[i]), **TAX['moves'][i]} for i in c['moves'] if i in by]}


def move_tax(d):
    """What one trade or signing added to its season's luxury tax bill, or took off it; or why that is not known."""
    m = TAX['moves'].get(d['decision_id'])
    if not m:
        return {}
    return {'move_tax_note': m['note']} if 'note' in m else {'move_tax': m['tax'], 'move_tax_low': m['low'], 'move_tax_high': m['high'], 'move_tax_season': m['season']}


def after_pay(d):
    """A trade's grade after pay (trade_pay.py), beside its value grade; or why it has none."""
    p = PAY.get(d['decision_id'])
    if not p:
        return {}
    return {'after_pay_note': p['note']} if 'note' in p else {'after_pay_at_time': p['at_time'], 'after_pay': p['turned_out']}


def ordinal(n):
    if n is None:
        return '—'
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


# ---------------------------------------------------------------- Data Room
DICT = {
    'gm_tenures': ('one person in charge of one team, start to end. These are the dates of the job. The GM pages count the days he was credited with, which '
                   'can be fewer: the years under a president are the president\'s (Dave Wohl in Miami from September 1995, Bobby Webster in Toronto until 2025)', {
        'tenure_id': ('id', 'the tenure', 'this build'), 'person_id': ('id', 'the person', 'Basketball-Reference executive id, or ESPN / fact ids'), 'person': ('text', 'name', ''),
        'team': ('code', 'franchise (Charlotte 1988-2002 on New Orleans\' line)', ''), 'title': ('text', 'title held, when a source gives it', 'press releases, ESPN, Wikipedia'),
        'start': ('date', 'first day in the job', ''), 'start_precision': ('text', 'day, game, games, month, offseason, season or before coverage; estimated: a handover the sources do not date, credited from the day after the last head\'s last known day (B31, Dec 2026)', ''),
        'end': ('date', 'last day in the job (empty while active)', ''), 'end_precision': ('text', 'as start_precision; active (still in charge), successor (the day before his successor\'s dated start), announced (a departure announced earlier, on the day it took effect), estimated (the job was then empty, sourced; his last day itself is not known)', ''), 'role': ('text', 'lead, shared or under only', ''),
        'confidence': ('text', 'clear, likely or disputed', ''), 'sources': ('text', 'source links, " | " between', '')}),
    'assets': ('one asset: a player, a draft pick, a swap right, cash or an exception', {
        'asset_id': ('id', 'the asset', ''), 'kind': ('text', 'player, pick, swap, cash, exception', ''), 'name': ('text', 'player name or pick label', ''),
        'player_id': ('id', 'Savant player id', ''), 'year': ('season', 'draft year (picks)', ''), 'round': ('int', 'round (picks)', ''),
        'original_owner': ('code', 'team whose pick it was', ''), 'overall': ('int', 'where it was used', ''), 'became_id': ('id', 'the player it became', ''),
        'protection': ('text', 'protection note, when known', 'hand-filled from press coverage for the biggest pre-2017 trades'), 'notes': ('text', 'ledger notes', '')}),
    'asset_events': ('one move of one asset between holders', {
        'date': ('date', 'the day it moved (the official date for a delayed trade)', ''), 'asset_id': ('id', 'the asset', ''), 'from': ('code', 'holder before (POOL = free agents, DRAFT, OPENING)', ''),
        'to': ('code', 'holder after', ''), 'kind': ('text', 'trade, sign, re-sign, waive, drafted, conveyed, lapsed (inferred), repair ...', ''),
        'tx': ('id', 'the transaction', ''), 'source': ('text', 'source link or "inferred"', 'Basketball-Reference, ESPN, NBA.com, press')}),
    'gm_decisions': ('one decision by one team, with both grades', {
        'decision_id': ('id', 'the decision', ''), 'agreed': ('date', 'agreement date (the at-the-time grade uses data before it)', ''), 'official': ('date', 'official date', ''),
        'type': ('text', 'trade, draft, signing, re-signing, extension, left in free agency (his rights ended and he signed elsewhere: whether the team made an offer is not known), waiver, release, waiver claim, sign-and-trade, coach hire, coach firing', ''),
        'team': ('code', 'the deciding team', ''), 'credited': ('text', 'person:weight, " | " between', 'credit table'),
        'at_time': ('points', 'value of the decision with only what was known that day (up to ten seasons, 5%, each by the chance the player is still there)', 'point-in-time model, version in models'),
        'turned_out': ('points', 'what it brought until each player left (free agency, waiver, sign-and-trade), plus projection by the chance he is still there; drafts: the first ten seasons anywhere, less the slot', 'player value (rating.py), era footing'),
        'at_time_note': ('text', 'why there is no at-the-time grade, when there is none (coach hires and firings have none; a drafted player\'s first contract has neither grade: it is part of the pick, or of the trade that brought his draft rights)', ''), 'low_confidence': ('text', 'reasons, " | " between', ''),
        'models': ('text', 'model versions behind the at-the-time grade', ''), 'grade_version': ('text', 'grading code version', ''), 'label': ('text', 'what happened', ''),
        'grade_basis': ('text', 'drafts: what the at_time grade is against: consensus (the best available on the consensus board) or slot (no consensus board for that draft: no at_time grade). turned_out is against the slot in every draft', 'boards.py: archived big boards'),
        'consensus_rank': ('int', 'drafts: the chosen player\'s consensus rank among that draft\'s players', 'boards.py'),
        'best_available': ('text', 'drafts: the highest consensus-ranked player still available at the pick', 'boards.py'),
        'best_available_rank': ('int', 'drafts: his consensus rank', 'boards.py'),
        'titles_at_time': ('titles', 'expected titles at the time: the at-the-time points by season x the projected title curve\'s slope that day', 'titles.py, titles_dec.py'),
        'titles_turned_out': ('titles', 'expected titles as it turned out: the points by season x the team-season\'s secant slope (played seasons), today\'s projection after', 'titles.py, titles_dec.py'),
        'blended_at_time': ('points', 'at_time + lambda x titles_at_time (lambda in the dictionary notes)', ''),
        'blended_turned_out': ('points', 'turned_out + lambda x titles_turned_out', ''),
        'salary_cost': ('dollars', 'salary the decision committed over the whole contract, through any later trade (signings and re-signings from 2005-06; trades: what came in); null where it is not on file or before 2005-06', 'the Contract tab'),
        'cap_hit': ('dollars', 'first-season cap hit of what came in, less what went out; null before 2005-06', 'the Contract tab'),
        'value_per_dollar': ('points per $1M', 'turned_out per million dollars of salary_cost; null without a salary_cost', 'the Contract tab'),
        'dead_money': ('dollars', 'waivers and releases: what they left on the cap; null before 2005-06', 'the Contract tab'),
        'years_of_control': ('seasons', 'seasons left under contract on the day, through any later trade (null where the contract is not on file)', 'the Contract tab'),
        'cost_grade': ('points', 'signings, re-signings and extensions from 2005-06: the points the market would have had to be paid for (the market model, from what was projected on the day) less those his pay bought, over the contract\'s seasons through 2025-26; null where the market model has no grade', 'gm_model.py'),
        'cost_grade_turned_out': ('points', 'the same, with what he went on to produce over the contract in place of the projection; for a contract still running, the seasons played so far', 'gm_model.py'),
        'market_would_pay': ('dollars', 'what the model says the market would have paid for the contract, held between his minimum and maximum salary; null without a cost_grade', 'gm_model.py'),
        'field_average': ('points', 'drafts: what the next five players he could have taken did on average (first ten seasons, 5%); null where fewer than three were left or it is too early', 'consensus.py'),
        'turned_out_field': ('points', 'drafts: what the chosen player did less field_average', 'consensus.py'),
        'field_basis': ('text', 'drafts: who those five are: the next on the consensus board, or the next drafted where there is no board', 'consensus.py')}),
    'gm_seasons': ('one person at one team in one season', {
        'person_id': ('id', 'the person', ''), 'person': ('text', 'name', ''), 'team': ('code', 'team', ''), 'share': ('share', 'his credit weight over the season\'s games', ''),
        'produced_margin': ('points', 'margin with 30% of opponents\' shooting luck taken out x value per margin point x share', 'Basketball-Reference opponent totals'),
        'payroll_charge': ('points', 'the payroll he answers for above the league\'s average that season, at what a fifth of the cap buys, in proportion: the team\'s payroll x share (x the part of the schedule played, for the season in progress), less what it already owed the day he took over, against what the average team owed; below zero is a credit; 0 before 2005-06. Seasons after his last, on contracts he left or holds, are in nba.gm_spells', 'the Contract tab'),
        'produced_player_value': ('points', 'team player value above the league average x share', ''), 'decisions': ('int', 'decisions credited to him', ''),
        'turned_out': ('points', 'his decisions\' how-it-turned-out grades x his weight', ''), 'at_time': ('points', 'the same, at the time', ''),
        'title_chance': ('share', 'the team\'s chance of the title that season (played seasons; the season in progress on today\'s projection)', 'titles.py: the season simulated'),
        'title_chance_average_team': ('share', 'the same team replayed at league-average strength', 'titles.py'),
        'titles_above_average': ('titles', '(title_chance - 1/teams) x share', ''), 'expected_titles': ('titles', 'title_chance x share (played seasons)', ''),
        'titles_won': ('titles', 'won the title x share', 'the Finals'), 'playoff_luck': ('titles', 'titles_won - expected_titles', ''),
        'payroll': ('dollars', 'the team\'s Team Salary at its last regular-season game; null before 2005-06 and for a season without every salary on file', 'the Contract tab'),
        'tax_paid': ('dollars', 'luxury tax for that season: the league\'s published bill where there is one, none where the league\'s complete list of taxpayers leaves the team out, else the CBA computation (nba.team_payroll.tax_bill_basis says which); null before 2005-06 and for a season in progress', 'the Contract tab'),
        'apron_status': ('text', 'under the cap, over the cap, over the tax, over the first apron or over the second apron, at season end (2011-12 to 2022-23 had one apron, shown as the first); null as payroll', 'the Contract tab'),
        'dead_money': ('dollars', 'cap hits for players waived and still paid; null as payroll', 'the Contract tab'),
        'value_per_dollar': ('points per $1M', 'produced_margin per million dollars of payroll; null as payroll', 'the Contract tab')}),
}


TAX_NOTE = ('tax_paid is the league\'s published bill where there is one, else the bill computed from the CBA at the share the '
            'league charged (December 2026; it was always the computed bill). nba.team_payroll.tax_bill_basis says which: '
            'reported, reported (estimate) or computed. A GM card\'s tax_paid covers every billed season of the job; cap_management.tax_paid only the seasons it lists.')


def has_bill():
    """B40: whether the payroll history carries the published bills yet (it does once contracts/build_history.py is rerun)."""
    return any('tax_bill' in p for p in SAL._data()['pay'].values())


TEAM_CODES_NOTE = ('Team codes are the NBA\'s thirty (BKN, CHA, PHX), as in the coaching, salary and payroll tables. Until December 2026 '
                   'these tables used Basketball-Reference\'s BRK, CHO and PHO, so a join with those tables dropped three teams; the '
                   'GM tools still accept the old codes. A franchise keeps one code through its moves (OKC for the Seattle years, '
                   'NOP for the Charlotte Hornets\' 1988-2002 front office); team_era gives the code it played under.')


def season_titles(team, y, share):
    re = TC.realized(team, y)
    if re:
        return [round(re['E'], 5), round(re['E0'], 5), round((re['E'] - 1 / re['n']) * share, 5), round(re['E'] * share, 5),
                round(float(re['won']) * share, 5), round((float(re['won']) - re['E']) * share, 5)]
    p = TC.projected(team, y, today=True) if y > TC.LAST_PLAYED else None
    if p and not (TC.HELD_BACK and y == TC.NOW_SEASON):
        return [round(p['chance'], 5), round(p['chance0'], 5), round((p['chance'] - 1 / TC.n_teams(y)) * share, 5), None, None, None]
    return [None] * 6


def table_file(table, season, cols, rows, through=None):
    for c in CODE_KEYS:                               # B41: the NBA's codes in every team column, and the gate
        if c in cols:
            i = cols.index(c)
            rows = [list(r) for r in rows]           # (a copy: callers' rows are left as they were)
            for r in rows:
                if r[i] is not None:
                    r[i] = TCODE.canon(r[i])
                    if r[i] not in TCODE.CANON and r[i] not in PLACES:
                        raise SystemExit(f'team code gate: {table} {season} {c}={r[i]!r} is not one of the thirty')
    txt = [i for i, c in enumerate(cols) if c not in CODE_KEYS and c not in KEEP_COLS and not c.endswith('_id')]
    rows = [[TCODE.text(v) if i in txt else v for i, v in enumerate(r)] for r in rows]     # labels and notes, as in the page files
    d = os.path.join(PUB, 'data', table)
    os.makedirs(d, exist_ok=True)
    dates = [r[cols.index(c)] for r in rows for c in ('date', 'agreed', 'end') if c in cols and r[cols.index(c)]]
    dump({'table': table, 'season': season, 'columns': cols, 'rows': rows, 'through': through or (max(dates) if dates else None)}, os.path.join(d, f'{season}.json'))


def dataroom(dec_by):
    seasons = collections.defaultdict(dict)
    c = list(DICT['gm_tenures'][1])
    table_file('gm_tenures', 'all', c, [[t.get('tenure_id'), t.get('person_id'), t.get('person'), t.get('team'), t.get('title'), (t.get('start_sourced') or t)['start'],
                                          (t.get('start_sourced') or {}).get('precision') or t.get('start_precision'),
                                          t.get('end'), t.get('end_precision'), t.get('role'), t.get('confidence'), ' | '.join(t.get('sources') or [])] for t in TEN],
               # an active tenure has no end: the table is as of the build's day (B30), not the last tenure that ended
               through=GR.TODAY if any(t.get('end') is None for t in TEN) else None)
    c = list(DICT['assets'][1])
    rows = []
    for aid, a in GR.A.items():
        b = GR.pid_of('player:' + a['became']) if a.get('became') else None
        rows.append([aid, a.get('kind'), a.get('name') or LT.label(aid), pid_num(aid), a.get('year'), a.get('round'), a.get('original_owner'), a.get('overall'),
                     b if isinstance(b, int) else None, next((n for n in (a.get('notes') or []) if 'protect' in n), None), ' | '.join(a.get('notes') or [])])
    table_file('assets', 'all', c, rows)
    c = list(DICT['asset_events'][1])
    by = collections.defaultdict(list)
    for e in GR.E:
        by[season_label(GR.season_of(e['date']))].append([e['date'], e['asset'], e['from'], e['to'], e['kind'], e.get('tx'), e.get('source')])
    for s, rows in by.items():
        table_file('asset_events', s, c, sorted(rows))
    c = list(DICT['gm_decisions'][1])
    by = collections.defaultdict(list)
    for d in D:
        cr = ' | '.join(f"{p['person']}:{p['weight']}" for p in d['credit']['people'])
        by[season_label(GR.season_of(d['agreed']))].append([did(d), d['agreed'], d['date'], d['type'], d['team'], cr, d['at_time'], d['turned_out'], d.get('at_time_note'),
                                                            ' | '.join(d['low_confidence']), ' | '.join(d.get('models') or []), GR.VERSION, decision_label(d),
                                                            d.get('grade_basis'), d.get('consensus_rank'), d.get('best_available'), d.get('best_available_rank'),
                                                            d.get('titles_at_time'), d.get('titles_turned_out'), blend(d['at_time'], d.get('titles_at_time')),
                                                            blend(d['turned_out'], d.get('titles_turned_out'))] + [SAL.decision(d)[k] for k in SAL.DECISION_FIELDS]
                                                           + [d.get('field_average'), d.get('turned_out_field'), d.get('field_basis')])
    for s, rows in by.items():
        # agreed, then the decision's own id: moves agreed the same day used to keep whatever order grading produced,
        # which varied run to run, so a refresh with nothing new rewrote every season file (Nov 25, 2026)
        table_file('gm_decisions', s, c, sorted(rows, key=lambda r: (r[1], r[0])))
    c = list(DICT['gm_seasons'][1])
    by = collections.defaultdict(list)
    for r in SP:
        segs = [(sg['from'], sg['to'], p['weight']) for sg in CRED.get(r['team'], []) for p in sg['people']
                if TID.get(p['tenure_id'], {}).get('person_id', p['tenure_id']) == r['person_id'] and sg['to'] >= r['start'] and sg['from'] <= (r['end'] or GR.TODAY)]
        segs.sort()
        if not segs:
            continue
        for y in range(GR.season_of(r['start']), min(GR.season_of(r['end'] or GR.TODAY), GR.NOW_SEASON) + 1):
            dates = gm5.season_games(r['team'], y)
            if not dates:
                continue
            share = sum(gm5.weight_on(segs, x) for x in dates) / len(dates)
            if share <= 0:
                continue
            k = (r['team'], y)
            ds = [(d, w) for d, w in dec_by[r['person_id']] if d['team'] == r['team'] and GR.season_of(d['agreed']) == y]
            by[season_label(y)].append([r['person_id'], r['person'], r['team'], round(share, 3), round(gm5.ADJ.get(k, 0) * gm5.ADJ_TO_VALUE * gm5.played_share(*k) * share, 1),
                                        round(r['payroll_by_season'].get(str(y), 0.0), 1),
                                        round((gm5.TEAMVAL.get(k, 0) - gm5.LEAGUE_AVG.get(y, 0)) * share, 1), len(ds),
                                        round(sum((d['turned_out'] or 0) * w for d, w in ds), 1), round(sum((d['at_time'] or 0) * w for d, w in ds if d['at_time'] is not None), 1)]
                                       + season_titles(r['team'], y, share) + [SAL.season(r['team'], y)[k] for k in SAL.SEASON_FIELDS])
    for s, rows in by.items():
        table_file('gm_seasons', s, c, rows)
    dic = {'tables': {t: {'row': row, 'columns': {k: {'unit': u, 'what': w, 'source': src} for k, (u, w, src) in cols.items()}} for t, (row, cols) in DICT.items()},
           'notes': NOTES, 'version': VERSION, 'lambda_points_per_title': LAM, 'team_codes': TEAM_CODES_NOTE, 'team_aliases': TCODE.ALIASES,
           'tax_paid': TAX_NOTE if has_bill() else ('tax_paid is still the bill computed from the CBA: the payroll history has not been '
                                                   'rebuilt with the published bills yet (contracts/build_history.py). ' + TAX_NOTE),
           'credit_flags': ('low_confidence carries "credit: …" when who is credited with a decision is uncertain: a handover date '
                            'estimated, a vacancy credited to the successor, a successor named the day his predecessor\'s exit was '
                            'announced (credited to the successor from that day), or sources that conflict (December 2026).'),
           'moved_ids': {'about': 'decision ids that no longer exist (gm_decisions.decision_id): old id -> the id now holding the same move', 'ids': MOVED}}
    dump(dic, os.path.join(PUB, 'data', 'dictionary.json'))
    print('data room written', flush=True)


if __name__ == '__main__':
    main()
