"""
facts.py — hand-checked facts, each with the page it was read from and what that page says.
The build applies them over what the feeds say. Nothing goes in here from memory. A fact whose
page could not be read by script says so in `note`.
"""

# one person, two spellings: {name as a feed writes it: (Basketball-Reference exec id, source, says)}
SAME_PERSON = {
    'Donnie Nelson': ('nelsodo99x', 'https://en.wikipedia.org/w/index.php?title=Donnie_Nelson&oldid=1385712557',
                      '"Donn Nelson" redirects to this article; "He is the son of Hall of Fame basketball coach Don Nelson"; GM from 2005 to his 2021 parting, as Basketball-Reference has Donn Nelson (Dallas 2005-2021)'),
    "Pete D'Allesandro": ('dalespe99x', 'https://www.nba.com/kings/news/kings-name-pete-dalessandro-general-manager',
                          'the team: "Kings Name Pete D\'Alessandro General Manager" (June 2013); ESPN\'s feed misspells him that week'),
}

# dated starts and ends that override the feeds: (person, franchise) -> [(kind, date, source, says)]
# kind 'start' / 'end'. An end date is the last day in the job. 'seen': a day a source still has him in it (the exit
# itself undated: his successor is credited from the day after, flagged as estimated). 'announced': the day an exit that took effect later
# was announced (after the 'end' row); a successor named that day is credited from it (credit.named_the_same_day).
DATES = {
    ('Masai Ujiri', 'TOR'): [('end', '2025-06-27', 'https://www.nba.com/news/raptors-part-ways-masai-ujiri', 'NBA.com, June 27, 2025: "Raptors part ways with Masai Ujiri" (announced by MLSE the day after the 2025 draft, which he ran); B31, Dec 2026')],
    ('Pat Riley', 'MIA'): [('start_any', '1995-09-01', 'https://www.hoopsrumors.com/2015/09/longest-tenured-primary-basketball-executives.html', 'Hoops Rumors, longest-tenured primary basketball executives (Sept 2015): "Pat Riley, Heat: September 1995" (month only)')],
    ('Daryl Morey', 'HOU'): [('end', '2020-11-01', 'https://www.nba.com/news/daryl-morey-rockets-gm-steps-down', 'NBA.com, Oct 15, 2020: "Morey said he\'s leaving the team Nov. 1." (read Dec 9 2026)'),
                            ('announced', '2020-10-15', 'https://www.nba.com/news/daryl-morey-rockets-gm-steps-down', 'NBA.com, Oct 15, 2020: "The Rockets announced the move Thursday night"; the team will "promote vice president of basketball operations Rafael Stone to general manager" (Stone GM from Oct 15: Basketball-Reference\'s 2020 transactions); reply 08, Dec 9 2026')],
    ('Calvin Booth', 'DEN'): [('start', '2022-05-23', 'https://www.hoopsrumors.com/2024/08/longest-tenured-nba-gms-presidents-3.html', 'Hoops Rumors (Aug 2024): Calvin Booth, Nuggets (GM): May 23, 2022')],
    ('Jeff Bower', 'DET'): [('start', '2018-05-08', 'https://site.api.espn.com/apis/site/v2/sports/basketball/nba/transactions?season=2018&limit=1000', 'in charge from the day after ESPN 2018-05-07 "Fired coach and director of basketball operations Stan Van Gundy"; general manager under Van Gundy before (see UNDER)'),
                            ('end', '2018-06-01', 'https://www.freep.com/story/sports/nba/pistons/2018/06/01/detroit-pistons-part-ways-jeff-bower/665215002/', 'Wikipedia (Jeff Bower): "on June 1, 2018, Bower was fired from his position", citing the Detroit Free Press')],
    ('Ed Stefanski', 'DET'): [('start', '2018-05-24', 'https://www.hoopsrumors.com/2018/08/longest-tenured-nba-gmspresidents-2.html', 'Hoops Rumors: Ed Stefanski, Pistons (senior advisor): May 24, 2018; ESPN 2018-05-24 "Named Ed Stefanski senior executive"')],
    ('Joe Dumars', 'SAC'): [('end', '2020-09-16', 'https://www.hoopsrumors.com/2024/08/longest-tenured-nba-gms-presidents-3.html', 'interim until the day before Monte McNair (Hoops Rumors: Kings GM since September 17, 2020)'),
                            ('start', '2020-08-14', 'https://site.api.espn.com/apis/site/v2/sports/basketball/nba/transactions?season=2020&limit=1000', 'ESPN 2020-08-14: "Vlade Divac has stepped down as general manager of the Sacramento Kings and will be replaced on an interim basis by Joe Dumars"')],
    ('Monte McNair', 'SAC'): [('start', '2020-09-17', 'https://www.hoopsrumors.com/2024/08/longest-tenured-nba-gms-presidents-3.html', 'Hoops Rumors: Monte McNair, Kings (GM): September 17, 2020')],
    ('Gregg Popovich', 'SAS'): [('start', '1994-05-31', 'https://www.hoopsrumors.com/2018/08/longest-tenured-nba-gmspresidents-2.html', 'Gregg Popovich , Spurs (president): May 31, 1994'),
                                ('extend', None, 'https://www.hoopsrumors.com/2026/09/longest-tenured-nba-gms-presidents-4.html', 'still president of basketball operations in the Sept 2026 list ("President of basketball operations Gregg Popovich and CEO RC Buford are also involved in Spurs\' decisions")')],
    ('R.C. Buford', 'SAS'): [('start', '2002-07-01', 'https://www.hoopsrumors.com/2015/09/longest-tenured-primary-basketball-executives.html', 'R.C. Buford , Spurs: July 2002 (month only)'),
                             ('end', '2019-07-22', 'https://www.nba.com/news/spurs-promote-buford-wright-gm', 'published 2019-07-23: "Spurs promote Buford to CEO; Wright to serve as GM"')],
    ('Brian Wright', 'SAS'): [('start', '2019-07-23', 'https://www.hoopsrumors.com/2026/09/longest-tenured-nba-gms-presidents-4.html', 'Brian Wright , Spurs (GM): July 23, 2019')],
    ('John Paxson', 'CHI'): [('extend', '2020-04-12', 'https://site.api.espn.com/apis/site/v2/sports/basketball/nba/transactions?season=2020&limit=1000',
                              '2020-04-13 "Relieved general mangager Gar Forman of his duties. Named Arturas Karnisovas executive vice president of basketball operations. Named John Paxson senior advisor"')],
    ('Trevor Bukstein', 'PHO'): [('end', '2019-04-10', 'https://site.api.espn.com/apis/site/v2/sports/basketball/nba/transactions?season=2019&limit=1000',
                                  '2019-04-11 "Removed the interim tag from general manager James Jones"; Hoops Rumors (Aug 2024): Jones "was named the lone, permanent head of basketball operations on April 11, 2019"')],
    ('Gersson Rosas', 'DAL'): [('end', '2013-10-29', 'https://www.hoopsrumors.com/2013/10/mavericks-gersson-rosas.html', '"Gersson Rosas Resigns As Mavs GM", published 2013-10-29')],
    ('Bryan Colangelo', 'TOR'): [('end', '2013-05-30', 'https://www.si.com/nba/2013/05/31/masai-ujiri-denver-nuggets-toronto-raptors',
                                  'Colangelo, "who had overseen basketball operations, would be kept on in an advisory role"; the new GM "would report directly to [Leiweke], not Colangelo" (Ujiri named GM 2013-05-31)')],
    ('Doc Rivers', 'LAC'): [('end', '2017-08-03', 'https://www.nba.com/news/la-clippers-announce-separate-roles-doc-rivers-lawrence-frank',
                             'Aug 4, 2017: "Lawrence Frank will assume responsibility for basketball operations. Frank and Rivers will be peers"')],
    ('Lawrence Frank', 'LAC'): [('start', '2017-08-04', 'https://www.nba.com/news/la-clippers-announce-separate-roles-doc-rivers-lawrence-frank',
                                 'Aug 4, 2017: "Lawrence Frank will assume responsibility for basketball operations"')],
    ('James Jones', 'PHO'): [('end', '2025-04-30', 'https://www.nba.com/news/suns-announce-basketball-operations-changes',
                              'May 1, 2025: "Brian Gregory has been named general manager and James Jones will transition to the role of senior advisor"')],
    ('Lenny Wilkens', 'OKC'): [('end', '2007-06-06', 'https://www.spokesman.com/stories/2007/jul/07/another-link-cut',
                                'When the Sonics hired Sam Presti on June 7, Bennett announced that Presti held authority on all basketball-related decisions, and Wilkens would resume his role as vice chairman')],
    ('Sam Presti', 'OKC'): [('start', '2007-06-07', 'https://www.spokesman.com/stories/2007/jul/07/another-link-cut',
                             'the Sonics hired Sam Presti as their general manager on June 7 ... Presti held authority on all basketball-related decisions')],
    ('Dave Twardzik', 'ORL'): [('end', '2006-05-02', 'https://site.api.espn.com/apis/site/v2/sports/basketball/nba/transactions?season=2006&limit=1000',
                                '2006-05-03 "Promoted Otis Smith to general manager"; 2008-06-02 Twardzik is "assistant general manager"')],
    ('Mike Gansey', 'PHI'): [('start', '2026-06-04', 'https://www.nba.com/sixers/team/front-office/mike-gansey',
                              'Mike Gansey joined the Philadelphia 76ers as the President of Basketball Operations on June 4, 2026')],
    ('Ben Tenzer', 'DEN'): [('start', '2025-06-23', 'https://www.nba.com/nuggets/news/nuggets-name-ben-tenzer-as-executive-vice-president-of-basketball-operations-and-jonathan-wallace-as-executive-vice-president-of-player-personnel',
                             'published 2025-06-23: Tenzer and Wallace "our Executive Vice Presidents who will oversee the front office"')],
    ('Scott Perry', 'SAC'): [('start', '2025-04-21', 'https://cdn.nba.com/teams/uploads/sites/1610612758/2025/10/2025-26-Sacramento-Kings-Media-Guide-copy.pdf',
                              'Kings 2025-26 media guide: joined the Kings on April 21, 2025 as general manager')],
    # ---- summer handovers dated from the press (B549, Dec 25 2026). Basketball-Reference counts games, so a change of head
    # in the offseason had no date, and the new man was credited with the whole summer, the draft included. Each row is a
    # date a page states, or ('seen') a day it still has the outgoing man at work.
    ('Harry Glickman', 'POR'): [('end', '1981-05-18', 'https://www.basketball-reference.com/executives/glickha99x.html', 'Basketball-Reference, as a search result shows it: "Portland Trail Blazers: 1970 to May 18, 1981"')],
    ('Carl Scheer', 'LAC'): [('start', '1984-07-01', 'https://en.wikipedia.org/wiki/Carl_Scheer', 'joined the Clippers in July 1984 (month only), after the June 19 draft')],
    ('Bob Whitsitt', 'OKC'): [('start', '1986-05-28', 'https://archive.seattletimes.com/archive/20060719/sonicstimeline19/a-look-at-the-sonics-39-seasons-in-seattle', 'Seattle Times timeline, May 28, 1986: "Bob Whitsitt is hired as team president."'),
                              ('end', '1994-06-21', 'https://archive.seattletimes.com/archive/19940622/1916842/trader-bob-makes-final-deal', 'Seattle Times, June 22, 1994: released the day before, ahead of the June 29 draft')],
    ('Pat Williams', 'PHI'): [('seen', '1986-06-17', 'https://foxsports.com/stories/nba/the-1986-draft-proved-anything-but-magical-for-philadelphia-76ers', 'he made the June 16, 1986 trades and the draft of June 17: "I flew that next day to Orlando"; the Inquirer (June 25, 2014): "A few days after his trade barrage, Williams left for Orlando"')],
    ('Carl Scheer', 'DEN'): [('end', '1984-04-30', 'https://denverstiffs.com/remembering-vince-boryla-and-the-second-golden-era-of-nuggets', 'let go at the end of the 1983-84 season, before Vince Boryla took over (the day is not given)')],
    ('Vince Boryla', 'DEN'): [('start', '1984-05-01', 'https://denverstiffs.com/remembering-vince-boryla-and-the-second-golden-era-of-nuggets', 'made the June 7, 1984 trade with Portland "just one month after taking over for the popular Scheer" (month only)'),
                              ('seen', '1987-10-15', 'https://denverstiffs.com/remembering-vince-boryla-and-the-second-golden-era-of-nuggets', '"Boryla resigned just days before the 1987-88 season began" (it began November 6, 1987; the day is not given)')],
    ('Al Bianchi', 'NYK'): [('start', '1987-07-08', 'https://newspaper.library.tamu.edu/lccn/sn86088544/1987-07-09/ed-1/seq-7.pdf', 'The Battalion (AP), July 9, 1987: named the day before, after a 12-week search for a successor to Scotty Stirling')],
    ('Allan Bristow', 'NOP'): [('start', '1990-04-23', 'https://scholar.lib.vt.edu/VA-news/ROA-Times/issues/1990/rt9004/900424/04240081.htm', 'Roanoke Times, April 24, 1990: hired by Charlotte on April 23')],
    ('Dave Gavitt', 'BOS'): [('start', '1990-05-29', 'https://www.deseret.com/1990/5/30/18864258/gavitt-will-head-celtics-operations/', 'Deseret News, May 30, 1990: "the new head of basketball operations for the Boston Celtics", who "accepted the offer Tuesday" (May 29)')],
    ('Bob Ferry', 'WAS'): [('end', '1990-06-12', 'https://en.wikipedia.org/wiki/Bob_Ferry', 'resigned as general manager on June 12, 1990')],
    ('John Nash', 'WAS'): [('start', '1990-06-18', 'https://www.upi.com/Archives/1990/06/25/Bullets-Jazz-Kings-make-three-way-deal/7287646286400/', 'UPI, June 25, 1990: John Nash "replaced Bob Ferry last week" (the week of June 18; the day is not given)')],
    ('Bernie Bickerstaff', 'DEN'): [('start', '1990-07-11', 'https://archive.seattletimes.com/archive/19900711/1081585/bickerstaff-to-accept-denver-job----ex-sonic-coach-to-become-gm', 'Seattle Times, July 11, 1990: introduced by Denver that day; the job had been open through the draft (Roanoke Times, June 23, 1990)')],
    ('Gene Shue', 'PHI'): [('start', '1990-07-24', 'https://archive.seattletimes.com/archive/19900724/1083893/ex-coach-named-general-manager-for-philadelphia', 'Seattle Times, July 24, 1990: named general manager, succeeding John Nash, "who resigned at the end of last season"')],
    ('Mike Dunleavy', 'MIL'): [('start', '1992-05-12', 'https://www.upi.com/Archives/1992/05/12/Dunleavy-quits-Lakers-returns-to-Bucks/7621705643200/', 'UPI, May 12, 1992: "Dunleavy quits Lakers, returns to Bucks"')],
    ('Steve Patterson', 'HOU'): [('seen', '1993-07-30', 'https://www.houstonpress.com/news/greed-head-6571194/', 'general manager at the June 30, 1993 draft (The Battalion, July 1, 1993) and dismissed shortly after Les Alexander took over; the sale closed on Friday, July 30, 1993 (The Battalion, August 2, 1993)')],
    ('Bob Whitsitt', 'POR'): [('start', '1994-07-13', 'https://www.deseret.com/1994/7/13/19119668/whitsitt-joins-trail-blazers-front-office/', 'Deseret News, July 13, 1994: hired by Portland, which had no general manager at the June 29 draft (Spokesman-Review, July 9, 1994)')],
    ('Kevin McHale', 'MIN'): [('start', '1995-05-11', 'https://www.startribune.com/timeline-of-glen-taylors-ownership-of-the-timberwolves-and-lynx/601378011', 'Star Tribune timeline, May 11, 1995: Glen Taylor fires Jack McCloskey and replaces him with Kevin McHale')],
    ('John Gabriel', 'ORL'): [('start', '1996-04-29', 'https://www.nba.com/magic/news/orlando-magic-induct-john-gabriel-and-brian-hill-magic-hall-fame-20220302', 'Orlando Magic Hall of Fame release (March 2, 2022): promoted to general manager on April 29, 1996')],
    ('Wes Unseld', 'WAS'): [('start', '1996-05-01', 'https://digital.lib.ku.edu/islandora/object/ku-udk%3A67684/datastream/OCR/download', "University Daily Kansan, May 2, 1996, Wednesday's transactions: \"WASHINGTON BULLETS-Named Wes Unseld vice president and general manager\""),
                            ('start', '2001-09-25', 'https://www.nba.com/wizards/news/mj_010924.html', 'back in charge when Michael Jordan gave up the presidency to play, announced for September 25, 2001')],
    ('Michael Jordan', 'WAS'): [('end', '2001-09-24', 'https://www.nba.com/wizards/news/mj_010924.html', 'president of basketball operations until he signed to play, September 25, 2001; he ran the June 27, 2001 draft (ESPN, June 28, 2001)')],
    ('Dave Checketts', 'NYK'): [('end', '1999-06-25', 'https://www.cbsnews.com/news/knicks-give-layden-multi-yrs', "de facto general manager from April 21, 1999 (University Daily Kansan, April 22, 1999); Ed Tapscott was \"performing the general manager's duties on an interim basis since the end of the NBA Finals\" (June 25, 1999)")],
    ('Ed Tapscott', 'NYK'): [('end', '1999-08-09', 'https://www.cbsnews.com/news/knicks-give-layden-multi-yrs', 'interim until Scott Layden was named (CBS/AP, August 10, 1999)')],
    ('Scott Layden', 'NYK'): [('start', '1999-08-10', 'https://www.cbsnews.com/news/knicks-give-layden-multi-yrs', 'CBS/AP, August 10, 1999: "Layden, who spent 18 years with the Utah Jazz, joins the Knicks as general manager"')],
    ('Scott Layden', 'UTA'): [('end', '1999-08-09', 'https://www.cbsnews.com/news/oconnor-named-jazz-vp', 'left for New York on August 10, 1999 (CBS/AP: Kevin O\'Connor "succeeds Scott Layden, who left Aug. 10")')],
    ("Kevin O'Connor", 'UTA'): [('start', '1999-08-26', 'https://www.cbsnews.com/news/oconnor-named-jazz-vp', 'CBS/AP: hired on Thursday, August 26, 1999')],
    ('Bob Weinhauer', 'MIL'): [('end', '1999-08-11', 'https://www.cbsnews.com/news/bucks-wont-renew-gm-deal', "contract not renewed (CBS/AP; Wikipedia, citing the New York Times: August 11, 1999)")],
    ('Ernie Grunfeld', 'MIL'): [('start', '1999-08-13', 'https://www.cbsnews.com/news/bucks-hire-grunfeld-as-gm', 'CBS/AP: hired by Milwaukee on August 13, 1999')],
    ('Billy Knight', 'MEM'): [('start', '2000-05-10', 'https://www.espn.com/nba/news/2000/0508/523149.html', 'ESPN, May 8, 2000: news conference to name him general manager on Wednesday, May 10')],
    ('Joe Dumars', 'DET'): [('start', '2000-06-06', 'https://www.mitchalbom.com/for-better-or-worse-dumars-takes-pistons/', 'Detroit Free Press, June 6, 2000: the Pistons name Joe Dumars "their president of basketball operations" that day')],
    ('Mitch Kupchak', 'LAL'): [('start', '2000-08-07', 'https://www.cbsnews.com/news/as-expected-west-retires', 'CBS/AP: Jerry West retired on Monday, August 7, 2000; Kupchak succeeds him')],
    ('Jeff Bower', 'NOP'): [('start', '2005-10-01', 'https://www.ptt.cc/bbs/Pelicans/M.1128224421.A.EE5.html', "team release (as posted October 2, 2005, Taiwan time): \"Allan Bristow has stepped down as general manager due to health concerns\" and Jeff Bower is promoted")],
    ('Steve Kerr', 'PHO'): [('end', '2010-06-30', 'https://www.nba.com/suns/news/kerr_100615.html', 'Suns, June 15, 2010: will not return when his contract ends on June 30; Fox Sports: "left the team at the end of June"')],
    ('Donnie Walsh', 'IND'): [('start', '2012-06-27', 'https://www.nba.com/pacers/news/bird-provides-seamless-transition-walsh-and-pritchard', 'Pacers.com and UPI, June 27, 2012: named president of basketball operations as Larry Bird leaves')],
    ('Mike Budenholzer', 'ATL'): [('start', '2014-09-12', 'https://www.nba.com/hawks/news/koonin-ferry-taking-leave-absence', 'Hawks, September 12, 2014: Danny Ferry takes a leave of absence and Mike Budenholzer takes over basketball operations')],
    ('Flip Saunders', 'MIN'): [('end', '2015-09-11', 'https://www.nba.com/timberwolves/sam-mitchell-serve-timberwolves-interim-head-coach', 'Timberwolves, September 11, 2015: Saunders steps away for treatment; he was president of basketball operations through the 2015 draft')],
    ('David Griffin', 'CLE'): [('end', '2017-06-19', 'https://www.nba.com/news/cleveland-cavaliers-and-general-manager-david-griffin-part-ways', 'NBA.com, June 19, 2017: the Cavaliers and David Griffin part ways')],
    ('Justin Zanik', 'UTA'): [('start', '2021-06-27', 'https://www.nba.com/news/utah-jazz-executive-vp-of-basketball-operations-dennis-lindsey-to-move-into-advisory-role', 'NBA.com and Deseret News, June 27, 2021: Dennis Lindsey steps down; Justin Zanik runs basketball operations')],
    ('Sachin Gupta', 'MIN'): [('start', '2021-09-22', 'https://www.nba.com/news/gersson-rosas-out-as-timberwolves-president-of-basketball-operations', 'NBA.com, September 22, 2021: Gersson Rosas out; Sachin Gupta takes over')],
}

# people in charge the feeds do not list as heads: added as tenures (credited by the hierarchy rule)
EXTRA_TENURES = [
    {'person': 'Jonathan Wallace', 'team': 'DEN', 'start': '2025-06-23', 'title': 'executive vice president of player personnel',
     'source': 'https://www.nba.com/nuggets/news/nuggets-name-ben-tenzer-as-executive-vice-president-of-basketball-operations-and-jonathan-wallace-as-executive-vice-president-of-player-personnel',
     'says': '"Ben Tenzer and Jon Wallace as our Executive Vice Presidents who will oversee the front office" (2025-06-23)'},
    {'person': 'Trevor Bukstein', 'team': 'PHO', 'start': '2018-10-08', 'title': 'assistant general manager (interim co-GM)',
     'source': 'https://www.nba.com/suns/press-release/suns-relieve-ryan-mcdonough-general-manager-duties',
     'says': 'Oct 8, 2018: "In the interim, general manager duties will be handled by Vice President of Basketball Operations James Jones and Assistant General Manager Trevor Bukstein."',
     'also': 'https://www.hoopsrumors.com/2024/08/longest-tenured-nba-gms-presidents-3.html'},
    {'person': 'Ed Tapscott', 'team': 'NYK', 'start': '1999-06-26', 'title': 'player personnel director (interim general manager)',
     'source': 'https://www.cbsnews.com/news/knicks-give-layden-multi-yrs',
     'says': '"performing the general manager\'s duties on an interim basis since the end of the NBA Finals" (CBS/AP, August 10, 1999; the Finals ended June 25)'},
]

# Spans when the job was empty and a source says so (B549): moves made then belong to nobody, not to a man hired later.
# Offseason only: a season's games always belong to someone. Any other gap between two dated heads still goes to the
# successor (credit.date_handovers).
VACANT = [
    {'team': 'NYK', 'from': '1987-04-19', 'to': '1987-07-07', 'source': 'https://newspaper.library.tamu.edu/lccn/sn86088544/1987-07-09/ed-1/seq-7.pdf',
     'says': 'Al Bianchi named July 8, 1987 after a 12-week search (it began as the season ended); New York drafted Mark Jackson on June 22'},
    {'team': 'PHI', 'from': '1990-06-18', 'to': '1990-07-23', 'source': 'https://archive.seattletimes.com/archive/19900724/1083893/ex-coach-named-general-manager-for-philadelphia',
     'says': 'John Nash "resigned at the end of last season" and was in Washington the week of June 18; Gene Shue named July 24, 1990'},
    {'team': 'POR', 'from': '1994-05-19', 'to': '1994-07-12', 'source': 'https://www.kerryeggers.com/stories/2026/rick-adelman-is-gone-but-definitely-not-forgotten',
     'says': 'Geoff Petrie "resigned" "a few days before Adelman was fired" (May 19, 1994); no general manager at the June 29 draft (Spokesman-Review, July 9, 1994); Bob Whitsitt hired July 13'},
    {'team': 'CLE', 'from': '2005-04-22', 'to': '2005-06-26', 'source': 'https://site.api.espn.com/apis/site/v2/sports/basketball/nba/transactions?season=2005&limit=1000',
     'says': 'Jim Paxson dismissed April 21, 2005; Danny Ferry named June 27 (spokesman.com/stories/2005/jun/27/ferry-named-cavs-gm); Mike Brown was hired as coach between the two'},
    {'team': 'PHO', 'from': '2010-07-01', 'to': '2010-07-19', 'source': 'https://www.nba.com/suns/news/babby_newsroom_100720.html',
     'says': 'Steve Kerr left on June 30, 2010; Lon Babby named president of basketball operations July 20'},
]

# who led when two were in charge together. Each rule covers a team and a span; 'lead' takes the
# credit, 'under' are No. 2s (shown, not counted), 'co' are real co-leads (equal split).
HIERARCHY = [
    {'team': 'MIA', 'from': '1995-09-01', 'to': '2008-10-29', 'lead': 'Pat Riley', 'under': ['Dave Wohl', 'Randy Pfund'], 'basis': 'source: primary basketball executive',
     'source': 'https://www.hoopsrumors.com/2015/09/longest-tenured-primary-basketball-executives.html', 'says': 'Hoops Rumors lists Riley as the Heat\'s primary basketball executive since September 1995; Basketball-Reference lists Wohl, then Pfund, as executives under him'},
    {'team': 'PHI', 'from': '2020-11-02', 'to': '2020-12-23', 'lead': 'Daryl Morey', 'under': ['Elton Brand'], 'basis': 'title',
     'source': 'https://www.nba.com/sixers/news/team-names-morey-president-basketball-operations',
     'says': 'Nov 2, 2020: Morey named president of basketball operations; "In addition, the team announced that General Manager Elton Brand has signed a multi-year contract extension."'},
    {'team': 'NOP', 'from': '2001-06-04', 'to': '2003-05-07', 'lead': 'Bob Bass', 'under': ['Jeff Bower'], 'basis': 'title',
     'source': 'https://www.cbc.ca/sports/basketball/bower-steps-down-as-hornets-gm-1.407059',
     'says': 'May 8, 2003: "Hornets executive vice-president of basketball operations Bob Bass"; Bower was general manager (ESPN 2001-06-04 "Promoted Jeff Bower to general manager")'},
    {'team': 'GSW', 'from': '2004-05-20', 'to': '2007-05-30', 'lead': 'Chris Mullin', 'under': ['Rod Higgins'], 'basis': 'title',
     'source': 'https://site.api.espn.com/apis/site/v2/sports/basketball/nba/transactions?season=2004&limit=1000',
     'says': 'Mullin executive vice president of basketball operations; 2004-05-20 "named Rod Higgins general manager"'},
    {'team': 'ORL', 'from': '2005-05-23', 'to': '2006-05-02', 'co': ['Dave Twardzik', 'Otis Smith'], 'basis': 'co-leads',
     'source': 'https://site.api.espn.com/apis/site/v2/sports/basketball/nba/transactions?season=2005&limit=1000',
     'says': '2005-05-23 "named director of player personnel Dave Twardzik and director of player development Otis Smith to run the basketball operations"'},
    {'team': 'PHO', 'from': '2010-07-20', 'to': '2013-04-16', 'lead': 'Lon Babby', 'under': ['Lance Blanks'], 'basis': 'title',
     'source': 'https://site.api.espn.com/apis/site/v2/sports/basketball/nba/transactions?season=2010&limit=1000',
     'says': '2010-07-20 "Named Lon Babby president of basketball operations"; Blanks general manager'},
    {'team': 'TOR', 'from': '2011-10-26', 'to': '2013-05-30', 'lead': 'Bryan Colangelo', 'under': ['Ed Stefanski'], 'basis': 'title',
     'source': 'https://site.api.espn.com/apis/site/v2/sports/basketball/nba/transactions?season=2011&limit=1000',
     'says': 'Colangelo "president and general manager" (ESPN 2006-02-28); 2011-10-26 "Named Ed Stefanski executive vice president of basketball operations"'},
    {'team': 'TOR', 'from': '2013-05-31', 'to': '2017-05-22', 'lead': 'Masai Ujiri', 'under': ['Jeff Weltman'], 'basis': 'reports to',
     'source': 'https://thescore.com/nba/news/1091744',
     'says': 'Sep 2, 2016: "Ujiri will continue to oversee basketball operations ... since taking over for former general manager Bryan Colangelo in 2013"'},
    {'team': 'DAL', 'from': '2002-07-01', 'to': '2005-03-18', 'co': ['Don Nelson', 'Donn Nelson'], 'basis': 'hierarchy not sourced',
     'source': 'https://site.api.espn.com/apis/site/v2/sports/basketball/nba/transactions?season=2002&limit=1000',
     'says': '2002-07-01 "Named Donnie Nelson president of basketball operations"; 2003-07-01 "coach-general manager Don Nelson". No source found says who decided; equal split until one does'},
    {'team': 'DAL', 'from': '2013-07-22', 'to': '2013-10-29', 'lead': 'Donn Nelson', 'under': ['Gersson Rosas'], 'basis': 'title',
     'source': 'https://site.api.espn.com/apis/site/v2/sports/basketball/nba/transactions?season=2013&limit=1000',
     'says': 'Nelson president of basketball operations (2002 on); 2013-07-22 "Named Gersson Rosas general manager"'},
    {'team': 'MIN', 'from': '2013-09-06', 'to': '2016-05-31', 'lead_by_title': True, 'basis': 'title',
     'source': 'https://site.api.espn.com/apis/site/v2/sports/basketball/nba/transactions?season=2013&limit=1000',
     'says': 'Saunders, then Thibodeau, president of basketball operations; Milt Newton general manager (2013-09-06 "Named Milt Newton general manager")'},
    {'team': 'LAC', 'from': '2016-06-30', 'to': '2017-08-03', 'lead': 'Doc Rivers', 'under': ['Lawrence Frank'], 'basis': 'reports to',
     'source': 'https://www.nba.com/clippers/news/press-release-executive-vp-basketball-operations-lawrence-frank',
     'says': 'June 30, 2016: Frank will "report directly to Clippers President of Basketball Operations and Head Coach Doc Rivers"'},
    {'team': 'LAL', 'from': '2017-02-21', 'to': '2019-04-09', 'lead': 'Magic Johnson', 'under': ['Rob Pelinka'], 'basis': 'reports to',
     'source': 'https://www.nba.com/news/lakers-sign-rob-pelinka-to-contract-extension',
     'says': '"When he first joined the Lakers\' front office, Pelinka was the general manager reporting to Magic Johnson"'},
    {'team': 'SAC', 'from': '2017-04-21', 'to': '2017-07-13', 'lead': 'Vlade Divac', 'under': ['Scott Perry'], 'basis': 'reports to',
     'source': 'https://www.nba.com/kings/news/kings-name-scott-perry-executive-vice-president-basketball-ops',
     'says': 'Apr 21, 2017: "Perry will report directly to Divac"'},
    {'team': 'DEN', 'from': '2017-06-15', 'to': '2020-04-12', 'lead': 'Tim Connelly', 'under': ['Arturas Karnisovas'], 'basis': 'title',
     'source': 'https://site.api.espn.com/apis/site/v2/sports/basketball/nba/transactions?season=2017&limit=1000',
     'says': '2017-06-15 "Promoted Arturas Karnisovas to general manager and Tim Connelly president of basketball operations"'},
    {'team': 'TOR', 'from': '2017-06-28', 'to': '2025-06-27', 'lead': 'Masai Ujiri', 'under': ['Bobby Webster'], 'basis': 'title',
     'source': 'https://thescore.com/nba/news/1091744',
     'says': 'Ujiri president (Sep 2016: "Raptors extend president Ujiri"); 2017-06-28 ESPN "Promoted Bobby Webster to general manager"'},
    {'team': 'NYK', 'from': '2017-07-14', 'to': '2020-02-03', 'lead': 'Steve Mills', 'under': ['Scott Perry'], 'basis': 'title',
     'source': 'https://site.api.espn.com/apis/site/v2/sports/basketball/nba/transactions?season=2017&limit=1000',
     'says': '2017-07-14 "Promoted Steve Mills to president. Named Scott Perry general manager."'},
    {'team': 'MIN', 'from': '2024-07-10', 'to': None, 'lead': 'Tim Connelly', 'under': ['Matt Lloyd'], 'basis': 'title',
     'source': 'https://www.nba.com/timberwolves/news/minnesota-timberwolves-promote-matt-lloyd-to-general-manager',
     'says': 'July 10, 2024: "Timberwolves President of Basketball Operations Tim Connelly" announced Lloyd\'s promotion to General Manager'},
    {'team': 'UTA', 'from': '2025-06-02', 'to': None, 'lead': 'Austin Ainge', 'under': ['Danny Ainge'], 'basis': 'final say',
     'source': 'https://www.hoopsrumors.com/2025/06/jazz-owner-austin-ainge-will-run-show.html',
     'says': 'June 2, 2025: owner Ryan Smith "declared ... Austin Ainge will have final say on personnel decisions. \'This is Austin\'s show\'"; Danny Ainge remains CEO and alternate governor',
     'under_role': 'CEO and alternate governor (not credited: the owner gave Austin Ainge final say)'},
    {'team': 'DAL', 'from': '2025-11-11', 'to': '2026-05-03', 'co': ['Michael Finley', 'Matt Riccardi'], 'basis': 'co-leads',
     'source': 'https://www.hoopsrumors.com/2025/11/mavs-to-make-michael-finley-matt-riccardi-interim-co-gms.html',
     'says': 'Nov 11, 2025: "the Mavericks will make Michael Finley and Matt Riccardi their interim co-GMs"'},
    {'team': 'DEN', 'from': '2025-06-23', 'to': None, 'co': ['Ben Tenzer', 'Jonathan Wallace'], 'basis': 'co-leads',
     'source': 'https://www.nba.com/nuggets/news/nuggets-name-ben-tenzer-as-executive-vice-president-of-basketball-operations-and-jonathan-wallace-as-executive-vice-president-of-player-personnel',
     'says': '"Ben Tenzer and Jon Wallace as our Executive Vice Presidents who will oversee the front office"'},
    {'team': 'SAS', 'from': '2002-07-01', 'to': '2019-07-22', 'co': ['R.C. Buford', 'Gregg Popovich'], 'basis': 'sources conflict',
     'source': 'https://www.hoopsrumors.com/2015/09/longest-tenured-primary-basketball-executives.html', 'also': ['https://www.hoopsrumors.com/2017/08/longest-tenured-nba-gmspresidents.html', 'https://www.hoopsrumors.com/2018/08/longest-tenured-nba-gmspresidents-2.html'],
     'says': 'Sept 2015 list of each team\'s "primary personnel decision-maker": R.C. Buford, Spurs, July 2002. Aug 2017 and Aug 2018 lists: Popovich "has the final say on basketball decisions, even though GM R.C. Buford plays a huge part". The sources conflict, so equal split, flagged'},
    {'team': 'SAS', 'from': '2019-07-23', 'to': None, 'lead': 'Brian Wright', 'under': ['Gregg Popovich'], 'basis': 'decides',
     'source': 'https://www.hoopsrumors.com/2026/09/longest-tenured-nba-gms-presidents-4.html', 'also': ['https://www.hoopsrumors.com/2024/08/longest-tenured-nba-gms-presidents-3.html'],
     'says': 'Sept 2026: "President of basketball operations Gregg Popovich and CEO RC Buford are also involved in Spurs\' decisions, but we view Wright as the team\'s lead basketball executive." Aug 2024: Wright "is believed to lead most front office business, but Popovich\'s title indicates he\'s above Wright"',
     'under_role': 'president of basketball operations (involved in decisions; Hoops Rumors views Wright as the lead)'},
    {'team': 'CHI', 'from': '2009-05-21', 'to': '2020-04-12', 'co': ['Gar Forman', 'John Paxson'], 'basis': 'sources conflict',
     'source': 'https://www.hoopsrumors.com/2015/09/longest-tenured-primary-basketball-executives.html', 'also': ['https://www.hoopsrumors.com/2017/08/longest-tenured-nba-gmspresidents.html', 'https://www.hoopsrumors.com/2018/08/longest-tenured-nba-gmspresidents-2.html'],
     'says': 'Sept 2015 "primary personnel decision-maker": Gar Forman, Bulls, May 2009. Aug 2017 and 2018: "GM Gar Forman has played a major part in personnel decisions since his hiring in 2009, but Paxson is believed to still be the head of basketball operations, reporting only to ownership." The sources conflict, so equal split, flagged'},
    {'team': 'PHO', 'from': '2018-10-08', 'to': '2019-04-10', 'co': ['James Jones', 'Trevor Bukstein'], 'basis': 'co-leads',
     'source': 'https://www.nba.com/suns/press-release/suns-relieve-ryan-mcdonough-general-manager-duties', 'also': ['https://www.hoopsrumors.com/2024/08/longest-tenured-nba-gms-presidents-3.html'],
     'says': 'Oct 8, 2018: GM duties "will be handled by ... James Jones and ... Trevor Bukstein"; Hoops Rumors (Aug 2024): Jones "began serving as the Suns\' co-interim GM alongside Trevor Bukstein in October 2018, but was named the lone, permanent head of basketball operations on April 11, 2019"'},
    {'team': 'MIN', 'from': '2004-07-09', 'to': '2008-12-06', 'lead': 'Kevin McHale', 'under': ['Jim Stack'], 'basis': 'reports to',
     'source': 'https://www.nba.com/timberwolves/news/timberwolves_re-sign_stack.html', 'also': ['https://www.espn.com/nba/news/story?id=1837113'],
     'says': 'July 1, 2005 (Timberwolves release): "Vice President of Basketball Operations Kevin McHale today announced the NBA club has re-signed General Manager Jim Stack"; ESPN, July 2004 (read from a search excerpt; the page answers 202 to scripts): McHale "remains vice president of basketball operations and his role won\'t change"'},
]

# No. 2s who never appear as a head: shown on their pages, not counted. end None = still there (as of the source)
UNDER = [
    {'person': 'Jeff Bower', 'team': 'DET', 'start': '2014-06-03', 'end': '2018-05-07', 'title': 'general manager', 'under': 'Stan Van Gundy',
     'source': 'http://www.nba.com/pistons/news/detroit-pistons-name-jeff-bower-general-manager',
     'says': 'Wikipedia (Jeff Bower): "On June 3, 2014, Bower was named the general manager of the Detroit Pistons", citing the Pistons release; ESPN 2014-05-14 "Named Stan Van Gundy coach and president of basketball operations"'},
    {'person': 'Gersson Rosas', 'team': 'HOU', 'start': '2013-12-26', 'end': '2019-05-02', 'title': 'executive vice president of basketball operations', 'under': 'Daryl Morey',
     'source': 'https://www.nba.com/rockets/news/gersson-rosas-returning-rockets',
     'says': 'Houston Rockets General Manager Daryl Morey announced today that the team has re-hired Gersson Rosas ... He returns as Executive Vice President of Basketball Operations (published 2013-12-27T01:01Z); ends the day before his Minnesota tenure'},
    {'person': 'Chad Buchanan', 'team': 'IND', 'start': '2017-07-01', 'end': None, 'title': 'general manager', 'under': 'Kevin Pritchard',
     'source': 'https://www.nba.com/pacers/news/pacers-name-buchanan-general-manager-promote-dinwiddie', 'says': 'published 2017-07-01; 2025-26 media guide lists Pritchard President, Buchanan General Manager'},
    {'person': 'Mike Gansey', 'team': 'CLE', 'start': '2022-02-23', 'end': '2026-06-03', 'title': 'general manager', 'under': 'Koby Altman',
     'source': 'https://www.nba.com/cavaliers/mike-gansey-elevated-cavaliers-general-manager', 'says': '"Gansey will continue assisting Altman in scouting and personnel decisions" (2022-02-23); left for Philadelphia June 4, 2026'},
    {'person': 'Michael Winger', 'team': 'LAC', 'start': '2017-08-23', 'end': '2023-05-23', 'title': 'general manager', 'under': 'Lawrence Frank',
     'source': 'https://nba.com/article/2017/08/23/los-angeles-clippers-close-deal-michael-winger-new-gm', 'says': '"Winger and Redden will report to Lawrence Frank" (2017-08-23); ends the day before his Washington tenure'},
    {'person': 'Andy Elisburg', 'team': 'MIA', 'start': '2013-09-28', 'end': None, 'title': 'senior vice president of basketball operations and general manager', 'under': 'Pat Riley',
     'source': 'https://site.api.espn.com/apis/site/v2/sports/basketball/nba/transactions?season=2013&limit=1000', 'says': '2013-09-28 "Promoted Andy Elisburg to senior vice president of basketball operations and general manager"; nba.com bio: assists "President Pat Riley in running the basketball operation"',
     'also': 'https://www.nba.com/heat/bio/andy-elisburg'},
    {'person': 'Anthony Parker', 'team': 'ORL', 'start': '2023-07-05', 'end': None, 'title': 'general manager', 'under': 'Jeff Weltman',
     'source': 'https://www.nba.com/news/anthony-parker-new-gm-orlando-magic', 'says': 'July 5, 2023: Magic "promoting Anthony Parker to general manager"; Weltman President of Basketball Operations'},
    {'person': 'Will Dawkins', 'team': 'WAS', 'start': '2023-06-08', 'end': None, 'title': 'general manager', 'under': 'Michael Winger',
     'source': 'https://www.hoopsrumors.com/2023/06/wizards-notes-winger-dawkins-schlenk-draft.html', 'says': '"Winger made it clear he would be accountable as the team\'s primary decision-maker, Dawkins will run the day-to-day operations"'},
    {'person': 'Mike Schmitz', 'team': 'DAL', 'start': '2026-05-08', 'end': None, 'title': 'general manager', 'under': 'Masai Ujiri',
     'source': 'https://www.nba.com/mavs/news/dallas-mavericks-name-mike-schmitz-general-manager', 'says': '"Schmitz will report to President Masai Ujiri" (2026-05-08)'},
    {'person': 'Justin Zanik', 'team': 'UTA', 'start': '2021-12-15', 'end': None, 'title': 'general manager', 'under': 'Danny Ainge',
     'source': 'https://www.nba.com/jazz/news/danny-ainge-appointed-alternate-governor-and-ceo-utah-jazz-basketball', 'says': 'Dec 15, 2021: Ainge CEO of Utah Jazz Basketball; "the incredible leadership of General Manager Justin Zanik"'},
]

# titles read from a source (the lead's title on the page): (person, franchise) -> [(date, title, source)]
TITLES = {
    ('Milt Newton', 'MIN'): [('2013-09-06', 'general manager', 'https://site.api.espn.com/apis/site/v2/sports/basketball/nba/transactions?season=2013&limit=1000')],
    ('Rob Pelinka', 'LAL'): [('2017-03-07', 'general manager', 'https://site.api.espn.com/apis/site/v2/sports/basketball/nba/transactions?season=2017&limit=1000'),
                             ('2025-04-18', 'president of basketball operations and general manager', 'https://www.nba.com/news/lakers-sign-rob-pelinka-to-contract-extension')],
    ('Onsi Saleh', 'ATL'): [('2025-04-21', 'general manager', 'https://www.nba.com/news/onsi-saleh-new-gm-landry-fields-out-hawks'),
                            ('2026-05-28', 'president of basketball operations', 'https://www.nba.com/news/hawks-promote-onsi-saleh-president-basketball-operations')],
    ('Brad Stevens', 'BOS'): [('2021-06-02', 'president of basketball operations', 'https://www.nba.com/news/brad-stevens-nba-executive-of-year-2025-26')],
    ('Bryson Graham', 'CHI'): [('2026-05-04', 'executive vice president of basketball operations', 'https://www.nba.com/bulls/news/bulls-name-bryson-graham-executive-vice-president-basketball-operations')],
    ('Jeff Peterson', 'CHO'): [('2024-03-05', 'president of basketball operations', 'https://cdn.nba.com/teams/uploads/sites/1610612766/2025/10/2025-26_CHA_MediaGuide.pdf')],
    ('Masai Ujiri', 'DAL'): [('2026-05-04', 'president and alternate governor', 'https://www.nba.com/mavs/news/dallas-mavericks-name-masai-ujiri-president-and-alternate-governor')],
    ('Ben Tenzer', 'DEN'): [('2025-06-23', 'executive vice president of basketball operations', 'https://www.nba.com/nuggets/news/nuggets-name-ben-tenzer-as-executive-vice-president-of-basketball-operations-and-jonathan-wallace-as-executive-vice-president-of-player-personnel')],
    ('Trajan Langdon', 'DET'): [('2024-05-31', 'president of basketball operations', 'https://www.nba.com/news/pistons-name-trajan-langdon-president-of-basketball-operations')],
    ('Mike Dunleavy', 'GSW'): [('2023-06-16', 'general manager', 'https://www.nba.com/warriors/news/dunleavy-ready-to-take-on-new-role-as-dubs-top-basketball-decision-maker-20230620')],
    ('Rafael Stone', 'HOU'): [('2020-10-15', 'general manager', 'https://nba.com/article/2020/10/15/daryl-morey-rockets-gm-steps-down')],
    ('Kevin Pritchard', 'IND'): [('2017-05-01', 'president of basketball operations', 'https://www.nba.com/pacers/news/pacers-name-buchanan-general-manager-promote-dinwiddie')],
    ('Koby Altman', 'CLE'): [('2022-02-23', 'president of basketball operations', 'https://www.nba.com/cavaliers/mike-gansey-elevated-cavaliers-general-manager')],
    ('Lawrence Frank', 'LAC'): [('2017-08-04', 'president of basketball operations', 'https://www.nba.com/news/la-clippers-announce-separate-roles-doc-rivers-lawrence-frank')],
    ('Doc Rivers', 'LAC'): [('2016-06-30', 'president of basketball operations', 'https://www.nba.com/clippers/news/press-release-executive-vp-basketball-operations-lawrence-frank')],
    ('Zach Kleiman', 'MEM'): [('2019-04-11', 'executive vice president of basketball operations and general manager', 'https://www.nba.com/news/memphis-grizzlies-front-office-shakeup')],
    ('Pat Riley', 'MIA'): [('2013-09-28', 'president', 'https://www.nba.com/heat/bio/andy-elisburg')],
    ('Jon Horst', 'MIL'): [('2017-06-16', 'general manager', 'https://www.nba.com/bucks/news/milwaukee-bucks-name-jon-horst-general-manager')],
    ('Joe Dumars', 'NOP'): [('2025-04-16', 'executive vice president of basketball operations', 'https://www.nba.com/news/pelicans-name-joe-dumars-executive-vp-basketball-operations')],
    ('Leon Rose', 'NYK'): [('2020-03-02', 'president', 'https://www.nba.com/news/new-york-knicks-hire-leon-rose-president')],
    ('Sam Presti', 'OKC'): [('2026-07-19', 'executive vice president and general manager', 'https://www.nba.com/thunder/news/release-trade-260719')],
    ('Jeff Weltman', 'ORL'): [('2017-05-23', 'president of basketball operations', 'https://www.nba.com/news/anthony-parker-new-gm-orlando-magic')],
    ('Mike Gansey', 'PHI'): [('2026-06-04', 'president of basketball operations', 'https://www.nba.com/sixers/team/front-office/mike-gansey')],
    ('Brian Gregory', 'PHO'): [('2025-05-01', 'general manager', 'https://www.nba.com/news/suns-announce-basketball-operations-changes')],
    ('Joe Cronin', 'POR'): [('2022-05-10', 'general manager', 'https://www.nba.com/blazers/forwardcenter/joe-cronin-shakes-interim-tag-become-portlands-11th-general-manager')],
    ('Scott Perry', 'SAC'): [('2025-04-21', 'general manager', 'https://cdn.nba.com/teams/uploads/sites/1610612758/2025/10/2025-26-Sacramento-Kings-Media-Guide-copy.pdf')],
    ('Brian Wright', 'SAS'): [('2019-07-23', 'general manager', 'https://www.nba.com/news/spurs-promote-buford-wright-gm')],
    ('Bobby Webster', 'TOR'): [('2026-06-08', 'general manager and executive vice president', 'https://www.nba.com/news/raptors-extend-promote-general-manager-bobby-webster')],
    ('Austin Ainge', 'UTA'): [('2025-06-02', 'president of basketball operations', 'https://www.hoopsrumors.com/2025/06/jazz-owner-austin-ainge-will-run-show.html')],
    ('Danny Ainge', 'UTA'): [('2021-12-15', 'CEO of Utah Jazz Basketball and alternate governor', 'https://www.nba.com/jazz/news/danny-ainge-appointed-alternate-governor-and-ceo-utah-jazz-basketball')],
    ('Michael Winger', 'WAS'): [('2023-05-24', 'president, Monumental Basketball', 'https://www.hoopsrumors.com/2023/05/wizards-to-hire-michael-winger-to-run-front-office.html')],
    ('Masai Ujiri', 'TOR'): [('2013-05-31', 'executive vice president and general manager', 'https://www.si.com/nba/2013/05/31/masai-ujiri-denver-nuggets-toronto-raptors'),
                             ('2016-09-02', 'president', 'https://thescore.com/nba/news/1091744')],
}

# the page's labels and notes for teams whose name differs from the franchise line
TEAM_LABELS = {
    ('NOP', 1988, 2002): {'label': 'Charlotte Hornets (1988–2002)',
                          'note': "Kept on New Orleans' line here because its players, picks and front office moved there in 2002. The NBA's official history assigns these seasons to Charlotte."},
}

# Trades Basketball-Reference's league page renders blank (Aug 29 - Nov 8, 2026: team and player links empty),
# entered from press. A trade counts when press confirms it; ESPN rosters never confirm (they show players,
# not picks or swaps). Assets move on `official`; an "at the time" grade uses data as of `agreed`.
# Items: ('player', name, br_id or None) | ('pick', year, round, original owner, protection) | ('swap', year,
# round, the two teams) | ('cash',). year None = the source does not say.
HR = 'https://www.hoopsrumors.com/2026/'
# Moves a source books on a transaction they were not part of. Basketball-Reference lists the 2026 2nd (Otega Oweh)
# on Charlotte's January 23, 2024 Rozier trade, with the note "CHO sent pick to resolve dispute over January 2024 Terry
# Rozier trade because of NBA and FBI gambling investigations": sent later, and Charlotte did not have it then (OKC
# did; it reached Charlotte through New York on October 2, 2024). No date is given, so it is booked on the last day
# it could have been sent, the day before the 2026 draft at which Miami used it (PRESS_TRADES below).
DEFERRED = [
    {'on': '2024-01-23', 'became': 'owehot01', 'booked': '2026-06-22',
     'source': 'https://www.basketball-reference.com/leagues/NBA_2024_transactions.html'},
]

# Trades that were announced, reported to the league and then undone (a failed physical). They never took effect.
CALLED_OFF = [
    {'date': '2016-02-18', 'off': '2016-02-22', 'player': 'Donatas Motiejunas', 'teams': ('DET', 'HOU', 'PHI'),
     'source': 'ESPN transactions, February 22, 2016: "Announced the trade ... was rescinded because medical clearance was not given on all players."'},
    {'date': '2022-01-10', 'off': '2022-01-13', 'player': 'Bol Bol', 'teams': ('DEN', 'DET'),
     'source': 'ESPN transactions, January 13, 2022: "Rescinded the Monday trade ..."; Basketball-Reference: "trade completely voided 01/13/22"'},
    {'date': '2025-02-06', 'off': '2025-02-08', 'player': 'Mark Williams', 'teams': ('CHO', 'LAL'), 'source': 'https://www.nba.com/news/lakers-hornets-trade-rescinded'},
]

# Trades of draft rights where the days between draft and deal mislead: {(player, trade's date, team that gave him up): (made with the draft, source, says)}. The rule
# without one is grade.DEAL_DAYS. True: the pick was made for the team that got him. False: a later deal of its own (B550).
RIGHTS_DEALS = {
    ('player:millste01', '1990-08-01', 'MIL'): (True, 'https://www.deseret.com/1990/8/1/18874238/nuggets-ship-schayes-to-bucks-for-mills/',
        '"The Bucks had announced their intention to trade Mills right after taking him", then waited for cap room to fit Schayes'),
    ('player:rogerca01', '1994-07-18', 'OKC'): (True, 'https://www.deseret.com/1994/7/19/19120596/sonics-trade-pierce-draft-pick-to-warriors-for-marciulionis',
        'reported in late June; a players association lawsuit kept it from being made official'),
    ('player:bendejo01', '1999-08-01', 'TOR'): (True, 'https://www.cbsnews.com/news/pacers-raptors-finalize-trade',
        '"The trade was made June 30 on the night of the NBA draft"; league rules kept it from being announced until August 1'),
    ('player:maledth01', '2020-12-08', 'PHI'): (True, 'https://www.nba.com/news/report-76ers-trade-al-horford-picks-to-thunder-for-danny-green',
        'the Horford deal, reported on draft day, November 18, 2020, with the 34th pick in it'),
    ('player:witheje01', '2013-07-10', 'POR'): (False, 'https://www.reviewjournal.com/sports/basketball/nba-moves-pelicans-blazers-kings-make-deal',
        'the Tyreke Evans deal, agreed on a Thursday (July 4, 2013), a week after the draft: "Portland is sending second-round draft pick Jeff Withey to New Orleans"'),
    ('player:todorma01', '2013-07-10', 'POR'): (False, 'https://www.si.com/nba/2013/07/01/thomas-robinson-trade-analysis-houston-rockets-portland-trail-blazers-marko-todorovic-kostas-papanikolaou',
        'the Thomas Robinson deal, agreed after the draft (July 1, 2013): "Todorovic, 21, was the No. 45 pick in this year\'s draft"'),
    ('player:gudaiar01', '2015-07-09', 'PHI'): (False, 'https://www.hoopsrumors.com/2015/07/acquire-stauskas-thompson.html',
        'the Stauskas deal, first reported July 1, 2015, six days after the draft'),
    ('player:mitrolu01', '2015-07-09', 'PHI'): (False, 'https://www.hoopsrumors.com/2015/07/acquire-stauskas-thompson.html',
        'the Stauskas deal, first reported July 1, 2015, six days after the draft'),
    ('player:kesslwa01', '2022-07-06', 'MIN'): (False, 'https://www.ksl.com/article/50433353/ap-source-rudy-gobert-traded-by-jazz-to-timberwolves',
        'the Gobert deal, struck July 1, 2022, eight days after the draft: "a first-round pick from this year\'s draft in Walker Kessler"'),
    # trades of that night the transaction list lacks: the ledger only learns of them from a later move
    ('player:cookom01', '2001-10-25', 'ORL'): (True, 'https://www.espn.com/nba/draft2001/s/2001/0628/1220094.html',
        '"Grabbing St. John\'s point Omar Cook in a trade with Orlando" (Denver\'s draft grade, June 28, 2001)'),
    ('player:chrisra01', '2015-07-23', 'MIN'): (True, 'https://thescore.com/nba/news/738993',
        'taken Thursday night at No. 36 (June 25, 2015), he "will head to the Cleveland Cavaliers" in the Tyus Jones trade'),
}

PRESS_TRADES = [
    {'agreed': '2026-06-22', 'official': '2026-06-22',
     'legs': [('CHO', 'MIA', [('pick', 2026, 2, 'GSW', 'sent to settle the dispute over the January 2024 Terry Rozier trade', 'owehot01')])],
     'says': 'Charlotte sent Miami a 2026 2nd-round pick (Otega Oweh was later selected) to resolve the dispute over the January 2024 '
             'Terry Rozier trade (Basketball-Reference: "CHO sent pick to resolve dispute over January 2024 Terry Rozier trade because of '
             'NBA and FBI gambling investigations"; no date given: booked the day before the draft at which Miami used it).',
     'sources': ['https://www.basketball-reference.com/leagues/NBA_2024_transactions.html']},
    {'agreed': '2026-06-30', 'official': '2026-09-14',
     'legs': [('LAC', 'TOR', [('player', 'Kawhi Leonard', 'leonaka01')]),
              ('TOR', 'LAC', [('player', 'Brandon Ingram', 'ingrabr01'), ('player', 'Gradey Dick', 'dickgr01'),
                              ('pick', 2031, 1, 'TOR', 'unprotected'), ('pick', 2033, 1, 'TOR', 'unprotected'),
                              ('pick', 2030, 2, 'TOR', None), ('pick', 2033, 2, 'TOR', None), ('swap', 2027, 1, ('TOR', 'LAC'))])],
     'sources': [HR + '09/clippers-raptors-agree-to-complete-kawhi-leonard-trade.html', 'https://cbssports.com/nba/news/kawhi-leonard-raptors-clippers-trade-grades',
                 'https://www.nba.com/news/raptors-clippers-kawhi-leonard-trade'],
     'says': 'Hoops Rumors, Sept 14, 2026: "Roughly two-and-a-half months after the two teams initially agreed to terms, the trade is official, the Raptors have confirmed in a press release"; the Clippers get "Ingram, Dick, the Raptors\' 2031 first-round pick, the Raptors\' 2033 first-round pick, the Raptors\' 2030 second-round pick, the Raptors\' 2033 second-round pick, and the right to swap first-round picks with the Raptors in 2027". CBS, July 1: "unprotected first-round picks in 2031 and 2033". NBA.com\'s report of the agreement is dated June 30.'},
    {'agreed': '2026-08-29', 'official': '2026-08-29',
     'legs': [('MIN', 'UTA', [('player', 'Josh Green', None), ('cash',)]), ('UTA', 'MIN', [('player', 'Cody Williams', None), ('player', 'John Konchar', None)])],
     'sources': [HR + '08/timberwolves-to-trade-josh-green-to-jazz.html'],
     'says': 'Aug 29, 2026 10:04 am: "The trade is official, according to a Timberwolves press release." "Minnesota is also trading cash to the Jazz"'},
    {'agreed': '2026-09-08', 'official': '2026-09-08',
     'legs': [('NOP', 'MEM', [('player', 'Jordan Hawkins', None), ('player', 'Micah Peavy', None), ('pick', 2031, 2, 'TOR', None), ('swap', 2032, 2, ('NOP', 'MEM'))]),
              ('MEM', 'NOP', [('player', 'AJ Johnson', None), ('player', 'Taj Gibson', None)])],
     'sources': [HR + '09/pelicans-grizzlies-agree-to-four-player-trade.html', HR + '06/2026-nba-offseason-trades.html'],
     'says': 'Sept 8, 2026: agreed 7:52 am ("Hawkins and Micah Peavy to the Grizzlies along with a future second-round pick and a second-round swap"), official 11:41 am "according to press releases from both the Pelicans and Grizzlies". The day\'s report gave no years; Hoops Rumors\' trade list does (B649): "the Raptors\' 2031 second-round pick, and the right to swap either the Grizzlies\', Sixers\', or Jazz\'s 2032 second-round pick (whichever is most favorable) for the Pelicans\' 2032 second-round pick"'},
    {'agreed': '2026-09-22', 'official': '2026-09-22',
     'legs': [('CHO', 'ATL', [('player', 'Dorian Finney-Smith', None)]), ('ATL', 'CHO', [('player', 'Buddy Hield', None), ('player', 'Ryan Nembhard', None), ('cash',)])],
     'sources': [HR + '09/hawks-trading-hield-nembhard-to-hornets-for-finney-smith.html'],
     'says': 'Sept 22, 2026: agreed 2:56 pm, official 7:05 pm, "the Hawks confirmed in a press release"; Finney-Smith to Atlanta "in exchange for ... Buddy Hield, guard Ryan Nembhard, and cash"'},
    {'agreed': '2026-09-26', 'official': '2026-09-27',
     'legs': [('CHO', 'CHI', [('player', 'Buddy Hield', None), ('cash',)]), ('CHI', 'CHO', [('player', 'Rob Dillingham', None)])],
     'sources': [HR + '09/bulls-trading-rob-dillingham-to-hornets-for-buddy-hield.html'],
     'says': 'Sept 26: "The Bulls will acquire Buddy Hield and cash from the Hornets in exchange for Rob Dillingham"; Sept 27: "The trade is official, both teams announced in press releases"'},
    {'agreed': '2026-11-08', 'official': '2026-11-08',
     'legs': [('SAC', 'OKC', [('player', 'Nique Clifford', None)]), ('OKC', 'SAC', [('pick', 2028, 2, 'UTA', None), ('pick', 2030, 2, 'MIN', None)])],
     'sources': [HR + '11/kings-trading-nique-clifford-to-thunder-for-two-second-round-picks.html'],
     'says': 'Nov 8, 2026: official 2:47 pm per the Thunder\'s press release; "The second-rounders heading to the Kings will be Utah\'s in 2028 and Minnesota\'s in 2030"'},
    {'agreed': '2026-08-19', 'official': '2026-08-20', 'completes_br': '2026-08-20',
     'legs': [('CLE', 'DEN', [('pick', 2031, 1, 'CLE', None), ('pick', 2032, 2, 'SAC', None)]),
              ('LAC', 'WAS', [('pick', 2027, 2, 'GSW', 'second-most favorable of PHI; GSW or PHO (more favorable); OKC, HOU, IND or MIA (most favorable)')])],
     'sources': [HR + '08/more-details-on-five-team-peyton-watson-trade.html', HR + '08/cavs-nuggets-clippers-hornets-wizards-finalize-watson-trade.html'],
     'says': 'the clauses Basketball-Reference renders blank in its Aug 20, 2026 five-team entry: "Nuggets to acquire ... the Cavaliers\' 2031 first-round pick (from Cavaliers), and the Kings\' 2032 second-round pick (from Cavaliers)"; "Wizards to acquire ... a 2027 second-round pick (from Clippers)". Agreed Wednesday night, Aug 19'},
    # Basketball-Reference published this trade with every name blank (ledger.blank_line), so it was held from
    # Dec 3 to Dec 9, 2026 (B71). Sources read Dec 9, 2026 (reply 18). The team releases give no years; AP and Hoops
    # Rumors do. One outlet (ClutchPoints) has the cash going to Phoenix; AP, Fox 8 (citing ESPN), Hoops Rumors and
    # the Pelicans' own release ("cash considerations from the Phoenix Suns") have it going to New Orleans.
    # agreed Dec 3: every report came after midnight Eastern (AP 12:56 am ET; Fox 8 11:50 pm CST Dec 2), after that
    # night's games, and an at-the-time grade uses data as of `agreed`
    {'agreed': '2026-12-03', 'official': '2026-12-03', 'completes_br': '2026-12-03',
     'legs': [('NOP', 'PHO', [('player', 'Dejounte Murray', None), ('pick', 2033, 2, 'NOP', None), ('swap', 2032, 2, ('NOP', 'PHO'))]),
              ('PHO', 'NOP', [('player', 'Jalen Green', None), ('cash',)])],
     'sources': ['https://www.actionnewsjax.com/sports/suns-acquire-veteran/UFHNVE6OXY5U5K7T7JCLBU6L6I/',
                 'https://www.nba.com/suns/news/suns-add-guard-dejounte-murray-in-trade-with-new-orleans',
                 'https://www.nba.com/pelicans/news/jalen-green-trade-new-orleans-pelicans-phoenix-suns-12-3-2026',
                 'https://www.fox10phoenix.com/sports/suns-acquire-dejounte-murray-from-pelicans-exchange-jalen-green',
                 'https://www.fox8live.com/2026/12/03/reports-pelicans-trade-dejounte-murray-phoenix-suns-jalen-green/',
                 HR + '12/suns-trading-jalen-green-to-pelicans-for-dejounte-murray-draft-picks.html'],
     'says': 'AP (David Brandt), Dec 3 12:56 am ET: "The Suns also received a 2032 second-round pick swap and a 2033 second-round pick." '
             '"The Pelicans also received $3 million." Suns release, Dec 3 1:30 pm MST: "acquiring guard Dejounte Murray, a future '
             'second-round pick and a second-round pick swap in exchange for guard Jalen Green." Pelicans release, Dec 3 2:30 pm CST: '
             '"acquired Jalen Green and cash considerations from the Phoenix Suns". Fox 8, Dec 2 11:50 pm CST (agreed that night): '
             '"the Pelicans will receive $3 million in cash". Hoops Rumors: "a 2033 second-round pick from the Pelicans as well as a '
             '2032 second-round pick swap"; Phoenix swaps the less favorable of Houston\'s and its own 2032 second for New Orleans\'.'},
    # both lines came with every name blank. Until Dec 22, 2026 the first was missing altogether (ESPN's line spells it "Kriss Dunn", so
    # ledger.nba_supplement could not match it) and the second had its players from NBA.com without the picks (B442)
    {'agreed': '2026-12-16', 'official': '2026-12-16', 'completes_br': '2026-12-17',
     'legs': [('DEN', 'LAC', [('player', 'Aaron Gordon', None), ('player', 'Zeke Nnaji', None), ('pick', 2031, 1, 'CLE', 'unprotected'), ('pick', 2032, 2, 'SAC', None)]),
              ('LAC', 'DEN', [('player', 'Rui Hachimura', None), ('player', 'Derrick Jones Jr.', None), ('player', 'Kris Dunn', None)])],
     'sources': ['https://www.nba.com/clippers/news/clippers-acquire-gordon-nnaji-and-draft-capital-from-denver', HR + '12/nuggets-to-trade-aaron-gordon-to-clippers-in-five-player-deal.html',
                 'https://www.nbcsports.com/nba/news/nuggets-shake-things-up-reportedly-trade-gordon-nnaji-picks-to-clippers-for-hachimura-jones-jr-dunn'],
     'says': 'Clippers release, Dec 16, 2026, 9:22 pm PST: "a 2031 first-round draft pick and a 2032 second-round draft pick from the Denver Nuggets". NBC Sports: "a first-round pick — Cleveland\'s 2031 unprotected — and a second-rounder (Sacramento\'s 2032)". '
             'Hoops Rumors: the teams "put out press releases late on Wednesday night confirming that the trade is official"'},
    {'agreed': '2026-12-10', 'official': '2026-12-11', 'completes_br': '2026-12-11',
     'legs': [('BRK', 'NOP', [('player', 'Michael Porter Jr.', None), ('player', 'Terance Mann', None), ('pick', 2027, 1, 'NYK', 'top-16 protected'), ('pick', 2029, 1, 'HOU', 'least favorable of HOU, PHO and DAL'),
                              ('pick', 2027, 2, 'LAL', None), ('pick', 2028, 2, 'BRK', None)]),
              ('NOP', 'BRK', [('player', 'Trey Murphy III', None), ('player', 'Jordan Poole', None)])],
     'sources': [HR + '12/nets-trading-mpj-mann-draft-capital-to-pelicans-for-murphy-poole.html', 'https://www.nba.com/news/nets-pelicans-michael-porter-jr-trey-murphy-trade', HR + '11/2026-27-in-season-nba-trades.html'],
     'says': 'NBA.com: "a top-16 protected pick in 2027 that originally belonged to the Knicks"; "the least favorable 2029 pick of the Phoenix Suns, Houston Rockets and Dallas Mavericks"; "One second-round pick is in 2027 via the Los Angeles Lakers and in 2028, '
             'the Nets\' own pick." Hoops Rumors: agreed Dec 10, official Dec 11 at 11:49 am; if the 2027 first does not go over, Memphis\'s 2029 and Brooklyn\'s 2031 seconds do instead. Basketball-Reference\'s line calls the 2029 first "a swap"; the other two list it as a pick sent. '
             'Of the three teams\' picks Brooklyn held the worst, booked as Houston\'s (PICK_GROUPS)'},
]

# trades whose official date is later than the date Basketball-Reference files them under (both stored)
OFFICIAL_LATER = [
    {'br_date': '2015-07-09', 'players': ['David Lee', 'Gerald Wallace', 'Chris Babb'], 'official': '2015-07-27',
     'source': 'https://stats.nba.com/js/data/playermovement/NBA_Player_Movement.json',
     'says': 'NBA.com dates the trade July 27, 2015; Basketball-Reference files it under July 9 (the agreement)'},
]

# picks the source names wrongly or names by the year first expected (B445): 'was' is the pick as it lists it, 'is' the one that moved.
SECONDS_2027 = 'https://www.hoopsrumors.com/2026/12/traded-second-round-picks-for-2027-nba-draft.html'
PICK_IS = [
    # four 2027 firsts whose protection the source leaves out (B651); year by year in pick_terms.json. Today's terms, the same: https://www.hoopsrumors.com/2026/09/traded-first-round-picks-for-2027-nba-draft.html
    {'date': '2022-06-23', 'from': 'DEN', 'to': 'OKC', 'was': (2027, 1), 'is': (2027, 1), 'note': 'DEN own, top-5 protected', 'terms': ['top-5 protected in 2027, 2028 and 2029', 'a 2029 second goes instead if it never does'], 'source': 'https://www.hoopsrumors.com/2022/06/nuggets-to-trade-jamychal-green-to-thunder.html'},
    {'date': '2023-02-09', 'from': 'LAL', 'to': 'UTA', 'was': (2027, 1), 'is': (2027, 1), 'note': 'LAL own, top-4 protected', 'terms': ['top-4 protected', 'their 2027 second goes instead if it does not'], 'source': 'https://www.hoopsrumors.com/2023/02/lakers-jazz-wolves-trade-notes-2027-pick-westbrook-conley-tpes.html'},
    {'date': '2024-02-08', 'from': 'DAL', 'to': 'CHO', 'was': (2027, 1), 'is': (2027, 1), 'note': 'DAL own, top-2 protected', 'terms': ['top-2 protected', 'a 2028 second goes instead if it does not'], 'source': 'https://www.hoopsrumors.com/2024/02/mavericks-to-acquire-p-j-washington.html'},
    {'date': '2025-06-25', 'from': 'SAC', 'to': 'OKC', 'was': (2027, 1), 'is': (2027, 1), 'note': 'SAS own, top-16 protected', 'terms': ['top-16 protected', 'two 2027 seconds go instead if it does not'], 'source': 'https://www.hoopsrumors.com/2025/06/kings-to-acquire-no-24-from-thunder-draft-nique-clifford.html'},
    # the 2027 seconds the source does not name, some of which the build had taken for another team's (B654): each read from the story of its trade, and
    # where it ended up from Hoops Rumors' list of the traded 2027 seconds (SECONDS_2027). Charlotte's went Atlanta, San Antonio, Sacramento (what
    # its protected first became), and the Clippers got their own back from Atlanta: the two had taken each other's place.
    {'date': '2022-06-30', 'from': 'ATL', 'to': 'SAS', 'was': (2027, 2), 'is': (2027, 2), 'note': 'CHO own', 'source': SECONDS_2027},
    {'date': '2025-02-03', 'from': 'SAS', 'to': 'SAC', 'was': (2027, 2), 'is': (2027, 2), 'note': 'CHO own', 'source': SECONDS_2027},
    {'date': '2025-02-06', 'from': 'ATL', 'to': 'LAC', 'was': (2027, 2), 'is': (2027, 2), 'note': 'LAC own',
     'source': 'https://www.hoopsrumors.com/2025/02/hawks-to-send-bogdanovic-to-clippers-for-mann-hyland.html'},
    {'date': '2025-02-06', 'from': 'WAS', 'to': 'PHI', 'was': (2027, 2), 'is': (2027, 2), 'note': 'GSW own; more favorable of GSW and PHO',
     'source': 'https://hoopsrumors.com/2025/02/sixers-trading-reggie-jackson-first-round-pick-to-wizards-for-jared-butler-four-second-rounders.html'},
    {'date': '2025-02-06', 'from': 'BOS', 'to': 'HOU', 'was': (2027, 2), 'is': (2027, 2), 'note': 'POR own, top-55 protected; least favorable of NOP and POR',
     'source': 'https://www.hoopsrumors.com/2025/02/celtics-trading-jaden-springer-second-round-pick-to-rockets.html'},
    {'date': '2025-06-26', 'from': 'ORL', 'to': 'BOS', 'was': (2027, 2), 'is': (2027, 2), 'note': 'ORL own; more favorable of BOS and ORL', 'source': SECONDS_2027},
    {'date': '2025-08-06', 'from': 'BOS', 'to': 'UTA', 'was': (2027, 2), 'is': (2027, 2), 'note': 'ORL own; more favorable of BOS and ORL', 'source': SECONDS_2027},
    {'date': '2026-02-04', 'from': 'ORL', 'to': 'CHO', 'was': (2027, 2), 'is': (2027, 2), 'note': 'BOS own; least favorable of BOS and ORL', 'source': SECONDS_2027},
    {'date': '2022-02-10', 'from': 'PHI', 'to': 'BRK', 'was': (2027, 1), 'is': (2028, 1), 'note': 'PHI own, top-8 protected',
     'terms': ['top-8 protected', 'first expected in 2027; it had to wait two years after Philadelphia\'s pick to Oklahoma City, which went in 2026'],
     'source': 'https://basketball.realgm.com/nba/teams/Philadelphia-Sixers/22/draft-picks'},
    {'date': '2026-07-06', 'from': 'PHI', 'to': 'BOS', 'was': (2028, 1), 'is': (2028, 1), 'note': 'LAC own, can become a swap',
     'terms': ['in the top 16 it becomes a right to swap: Boston may give the worse of its own and San Antonio\'s for it, or for Philadelphia\'s if that is in the top 8'],
     'source': 'https://nba.com/celtics/news/press-release-20260706-celtics-acquire-nine-time-nba-all-star-paul-george-and-future-draft-picks'},
    {'date': '2026-07-06', 'from': 'PHI', 'to': 'BOS', 'was': (2031, 1), 'is': (2031, 1), 'note': 'PHI own, unprotected', 'terms': ['unprotected'],
     'source': 'https://nba.com/celtics/news/press-release-20260706-celtics-acquire-nine-time-nba-all-star-paul-george-and-future-draft-picks'},
]

# picks a source describes as a group ("the two most favorable of DAL, PHO, HOU"), which it lists as one unnamed pick:
# the picks that changed hands, by trade. Which two are the best is settled on draft day; the giver of its own pick is
# the usual worst of the three (HOU), so the other two stand for the two it received. 'legs' replaces each
# leg's unnamed picks of that year and round with those teams' own.
PICK_GROUPS = [
    {'date': '2024-06-26', 'text': 'two most favorable of DAL, PHO, HOU', 'year': 2029, 'round': 1,
     'legs': {('BRK', 'HOU'): ['DAL', 'PHO'], ('HOU', 'BRK'): ['HOU']},
     'source': 'https://basketball.realgm.com/nba/draft/future_drafts/detailed'},
]

# The picks of a trade Basketball-Reference lists wrongly (B649): it leaves some out ("traded Bennett Stirtz to the Oklahoma City Thunder for Ebuka
# Okorie": two seconds went with him), names the wrong team's, or lists its notes in another order than its sentence. The picks and swap rights
# here take the place of all of the ones its line lists; players and cash stay as listed. ('pick', year, round, whose, the terms); ('swap', year,
# round, (who owes it, who may use it)): a new right; ('right', year, round, teams): one the giver already held, passed on.
# Each was read from Hoops Rumors' list of the summer's trades (LIST), checked against the teams' own releases and against who held each pick on
# our own books the day before. A trade taken from NBA.com's file comes without its picks: it goes here too, with empty legs if none moved (B694). "The most favorable of" several is booked as one of the picks the giver held on our books: the one likeliest to land highest.
LIST = HR + '06/2026-nba-offseason-trades.html'
TRADE_PICKS = [
    {'date': '2024-02-08', 'players': ['Dalano Banton'],
     'legs': [('POR', 'BOS', [('pick', 2027, 2, 'POR', 'top-55 protected; least favorable of NOP and POR')])],
     'sources': ['https://www.hoopsrumors.com/2024/02/celtics-trading-dalano-banton-to-trail-blazers.html', 'https://www.hoopsrumors.com/2025/02/celtics-trading-jaden-springer-second-round-pick-to-rockets.html', SECONDS_2027],
     'says': 'Hoops Rumors: Boston gets "a top-55 protected 2027 second-round pick" from Portland, which Basketball-Reference leaves out; a year later Boston sent it to Houston, "either the Trail Blazers\' or Pelicans\' pick (whichever is least favorable; top-55 protected)"'},
    {'date': '2026-06-23', 'players': ['Bennett Stirtz', 'Ebuka Okorie'],
     'legs': [('OKC', 'MEM', [('pick', 2030, 2, 'MIA', 'most favorable of DEN, HOU and MIA'), ('pick', 2033, 2, 'OKC', None)])],
     'sources': [LIST, HR + '06/grizzlies-to-trade-no-16-pick-bennett-stirtz-to-thunder.html', 'https://www.nba.com/news/grizzlies-swap-first-round-picks-thunder-pistons'],
     'says': 'Hoops Rumors: "a 2030 selection (the most favorable of Denver\'s, Miami\'s, and Houston\'s picks) and Oklahoma City\'s 2033 pick, reports Jake Fischer". NBA.com: "2 future second-round picks (via OKC)"'},
    {'date': '2026-06-23', 'players': ['Karim Lopez', 'Ebuka Okorie'],
     'legs': [('DET', 'MEM', [('pick', 2029, 2, 'DET', 'most favorable of DET, NYK and MIL'), ('pick', 2031, 2, 'DAL', None), ('pick', 2032, 2, 'DET', None)])],
     'sources': [LIST, HR + '06/pistons-to-acquire-no-17-pick-ebuka-okorie-from-grizzlies.html', 'https://www.nba.com/pistons/news/pistons-acquire-draft-rights-to-ebuka-okorie'],
     'says': 'the Pistons: "Detroit sent the draft rights to Karim Lopez (No. 21 overall) and three future second round picks to the Memphis Grizzlies". Hoops Rumors names them; the same three went back to Detroit on July 8'},
    {'date': '2026-06-24', 'players': ['Jack Kayil', 'Bruce Thornton'],
     'legs': [('HOU', 'NYK', [('pick', 2029, 2, 'SAC', None)])],
     'sources': [LIST, HR + '06/knicks-to-trade-no-31-pick-to-rockets.html', 'https://www.nba.com/news/knicks-rockets-trade-second-round-2026-nba-draft'],
     'says': 'NBA.com: "2029 Second-Round pick (via Sacramento)"'},
    {'date': '2026-07-06', 'players': ['Dorian Finney-Smith'],
     'legs': [('HOU', 'CHO', [('pick', 2027, 2, 'MEM', None), ('pick', 2028, 2, 'HOU', None), ('pick', 2033, 2, 'HOU', None)])],
     'sources': [LIST, HR + '07/rockets-to-trade-finney-smith-three-second-round-picks-to-hornets.html'],
     'says': 'Basketball-Reference has Charlotte sending Houston "a 2033 2nd round draft pick (cash was later selected)": it sent cash alone ("Rockets acquire cash ($110K)"). Read as a pick, it undid the 2033 second Houston gave up'},
    {'date': '2026-07-06', 'players': ['Isaiah Joe'],
     'legs': [('DET', 'OKC', [('pick', 2030, 2, 'MIN', None), ('pick', 2031, 2, 'DET', None)])],
     'sources': [LIST, HR + '08/nba-2026-offseason-check-in-oklahoma-city-thunder.html', 'https://www.nba.com/thunder/news/thunder-trade-detroit-260706'],
     'says': 'Basketball-Reference names Dallas\'s 2031 second. Detroit had sent that one to Memphis on June 24 and got it back only on July 8. Hoops Rumors: "the Timberwolves\' 2030 second-round pick and the Pistons\' 2031 second-round pick"'},
    {'date': '2026-07-08', 'players': ['Santi Aldama', 'John Collins'],
     'legs': [('DAL', 'MEM', [('pick', 2030, 1, 'GSW', 'top-20 protected'), ('pick', 2029, 2, 'HOU', None)]), ('DAL', 'WAS', [('pick', 2033, 2, 'DAL', None)]),
              ('DET', 'LAC', [('pick', 2030, 2, 'DET', 'top-55 protected')]),
              ('DET', 'MIL', [('pick', 2027, 2, 'MIL', None), ('pick', 2027, 2, 'DAL', 'least favorable of BRK and DAL')]),
              ('MEM', 'DET', [('pick', 2029, 2, 'DET', 'second-most favorable of DET, NYK and MIL'), ('pick', 2031, 2, 'DAL', None), ('pick', 2032, 2, 'DET', None)]),
              ('WAS', 'MEM', [('pick', 2029, 2, 'LAL', None), ('pick', 2033, 2, 'WAS', None), ('swap', 2032, 2, ('WAS', 'MEM'))])],
     'sources': [LIST, HR + '07/mavs-pistons-grizzlies-clippers-bucks-wizards-finalize-six-team-trade.html', HR + '07/pistons-to-trade-levert-second-rounders-to-bucks-for-prince-harris.html',
                 'https://www.nba.com/mavs/news/aldama-among-three-players-mavericks-acquire-in-multi-team-trade'],
     'says': 'Basketball-Reference lists the notes by who received, not in the order of its sentence, so the Lakers\' second was read as Memphis\'s and Detroit\'s as Washington\'s. The Mavericks: "two 2027 second-round draft picks to Milwaukee", '
             '"two second-round picks to Memphis" from Washington. Hoops Rumors: the Clippers\' pick is Detroit\'s 2030 second, not a 2028 one as first reported'},
    {'date': '2026-07-19', 'players': ['Luguentz Dort', 'Zaccharie Risacher'],
     'legs': [('ATL', 'DAL', [('pick', 2027, 2, 'ATL', 'top-55 protected')]), ('DAL', 'OKC', [('pick', 2027, 2, 'CHI', None)]),
              ('ATL', 'OKC', [('pick', 2031, 2, 'ATL', None), ('right', 2031, 2, ('HOU', 'ATL')), ('pick', 2032, 2, 'ATL', 'most favorable of LAL and ATL')])],
     'sources': [LIST, HR + '07/dort-to-hawks-risacher-to-mavericks-in-three-team-trade.html', 'https://www.nba.com/news/hawks-trade-for-lu-dort-thunder-mavericks', 'https://www.nba.com/thunder/news/release-trade-260719'],
     'says': 'the Thunder: "acquired three second-round picks". NBA.com: "2027 Chicago via Dallas, 2031 most favorable from Atlanta, plus a 2032 most favorable from Atlanta"; "a top-55 protected 2027 second-round pick from the Atlanta Hawks". '
             'The 2031 one is Atlanta\'s own with the right it held to take Houston\'s instead if that lands 31st to 55th'},
    # the two the trade-tracker comparison found on Dec 30, 2026 (B653)
    {'date': '2026-07-13', 'players': ['Miles Bridges', 'Grayson Allen'],
     'legs': [('PHO', 'CHO', [('pick', 2033, 1, 'PHO', None)]),
              ('CHO', 'PHO', [('pick', 2029, 1, 'MIN', 'least favorable of CHO, UTA, MIN (protected top 5) and CLE'), ('pick', 2027, 2, 'BOS', 'least favorable of BOS and ORL')])],
     'sources': [LIST, 'https://www.nba.com/hornets/news/charlotte-hornets-acquire-allen-oneale-first-round-pick', 'https://www.espn.com/nba/story/_/id/49208142/sources-hornets-trade-veteran-miles-bridges-suns', SECONDS_2027],
     'says': 'Basketball-Reference has no 2029 first. The Hornets: "in exchange for Miles Bridges, a 2029 first-round pick and a 2027 second-round pick". ESPN: the first "will be the least favorable from Charlotte, Utah", Cleveland and Minnesota. '
             'Charlotte held its own and the worst of the other three, booked as Minnesota\'s; the second is the lesser of Boston\'s and Orlando\'s'},
    {'date': '2026-07-28', 'players': ['Johni Broome'],
     'legs': [('PHI', 'LAC', [('pick', 2027, 2, 'GSW', 'second-most favorable of PHI; GSW or PHO (more favorable); OKC, HOU, IND or MIA (most favorable)')])],
     'sources': [LIST, 'https://www.yardbarker.com/nba/articles/sixers_trading_johni_broome_second_round_pick_to_clippers/s1_14822_44111898', 'https://www.tsn.ca/nba/article/clippers-acquire-broome-second-round-pick-in-trade-with-76ers/'],
     'says': 'Basketball-Reference has cash alone for Johni Broome. Jake Fischer: "the Clippers will receive the second-most favorable of three 2027 second-rounders controlled by the 76ers". On the day the best of the three was the one of four teams\' picks, '
             'then Golden State\'s or Phoenix\'s, then Philadelphia\'s own. The Clippers sent it on to Washington on August 20'},
    {'date': '2026-12-31', 'players': ['Anthony Davis', 'Draymond Green'],
     'legs': [('GSW', 'WAS', [('pick', 2032, 1, 'GSW', 'unprotected')])],
     'sources': [HR + '12/wizards-to-trade-anthony-davis-to-warriors.html', 'https://www.espn.com/nba/story/_/id/50911368', 'https://frontofficesports.com/article/wizards-warriors-anthony-davis-draymond-green-first-round-pick/'],
     'says': 'NBA.com\'s file, where this trade comes from, lists its players and "draft consideration". ESPN\'s transactions: "a 2032 first-round draft pick". Hoops Rumors: Green, Moody and Porzingis go to Washington "along with the Warriors\' unprotected 2032 first-round pick"; "The trade is official, according to press releases from the Warriors and Wizards"'},
]
