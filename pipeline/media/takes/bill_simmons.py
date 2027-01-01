"""
Bill Simmons' takes, typed in by hand. Each one: id, day he said it (about: the day is the article's, not the show's), his exact words, who or
what it is about, where he said it, the page the words were read on, how sure he sounded (volume 1 to 5), how the words are read, and the claim.

volume: 1 "might", 2 "I think", 3 says it flat, 4 no doubt, 5 "100%" or bets his life.
where: own = his own post or column, read there. Otherwise the outlet that printed his words.
`read` and `claim` are filed before the result is looked up (claims.py has the standing readings).
"""
X = 'https://x.com/BillSimmons/status/'
B = 'http://bottom-of-the-barrel.blogspot.com/'
F = 'https://fadeawayworld.net/'
A = 'https://awfulannouncing.com/'
L = 'https://larrybrownsports.com/basketball/'
D07 = ('https://grantland.com/features/welcome-to-draft-diary-xi/', 'own', 'His 2007 draft diary')
COL = 'His ESPN column, quoted by '
GL = 'His Grantland column, quoted by '
BOB = 'Bottom of the Barrel'
PER = {'name': 'Bill Simmons', 'slug': 'bill-simmons', 'jobs': 'The Ringer founder. Before that: ESPN, Grantland', 'since': 2001}

T = []


def t(id, day, words, about, src, where, vol, read, claim, own=False, near=False, **k):
    T.append({'id': id, 'day': day, 'words': words, 'about': about, 'url': src, 'where': where, 'own': own, 'day_is_the_articles': near, 'volume': vol, 'read': read, 'claim': claim, **k})


def fact(ok, out, settled=None, **k):
    return {'kind': 'fact', 'came_true': ok, 'out': out, 'settled': settled, **k}


# ---- 2006 to 2009
t('wallace-2006', '2006-11-29', 'It might have been a mistake to hand out $60 million to a past-his-prime, mercurial, 34-year-old rebounder/defender', 'Ben Wallace', 'http://www.yostbuilt.com/2006/11/yeah-we-get-it-you-dont-like-pistons.html',
  COL + 'The Blog That Yost Built', 2, 'Out on Ben Wallace in Chicago', {'kind': 'beats', 'who': 'Ben Wallace', 'side': 'below'}, near=True)
t('oden-april-2007', '2007-04-03', 'Greg Oden is the No. 1 pick in the draft. The debate is over.', 'Greg Oden over Kevin Durant', 'https://ripcityproject.com/2007/06/20/this-is-common-sense/',
  COL + 'Rip City Project', 5, 'Oden will give more than Durant over their first five seasons', {'kind': 'more', 'a': ['Greg Oden'], 'b': ['Kevin Durant'], 'n': 5}, flip='durant-june-2007')
t('durant-june-2007', '2007-06-20', "We know who they're taking because it's the No Balls Association.", 'Kevin Durant over Greg Oden', 'https://ripcityproject.com/2007/06/20/this-is-common-sense/',
  COL + 'Rip City Project', 4, 'Portland should take Durant: he will give more than Oden over their first five seasons', {'kind': 'more', 'a': ['Kevin Durant'], 'b': ['Greg Oden'], 'n': 5}, flip='oden-april-2007')
for i, w, who, v, r, c in (
        ('yi-2007', 'This is gonna end badly', 'Yi Jianlian', 4, 'Out on Yi as the No. 6 pick', {'kind': 'beats', 'who': 'Yi Jianlian', 'side': 'below', 'n': 5}),
        ('conley-2007', 'Really good pick', 'Mike Conley', 3, 'In on Conley as the No. 4 pick', {'kind': 'beats', 'who': 'Mike Conley', 'n': 5}),
        ('dudley-2007', 'my favorite sleeper', 'Jared Dudley', 3, 'In on Dudley as the No. 22 pick', {'kind': 'beats', 'who': 'Jared Dudley', 'n': 5}),
        ('splitter-2007', 'typically savvy Spurs stash-away pick', 'Tiago Splitter', 3, 'In on Splitter as the No. 28 pick, over ten seasons because he stayed in Spain first', {'kind': 'beats', 'who': 'Tiago Splitter', 'n': 10}),
        ('law-2007', 'quality point guard', 'Acie Law', 3, 'In on Law as the No. 11 pick', {'kind': 'beats', 'who': 'Acie Law', 'n': 5}),
        ('brewer-2007', 'well-done, logical pick', 'Corey Brewer', 3, 'In on Brewer as the No. 7 pick', {'kind': 'beats', 'who': 'Corey Brewer', 'n': 5}),
        ('randolph-2007', 'good for a 25-10 in the East', 'Zach Randolph', 3, 'Randolph scores 25 a game in his first season with the Knicks', {'kind': 'ppg', 'who': 'Zach Randolph', 'pts': 25, 'y': 2008})):
    t(i, '2007-06-28', w, who, D07[0], D07[2], v, r, c, own=True)
t('oden-2009', '2009-05-22', "It's been a full-fledged blackout for two seasons.", 'Greg Oden', 'https://ripcityproject.com/2009/05/22/more-bill-simmons-on-greg-oden/', COL + 'Rip City Project', 4, 'Out on Oden',
  {'kind': 'beats', 'who': 'Greg Oden', 'side': 'below'})
DD = B + '2009/06/boy-named-bill-and-his-draft-diary.html'
for i, w, who, v, r, c in (
        ('curry-star-2009', "He's going to be a star.", 'Stephen Curry', 4, 'A star within five seasons: one of the 30 most valuable players in a season', {'kind': 'top', 'who': 'Stephen Curry', 'rank': 30, 'n': 5}),
        ('curry-title-2009', "I'd bet on Blake Griffin, Ricky Rubio and Stephen Curry", 'Curry as a top-three man on a title team', 5, 'Curry is a top-three player on a title team within 12 seasons', {'kind': 'champ3', 'who': 'Stephen Curry'}),
        ('griffin-title-2009', "I'd bet on Blake Griffin, Ricky Rubio and Stephen Curry", 'Griffin as a top-three man on a title team', 5, 'Griffin is a top-three player on a title team within 12 seasons', {'kind': 'champ3', 'who': 'Blake Griffin'}),
        ('rubio-title-2009', "I'd bet on Blake Griffin, Ricky Rubio and Stephen Curry", 'Rubio as a top-three man on a title team', 5, 'Rubio is a top-three player on a title team within 12 seasons', {'kind': 'champ3', 'who': 'Ricky Rubio'}),
        ('harden-2009', 'Big mistake.', 'James Harden to the Thunder', 4, 'Out on Harden as the No. 3 pick', {'kind': 'beats', 'who': 'James Harden', 'side': 'below', 'n': 5}),
        ('thabeet-2009', 'Thabeet over Rubio', 'Ricky Rubio over Hasheem Thabeet', 4, 'The next "Darko over Carmelo": Rubio will give more than Thabeet over the next five seasons', {'kind': 'more', 'a': ['Ricky Rubio'], 'b': ['Hasheem Thabeet'], 'n': 5}),
        ('class-2009', "It's the worst draft class since the infamous Kenyon Martin Draft in 2000.", 'The 2009 draft class', 4, 'The weakest class since 2000 over its first five seasons', {'kind': 'worst_class', 'y': 2009, 'since': 2000}),
        ('derozan-2009', 'That pick left me cold.', 'DeMar DeRozan', 3, 'Out on DeRozan as the No. 9 pick', {'kind': 'beats', 'who': 'DeMar DeRozan', 'side': 'below', 'n': 5}),
        ('twill-2009', 'the last 2009 prospect with a chance to be a top-four guy on a title team', 'Terrence Williams', 2, 'In on Williams as the No. 11 pick', {'kind': 'beats', 'who': 'Terrence Williams', 'n': 5})):
    t(i, '2009-06-26', w, who, DD, 'His 2009 draft diary, quoted by ' + BOB, v, r, c)
QA = B + '2009/07/bill-simmons-quote-athon-part-1_29.html'
t('ariza-2009', '2009-07-28', 'Total steal.', 'Trevor Ariza to Houston', QA, COL + BOB, 4, 'In on Ariza in Houston', {'kind': 'beats', 'who': 'Trevor Ariza'})
t('artest-2009', '2009-07-28', "then absolutely, you're on drugs.", 'The Lakers swapping Ariza for Ron Artest', QA, COL + BOB, 5, 'If you think the Lakers got better: Ariza will give more than Artest over the next three seasons',
  {'kind': 'more', 'a': ['Trevor Ariza'], 'b': ['Metta World Peace'], 'n': 3})
t('durant-leader-2009', '2009-07-28', 'All signs point to Durant becoming one of those galvanizing, personable, Duncan-like leaders', 'Kevin Durant', QA, COL + BOB, 4, 'A superstar: one of the ten most valuable players within three seasons',
  {'kind': 'top', 'who': 'Kevin Durant', 'rank': 10, 'n': 3})
t('durant-scoring-2009', '2009-10-23', 'Prediction No. 1: Your 2009-10 scoring champ.', 'Kevin Durant', 'https://www.dailythunder.com/the-sports-guy-wants-to-get-you-excited/', COL + 'Daily Thunder', 4, 'Durant leads the league in points a game in 2009-10',
  {'kind': 'ppg', 'who': 'Kevin Durant', 'lead': True, 'y': 2010})
t('thunder-2009', '2009-10-23', 'With 10 days to go, the Zombies will be fighting for the eighth playoff spot', 'Oklahoma City Thunder', 'https://www.dailythunder.com/the-sports-guy-wants-to-get-you-excited/', COL + 'Daily Thunder', 3,
  'A playoff race: the Thunder finish in the top nine of the West', {'kind': 'seed', 'team': 'OKC', 'y': 2010, 'n': 9})
t('durant-special-2010', '2010-02-05', 'most special non-LeBron talent in basketball', 'Kevin Durant', 'https://www.dailythunder.com/how-good-is-kevin-durant-trade-a-championship-for-him-good/', COL + 'Daily Thunder', 4,
  'The second most valuable player in the league, or better, within three seasons', {'kind': 'top', 'who': 'Kevin Durant', 'rank': 2, 'n': 3})
# ---- 2010 to 2015
D10 = B + '2010/07/here-is-bill-simmons-2010-draft-diary.html'
for i, w, who, v, r, c in (
        ('favors-2010', "might be the best 2010 rookie when everything's said and done", 'Derrick Favors', 1, 'The most valuable man of the 2010 draft over ten seasons', {'kind': 'best', 'who': 'Derrick Favors', 'n': 10}),
        ('bledsoe-2010', 'my favorite remaining prospect', 'Eric Bledsoe', 3, 'In on Bledsoe as the No. 18 pick', {'kind': 'beats', 'who': 'Eric Bledsoe', 'n': 5}),
        ('wesley-2010', "a fourth-year junior who can't get much better than he already is", 'Wesley Johnson', 3, 'Out on Johnson as the No. 4 pick', {'kind': 'beats', 'who': 'Wesley Johnson', 'side': 'below', 'n': 5})):
    t(i, '2010-06-25', w, who, D10, 'His 2010 draft diary, quoted by ' + BOB, v, r, c)
t('turner-2011', '2011-04-08', 'Poor Evan Turner might be the latest to get nailed by the Curse of Sam Bowie.', 'Evan Turner', B + '2011/04/bill-simmons-still-writes-articles-for_25.html', COL + BOB, 1, 'Out on Turner',
  {'kind': 'beats', 'who': 'Evan Turner', 'side': 'below'})
t('nash-2012', '2012-07-05', 'Sources say this Nash/Lakers trade ruined my 4th of July.', 'Steve Nash to the Lakers', X + '220718126382321664', 'His own post', 3, 'The Lakers come out ahead in the Nash trade', {'kind': 'trade', 'id': '792e55568b529086'}, own=True)
M12 = B + '2012/08/quotes-from-moviestv-showsbill.html'
t('dirk-2012', '2012-07-25', "You could almost hear the sound of Dirk's second title window slamming shut.", 'Dirk Nowitzki and Dallas', M12, GL + BOB, 4, 'No title for Dallas in the next three seasons', {'kind': 'title', 'team': 'DAL', 'y': [2013, 2014, 2015], 'side': 'no'})
t('batum-2012', '2012-07-25', "Over the next four years, I'd rather pay Batum $46 million than Roy Hibbert $58 million.", 'Nicolas Batum over Roy Hibbert', M12, GL + BOB, 3, 'Batum will give more than Hibbert over the next four seasons',
  {'kind': 'more', 'a': ['Nicolas Batum'], 'b': ['Roy Hibbert'], 'n': 4})
t('clippers-2012', '2012-07-25', 'Fact: The 2012-13 Clippers are better, on paper, then the 2011-12 Clippers.', 'Los Angeles Clippers', M12, GL + BOB, 4, 'At least 50 wins, the pace of the season before (40-26)', {'kind': 'wins', 'team': 'LAC', 'y': 2013, 'w': 50})
t('lakers65-2012', '2012-08-17', 'In April, after the Lakers win 65 games and everyone is getting psyched for a Heat-Lakers Finals', 'The Nash, Howard and Kobe Lakers', B + '2013/06/bill-simmons-goes-all-in-on-dwight.html', GL + BOB, 4, 'The Lakers win 65 games',
  {'kind': 'wins', 'team': 'LAL', 'y': 2013, 'w': 65}, near=True)
t('rondo-2013', '2013-03-01', "He's one of the best eight or nine players alive.", 'Rajon Rondo', B + '2013/03/bill-simmons-has-resorted-to-just.html', GL + BOB, 4, 'One of the nine most valuable players in a season within three', {'kind': 'top', 'who': 'Rajon Rondo', 'rank': 9, 'n': 3})
t('streak-2013', '2013-03-29', "I can't see 27 happening again, much less 33.", 'A 27-game winning streak', B + '2013/04/but-wait-bill-simmons-has-some-thoughts.html', GL + BOB, 3, 'Nobody wins 27 in a row inside one regular season for ten years', {'kind': 'streak', 'w': 27})
D13 = B + '2013/06/bill-simmons-goes-all-in-on-dwight.html'
t('dwight-peak-2013', '2013-06-03', "Dwight Howard peaked from Year 5 through Year 7, and now he's here.", 'Dwight Howard', D13, GL + BOB, 4, 'Past his peak: no top-ten season in the next three', {'kind': 'top', 'who': 'Dwight Howard', 'rank': 10, 'n': 3, 'side': 'no'})
t('dwight-houston-2013', '2013-06-03', 'Only one franchise makes sense for Dwight.', 'Dwight Howard to Houston', D13, GL + BOB, 3, 'Howard signs with Houston that summer', fact(True, 'He signed with Houston five weeks later', '2013-07-13', move=['Dwight Howard', 'HOU', '2013-07']))
t('nets-trade-2013', '2013-06-27', 'That rumored Celtics-Nets trade is so bad for Boston that Doc Rivers just quit on the Celtics again.', 'The Celtics-Nets trade', X + '350304660172713984', 'His own post', 5, 'Boston comes out behind in the Garnett and Pierce trade',
  {'kind': 'trade', 'id': '0aeaad45516470a8', 'side': 'bad'}, own=True)
L13 = B + '2013/07/bill-simmons-fixes-lakers-since-hes.html'
t('lakers-worse-2013', '2013-07-19', "This year's Lakers team will be undeniably worse than last year's Lakers team", 'Los Angeles Lakers', L13, GL + BOB, 5, 'Fewer wins than the 45 of the season before', {'kind': 'wins', 'team': 'LAL', 'y': 2014, 'w': 45, 'side': 'under'})
t('lakers-eighth-2013', '2013-07-19', "in April, we'll be watching Kobe and Pau fighting for a no. 8 seed.", 'Los Angeles Lakers', L13, GL + BOB, 2, 'The Lakers finish in the top nine of the West', {'kind': 'seed', 'team': 'LAL', 'y': 2014, 'n': 9})
t('giannis-2013', '2013-12-28', "I think I like Greek Freak more than anyone in the 2014 Draft. I'm not even kidding.", 'Giannis Antetokounmpo over the 2014 draft', X + '416760842441355264', 'His own post', 3,
  'Giannis will give more than every man of the 2014 draft over their first five seasons', {'kind': 'best', 'who': 'Giannis Antetokounmpo', 'class': 2014, 'n': 5}, own=True)
TD = B + '2014/03/since-zach-lowe-works-for-bill-simmons.html'
t('granger-2014', '2014-03-03', 'But Granger looks done to me', 'Danny Granger', TD, 'His Grantland deadline diary, quoted by ' + BOB, 4, 'Done: under half of his forecast over the next three seasons', {'kind': 'beats', 'who': 'Danny Granger', 'side': 'below', 'x': .5})
t('sixers-2014', '2014-03-03', 'They might not get to 17 wins!', 'Philadelphia 76ers', TD, 'His Grantland deadline diary, quoted by ' + BOB, 1, 'The 76ers, 15-40 then, finish under 17 wins', fact(False, 'They won 19', '2014-04-16'))
t('love-lakers-2014', '2014-03-06', 'I think Love rides it out in Minnesota, then jumps to the Lakers in 2015.', 'Kevin Love', B + '2014/03/bill-simmons-gives-up-is-just-going-to.html', GL + BOB, 2, 'Love plays for the Lakers after 2015', fact(False, 'Cleveland traded for him in August 2014, and he stayed', '2014-08-23', move=['Kevin Love', 'CLE', '2014-08']))
A4 = B + '2014/04/bill-simmons-fuck-it-i-give-up-on.html'
t('decade-2014', '2014-04-04', 'LeBron and Durant are owning the rest of this decade.', 'LeBron James and Kevin Durant', A4, GL + BOB, 4, 'The two most valuable players over the next five seasons', {'kind': 'duo', 'who': ['LeBron James', 'Kevin Durant'], 'n': 5})
t('davis-mvp-2014', '2014-04-04', 'Davis is the safest bet.', 'Anthony Davis as the next new MVP', A4, GL + BOB, 3, 'The next first-time MVP is Davis', fact(False, 'Kevin Durant won his first a month later, then Stephen Curry a year after that', '2015-05-04'))
t('wiggins-parker-2014', '2014-04-04', '(1) Andrew Wiggins, (2) Jabari Parker, (3) Joel Embiid', 'Wiggins and Parker over Embiid', A4, GL + BOB, 2, 'Wiggins and Parker will each give more than Embiid over their first five seasons',
  {'kind': 'more', 'a': ['Andrew Wiggins', 'Jabari Parker'], 'b': ['Joel Embiid'], 'n': 5})
t('kyrie-2014', '2014-04-11', "someone who's giving off major Steve Francis/Steph Marbury fumes", 'Kyrie Irving', B + '2014/04/bill-simmons-fuck-it-i-give-up-on_14.html', GL + BOB, 3, 'Out on Irving', {'kind': 'beats', 'who': 'Kyrie Irving', 'side': 'below'}, near=True)
M2 = B + '2014/05/bill-simmons-still-out-of-ideas-for.html'
t('wizards-2014', '2014-05-02', 'Yes, yes, yes. They can make the Eastern finals.', 'Washington Wizards', M2, GL + BOB, 3, 'Washington beats Indiana in round two', {'kind': 'series', 'a': 'WAS', 'b': 'IND', 'y': 2014})
t('own-teams-2014', '2014-05-02', "It's starting to feel more and more like Durant and Westbrook might need their own teams.", 'Durant and Westbrook', M2, GL + BOB, 2, 'They split up by 2017, when both deals were over', fact(True, 'Durant left for Golden State in July 2016', '2016-07-07', move=['Kevin Durant', 'GSW', '2016-07']))
t('durant-stays-2014', '2014-05-22', "Either KD sticks around like Duncan stuck around in San Antonio, or he's a greater actor than Daniel Day-Lewis.", 'Kevin Durant', B + '2014/05/bill-simmons-attempts-to-get-all.html', GL + BOB, 4, 'Durant stays with the Thunder in 2016. "I\'m betting on the former."',
  fact(False, 'He left for Golden State two years later', '2016-07-07', move=['Kevin Durant', 'GSW', '2016-07']), near=True)
LM = B + '2014/05/bill-simmons-lazily-writes-another-fake.html'
t('gordon-2014', '2014-05-28', "I believe that Gordon is destined to become this year's Russell Westbrook.", 'Aaron Gordon', LM, GL + BOB, 4, 'A star within five seasons: one of the 30 most valuable players in a season', {'kind': 'top', 'who': 'Aaron Gordon', 'rank': 30, 'n': 5}, near=True)
t('embiid-first-2014', '2014-05-28', 'Embiid was always going first.', 'Joel Embiid', LM, GL + BOB, 4, 'Embiid is the No. 1 pick', fact(False, 'He broke a foot and went third. Wiggins went first', '2014-06-26'), near=True)
t('exum-2014', '2014-05-28', 'Orlando happily jumps on Dante Exum.', 'Dante Exum to Orlando', LM, GL + BOB, 3, 'Orlando drafts Exum', fact(False, 'Orlando took Aaron Gordon fourth, and Exum went fifth to Utah', '2014-06-26'), near=True)
t('love-draft-2014', '2014-05-28', "Yes, he's getting traded before the draft.", 'Kevin Love', LM, GL + BOB, 4, 'Love is traded by June 26, 2014', fact(False, 'He was traded two months after it', '2014-06-26'), near=True)
t('davis-duncan-2014', '2014-07-17', 'infinitely better chance of becoming the next Duncan', 'Anthony Davis', B + '2014/07/bill-simmons-confirms-that-god-does.html', GL + BOB, 3, 'A superstar: one of the ten most valuable players within three seasons', {'kind': 'top', 'who': 'Anthony Davis', 'rank': 10, 'n': 3}, near=True)
M15 = B + '2015/05/bill-simmons-keeps-his-mailbag-oath-for.html'
t('aldridge-2015', '2015-05-04', 'Right now, it has to be 50/50. And dropping.', 'LaMarcus Aldridge leaving Portland', M15, GL + BOB, 2, 'Aldridge leaves that summer', fact(True, 'He signed with San Antonio two months later', '2015-07-09', move=['LaMarcus Aldridge', 'SAS', '2015-07']))
t('rondo-2015', '2015-05-04', "I'm pretty sure we can't write off Rondo yet.", 'Rajon Rondo', M15, GL + BOB, 3, 'In on Rondo', {'kind': 'beats', 'who': 'Rajon Rondo'})
# ---- 2016 to 2020
t('smart-2016', '2016-01-30', 'Marcus Smart grows on me every game - he might have a chance to be special.', 'Marcus Smart', X + '693262086730702848', 'His own post', 1, 'A star within five seasons: one of the 30 most valuable players in a season', {'kind': 'top', 'who': 'Marcus Smart', 'rank': 30, 'n': 5}, own=True)
t('adams-2016', '2016-05-03', 'OKC might win the Harden trade yet!', 'Steven Adams and the Harden trade', X + '727346725547966464', 'His own post', 1, 'Steven Adams, the man OKC had left from it, gives more than James Harden over the next three seasons', {'kind': 'more', 'a': ['Steven Adams'], 'b': ['James Harden'], 'n': 3}, own=True)
t('murray-2016', '2016-06-24', "Oooof. That's an awesome pick. Damn the Spurs. Damn them to hell. They always win.", 'Dejounte Murray', X + '746172910373482497', 'His own post', 4, 'In on Murray as the No. 29 pick', {'kind': 'beats', 'who': 'Dejounte Murray', 'n': 5}, own=True)
t('brown-2016', '2016-06-24', 'Celts turned 3-16-23-31-35 into Jaylen Brown, French Draymond, Fiesty Croatian Center + 2019 Clips 1st. Im lukewarm.', 'Jaylen Brown', X + '746177232322715648', 'His own post', 2, 'Cool on Brown as the No. 3 pick: below what that pick usually gives', {'kind': 'beats', 'who': 'Jaylen Brown', 'side': 'below', 'n': 5}, own=True)
t('yabusele-2016', '2016-06-24', 'Just caught up on French Draymond on YouTube. Um... I kinda like him...', 'Guerschon Yabusele', X + '746230390231179264', 'His own post', 2, 'In on Yabusele as the No. 16 pick', {'kind': 'beats', 'who': 'Guerschon Yabusele', 'n': 5}, own=True)
t('porzingis-2017', '2017-06-22', "No. 3, Crowder, Boston's 2018 1st and the future Lakers/Kings pick for Zinger - can the Suns or Kings top that offer?", 'Kristaps Porzingis over the No. 3 pick', X + '877702434692268032', 'His own post', 3,
  'Porzingis will give more than the No. 3 pick (Jayson Tatum) over the next five seasons', {'kind': 'more', 'a': ['Kristaps Porziņģis'], 'b': ['Jayson Tatum'], 'n': 5}, own=True)
t('kawhi-2018', '2018-07-18', 'My guess for the Kawhi Trade (no inside info)... Kawhi/Gasol for DeRozan/ Poeltl plus an unprotected Raptors 1st in 2019.', 'The Kawhi Leonard trade', X + '1019501960011997184', 'His own post', 1, 'Toronto sends DeRozan, Poeltl and a 2019 first for Kawhi',
  fact(True, 'Hours later: DeRozan, Poeltl and a 2019 first. Danny Green came along, not Gasol', '2018-07-18', move=['Kawhi Leonard', 'TOR', '2018-07']), own=True)
t('nets-2019', '2019-06-06', "The Nets are doing everything right - this is a good trade. Two max spots now.", 'The Nets clearing room for two stars', X + '1136735395884830720', 'His own post', 4, 'Brooklyn fills both spots with stars that summer', fact(True, 'Kevin Durant and Kyrie Irving both came a month later', '2019-07-07', move=['Kyrie Irving', 'BKN', '2019-07']), own=True)
t('pelicans-2019', '2019-06-20', 'Another good Pelicans trade.', 'The Pelicans trading the No. 4 pick', X + '1141829079332610048', 'His own post', 3, 'New Orleans comes out ahead in the De\'Andre Hunter trade', {'kind': 'trade', 'id': 'c635ef6c53ccdb29'}, own=True)
t('thybulle-2019', '2019-06-21', 'This dude is gonna be good and they just gave him to their biggest division rival. Ridiculous.', 'Matisse Thybulle', X + '1141884929048842240', 'His own post', 4, 'In on Thybulle as the No. 20 pick', {'kind': 'beats', 'who': 'Matisse Thybulle', 'n': 5}, own=True)
t('knicks-2019', '2019-07-01', "They aren't trading those guys for anything other than 2nd rounders.", "The Knicks' five signings", X + '1145773154494812160', 'His own post', 4, 'None of the five brings back a first-round pick', fact(False, 'Marcus Morris did, from the Clippers, seven months later', '2020-02-06', move=['Marcus Morris', 'LAC', '2020-02']), own=True)
t('heat-2020', '2020-09-30', "I'm picking Miami in 6. And I really feel strongly about it.", 'The 2020 Finals', F + '2020/09/30/bill-simmons-im-picking-miami-in-6-and-i-really-feel-strongly-about-it-i-really-think-they-have-an-excellent-chance-of-winning-this-series/', 'His podcast, quoted by Fadeaway World', 4,
  'Miami beats the Lakers', {'kind': 'series', 'a': 'MIA', 'b': 'LAL', 'y': 2020})
# ---- 2021 to now
E21 = F + 'bill-simmons-terribly-wrong-about-anthony-edwards-born-wrong-era'
t('edwards-2021', '2021-01-15', "I'd pick Edwards 4th in a re-draft after Wiseman, Haliburton and LaMelo", 'Anthony Edwards', E21, 'Quoted by Fadeaway World', 3, 'Wiseman, Haliburton and Ball will each give more than Edwards over their first five seasons',
  {'kind': 'more', 'a': ['James Wiseman', 'Tyrese Haliburton', 'LaMelo Ball'], 'b': ['Anthony Edwards'], 'n': 5}, near=True)
t('edwards20-2021', '2021-01-15', "he's going to be a 20-a-game guy in two years", 'Anthony Edwards', E21, 'Quoted by Fadeaway World', 3, 'Edwards scores 20 a game in 2022-23', {'kind': 'ppg', 'who': 'Anthony Edwards', 'pts': 20, 'y': 2023}, near=True)
LB = F + 'nba-media/bill-simmons-says-lebron-james-will-never-win-his-5th-nba-championship-oh-5-is-not-happening-i-hate-to-break-it-to-him'
t('lebron5-2022', '2022-01-10', "it's certainly not gonna happen this year ... I don't see it next year either", 'The Lakers winning with LeBron', LB, 'His podcast, quoted by Fadeaway World', 4, 'No Lakers title in 2022 or 2023', {'kind': 'title', 'team': 'LAL', 'y': [2022, 2023], 'side': 'no'}, near=True)
t('beal-2022', '2022-02-08', 'I could get Bradley Beal for Simmons and picks', 'Bradley Beal over James Harden', F + 'nba-trade-rumors/brooklyn-nets/bill-simmons-reveals-the-brooklyn-nets-want-to-trade-james-harden-for-ben-simmons-but-seth-curry-must-be-included-in-the-deal', 'His podcast, quoted by Fadeaway World', 3,
  'Philadelphia should wait for Beal: he will give more than Harden over the next three seasons', {'kind': 'more', 'a': ['Bradley Beal'], 'b': ['James Harden'], 'n': 3}, near=True)
t('jalen-2022', '2022-04-13', 'Jalen is gonna be excellent', 'Jalen Green', A + 'nba/bill-simmons-jalen-green-rookie-podcast.html', 'His podcast, quoted by Awful Announcing', 3, 'A star within five seasons: one of the 30 most valuable players in a season', {'kind': 'top', 'who': 'Jalen Green', 'rank': 30, 'n': 5})
t('suns-finals-2022', '2022-04-16', 'the safest bet since the 2019 Warriors to make the Finals', 'Phoenix Suns', X + '1515349594061910025', 'His own post', 5, 'Phoenix makes the 2022 Finals', {'kind': 'final', 'teams': ['PHX'], 'y': 2022}, own=True)
t('chet-2022', '2022-04-20', 'Chet as the #1 pick????', 'Chet Holmgren going first', X + '1516855726483775495', 'His own post', 3, 'Holmgren is not the No. 1 pick', fact(True, 'Paolo Banchero went first, Holmgren second', '2022-06-23'), own=True)
t('westbrook-2022', '2022-09-03', 'We Might Have Seen Westbrook Play His Last NBA Game Already', 'Russell Westbrook', F + 'nba-media/bill-simmons-says-russell-westbrook-will-be-out-of-the-league-if-he-gets-traded-to-the-utah-jazz-we-might-have-seen-westbrook-play-his-last-nba-game-already-russ-to-play-china-maybe', 'His podcast, quoted by Fadeaway World', 1,
  'He never plays in the NBA again', {'kind': 'gone', 'who': 'Russell Westbrook'}, near=True)
S22 = L + 'bill-simmons-prediction-sale-phoenix-suns/609029'
t('suns-sale-2022', '2022-09-22', 'The Suns are going to be evaluated over $4 billion. Mark my words', 'The Suns sale price', S22, 'His podcast, quoted by Larry Brown Sports', 5, 'The Suns are sold at a value of about $4 billion', fact(True, 'Sold at a $4 billion value, a record then', '2023-02-07'))
t('ishbia-2022', '2022-09-22', 'somebody that could just write a check for the Suns', 'Mat Ishbia as the Suns buyer', S22, 'His podcast, quoted by Larry Brown Sports', 2, 'Ishbia buys the Suns', fact(True, 'He did, three months later', '2023-02-07'))
t('mazzulla-2023', '2023-05-22', "I don't think he will come back", 'Joe Mazzulla', L + 'bill-simmons-ominous-prediction-celtics-joe-mazzulla/615461', 'His podcast, quoted by Larry Brown Sports', 2, 'Boston lets Mazzulla go that summer', fact(False, 'He stayed and won the title the next season', '2023-10-25'), near=True)
t('pacers-2023', '2023-10-24', 'We all agreed on one lock... Indiana over 38.5 wins.', 'Indiana Pacers', X + '1716606855542378741', 'His own post', 5, 'At least 39 wins', {'kind': 'wins', 'team': 'IND', 'y': 2024, 'w': 39, 'book': True}, own=True)
t('luka70-2024', '2024-01-23', 'Luka will absolutely 100% be the next guy to join', 'Luka Dončić scoring 70', L + 'bill-simmons-nailed-prediction-luka-doncic-70/627713', 'His podcast, quoted by Larry Brown Sports', 5, 'Dončić is the next man to score 70', fact(True, 'He scored 73 three days later', '2024-01-26'))
t('finals-three-2024', '2024-02-09', "it's the Nuggets, Clippers and Celts as our only \"Could Absolutely See Them In The Finals\" teams right now", 'The 2024 Finals', X + '1755827532660981797', 'His own post', 3, 'Both finalists come from those three', {'kind': 'final', 'any': ['DEN', 'LAC', 'BOS'], 'y': 2024}, own=True)
t('wemby-dpoy-2024', '2024-03-18', 'Can Wemby really win DPOY playing for a bad defensive team? I said no, RR said yes.', 'Victor Wembanyama', X + '1769845532078563550', 'His own post', 3, 'Wembanyama is not Defensive Player of the Year in 2024', fact(True, 'Rudy Gobert won it, Wembanyama was second', '2024-05-07'), own=True)
t('magic-2024', '2024-04-28', "My fav series value: Magic +142 just cuz I think that's a 50/50 series.", 'Magic against the Cavaliers', X + '1784618981275615290', 'His own post', 2, 'Orlando beats Cleveland, level at 2-2 then', {'kind': 'series', 'a': 'ORL', 'b': 'CLE', 'y': 2024}, own=True)
t('tnt-2024', '2024-05-01', 'Warner Discovery is out. That would be the prediction', 'TNT losing the NBA', A + 'ringer/bill-simmons-predicts-tnt-will-left-out-nba-media-rights-deal.html', 'His podcast, quoted by Awful Announcing', 3, 'TNT is left out of the next TV deal', fact(True, 'ESPN, NBC and Amazon got it', '2024-07-24'))
t('wolves-sweep-2024', '2024-05-08', "I think Minnesota's gonna sweep Denver", 'Timberwolves against Nuggets', A + 'ringer/bill-simmons-all-time-flip-flop-nuggets-timberwolves.html', 'His podcast, quoted by Awful Announcing', 3, 'Minnesota, up 2-0, wins 4-0', {'kind': 'series', 'a': 'MIN', 'b': 'DEN', 'y': 2024, 'exact': [4, 0]}, near=True)
BM = A + 'ringer/bill-simmons-donovan-mitchell-cleveland-loss.html'
t('brunson-2024', '2024-07-03', 'the sixth-best player in the league', 'Jalen Brunson', BM, 'His podcast, quoted by Awful Announcing', 4, 'One of the six most valuable players in a season within three', {'kind': 'top', 'who': 'Jalen Brunson', 'rank': 6, 'n': 3})
t('mitchell-2024', '2024-07-03', "which I did not think was going to happen. I'll take the loss", 'Donovan Mitchell staying in Cleveland', BM, 'His podcast, quoted by Awful Announcing', 3, 'He had Mitchell leaving Cleveland', fact(False, 'Mitchell signed a new deal that week', '2024-07-03'))
t('george-2024', '2024-07-08', "It's kind of how I feel about Paul George in Philly", 'Paul George', A + 'ringer/bill-simmons-paul-george-analogy.html', 'His podcast, quoted by Awful Announcing', 3, 'Out on George in Philadelphia', {'kind': 'beats', 'who': 'Paul George', 'side': 'below'})
t('tatum-olympics-2024', '2024-07-26', 'might play way less than I think people realize', 'Jayson Tatum at the Olympics', A + 'ringer/bill-simmons-pushing-jayson-tatum-lebron-james-team-usa.html', 'His podcast, quoted by Awful Announcing', 1, 'Tatum sits out a game in Paris', fact(True, 'He did not play in two of the six', '2024-08-10'), near=True)
for i, tm, w, who in (('thunder55-2024', 'OKC', 55, 'Oklahoma City Thunder'), ('suns45-2024', 'PHX', 45, 'Phoenix Suns'), ('cavs45-2024', 'CLE', 45, 'Cleveland Cavaliers')):
    t(i, '2024-10-18', 'OKC 55+ wins Suns 45+ wins Cavs 45+ wins', who, X + '1847384831963156608', 'His own post', 4, f'At least {w} wins', {'kind': 'wins', 'team': tm, 'y': 2025, 'w': w}, own=True)
t('reid-2025', '2025-03-15', 'He will not be on Minnesota next year', 'Naz Reid', A + 'ringer/bill-simmons-wrong-about-naz-reid-timberwolves.html', 'His podcast, quoted by Awful Announcing', 4, 'Reid leaves Minnesota that summer', fact(False, 'He signed for five more years', '2025-07-06', move=['Naz Reid', 'MIN', '2025-0']), near=True)
t('reaves-2025', '2025-05-12', 'When Reaves gets traded this summer -- and he WILL get traded', 'Austin Reaves', L + 'bill-simmons-bombshell-prediction-lakers/697180', 'His post, quoted by Larry Brown Sports', 5, 'The Lakers trade Reaves that summer', fact(False, 'He stayed and scored 23 a game for them', '2025-10-21'), near=True)
t('kd-spurs-2025', '2025-06-08', "I think they're just gonna trade for KD", 'Kevin Durant to the Spurs', A + 'nba/bill-simmons-spurs-suns-kevin-durant-trade-may-be-done-already.html', 'His podcast, quoted by Awful Announcing', 2, 'San Antonio trades for Durant', fact(False, 'Houston did, two weeks later', '2025-06-22', move=['Kevin Durant', 'HOU', '2025-0']))
t('mathurin-2025', '2025-06-10', "I feel like he's gonna have one of those", 'Bennedict Mathurin', A + 'ringer/bill-simmons-insanely-accurate-finals-prediction.html', 'His podcast, quoted by Awful Announcing', 2, 'Mathurin has a game in the Finals of 27 points in 22 minutes', fact(True, 'Exactly 27 points in 22 minutes in Game 3', '2025-06-11'), near=True)
t('queen-2025', '2025-06-26', 'one of the five dumbest trades of this decade', 'The Pelicans trading up for Derik Queen', A + 'ringer/bill-simmons-new-orleans-pelicans-x-shams-charainia-take.html', 'Quoted by Awful Announcing', 5, 'New Orleans comes out behind in the trade', {'kind': 'trade', 'id': '81eced4e15a55220', 'side': 'bad'})
t('raptors-2025', '2025-06-27', "let's wager on it ASAP", 'Toronto Raptors', A + 'nba/kendrick-perkins-bill-simmons-raptors-wager-record.html', 'Quoted by Awful Announcing', 5, 'Toronto does not finish in the top six of the East', {'kind': 'seed', 'team': 'TOR', 'y': 2026, 'n': 6, 'side': 'no'})
t('flagg-2025', '2025-10-15', 'I only had one vote - a vote that had Cooper Flagg 29th. I stand by it.', 'Cooper Flagg', X + '1978456408375853547', 'His own post', 4, 'Flagg is one of the 30 most valuable players as a rookie', {'kind': 'top', 'who': 'Cooper Flagg', 'rank': 30, 'n': 1}, own=True)
FD = 'https://www.fanduel.com/research/bill-simmons-best-bets-nba-win-total-over-unders-for-the-2025-26-season'
for i, tm, who, side, w in (('bucks-2025', 'MIL', 'Milwaukee Bucks', 'over', 43), ('cavs-2025', 'CLE', 'Cleveland Cavaliers', 'over', 57), ('kings-2025', 'SAC', 'Sacramento Kings', 'under', 36), ('mavs-2025', 'DAL', 'Dallas Mavericks', 'over', 41),
                            ('nets-2025', 'BKN', 'Brooklyn Nets', 'under', 20), ('nuggets-2025', 'DEN', 'Denver Nuggets', 'over', 54), ('spurs-2025', 'SAS', 'San Antonio Spurs', 'over', 44), ('thunder-2025', 'OKC', 'Oklahoma City Thunder', 'over', 63),
                            ('wizards-2025', 'WAS', 'Washington Wizards', 'under', 21)):
    t(i, '2025-10-17', f'{side.capitalize()} {w - .5} wins', who, FD, 'His FanDuel best bets', 4, f'{"At least" if side == "over" else "Fewer than"} {w} wins', {'kind': 'wins', 'team': tm, 'y': 2026, 'w': w, 'side': side, 'book': True}, pick=True)
P26 = (X + '1980657894887682184', 'His own post')
t('finals-2025', '2025-10-21', 'Finals: Denver over Cleveland', 'The 2026 title', P26[0], P26[1], 3, 'Denver beats Cleveland in the 2026 Finals', {'kind': 'final', 'teams': ['DEN', 'CLE'], 'champ': 'DEN', 'y': 2026}, own=True)
t('suns-under-2025', '2025-10-22', 'My only Suns pick was UNDER 31.5 wins just FYI', 'Phoenix Suns', L + 'mat-ishbia-online-bill-simmons/723574', 'His post, quoted by Larry Brown Sports', 3, 'Fewer than 32 wins', {'kind': 'wins', 'team': 'PHX', 'y': 2026, 'w': 32, 'side': 'under', 'book': True}, pick=True)
t('clippers-2025', '2025-12-04', 'I thought the Clippers would win 50+ games', 'Los Angeles Clippers', X + '1996667111100633419', 'His own post', 3, 'At least 50 wins, as he said before the season', {'kind': 'wins', 'team': 'LAC', 'y': 2026, 'w': 50}, own=True, before='2025-10-21')
t('lakers-playin-2025', '2025-12-04', 'and the Lakers were gonna be a play-in team', 'Los Angeles Lakers', X + '1996667111100633419', 'His own post', 3, 'The Lakers miss the top six of the West, as he said before the season', {'kind': 'seed', 'team': 'LAL', 'y': 2026, 'n': 6, 'side': 'no'}, own=True, before='2025-10-21')
for i, tm, who, side, w, said in (('cavs-feb-2026', 'CLE', 'Cleveland Cavaliers', 'over', 53, 'Cle over 52.5'), ('knicks-feb-2026', 'NYK', 'New York Knicks', 'over', 53, 'NYK over 52.5'), ('rockets-feb-2026', 'HOU', 'Houston Rockets', 'under', 52, 'Hou under 51.5'),
                                  ('wolves-feb-2026', 'MIN', 'Minnesota Timberwolves', 'over', 50, 'Minn over 49.5'), ('magic-feb-2026', 'ORL', 'Orlando Magic', 'under', 46, 'Orl under 45.5')):
    t(i, '2026-02-18', said, who, X + '2024257353051492763', 'His own post', 3, f'{"At least" if side == "over" else "Fewer than"} {w} wins', {'kind': 'wins', 'team': tm, 'y': 2026, 'w': w, 'side': side, 'book': True}, own=True, pick=True)
t('giannis-doubt-2026', '2026-03-23', "He's closer to Embiid than Jokic. He gets hurt all the time", 'Giannis Antetokounmpo', F + 'nba/milwaukee-bucks/bill-simmons-doubts-if-giannis-antetokounmpo-is-still-a-top-5-nba-player', 'His podcast, quoted by Fadeaway World', 4, 'Out on Giannis', {'kind': 'beats', 'who': 'Giannis Antetokounmpo', 'side': 'below'}, near=True)
PB = (X + '2045526844527829106', 'His own post')
t('four-advance-2026', '2026-04-18', 'Best Bet: SA/NYK/Bos/Den advance', 'Four first-round series at once', PB[0], PB[1], 4, 'San Antonio, New York, Boston and Denver all win in round one', {'kind': 'series', 'y': 2026, 'legs': [['SAS', 'POR'], ['NYK', 'ATL'], ['BOS', 'PHI'], ['DEN', 'MIN']]}, own=True)
t('knicks-six-2026', '2026-04-18', 'NYK in 6', 'Knicks against Hawks', PB[0], PB[1], 2, 'New York beats Atlanta in exactly six', {'kind': 'series', 'a': 'NYK', 'b': 'ATL', 'y': 2026, 'exact': [4, 2]}, own=True)
t('cavs-six-2026', '2026-04-18', 'Cle in 6', 'Cavaliers against Raptors', PB[0], PB[1], 2, 'Cleveland beats Toronto in exactly six', {'kind': 'series', 'a': 'CLE', 'b': 'TOR', 'y': 2026, 'exact': [4, 2]}, own=True)
t('spurs-six-2026', '2026-06-03', 'Finals pick: SA in 6.', 'The 2026 Finals', X + '2062197803737391563', 'His own post', 4, 'San Antonio beats New York', {'kind': 'series', 'a': 'SAS', 'b': 'NYK', 'y': 2026}, own=True)
t('wemby-four-2026', '2026-03-26', 'I still would take Wemby', 'Victor Wembanyama over the top of the 2026 draft', F + 'nba/san-antonio-spurs/bill-simmons-would-rather-have-victor-wembanyama-than-all-of-the-top-4-picks-of-2026-nba-draft', 'His podcast, quoted by Fadeaway World', 4, 'Wembanyama will give more than each of the top four picks over the next five seasons', {'kind': 'more', 'a': ['Victor Wembanyama'], 'b': ['AJ Dybantsa', 'Darryn Peterson', 'Cameron Boozer', 'Caleb Wilson'], 'n': 5}, near=True)
t('warriors-lebron-2026', '2026-06-20', "if I had to bet my life on a team, I'd think I would bet on them", 'LeBron James to the Warriors', F + 'nba-trade-rumors/golden-state-warriors/bill-simmons-willing-to-bet-his-life-on-lebron-james-joining-warriors', 'His podcast, quoted by Fadeaway World', 4, 'LeBron signs with Golden State', fact(False, 'He signed with Philadelphia', '2026-07-26', move=['LeBron James', 'PHI', '2026-07']), near=True)
t('wilson-2026', '2026-07-23', 'this is like watching T-Mac again', 'Caleb Wilson', L + 'bill-simmons-most-outrageous-quote-caleb-wilson/763431', 'His podcast, quoted by Larry Brown Sports', 4, 'A star within five seasons: one of the 30 most valuable players in a season', {'kind': 'top', 'who': 'Caleb Wilson', 'rank': 30, 'n': 5}, near=True)
t('brown-philly-2026', '2026-07-29', "He's basically going to have to be their Derrick White", 'Jaylen Brown in Philadelphia', F + 'nba/philadelphia-76ers/bill-simmons-claims-jaylen-brown-went-from-being-a-franchise-star-to-fourth-option-with-the-76ers', 'His podcast, quoted by Fadeaway World', 3, 'Out on Brown in Philadelphia', {'kind': 'beats', 'who': 'Jaylen Brown', 'side': 'below'}, near=True)
t('celtics-rockets-2026', '2026-10-16', "My fav: Bos 50+ wins / Hou 45+ wins - that's +120", 'Celtics and Rockets', X + '2111113536600752530', 'His own post', 4, 'Boston wins 50 and Houston wins 45', {'kind': 'wins', 'y': 2027, 'legs': [['BOS', 50, 'over'], ['HOU', 45, 'over']], 'odds': .455}, own=True)
t('okc-indy-2026', '2026-10-16', 'Long shot: OKC/Indy Finals 30-1... The rematch!', 'The 2027 Finals', X + '2111113536600752530', 'His own post', 1, 'Oklahoma City and Indiana meet in the 2027 Finals', {'kind': 'final', 'teams': ['OKC', 'IND'], 'y': 2027}, own=True)
