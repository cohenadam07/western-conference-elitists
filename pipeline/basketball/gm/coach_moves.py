"""
coach_moves.py — every change of NBA head coach from 1996-97, with the hire and the departure dated from a source
(bug squash wave 4, Dec 2026: B27, B34, B35).

    python3 coach_moves.py        # -> out/coach_moves.json and a summary; exit 1 when the check fails

What a change is. The Coaching Savant's game-level tenures (public/bcs/data/coaches.json) name the head coach of
record of every team-game from 1996-97. A spell is one man's unbroken run of games at a team; a change is where the
next spell at the team is another man's. An acting coach (coaching/registry.py HC_FIXES, `acting_for`: a fill-in
while the head coach is out, Kenny Atkinson for Steve Kerr on Feb 12, 2024) is never a spell: the head coach of record
keeps those games, and a fill-in is not a hire (B27, option C; REVIEW: decided by Claude (chat) on Adam's behalf,
Dec 8 2026). A named interim after a firing or a resignation is a head coach of record: his run is a spell and his
appointment a hire.

Hires (B35). A spell's hire is the first hire or appointment of him by that team that a source dates, from 30 days
before his predecessor's last game to the day after his own first game. Failing that it is his first game, flagged
"date estimated". Until Dec 2026 every hire was dated on the first game (Mike Brown's Knicks hire on Oct 22, 2025,
not in July), which could hand a summer hire to the wrong GM, and the Coaching Savant's stints merged an acting stint
into the next real one (Jacque Vaughn's Brooklyn hire read Feb 28, 2022, three games he coached for Steve Nash).

Departures (B34). A spell's end is a departure a source dates, from the day before his last game to the day after his
successor's first (to today for the last spell at a team: the coaching registry runs some weeks behind; a hand-entered
one from his first game, as a departure can be announced before the season ends). Kinds: fired, mutual (a parting
announced as mutual), reassigned, released, resigned, retired, suspended, leave, transition (a move to another job at
the club), not retained. With no source: an interim's run ends when his successor is hired ("interim ended"), and
anyone else's is "not sourced", dated the day after his last game. Only fired, mutual, reassigned and not retained
are GM decisions ("coach firing"; not retained since Dec 9 2026, reply 08: the team chose to move on, the same decision
as a firing or a mutual parting, flagged with what the source says, "contract not renewed" or "option declined"); an
unsourced departure is not graded, because the registry's games cannot tell a firing
from a resignation, an illness (Gregg Popovich, Nov 2024) or a leave (Chauncey Billups, Oct 2025). Since 2019-20 the
moves no feed dates are dated by hand from a report (MOVES, review of Dec 8 2026), flagged "dated from a
hand-entered source".
Until Dec 2026 firings came from the coach pages alone, through a pattern that missed any line with words after the
team name ("(Parties mutually agreed to part ways.)"), and those pages list almost nothing after 2021: 14 firings
since 2019-20, none in 2021-22 and none after February 2024.

Sources, in this order when two date one move: the hand-entered table below (MOVES), Basketball-Reference's coach
pages (their transactions, carried in coaches.json), its season transaction pages (ledger.paragraphs(): the pages
cached in out/br_tx.json on the Mac, the facts parsed from them in the cloud; they run past the coach pages' Oct 27
cache), and ESPN's transactions (out/espn_tx.json; a line names the coach, so it is matched by surname at the team in
the window). A move any source calls a mutual parting is a mutual parting (Mike Budenholzer, Atlanta, Apr 25 2018: the
coach page says fired, ESPN says mutually agreed). "Released" is a release, not a firing, whichever feed says it
(decision 12.4, as the coach pages already read it: Wes Unseld, Washington, Jan 25 2024; until Dec 2026 ESPN's
"released" read as fired. Its one such head-coach line, Jacque Vaughn's of Feb 19 2024, is outranked by the coach
page's "Fired", so no graded firing changes). Nothing here fetches.

The check: every change of head coach in the registry has exactly one hire and exactly one departure.
"""
import collections
import datetime as dt
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'out')
REPO = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
COACHES = os.path.join(REPO, 'public', 'bcs', 'data', 'coaches.json')
BR = 'https://www.basketball-reference.com'

FEEDS = ('table', 'br_coach', 'br_season', 'espn')     # priority when two sources date one move
HIRE_KINDS = ('hired', 'interim')
DEPART_KINDS = ('fired', 'mutual', 'reassigned', 'released', 'resigned', 'retired', 'suspended', 'leave', 'transition', 'not retained')
FIRING_KINDS = ('fired', 'mutual', 'reassigned', 'not retained')   # a GM decision: listed as a "coach firing"
HIRE_BEFORE = 30                                   # a hire can be dated this many days before the predecessor's last game
OPENING_OFFSEASON = 200                            # days before an opening-season spell's first game a predecessor's exit counts
SUFFIX = {'jr', 'sr', 'ii', 'iii', 'iv'}
NOT_NBA = re.compile(r'g league|nbagl|d-league|development league|affiliate|summer league|wolves \(|capital city|santa cruz|wnba', re.I)


HAND_NOTE = 'dated from a hand-entered source (coach_moves.py MOVES)'
NBA = 'https://www.nba.com'
# The moves since 2019-20 that no feed on disk dates (review of Dec 8 2026, B34/B35): (date, franchise, coach, kind,
# source, what it says, in our words). Each date is the club's announcement (US Eastern), checked against the club's
# release or an AP, ESPN, NBA.com or Sports Illustrated report on Dec 8 2026; where a deal was reported earlier, the
# announcement is the date. A row ranks above every feed, so a later refresh of a feed cannot redate the move (its id
# carries the date). Kinds as in DEPART_KINDS and HIRE_KINDS; "not retained" (an option declined, a contract left to run
# out) is graded as a firing, flagged with NOT_RETAINED's words for it (reply 08, Dec 9 2026; until then a departure,
# not graded). Not here, because no
# report dates them: James Borrego's exit from New Orleans (May 2026) and Tiago Splitter's from Portland (June 2026),
# interims whose runs ended with no announcement; each is "interim ended", dated on his successor's hire.
MOVES = [
    ('2020-09-08', 'OKC', 'donovbi99c', 'mutual', f'{NBA}/thunder/news/donovan-200908', 'The club and Donovan announced a mutual parting as his contract ran out.'),
    ('2020-09-13', 'HOU', 'dantomi01c', 'resigned', f'{NBA}/news/rockets-mike-dantoni-not-returning', "D'Antoni told the club after its elimination that he would not return when his deal ended."),
    ('2021-02-21', 'MIN', 'saundry01c', 'fired', f'{NBA}/news/minnesota-timberwolves-relieve-ryan-saunders-of-head-coaching-duties', 'Minnesota relieved Saunders of his duties late on a Sunday night.'),
    ('2021-03-01', 'ATL', 'piercll01c', 'fired', f'{NBA}/news/hawks-relieve-lloyd-pierce-of-head-coaching-duties', 'Atlanta relieved Pierce at 14-20 and made Nate McMillan interim coach.'),
    ('2021-06-02', 'BOS', 'stevebr99c', 'transition', f'{NBA}/celtics/news/pressrelease/danny-ainge-announces-retirement-brad-stevens-promoted-president-basketball', 'Stevens left the bench to run basketball operations when Danny Ainge retired.'),
    ('2021-06-04', 'POR', 'stottte99c', 'mutual', f'{NBA}/news/trail-blazers-terry-stotts-mutually-agree-to-part-ways', 'The club and Stotts announced a mutual parting after nine seasons.'),
    ('2021-06-05', 'ORL', 'cliffst99c', 'mutual', f'{NBA}/magic/orlando-magic-steve-clifford-mutually-agree-part-ways-20210605', 'The club and Clifford announced a mutual parting as it began a rebuild.'),
    ('2021-06-09', 'IND', 'bjorkna99c', 'fired', 'https://www.si.com/nba/2021/06/09/nate-bjorkgren-fired-pacers-head-coach', 'Indiana let Bjorkgren go after one season.'),
    ('2021-06-16', 'NOP', 'vangust99c', 'mutual', f'{NBA}/pelicans/news/new-orleans-pelicans-and-stan-van-gundy-mutually-agree-part-ways', 'The club and Van Gundy announced a mutual parting after one season.'),
    ('2021-06-16', 'WAS', 'brooksc01c', 'not retained', f'{NBA}/wizards/wizards-part-ways-with-brooks', 'Washington chose not to give Brooks a new contract as his deal ran out.'),
    ('2021-06-24', 'IND', 'carliri01c', 'hired', f'{NBA}/pacers/news/pacers-reach-agreement-rick-carlisle-become-head-coach', 'Indiana brought Carlisle back as head coach.'),
    ('2021-06-27', 'POR', 'billuch01c', 'hired', f'{NBA}/blazers/news/2021/6/27/trail-blazers-name-chauncey-billups-head-coach', 'Portland named Billups head coach.'),
    ('2021-07-11', 'ORL', 'mosleja01c', 'hired', f'{NBA}/magic/orlando-magic-name-jamahl-mosley-head-coach-20210711', 'Orlando hired the Dallas assistant Mosley.'),
    ('2021-07-17', 'WAS', 'unselwe02c', 'hired', f'{NBA}/wizards/wizards-name-wes-unseld-jr-head-coach', 'Washington hired the Denver assistant Unseld.'),
    ('2021-07-22', 'NOP', 'greenwi01c', 'hired', f'{NBA}/pelicans/news/willie-green-named-new-head-coach-new-orleans-pelicans', 'New Orleans named Green head coach.'),
    ('2021-11-21', 'SAC', 'waltolu01c', 'fired', f'{NBA}/news/report-sacramento-kings-fire-coach-luke-walton-after-6-11-start', 'Sacramento fired Walton after a 6-11 start.'),
    ('2021-11-21', 'SAC', 'gentral99c', 'interim', f'{NBA}/news/report-sacramento-kings-fire-coach-luke-walton-after-6-11-start', 'Gentry took over as interim coach the day Walton was fired.'),
    ('2022-04-11', 'LAL', 'vogelfr99c', 'fired', f'{NBA}/news/lakers-part-ways-with-coach-frank-vogel', 'The Lakers dismissed Vogel the day after their season ended.'),
    ('2022-04-22', 'CHO', 'borreja99c', 'fired', f'{NBA}/hornets/hornets-relieve-james-borrego-head-coaching-duties', 'Charlotte relieved Borrego after a second straight play-in exit.'),
    ('2022-05-09', 'SAC', 'brownmi99c', 'hired', f'{NBA}/kings/news/kings-announce-mike-brown-head-coach', 'Sacramento named Brown head coach.'),
    ('2022-06-24', 'CHO', 'cliffst99c', 'hired', f'{NBA}/hornets/news/charlotte-hornets-name-steve-clifford-head-coach', 'Charlotte brought Clifford back as head coach.'),
    ('2022-06-29', 'UTA', 'hardywi99c', 'hired', f'{NBA}/jazz/news/utah-jazz-name-will-hardy-head-coach', 'Utah named Hardy head coach.'),
    ('2022-09-23', 'BOS', 'mazzujo99c', 'interim', 'https://www.cbssports.com/nba/news/ime-udoka-suspension-celtics-name-joe-mazzulla-interim-head-coach-brad-stevens-had-no-plans-to-step-in-again',
     'With Udoka suspended for the season, Boston confirmed Mazzulla as its interim coach.'),
    ('2023-04-10', 'HOU', 'silasst01c', 'not retained', f'{NBA}/news/rockets-pass-stephen-silas-option', 'Houston declined its option on Silas for 2023-24.'),
    ('2023-06-01', 'PHI', 'nurseni01c', 'hired', f'{NBA}/sixers/news/nick-nurse-76ers-head-coach', 'Philadelphia named Nurse head coach.'),
    ('2023-06-02', 'DET', 'willimo01c', 'hired', f'{NBA}/pistons/news/detroit-pistons-name-monty-williams-as-head-coach', 'Detroit named Williams head coach.'),
    ('2023-06-05', 'MIL', 'griffad01c', 'hired', f'{NBA}/bucks/news/milwaukee-bucks-hire-adrian-griffin-as-head-coach', 'Milwaukee hired the Toronto assistant Griffin.'),
    ('2023-06-13', 'TOR', 'rajakda01c', 'hired', f'{NBA}/raptors/news/raptors-name-darko-rajakovic-as-head-coach', 'Toronto hired the Memphis assistant Rajakovic.'),
    ('2024-04-03', 'CHO', 'cliffst99c', 'transition', f'{NBA}/news/steve-clifford-to-step-down-hornets', 'Clifford said he would leave the bench at the season\'s end for an advisory front-office role.'),
    ('2024-04-22', 'BRK', 'fernajo99c', 'hired', f'{NBA}/nets/news/brooklyn-nets-name-jordi-fernandez-head-coach', 'Brooklyn named the Sacramento assistant Fernandez head coach.'),
    ('2024-06-28', 'CLE', 'atkinke01c', 'hired', f'{NBA}/cavaliers/news/releases-kenny-atkinson-240628', 'Cleveland hired the Golden State assistant Atkinson.'),
    ('2024-07-03', 'DET', 'bickejb01c', 'hired', f'{NBA}/news/pistons-jb-bickerstaff-next-coach', 'Detroit made Bickerstaff its head coach.'),
    ('2024-11-02', 'SAS', 'popovgr99c', 'leave', f'{NBA}/news/spurs-gregg-popovich-sidelined-undisclosed-illness', 'Popovich missed that night\'s game ill (later disclosed as a mild stroke) and did not return to the bench.'),
    ('2024-11-02', 'SAS', 'johnsmi99c', 'interim', f'{NBA}/news/spurs-gregg-popovich-sidelined-undisclosed-illness',
     'Johnson coached from that night on; on Nov 4 the club named him interim for an absence with no timetable (dated on the 2nd, the day he took over).'),
    ('2024-12-27', 'SAC', 'brownmi99c', 'fired', f'{NBA}/kings/news/mike-brown-relieved-as-kings-head-coach', 'Sacramento relieved Brown and named Doug Christie interim coach.'),
    ('2024-12-27', 'SAC', 'chrisdo01c', 'interim', f'{NBA}/kings/news/mike-brown-relieved-as-kings-head-coach', 'Christie was named interim coach when Brown was relieved.'),
    ('2025-03-28', 'MEM', 'iisaltu01c', 'interim', f'{NBA}/news/grizzlies-part-ways-taylor-jenkins', 'Iisalo was named interim coach the night Jenkins was let go.'),
    ('2025-04-14', 'PHO', 'budenmi99c', 'fired', 'https://www.ksat.com/sports/2025/04/14/phoenix-suns-fire-coach-mike-budenholzer-after-one-dismal-season-with-high-priced-roster/',
     'Phoenix let Budenholzer go the day after a 36-46 season ended (AP).'),
    ('2025-07-07', 'NYK', 'brownmi99c', 'hired', 'https://www.espn.com/nba/story?id=45690579', 'New York made Brown its head coach official; the offer was reported on July 2.'),
    ('2025-10-23', 'POR', 'billuch01c', 'leave', 'https://www.foxsports.com/articles/nba/tiago-splitter-named-interim-coach-of-blazers-with-chauncey-billups-on-leave-after-indictment',
     'Portland put Billups on leave after his arrest.'),
    ('2025-10-23', 'POR', 'splitti01c', 'interim', 'https://www.foxsports.com/articles/nba/tiago-splitter-named-interim-coach-of-blazers-with-chauncey-billups-on-leave-after-indictment',
     'Splitter took over as interim coach while Billups was on leave.'),
    ('2025-11-15', 'NOP', 'greenwi01c', 'fired', f'{NBA}/pelicans/news/willie-green-relieved-head-coaching-duties-new-orleans-pelicans-head-coach-james-borrego',
     'New Orleans relieved Green at 2-10 and named James Borrego interim coach.'),
    ('2025-11-15', 'NOP', 'borreja99c', 'interim', f'{NBA}/pelicans/news/willie-green-relieved-head-coaching-duties-new-orleans-pelicans-head-coach-james-borrego',
     'Borrego was named interim coach when Green was relieved.'),
    ('2026-04-13', 'MIL', 'riverdo01c', 'resigned', f'{NBA}/bucks/news/doc-rivers-steps-down-as-milwaukee-bucks-head-coach', 'Rivers stepped down after a 32-50 season.'),
    ('2026-04-30', 'MIL', 'jenkita01c', 'hired', f'{NBA}/news/bucks-name-taylor-jenkins-head-coach', 'Milwaukee named Jenkins head coach.'),
    ('2026-05-19', 'DAL', 'kiddja01c', 'mutual', f'{NBA}/mavs/news/dallas-mavericks-and-jason-kidd-mutually-agree-to-part-ways', 'The club and Kidd announced a mutual parting after five seasons.'),
    ('2026-06-01', 'ORL', 'sweense01c', 'hired', f'{NBA}/magic/news/orlando-magic-name-sean-sweeney-head-coach-20260601', 'Orlando hired the San Antonio associate head coach Sweeney.'),
    ('2026-06-16', 'CHI', 'splitti01c', 'hired', f'{NBA}/bulls/news/chicago-bulls-name-tiago-splitter-head-coach', "Chicago named Portland's interim coach Splitter head coach."),
    ('2026-06-23', 'DAL', 'maydu99c', 'hired', f'{NBA}/mavs/news/dallas-mavericks-name-dusty-may-head-coach', 'Dallas hired May from the University of Michigan.'),
    # Basketball-Reference has both lines (Nov 28) but they were held from Dec 1 to Dec 9 2026: a head-coach line links
    # a coach, not a player, so no second source could match it (B71). Read Dec 9 2026 (reply 18): the Wizards'
    # release, AP (Andrew Gillis, via NBC Chicago) and TSN.
    ('2026-11-28', 'WAS', 'keefebr01c', 'fired', f'{NBA}/wizards/news/wizards-relieve-brian-keefe-of-coaching-duties',
     'Washington relieved Keefe of his coaching duties on a Saturday night, hours after a loss to Orlando.'),
    ('2026-11-28', 'WAS', 'caporad99c', 'interim', f'{NBA}/wizards/news/wizards-relieve-brian-keefe-of-coaching-duties',
     'Washington named Caporn interim head coach through the end of the season, the night it relieved Keefe.'),
    # Read Dec 18 2026 (AP, Dec 3, via the Boston Globe and NBC Sports): fired after a 2-19 start, 51-103 with the Kings.
    # Until the coaching build took this season's moves ahead of its registry (B83) his games ran on, and once they
    # stopped his spell read "interim ended", the rule for an interim with no dated departure (he was promoted in 2025).
    ('2026-12-03', 'SAC', 'chrisdo01c', 'fired', f'{NBA}/news/kings-fire-coach-doug-christie-after-2-plus-years-in-sacramento',
     'Sacramento fired Christie after a 2-19 start, 51-103 in all with the Kings (read Dec 18 2026).'),
    ('2026-12-03', 'SAC', 'woodsmi01c', 'interim', f'{NBA}/news/kings-fire-coach-doug-christie-after-2-plus-years-in-sacramento',
     'Sacramento named Woodson interim coach the day it relieved Christie (read Dec 9 2026; reply 08).'),
]

# What the source says a "not retained" was, shown as the firing's flag (reply 08, Dec 9 2026): (date, franchise, coach)
NOT_RETAINED = {
    ('2021-06-16', 'WAS', 'brooksc01c'): 'contract not renewed',    # NBA.com: "will not extend the contract of Head Coach Scott Brooks"
    ('2023-04-10', 'HOU', 'silasst01c'): 'option declined',         # NBA.com: "decided not to pick up his option for the 2023-24 season"
}


OWNER_NOTE = "the same announcement let the head of basketball operations go: an owner's decision, credited to no GM"


OWNER = re.compile(r'\b(fired|dismissed|relieved|released|reassigned|terminated)\b[^.;]*\b(general manager|basketball operations)\b', re.I)
LINES = {}            # (franchise, date) -> every source's lines for that team that day (load())


def sentences(text):
    """A line -> its sentences and clauses ("Fired coach Lionel Hollins. Reassigned general manager Billy King.")."""
    return re.split(r'[.;]\s*', re.sub(r'\b(Jr|Sr|St|Dr|Mr)\.', r'\1', text or ''))


def owner_line(move, team=None, lines=None):
    """Did the announcement of this move also let the team's head of basketball operations go (Denver, Apr 8 2025:
    "Fired head coach Michael Malone and general manager Calvin Booth. Named David Adelman interim head coach.")? Then
    the move is the owner's, not the outgoing GM's, though he was still in charge that day (REVIEW: decided by Claude on
    Adam's behalf, Dec 8 2026; the alternative credits the GM in charge, as any other move). Every source's lines for
    the team that day are read, each sentence (review of Dec 8 2026): until then only the line of the source chosen to
    date the move, and only a sentence that named both, so Brooklyn's Jan 10 2016 ("Fired coach Lionel Hollins.
    Reassigned general manager Billy King. ...") stayed King's, and Denver's would have gone back to Booth the day a
    coach page dated Malone's firing on a line of its own."""
    move = move or {}
    texts = [move.get('line'), move.get('text')]
    if team and move.get('date'):
        texts += (LINES if lines is None else lines).get((team, move['date']), [])
    return any(OWNER.search(c) for t in texts for c in sentences(t))


def line_index(espn_rows, br_rows, fr, team_of_name):
    """{(franchise, date): [line, ...]} from ESPN's transactions and Basketball-Reference's season pages, every line,
    for owner_line()."""
    idx = collections.defaultdict(list)
    for r in espn_rows:
        t = fr(r['team'], r['date']) if r.get('team') and r.get('date') else None
        if t:
            idx[(t, r['date'])].append(r.get('text') or '')
    for r in br_rows:
        m = re.match(r'^The (.+?) (fired|hired|appointed|reassigned|released|named|promoted|relieved|dismissed|parted)\b', r.get('text') or '')
        if m and r.get('date') and not r.get('approx'):
            t = team_of_name(m.group(1), r['date'])
            if t:
                idx[(t, r['date'])].append(r['text'])
    return dict(idx)


def shift(d, days):
    return (dt.date.fromisoformat(d) + dt.timedelta(days=days)).isoformat()


def norm(s):
    import unicodedata
    s = unicodedata.normalize('NFD', s or '')
    s = ''.join(c for c in s if unicodedata.category(c) != 'Mn').lower()
    return re.sub(r'\s+', ' ', re.sub(r'[^a-z ]', ' ', s.replace('-', ' '))).strip()


def surname(name):
    t = [x for x in norm(name).split() if x not in SUFFIX]
    return t[-1] if t else ''


def names_in(name, text):
    """Does a feed's line name this coach? His surname as a word (ESPN writes "Greg Popovich", "JJ Redick")."""
    s = surname(name)
    return bool(s) and re.search(r'\b' + re.escape(s) + r'\b', norm(text)) is not None


# ------------------------------------------------------------------ the sources, as dated events
def br_coach_events(coaches, team_of_name):
    """Basketball-Reference's coach-page transactions: "Fired as Head Coach by the Brooklyn Nets." and the like."""
    ev = []
    pats = [(r'^(Hired|Appointed) (?:as )?(Interim )?Head Coach by (?:the )?(.+?)\.(.*)$', None),
            (r'^Fired as Head Coach by (?:the )?(.+?)\.(.*)$', 'fired'),
            (r'^Reassigned from Head Coach role by (?:the )?(.+?)\.(.*)$', 'reassigned'),
            (r'^Released from contract as Head Coach by (?:the )?(.+?)\.(.*)$', 'released'),
            (r'^Released by (?:the )?(.+?)\.(.*)$', 'released'),
            (r'^Resigns as Head Coach (?:of|for) (?:the )?(.+?)\.(.*)$', 'resigned'),
            (r'^Retired as (?:Player/)?Head Coach (?:of|for) (?:the )?(.+?)\.(.*)$', 'retired')]
    for slug, c in coaches.items():
        for d, t in c.get('transactions') or []:
            if not d:
                continue
            for p, kind in pats:
                m = re.match(p, t)
                if not m:
                    continue
                if kind is None:
                    name, rest = m.group(3), m.group(4)
                    k = 'interim' if m.group(2) or 'interim' in rest.lower() else 'hired'
                else:
                    name, rest = m.group(1), m.group(2)
                    k = 'mutual' if kind == 'fired' and re.search(r'mutual|part ways', rest, re.I) else kind
                team = team_of_name(name, d)
                if team:
                    ev.append({'feed': 'br_coach', 'date': d, 'team': team, 'kind': k, 'coach': slug, 'text': t,
                               'source': f'{BR}/coaches/{slug}.html'})
                break
    return ev


def br_season_events(rows, team_of_name):
    """Basketball-Reference's season transaction pages (ledger.paragraphs(): the page, or in the cloud its parsed
    facts): "The Washington Wizards fired Brian Keefe as Head Coach.", "Rick Carlisle resigns as Head Coach for Dallas
    Mavericks." The coach is the page's link where the markup is here, else his name in the line; a month-only date
    ("July ?, 1986") is no date for a move."""
    ev = []
    for r in rows:
        t = r.get('text') or ''
        if 'Head Coach' not in t or r.get('approx') or not r.get('date'):
            continue
        m = re.match(r'^The (.+?) (fired|hired|appointed|reassigned|released|named|promoted) (.*?) ?as (?:the )?(Interim )?Head Coach\.?(.*)$', t)
        m2 = re.match(r'^(.+?) (resigns|retires|retired) as Head Coach (?:for|of) (?:the )?(.+?)\.(.*)$', t)
        if m:
            team_name, verb, who, rest = m.group(1), m.group(2), m.group(3), (m.group(4) or '') + m.group(5)
            if verb == 'fired':
                kind = 'mutual' if re.search(r'mutual|part ways', rest, re.I) else 'fired'
            elif verb in ('reassigned', 'released'):
                kind = verb
            else:
                kind = 'interim' if 'interim' in rest.lower() else 'hired'
        elif m2:
            who, team_name, kind = m2.group(1), m2.group(3), 'resigned' if m2.group(2) == 'resigns' else 'retired'
        else:
            continue
        lk = re.search(r'href="/coaches/([a-z0-9]+)\.html"', r.get('html') or '')
        team = team_of_name(team_name, r['date'])
        if team and (lk or who.strip()):
            ev.append({'feed': 'br_season', 'date': r['date'], 'team': team, 'kind': kind, 'coach': lk.group(1) if lk else None,
                       'who': who, 'text': t, 'source': r.get('source')})
    return ev


def espn_kind(c):
    """One clause of an ESPN transaction line -> the kind of coaching move it is, or None."""
    low = c.lower()
    if 'coach' not in low or NOT_NBA.search(c) or 'associate head coach' in low:
        return None
    if 'assistant' in low and 'head coach' not in low:
        return None
    if re.search(r'\bfined\b|\bretained\b|will be retained|remove[sd]? the interim|contract extension|\bextension\b|\bextended\b', low) \
            and not re.search(r'\b(fired|dismissed|relieved)\b', low):
        return None
    if re.search(r'mutual|part(ed)? ways', low):
        return 'mutual'
    if re.search(r'\b(fired|dismissed|relieved|terminated)\b', low):
        return 'fired'
    if re.search(r'\breleased\b', low):
        return 'released'                   # not a firing (decision 12.4), as on the coach pages
    if re.search(r'resign|step(ped|s)? down', low):
        return 'resigned'
    if re.search(r'\bretire', low):
        return 'retired'
    if re.search(r'\bsuspend', low):
        return 'suspended'
    if re.search(r'leave of absence|\bon leave\b|\bleave\b', low):
        return 'leave'
    if re.search(r'transition', low):
        return 'transition'
    if re.search(r'\b(named|hired|hiring|promoted|appointed)\b', low):
        return 'interim' if 'interim' in low else 'hired'
    return None


def espn_events(rows, fr):
    """ESPN's transactions: "Fired head coach Michael Malone and general manager Calvin Booth. Named David Adelman
    interim head coach." One event per clause; the coach is matched by surname when a move is looked up."""
    ev = []
    for r in rows:
        if 'coach' not in (r.get('text') or '').lower():
            continue
        team = fr(r['team'], r['date'])
        if not team:
            continue
        for c in re.split(r';\s*|(?<=[a-z]{2})\.\s+(?=[A-Z])', r['text']):
            k = espn_kind(c)
            if k:
                ev.append({'feed': 'espn', 'date': r['date'], 'team': team, 'kind': k, 'coach': None, 'text': c.strip(), 'line': r['text'],
                           'source': r.get('source')})
    return ev


def table_events(rows=None):
    """The hand-entered moves (MOVES) as events."""
    return [dict({'feed': 'table', 'date': d, 'team': t, 'kind': k, 'coach': c, 'text': what, 'source': src},
                 **({'why': NOT_RETAINED.get((d, t, c), 'not retained')} if k == 'not retained' else {}))
            for d, t, c, k, src, what in (MOVES if rows is None else rows)]


# ------------------------------------------------------------------ spells and moves
def spells(tenures, fr):
    """The registry's tenures (one row per coach-team-season) -> each man's unbroken runs at a team, in order. Acting
    stints (acting_for) are skipped: those games are the head coach of record's."""
    by = collections.defaultdict(list)
    for t in tenures:
        if t.get('acting_for') or not t.get('first'):
            continue
        by[fr(t['team'], t['first']) or t['team']].append(t)
    out = []
    for team, ts in sorted(by.items()):
        ts.sort(key=lambda t: (t['first'], t.get('order') or 0))
        run = []
        for t in ts:
            if run and run[-1]['coach'] == t['coach']:
                s = run[-1]
                s['last'] = max(s['last'], t['last'])
                if t['season'] not in s['seasons']:
                    s['seasons'].append(t['season'])
                s['g'] += t.get('g') or 0
            else:
                run.append({'team': team, 'reg_team': t['team'], 'coach': t['coach'], 'first': t['first'], 'last': t['last'],
                            'seasons': [t['season']], 'g': t.get('g') or 0})
        for i, s in enumerate(run):
            s['prev'] = run[i - 1]['coach'] if i else None
            s['prev_last'] = run[i - 1]['last'] if i else None
            s['next'] = run[i + 1]['coach'] if i + 1 < len(run) else None
            s['next_first'] = run[i + 1]['first'] if i + 1 < len(run) else None
        out += run
    return out


def _pick(cands):
    return min(cands, key=lambda e: (FEEDS.index(e['feed']), e['date'])) if cands else None


def _is(e, slug, name):
    return e['coach'] == slug if e['coach'] else names_in(name, e.get('who') or e['text'])


def moves(sp, events, name_of, today):
    """Each spell with its hire and its departure. -> list of {'team', 'coach', 'name', 'first', 'last', 'seasons',
    'prev', 'next', 'hire': {...} or None, 'departure': {...} or None}."""
    by_team = collections.defaultdict(list)
    for e in events:
        by_team[e['team']].append(e)
    earlier = collections.defaultdict(list)            # (team, coach) -> his earlier spells' last games there
    opening = min((s['seasons'][0] for s in sp), default=None)    # the games' first season (1996-97)
    out = []
    for s in sorted(sp, key=lambda s: (s['team'], s['first'])):
        nm = name_of(s['coach'])
        ev = [e for e in by_team[s['team']] if _is(e, s['coach'], nm)]
        lo = shift(s['prev_last'], -HIRE_BEFORE) if s['prev_last'] else '0000-00-00'
        for x in earlier[(s['team'], s['coach'])]:
            lo = max(lo, shift(x, 1))
        gone = [e['date'] for e in ev if e['kind'] in DEPART_KINDS and e['date'] < s['first']]
        if gone and not s['prev_last']:
            lo = max(lo, max(gone))                    # the team's first spell in the data: after his last departure from it
        h = _pick([e for e in ev if e['kind'] in HIRE_KINDS and lo <= e['date'] <= shift(s['first'], 1)])
        hire = None
        if h:
            hire = {'date': h['date'], 'kind': h['kind'], 'estimated': False, 'feed': h['feed'], 'text': h['text'], 'line': h.get('line'), 'source': h['source'],
                    'hand': h['feed'] == 'table'}
        elif s['prev'] or s['seasons'][0] != opening or any(
                e['kind'] in DEPART_KINDS and shift(s['first'], -OPENING_OFFSEASON) <= e['date'] < s['first']
                for e in by_team[s['team']] if not _is(e, s['coach'], nm)):
            hire = {'date': s['first'], 'kind': 'hired', 'estimated': True, 'feed': None, 'text': None, 'source': None, 'hand': False}
        # (a spell the games open with and no source dates: an incumbent, hired before 1996-97, so no hire here, unless
        # a source has the team losing another coach that offseason: Johnny Davis, Philadelphia 1996, after John Lucas was
        # fired on May 13. An expansion club's first coach has no predecessor either, but he is a hire: Bernie
        # Bickerstaff, Charlotte 2004)
        hi = shift(s['next_first'], 1) if s['next_first'] else today
        # (a hand-entered departure may be announced before his last game: Steve Clifford, Charlotte, Apr 3 2024)
        cands = [e for e in ev if e['kind'] in DEPART_KINDS and (s['first'] if e['feed'] == 'table' else shift(s['last'], -1)) <= e['date'] <= hi]
        d = _pick(cands)
        dep = None
        if d:
            dep = {'date': d['date'], 'kind': d['kind'], 'estimated': False, 'feed': d['feed'], 'text': d['text'], 'line': d.get('line'), 'source': d['source'],
                   'hand': d['feed'] == 'table'}
            if d.get('why'):
                dep['why'] = d['why']
            mu = next((e for e in cands if e['kind'] == 'mutual'), None)
            if mu and d['feed'] != 'table' and d['kind'] in ('fired', 'released', 'resigned'):
                dep['kind'] = 'mutual'                 # any source calling it a mutual parting makes it one (a hand-entered kind stands)
                if mu is not d:
                    dep['mutual_from'] = mu['source']
        elif s['next']:
            dep = {'date': shift(s['last'], 1), 'kind': 'interim ended' if hire and hire['kind'] == 'interim' else 'not sourced',
                   'estimated': True, 'feed': None, 'text': None, 'source': None, 'hand': False}
        earlier[(s['team'], s['coach'])].append(s['last'])
        out.append({'team': s['team'], 'reg_team': s['reg_team'], 'coach': s['coach'], 'name': nm, 'first': s['first'], 'last': s['last'],
                    'seasons': s['seasons'], 'g': s['g'], 'prev': s['prev'], 'next': s['next'], 'next_first': s['next_first'], 'hire': hire, 'departure': dep})
    # an interim's run ends when his successor is hired: date it so
    hires = {(m['team'], m['first']): m['hire'] for m in out}
    for m in out:
        dp = m['departure']
        if dp and dp['kind'] == 'interim ended' and m['next_first']:
            h = hires.get((m['team'], m['next_first']))
            if h and not h['estimated'] and m['last'] <= h['date']:
                dp['date'] = h['date']
    return out


def check(mv):
    """Every change of head coach in the registry has exactly one hire and exactly one departure. -> problems."""
    bad = []
    nxt = {(m['team'], m['first']): m for m in mv}
    for m in mv:
        if m['next'] and not m['departure']:
            bad.append(f"{m['team']} {m['name']}: left on {m['last']} with no departure")
        if m['hire'] and m['hire']['date'] > shift(m['first'], 1):
            bad.append(f"{m['team']} {m['name']}: hired on {m['hire']['date']}, after his first game ({m['first']})")
        if m['departure'] and m['next_first'] and m['departure']['date'] > shift(m['next_first'], 1):
            bad.append(f"{m['team']} {m['name']}: left on {m['departure']['date']}, after his successor's first game ({m['next_first']})")
        if m['prev'] and not m['hire']:
            bad.append(f"{m['team']} {m['name']}: took over on {m['first']} with no hire")
        if m['next']:
            n = nxt.get((m['team'], m['next_first']))
            if not n or n['coach'] != m['next']:
                bad.append(f"{m['team']} {m['name']}: successor {m['next']} on {m['next_first']} is not a spell")
    seen = collections.Counter((m['team'], m['coach'], m['hire']['date']) for m in mv if m['hire'])
    bad += [f'{t} {c}: hired twice on {d}' for (t, c, d), n in seen.items() if n > 1]
    seen = collections.Counter((m['team'], m['coach'], m['departure']['date']) for m in mv if m['departure'])
    bad += [f'{t} {c}: left twice on {d}' for (t, c, d), n in seen.items() if n > 1]
    return bad


def unmatched_firings(mv, events):
    """Firings a coach page dates that no spell's departure took: before the games begin (1979-80 to 1995-96), or a
    move the registry has not seen yet. Kept as decisions, as before Dec 2026."""
    used = {(m['team'], m['coach'], m['departure']['date']) for m in mv if m['departure'] and not m['departure']['estimated']}
    took = {(m['team'], m['coach']) for m in mv}
    out = []
    for e in events:
        if e['feed'] != 'br_coach' or e['kind'] not in FIRING_KINDS:
            continue
        if (e['team'], e['coach'], e['date']) in used:
            continue
        if (e['team'], e['coach']) in took and e['date'] >= '1996-07-01':
            # a spell of his at the team in the data whose departure a better-placed source dated: the same move
            near = [m for m in mv if m['team'] == e['team'] and m['coach'] == e['coach'] and m['departure']
                    and abs((dt.date.fromisoformat(m['departure']['date']) - dt.date.fromisoformat(e['date'])).days) <= 7]
            if near:
                continue
        out.append(e)
    return out


def load(fr=None, team_of_name=None, today=None):
    """-> (moves, events, coaches) from the files on disk."""
    if fr is None or team_of_name is None:
        from tenures import franchise, team_by_name
        fr, team_of_name = fr or franchise, team_of_name or team_by_name
    if today is None:
        today = os.environ.get('GM_ASOF') or dt.date.today().isoformat()
    from ledger import paragraphs
    C = json.load(open(COACHES))
    coaches = C['coaches']
    br = paragraphs()
    ev = table_events() + br_coach_events(coaches, team_of_name) + br_season_events(br, team_of_name)
    p = os.path.join(OUT, 'espn_tx.json')
    espn = json.load(open(p)) if os.path.exists(p) else []
    ev += espn_events(espn, fr)
    ev = [e for e in ev if e['date'] <= today]
    LINES.clear()
    LINES.update(line_index([r for r in espn if r['date'] <= today], [r for r in br if (r.get('date') or '9') <= today], fr, team_of_name))
    sp = spells(C['tenures'], fr)
    mv = moves(sp, ev, lambda s: (coaches.get(s) or {}).get('name') or s, today)
    return mv, ev, coaches


def summary(mv, ev, since='2019-07-01'):
    L = []
    hires = [m for m in mv if m['hire']]
    deps = [m for m in mv if m['departure']]
    L.append(f"spells {len(mv)}; changes of head coach {sum(1 for m in mv if m['next'])}")
    L.append(f"hires {len(hires)}: dated from a source {sum(1 for m in hires if not m['hire']['estimated'])}, date estimated (first game) "
             f"{sum(1 for m in hires if m['hire']['estimated'])}; by feed {dict(collections.Counter(m['hire']['feed'] for m in hires))}")
    L.append(f"departures {len(deps)} by kind {dict(collections.Counter(m['departure']['kind'] for m in deps))}")
    L.append(f"since {since}: hires {sum(1 for m in hires if m['hire']['date'] >= since)} "
             f"(estimated {sum(1 for m in hires if m['hire']['date'] >= since and m['hire']['estimated'])}), departures "
             f"{dict(collections.Counter(m['departure']['kind'] for m in deps if m['departure']['date'] >= since))}")
    return L


if __name__ == '__main__':
    mv, ev, _ = load()
    for line in summary(mv, ev):
        print(line)
    bad = check(mv)
    print(f'check: every change of head coach has one hire and one departure: {len(bad)} problems')
    for b in bad[:20]:
        print('   ', b)
    json.dump(mv, open(os.path.join(OUT, 'coach_moves.json'), 'w'), indent=0)
    sys.exit(1 if bad else 0)
