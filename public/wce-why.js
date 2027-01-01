/* WCE's "why you should care" icon: one small mark beside every number we work out ourselves, and one card behind it that
   tells someone who has never heard of the stat why it is worth their time. (WHY-CARE.md)

     <wce-why k="nba.rapm3"></wce-why>

   Its twin is the round "i" that opens a definition or a note. This file only draws it; the button, and what it opens, is the page's:

     <button class="ib" aria-label="How is this worked out?"><wce-i>i</wce-i></button>

   `k` is the page and the stat. A stat that is not ours has no entry and the tag shows nothing, so a page can put the tag
   on every row. If this script doesn't arrive, the tag is empty and the page is as it was.

   Every number below has a source in tools/why/sources.mjs, and `npm run check:why` fails on one that doesn't, on one that
   no longer matches its source, and on a new stat nobody has said is ours or not. Say what a test showed, including when
   the stat lost. Never "beats Vegas", never "beats BPR". */
(function () {
  'use strict';
  if (!window.customElements || customElements.get('wce-why')) return;

  /* kind: ahead = tested on games it had not seen, and it helps there; back = a fair account of what happened;
     context = how hard the job was, not how well it was done; style = a habit, neither good nor bad.
     big: how often it is right, said first: [the number, the rest of the sentence].
     proof: rows are [label, value, 1 if it is ours], drawn as bars; or text alone when there is nothing to compare. */
  var KIND = {
    ahead: ['Looks ahead', 'Tested on games it had not seen'],
    back: ['Looks back', 'A fair account of what has happened, not a forecast'],
    context: ['Context', 'How hard the job is, not how well he does it'],
    style: ['Style', 'How much he does it, not how well']
  };

  var ENTRIES = {
    /* ---------- NBA Savant ---------- */
    'nba.rapm': {
      keys: ['nba.rapm3', 'nba.orapm3', 'nba.drapm3'], name: '3-year RAPM', kind: 'ahead',
      ask: 'Does he make his team better, or does he just play with stars?',
      tldr: 'Above zero, it’s him: his team does better with him out there, whoever he plays with.',
      why: 'Plus-minus gives all five men on the floor the same credit, so a role player beside a superstar looks great. RAPM goes through every stretch of every game, looks at the other nine players out there, and works out how much of the score was him.',
      read: '+5 means an average lineup would do about 5 points better per 100 possessions, roughly one game, with him in it.',
      proof: { title: 'Guessing how lineups would do in games it had not seen', rows: [['3-year RAPM', '.096', 1], ['One-season RAPM', '.082', 1], ['BPM, last season', '.081'], ['On/off, this season', '.049']],
        note: 'Higher is better. Every score is small because one stretch of play is short and mostly luck. What counts is the order, and 3-year RAPM came first in all 21 seasons we tested, 2005-06 to 2025-26.' },
      limit: 'It says how much he helps, not why. And when a player changes teams, it forecasts him about as well as Savant value does, not better.'
    },
    'nba.rapm1': {
      keys: ['nba.rapm1', 'nba.orapm1', 'nba.drapm1'], name: 'Season RAPM', kind: 'back',
      ask: 'How much has he helped this season alone?',
      tldr: 'By about this many points, though one season of it is still partly luck.',
      why: 'The same idea as 3-year RAPM: take out the teammates and the opponents and see what is left. This one only looks at this season, so it notices a player who just got a lot better or worse. The price is more luck in the number.',
      read: 'Give it about 2,450 possessions, around 35 games for a starter. Before that it is more luck than player.',
      proof: { title: 'How well each one matches the same player three seasons later', rows: [['3-year RAPM', '.51', 1], ['One-season RAPM', '.33', 1]],
        note: 'Higher is better; 1 would be a perfect match. 5,023 pairs of player seasons.' },
      limit: 'When the two RAPMs disagree, lean on the 3-year one.'
    },
    'nba.value': {
      keys: ['nba.allsavant'], name: 'Savant value', kind: 'back',
      ask: 'How much would his team miss him?',
      tldr: 'By about this many points a season, next to a back-end rotation player at his position.',
      why: 'Points per game only counts what he scores. Savant value adds up the scoring, the passing, the rebounding, the defense and how often he plays, and compares it with a back-end rotation player at his position. The answer is in points, so you can put any two seasons side by side.',
      read: '+300 means he has been worth 300 more points to his team this season than a back-end rotation player at his position would have been.',
      proof: { title: 'How much worse NBA teams were without him', unit: ' pts a game', rows: [['Worth 0 to 2 a game', '1.3', 1], ['Worth 2 to 4', '2.5', 1], ['Worth 4 to 6', '3.7', 1], ['Worth more than 6', '6.7', 1]],
        note: '2,920 times a regular missed five or more games, 1997-98 to 2025-26, with home court and opponents evened out. Only 54 of those men were worth more than 6. It uses the box score part of his value, because the rest has already seen the games he missed.' },
      limit: 'It is a total for this season, so missed games cost him. BPM did a little better on this test, and at guessing how teams will do next season (a typical miss of 2.55 points a game, against 2.77).'
    },
    'nba.onoff': {
      keys: ['nba.onoffadj'], name: 'Luck-adjusted on/off', kind: 'back',
      ask: 'Is his team really better with him, or did the other team just go cold?',
      tldr: 'Well above zero, his team really has been better with him. It may still be his teammates.',
      why: 'On/off compares the score with him on the floor and with him on the bench. The trouble is that opponents sometimes just miss their threes, and he gets the credit. This version gives every opponent average shooting from three and at the line, so one cold month doesn’t make him a stopper.',
      read: '+6 means his team has been 6 points per 100 possessions better with him on the floor than without him.',
      proof: { title: 'Guessing how lineups would do in games it had not seen', rows: [['3-year RAPM', '.096', 1], ['Luck-adjusted on/off', '.049', 1]],
        note: 'Higher is better. On/off is the easier number to picture; RAPM is the better one to trust.' },
      limit: 'It can’t tell him apart from the four men he shares the floor with. That is the job RAPM does.'
    },
    'nba.shotq': {
      keys: ['nba.xefg'], name: 'Shot quality', kind: 'context',
      ask: 'Is he getting good looks, or living on hard shots?',
      tldr: 'The higher the number, the better his looks. A low one means he lives on hard shots.',
      why: 'Two players can both shoot 50% when one gets layups and the other takes contested jumpers. This says how an average NBA shooter would do on exactly the shots he takes, so you can see how hard his job is before you judge how well he does it.',
      read: '55% means an average shooter would have an effective field goal percentage of 55% on his shots. Read it next to shot-making.',
      proof: { text: 'We trained it on 2013-14 to 2024-25 and graded it on 2025-26, a season it had never seen. Whatever chance it gave a group of shots, they went in within 2 points of that.' },
      limit: 'It knows where he shot from and what kind of shot it was. It can’t see how close the defender was.'
    },
    'nba.shotmk': {
      keys: ['nba.shotmk'], name: 'Shot-making', kind: 'back',
      ask: 'Is he a great shooter, or does he just take easy ones?',
      tldr: 'Above zero, it’s him: he shoots better than an average player would on the same shots.',
      why: 'A center who only dunks can lead the league in field goal percentage. Shot-making takes out how easy the shots were and leaves the part that is his touch.',
      read: '+5 means he shoots 5 points better, in effective field goal percentage, than an average player would on the same shots.',
      proof: { title: 'How much of the number to believe', unit: '%', rows: [['After 100 shots', '16', 1], ['After 530', '50', 1], ['After 1,200', '69', 1]],
        note: 'Hot and cold spells are big. It takes about 530 shots before the number tells you more about him than about luck.' },
      limit: 'It is not a forecast after a hot week. The bar is striped until he has 210 shots.'
    },
    'nba.looks': {
      keys: ['nba.pmgood', 'nba.pmlook'], name: 'High-value shots he sets up', kind: 'back',
      ask: 'Was it a great pass, or did someone bail him out?',
      tldr: 'The higher his share of high-value shots, the less his teammates had to bail him out.',
      why: 'An assist counts the same either way. This asks what the shot was worth for the man who took it: where he shot from, what kind of shot it was, and how often he makes that shot. A lob to a great finisher is worth more than the same lob to a small guard.',
      read: 'A high-value shot is worth more than an average NBA shot. If 70% of his assists were high-value shots, 3 in 10 were not. High-value doesn’t mean open: a lob in a crowd still counts.',
      proof: { title: 'How well one half of a passer’s games matches the other half', rows: [['High-value shots', '.48', 1], ['Value per shot', '.49', 1], ['Better than their usual shot', '.30', 1]],
        note: '1 would be a perfect match. All 71 passers with 100 assists by Dec 28, 2026, games split at random. That is a moderate match, so half of what you see is luck until about 85 assists.' },
      limit: 'It only sees passes that became baskets. A perfect pass that was missed is not in here.'
    },
    'nba.looksgain': {
      keys: ['nba.pmgain'], name: 'Better than their usual shot', kind: 'back',
      ask: 'Does he make shots easier, or just pass to good shooters?',
      tldr: 'Above zero, he makes them easier. Nearly everyone does, so compare him with other passers.',
      why: 'Some passers play with better shooters. This compares each shot he set up with what the same shooter’s average shot is worth, so the teammate is taken out and what is left is how much better the shot was.',
      read: '0.10 means the shots he sets up are worth a tenth of a point more than those shooters’ usual shots.',
      proof: { title: 'How well one half of a passer’s games matches the other half', rows: [['Value per shot', '.49', 1], ['Better than their usual shot', '.30', 1]],
        note: '1 would be a perfect match. This is the shakiest of the three: it takes about 185 assists before half of it is the passer.' },
      limit: 'Assisted baskets are usually easier than a shooter’s own shots, so nearly every passer is above zero. Compare him with other passers, not with zero.'
    },
    'nba.looksopen': {
      keys: ['nba.pmopen'], name: 'Open shooters', kind: 'context',
      ask: 'Did he find the open man, or throw it into traffic?',
      tldr: 'He found the open man if his share beats an average passer’s on the same kinds of shots.',
      why: 'Two passers can have the same assists when one finds men standing alone and the other’s teammates score with a hand in their face. This is the share of his assists that went to a shooter with nobody within four feet. It depends on what he sets up, so his card also shows the average for his kinds of shots.',
      read: '50% means half his assists went to an open man. A low number is not bad by itself: 89% of assisted set threes are open and only 26% of assisted shots at the rim.',
      proof: { text: 'The NBA gives ranges, not feet, and not shot by shot. Where a quarter’s shots fall in more than one range, we count the odds. A game its cameras missed is left out.' },
      limit: 'It counts how far the defender was, not whether the pass created the space or the shooter did.'
    },
    'nba.matchup': {
      keys: ['nba.mtchc', 'nba.mtchc_score', 'nba.mtchc_create', 'nba.mtch'], name: 'Matchup difficulty', kind: 'context',
      ask: 'Does he guard the stars, or hide from them?',
      tldr: 'The higher he ranks, the more often he guards the other team’s most dangerous players.',
      why: 'Holding a bench player to 8 points is not the same as holding a superstar to 25. This looks at who he actually guards, possession by possession, and how dangerous those players are.',
      read: 'A high percentile means his coach keeps giving him the hardest jobs.',
      proof: { text: 'Coaches decide this one, and that is why it is worth a look: it shows who they trust. It settles after about 1,500 to 1,700 matchup possessions.' },
      limit: 'It says how hard his job is, not how well he does it.'
    },
    'nba.ddiff': {
      keys: ['nba.ddiff'], name: 'Defender difficulty', kind: 'context',
      ask: 'Is he doing this against good defenders?',
      tldr: 'A high rank means yes: he is usually guarded by some of the better defenders.',
      why: 'Stars draw the other team’s best defender every night, and role players get the ones left over. This is how good the men guarding him are, weighted by how long each one was on him.',
      read: 'A high percentile next to good scoring numbers means the scoring was earned the hard way.',
      proof: { text: 'It takes about 2,700 matchup possessions to settle, so early in a season it mostly tells you who he has happened to play.' },
      limit: 'It grades the defenders on their season as a whole, not on the night they guarded him.'
    },
    'nba.hunted': {
      keys: ['nba.mhunt', 'nba.mhunt_exp'], name: 'Isolation targeting', kind: 'context',
      ask: 'Do other teams go looking for him on defense?',
      tldr: 'Above zero, yes. They go at him more than the men he guards would explain.',
      why: 'In the playoffs you hear that a player is being hunted. This counts it: how often he gets isolated, compared with how often the men he guards isolate anyone.',
      read: 'Above zero, teams pick on him more than his assignments explain. Below zero, they stay away.',
      proof: { text: 'It holds up from season to season, so it is a real habit of the teams he faces. But being picked on did not mean a worse defense when we tested it.' },
      limit: 'It shows what opponents think of him. They can be wrong.'
    },
    'nba.syn': {
      keys: ['nba.syn'], name: 'Shot-making by play type', kind: 'back',
      ask: 'Is he good at the plays he actually runs?',
      tldr: 'Above 50, yes: he scores better than an ordinary player on the same mix of plays.',
      why: 'An isolation is a harder way to score than a cut to the rim, so comparing raw points between the two isn’t fair. This grades him against everyone else who runs each kind of play, then counts the ones he runs most the most.',
      read: '50 is an ordinary scorer on his mix of plays. Higher is better.',
      proof: { text: 'We haven’t tested it as a forecast, so we don’t call it one. Use it to see where his points come from and whether he is good at it.' },
      limit: 'It can’t see how good the pass was that set him up.'
    },
    'nba.wpa': {
      keys: ['nba.wpa'], name: 'Win probability added', kind: 'back',
      ask: 'Does he do it when the game is on the line?',
      tldr: 'The higher the number, the more his team’s chances rose with him out there in big moments.',
      why: 'A basket in a tie game with a minute left matters more than one when you are up 25. This adds up how much his team’s chance of winning moved while he was on the floor, so the big moments count the most.',
      read: 'It is in wins. +2 means his team’s chances rose by two wins’ worth, over the season, with him out there.',
      proof: { text: 'It is a running total of what happened, and everyone on the floor shares it. We haven’t tested it as a forecast, so we don’t call it one.' },
      limit: 'Big moments are partly luck. For how good he is, use RAPM.'
    },
    'nba.projections': {
      keys: ['nba.projections'], name: 'Projections', kind: 'ahead',
      ask: 'What will he do from here?',
      tldr: 'About this much a game. It has come closer than just using last season’s average.',
      why: 'Last season’s average is the guess everybody makes. Ours looks at three seasons, trusts each stat only as much as it has earned, allows for his age, and folds in this season a little more with every game.',
      read: 'It is his likely average per game, not his best night. Start with it when you set a lineup or make a trade.',
      proof: { title: 'Typical miss on points per game', unit: ' pts', low: 1, rows: [['Our preseason projection', '2.39', 1], ['Same as last season', '2.52'], ['Ours after 10 games', '1.90', 1], ['Season average after 10 games', '2.27']],
        note: 'Lower is better. Tested on 4,191 player seasons. The edge is small in October and bigger once games are played.' },
      limit: 'It doesn’t know about a trade, a new coach or an injury nobody has reported.'
    },
    'nba.vers': {
      keys: ['nba.vers'], name: 'Positional versatility', kind: 'context',
      ask: 'Can his coach put him on anybody?',
      tldr: 'The closer to 100, the more yes: he guards guards, forwards and centers about equally.',
      why: 'A defender who can take a guard on one play and a center on the next lets a team switch everything. This measures how evenly his time is split between guards, forwards and centers.',
      read: '100 means he guards all three equally. Near 0 means one position only.',
      proof: { text: 'It settles after about 1,100 matchup possessions.' },
      limit: 'It says where he is used, not whether he holds up there.'
    },
    /* the Value tab */
    'nba.worth': {
      keys: ['nba.worth'], name: 'Worth', kind: 'ahead', test: 'Each past contract was priced without anything that came later',
      ask: 'Is he worth the money?',
      tldr: 'Yes, if his worth is higher than his pay. The label at the top says it in words.',
      why: 'A salary tells you what a team agreed to pay, not what it gets back. Worth turns his play into dollars: what a team trying to win a title under the salary cap should pay for it. Put it beside his pay and you can see who is carrying his contract.',
      read: 'Paid $30M and worth $40M means his team gets $10M more than it pays for. The label at the top says the same thing in words.',
      proof: { title: 'How often he went on to be worth less than his pay', unit: '%', rows: [['Heavily underpaid', '2', 1], ['Underpaid', '17', 1], ['Fair value', '65', 1], ['Overpaid', '92', 1], ['Heavily overpaid', '97', 1]],
        note: '1,101 past contracts. Fair value fell short more often than not, because most contracts give a team less than they cost.' },
      limit: 'It isn’t what a team will offer him. Teams often pay more than this for average players in big minutes.'
    },
    'nba.addpg': {
      keys: ['nba.addpg'], name: 'Points added a game', kind: 'ahead',
      ask: 'How much better is a team when he plays?',
      tldr: 'By about this many points a game, next to an average player at his position.',
      why: 'Big scoring nights can hide a player who gives it all back on defense, and a good team can make anyone look good. This starts from everything in his box score, then checks what really happened with him on the floor against what the other nine players would lead you to expect.',
      read: '+5 means his team is about five points a game better with him than with an average player at his position.',
      proof: { title: 'Typical miss on how good a team would be the next season', unit: ' pts', low: 1, rows: [['Points added', '2.7', 1], ['Savant value alone', '3.1', 1]],
        note: 'Lower is better. Points per 100 possessions, given who played. It came closer in 16 of 17 seasons.' },
      limit: 'Players a few places apart are close to even, so look at the likely range, not just the rank.'
    },
    'nba.titleodds': {
      keys: ['nba.titleodds'], name: 'Championship value', kind: 'back',
      ask: 'Could he be the difference between a good team and a champion?',
      tldr: 'The more title squares he adds, the closer he is to being that player.',
      why: 'Only five men play at once, so one great player does more for a title than several good ones. This puts him on a strong team in place of an average player at his position and counts how many more titles it wins.',
      read: 'If the squares go from 12 to 27, he makes a strong team win about 15 more titles in 100 tries.',
      proof: { text: '17 of the 21 champions from 2005-06 to 2025-26 had one of that season’s ten best by this number. The champions were not used to build it.' },
      limit: 'It doesn’t know who he fits with, and it says nothing about the team he is on now.'
    },
    'nba.homeodds': {
      keys: ['nba.homeodds'], name: 'His team’s title chance', kind: 'ahead', test: 'Run on past seasons, 28 games in',
      ask: 'Can this team really win it all?',
      tldr: 'The percentage is our best guess, and even the best team usually doesn’t win it.',
      why: 'A hot start isn’t a title. Our simulation plays out the rest of the season and the playoffs thousands of times. The number you see first is halfway between that and what betting markets say, because two different guesses are harder to fool than one.',
      read: '16% means about one title in every six seasons like this one.',
      proof: { text: 'In 20 past seasons, 28 games in, the favorites won 10 titles, where our simulation said 7 or 8.' },
      limit: 'It doesn’t see trades coming. And the best team in the league usually doesn’t win the title.'
    },
    'nba.deal': {
      keys: ['nba.deal'], name: 'New deal price', kind: 'ahead',
      ask: 'What should his next contract be?',
      tldr: 'About this much a year, for a team that wants a fair price and is trying to win.',
      why: 'Teams pay for what a player has done and then live with what he does next. This looks ahead: how good he should be, how much he should play, and how players like him aged. Then it puts a price on every season of the deal.',
      read: '$30M a year on three years is a fair price for a team trying to win. The striped range is where 8 in 10 players like him landed.',
      proof: { title: 'Typical miss on how good a team would be the next season', unit: ' pts', low: 1, rows: [['Our player forecast', '2.8', 1], ['BPM', '2.9'], ['Savant value', '3.2', 1]],
        note: 'Lower is better. Points per 100 possessions, 540 team seasons from 2008-09 to 2025-26. This tests how good we think players will be, which is most of the price.' },
      limit: 'It isn’t what he will sign for, and it forecasts no missed games for anyone.'
    },
    'nba.dealedge': {
      keys: ['nba.dealedge'], name: 'Best and worst contracts', kind: 'back', test: 'A ranking of our worth numbers, not a test of its own',
      ask: 'Which contracts are the real steals?',
      tldr: 'The ones at the top: they give a team the most, next to contracts that pay about the same.',
      why: 'Somebody on the minimum can’t waste much money, and a superstar can’t be cheap. So comparing dollars alone puts most stars near the bottom. This compares each contract with the ones that pay about the same: is this team getting more for its money than teams usually do?',
      read: 'Worth $58M, usually $45M means he gives his team $13M a season more than that much pay usually gets.',
      proof: { text: 'The order is only as good as the worth numbers in it. Those were tested on 1,101 past contracts: see the light bulb at the top of this tab.' },
      limit: 'A high rank doesn’t always mean he is worth his pay. It can mean others at that price give even less.'
    },
    'nba.per1m': {
      keys: ['nba.per1m'], name: 'What the money buys', kind: 'back', test: 'A count divided by a salary, so there is nothing to test',
      ask: 'What is his team getting for its money?',
      tldr: 'A good return, if each point or stop costs less than it usually does from men paid like him.',
      why: 'Twenty points a game means one thing from a rookie and another from the highest-paid man in the league. This puts a price on what he does: what each point, rebound or stop costs his team, next to what players paid like him usually cost.',
      read: 'A point for $28K, usually $36K, means his points come cheaper than those of most players paid like him.',
      proof: { text: 'Both halves are facts: what he did, and what he was paid for it.' },
      limit: 'It rewards playing a lot, so a quiet number can just mean he was hurt.'
    },
    'nba.settle': {
      keys: ['nba.settle'], name: 'Settle points', kind: 'ahead',
      ask: 'Is this hot start real?',
      tldr: 'Probably not all of it. Until he has played enough, believe the diamond and not the bar.',
      why: 'A player who hits half his threes for two weeks is almost never a 50% shooter. We measured how many shots, possessions or games each stat needs before it tells you more about the player than about luck. Until then you see a diamond on the bar: our best guess at where he ends up.',
      read: 'Trust the diamond over the bar while there is one. Stripes mean there is too little to go on yet.',
      proof: { title: 'How much of a three-point percentage to believe', unit: '%', rows: [['After 25 threes', '16', 1], ['After 50', '27', 1], ['After 133', '50', 1], ['After 300', '69', 1]],
        note: 'Measured on 16 seasons of our data. The rest of the guess comes from last season, or from his position when there is no last season.' },
      limit: 'It is the likely answer, not a promise. Some players really do get better.'
    },
    /* ---------- NFL Savant ---------- */
    'nfl.adjqb': {
      keys: ['nfl.epadbx'], name: 'Adjusted EPA, quarterbacks', kind: 'ahead',
      ask: 'How good is he without all the help?',
      tldr: 'Above zero, he adds points even after his teammates and his schedule are taken out.',
      why: 'Great receivers, a great line and a soft schedule make any quarterback look better. Adjusted EPA goes play by play and takes out the defense, the receivers, the blocking, the down and distance, the play call and the weather. What is left is much closer to him.',
      read: 'It is in points per dropback. A starting quarterback drops back about 35 times a game, so +0.10 is about 3.5 points a game.',
      proof: { title: 'Telling you how a quarterback will do on a new team', rows: [['Adjusted EPA', '.31', 1], ['Plain EPA', '.23']],
        note: 'Higher is better; 1 would be a perfect match with his next season. 78 quarterbacks who changed teams.' },
      limit: 'Across all quarterbacks, plain EPA forecasts next season just as well (.35 each), because most of them keep the same help.'
    },
    'nfl.adjrb': {
      keys: ['nfl.epacarx'], name: 'Adjusted EPA, running backs', kind: 'back',
      ask: 'Is it the back, or is it the blocking?',
      tldr: 'Above zero, it’s the back: he does more than an average one would in the same spots.',
      why: 'Put an average back behind a great line and he looks like a star. This takes out the defenses he faced, his line, everyone else who blocks for him and how many men were waiting near the line, and keeps the part that is his.',
      read: 'It is in points per carry, and zero is an average back in the same spots.',
      proof: { text: 'We made up seasons where we already knew how good every back was, and had the number find them. It landed 9% closer to the truth than plain EPA.' },
      limit: 'It doesn’t forecast next season. A back’s own share of his EPA is small, and one season of it is mostly luck.'
    },
    'nfl.adjrec': {
      keys: ['nfl.epasnx'], name: 'Adjusted EPA, receivers', kind: 'back',
      ask: 'How much does he really give the offense?',
      tldr: 'About this many points per pass play, with some of his quarterback still in it.',
      why: 'Yards don’t tell you if a catch was on third and 12 or in garbage time. This counts what each throw to him did for his team’s chances of scoring, takes out the defense and the situation, and spreads it over every pass play he ran, not just the ones that came his way.',
      read: 'It is in points per pass play. Getting open and being thrown to counts, because a receiver nobody targets adds nothing.',
      proof: { text: 'One season matches the next at .33 for wide receivers and .38 for tight ends, where 1 would be a perfect match. Part of it is the player and a good part is luck.' },
      limit: 'His quarterback is still in it. When we took him out, the number got worse, so a great passer helps him here.'
    },
    'nfl.adjdef': {
      keys: ['nfl.covepa', 'nfl.rushepa', 'nfl.rsepa'], name: 'Points a defender saves', kind: 'back',
      ask: 'How many points does he take off the board?',
      tldr: 'About this many per play. In coverage, below zero is the good side.',
      why: 'Sacks and interceptions are rare and tackles can mean anything. This turns what a defender does, the hurries, the hits, the throws at him, the runs he stops, into points the offense didn’t get, for every play he was out there.',
      read: 'For pass rush and run stops, higher is better. For coverage, lower is better, and below zero means throwing at him cost the offense.',
      proof: { title: 'How well one season matches the next', rows: [['Pass rush', '.43', 1], ['Run stops', '.33', 1], ['Coverage', '.11', 1]],
        note: 'Higher is better; 1 would be a perfect match. Each bar is the lowest position in its group, 2013 to 2025. Coverage bounces around for everyone, so read it over more than one season.' },
      limit: 'For next season, plain pressure rate is the steadier guide (.53 or better). Use this for how much the pressure was worth.'
    },
    'nfl.adjkick': {
      keys: ['nfl.fgpax', 'nfl.fgoe', 'nfl.pepax'], name: 'Kicking over expected', kind: 'back',
      ask: 'Is he good, or were the kicks easy?',
      tldr: 'Above zero, he has been good: he beat what an average leg does on the same kicks.',
      why: 'A kicker who only tries from 30 yards indoors can go a season without a miss. This compares every kick with what an average leg does from the same spot, so the long ones into the wind count for what they are.',
      read: 'Above zero, he is giving his team more than an average kicker or punter would.',
      proof: { title: 'How well one season matches the next', rows: [['Punters', '.13', 1], ['Kickers', '.10', 1]],
        note: 'Higher is better; 1 would be a perfect match. These are low, and that is the lesson: last year’s perfect kicker is not a safe bet.' },
      limit: 'It tells you who has kicked well, not who will.'
    },
    'nfl.adjsched': {
      keys: ['nfl.epadbadj', 'nfl.epacaradj'], name: 'Opponent-adjusted EPA', kind: 'back',
      ask: 'Did he do it against anybody good?',
      tldr: 'If this is higher than his plain EPA, yes: his schedule was harder than most.',
      why: 'Football seasons are short, so one player can see five bad defenses while another sees five great ones. This moves his number up or down for who he faced.',
      read: 'If it is higher than his plain EPA, his schedule was harder than most.',
      proof: { text: 'It is the simplest fix we make, and the fairest one early in a season, when schedules are most lopsided.' },
      limit: 'It only fixes the schedule. Adjusted EPA also takes out his teammates, the situation and the weather.'
    },
    'nfl.value': {
      keys: ['nfl.sav', 'nfl.allsavant'], name: 'NFL Savant value', kind: 'back',
      ask: 'Who has really had the best season?',
      tldr: 'Whoever is highest here. He has added the most points over a replacement at his position.',
      why: 'All-Pro votes lean on names and highlights. Savant value adds up what a man has done at his own job, in points, and holds him to the men who play the same position. A guard gets the same fair look as a quarterback.',
      read: 'It is the points he has been worth this season above a replacement at his position. More plays and better plays both push it up.',
      proof: { title: 'Our picks who made the AP All-Pro first or second team', unit: '%', rows: [['Savant value', '54', 1], ['Our old method', '38']],
        note: '2018 to 2024. The voters’ picks were never used to build it, so agreeing with them is a check, not the goal.' },
      limit: 'It is about this season only. Players who miss games fall behind, even great ones.'
    },
    'nfl.faced': {
      keys: ['nfl.sosp', 'nfl.sosr', 'nfl.sospr', 'nfl.soso'], name: 'Who he has faced', kind: 'context',
      ask: 'Has he had it easy?',
      tldr: 'For a man on offense, a high number means yes. For a defender, a low one does.',
      why: 'Football seasons are short, so schedules are never even. This is how good the teams he has played were in all their other games. Check it before you believe a hot start or give up on a cold one.',
      read: 'For a man on offense, lower means tougher defenses. For a defender, higher means tougher offenses.',
      proof: { text: 'It says nothing about how he played, and it isn’t meant to. For the version that has already fixed his number for it, use Adjusted EPA.' },
      limit: 'It counts whole teams. If the other side’s best man was out that day, it doesn’t know.'
    },
    'nfl.line': {
      keys: ['nfl.linescore'], name: 'His line’s grade', kind: 'back',
      ask: 'How good is the line he plays on?',
      tldr: 'Above 50 is better than an average line, and the closer to 100 the better.',
      why: 'Linemen don’t have points or yards, so most sites say nothing about them. This grades the five of them together: how often the quarterback goes down, how often he gets hit, and how often the runs work.',
      read: '50 is an average line, and 100 is the best in the league at all three.',
      proof: { text: 'It is an average of three things that happened. We haven’t tested it as a forecast, so we don’t call it one.' },
      limit: 'It is the grade for the line, not for him, and a quarterback who holds the ball drags it down.'
    },
    'nfl.settle': {
      keys: ['nfl.settle'], name: 'Settle points', kind: 'ahead',
      ask: 'Is this hot start real?',
      tldr: 'Probably not all of it. Until he has played enough, believe the mark and not the bar.',
      why: 'Three big games can make anyone look like a star. We measured how much of each stat a player needs before it tells you more about him than about luck. Until then a mark on the bar shows where he is likely to end up.',
      read: 'Trust the mark over the bar while there is one. Stripes mean there is too little to go on yet.',
      proof: { text: 'Some numbers tell the truth fast and some don’t. A receiver’s share of the targets settles in two games. What he does with each target, in EPA, takes about 300, and nobody has seen more than 203 in a season since 2013.' },
      limit: 'It is the likely answer, not a promise. Some players really do get better.'
    },
    /* ---------- CBB Savant ---------- */
    'cbb.rating': {
      keys: ['cbb.prtg', 'cbb.prtg_o', 'cbb.prtg_d'], name: 'Player rating', kind: 'ahead',
      ask: 'Who actually makes his team better?',
      tldr: 'The man with the higher rating. It picks next season’s better team more often than scoring does.',
      why: 'Twenty points a game on a bad team and twelve on a great one are hard to compare. The rating puts every player in Division I on one scale: how many points he adds per 100 possessions, whoever he plays with and against.',
      read: '+8 means his team is 8 points per 100 possessions better with him than with an average Division I player in his place.',
      proof: { title: 'Picking the better of two teams, a season ahead', unit: '%', rows: [['Player ratings', '84.7', 1], ['Last season’s team', '80.9'], ['Points per game', '79.5']],
        note: 'We added up last season’s numbers for the men on each roster and asked which team would be better. 3,190 teams, 2017-18 to 2025-26. A coin flip gets 50%.' },
      limit: 'It uses this season only, so it is marked unsettled until he has played 10 games.',
      more: ['#ratings/why', 'See every team and test it yourself']
    },
    'cbb.value': {
      keys: ['cbb.value'], name: 'Savant value', kind: 'back',
      ask: 'Who is having the best season?',
      tldr: 'Whoever is highest here. He has added the most points over an average Division I player.',
      why: 'All-American teams are voted on. This isn’t. Savant value takes how good a man has been, adjusted for who he played, and multiplies it by how much he has played. No votes, and his high school ranking doesn’t count.',
      read: '100 means he has added 100 more points this season than an average Division I player would have in the same playing time.',
      proof: { title: 'Real All-Americans in the top 15 by each number', rows: [['Savant value', '133', 1], ['Total points', '70']],
        note: 'Out of the 226 men the Associated Press named over 15 seasons, 2009-10 to 2025-26. We used the voters to check our list, not to make it.' },
      limit: 'A star who misses games slides down. It also gives some credit for being on a good team. For who is best right now, whatever he has played, use the player rating.',
      test: 'Checked against the All-America teams'
    },
    'cbb.value_pos': {
      keys: ['cbb.value_pos'], name: 'Savant value at his position', kind: 'back',
      ask: 'Who is the best at each position?',
      tldr: 'The man at the top of each list. He has added the most points over an average man there.',
      why: 'A great center and a great guard help in different ways, and the average center rates higher than the average wing. This counts each man from the average player at his own position, so a wing is measured against wings. The best at each position make our All-Savant teams. Nobody votes.',
      read: '80 means he has added 80 more points this season than an average man at his position would have in the same playing time.',
      proof: { title: 'Real All-Americans on three teams of five', rows: [['Savant value at his position', '128', 1], ['Total points', '79']],
        note: 'Out of the 226 men the Associated Press named over 15 seasons, 2009-10 to 2025-26. We used the voters to check our teams, not to pick them.' },
      limit: 'It depends on which position we have him at, and some men play two. A star who misses games slides down.',
      test: 'Checked against the All-America teams'
    },
    'cbb.rapm': {
      keys: ['cbb.rapm', 'cbb.rapm_o', 'cbb.rapm_d'], name: 'RAPM', kind: 'back',
      ask: 'Is it him, or is it his teammates?',
      tldr: 'Above zero points to him, but one college season is only a hint.',
      why: 'A walk-on can have a great plus-minus on a great team. RAPM looks at everybody else on the floor, on both sides, and works out how much of the score was him.',
      read: '+5 means his team does about 5 points better per 100 possessions because he is out there.',
      proof: { text: 'On stretches of play it had never seen, it guessed the score better than plain on/off or the box score alone. The gap is small.' },
      limit: 'One college season is not much to go on. Treat it as a hint, and start with the player rating.'
    },
    'cbb.box': {
      keys: ['cbb.bi'], name: 'Box impact', kind: 'back',
      ask: 'What does his box score say he is worth?',
      tldr: 'About this many points per 100 possessions, where zero is an average player.',
      why: 'Points, rebounds, assists, steals and turnovers don’t all count the same. This turns the whole box score into one number: points added per 100 possessions.',
      read: 'Zero is an average player. Higher is better.',
      proof: { text: 'It matches from one season to the next at .48, where 1 would be a perfect match. It reads offense far better than defense, because box scores do too.' },
      limit: 'It can’t see good defense that doesn’t end in a steal, a block or a rebound.'
    },
    'cbb.onoff': {
      keys: ['cbb.onoff_luck'], name: 'Luck-adjusted on/off', kind: 'back',
      ask: 'Is his team really better with him, or did the other team just go cold?',
      tldr: 'It can’t tell you yet: one college season of this is mostly luck. Trust his player rating first.',
      why: 'On/off compares the score with him on the floor and with him on the bench. Opponents sometimes just miss their threes, and he gets the credit. This version evens that out.',
      read: '+10 means his team has been 10 points per 100 possessions better with him on the floor than without him.',
      proof: { text: 'It is the easiest impact number to picture, and the one that jumps around most. That is why the player rating and RAPM sit next to it.' },
      limit: 'It can’t tell him apart from the four men he shares the floor with.'
    },
    'cbb.shots': {
      keys: ['cbb.xefg', 'cbb.shotmk'], name: 'Shot quality and shot-making', kind: 'context',
      ask: 'Is he a great shooter, or does he just take easy ones?',
      tldr: 'Look at shot-making. Above average, it’s him and not just easy looks.',
      why: 'Shot quality is how an average player would do on the shots he takes. Shot-making is how much better he does than that. Together they split a shooting percentage into the looks and the touch.',
      read: 'High shot quality means good looks. High shot-making means he makes the hard ones too.',
      proof: { text: 'We graded it on 2025-26. Whatever chance it gave a group of shots, they went in within about 1 point of that.' },
      limit: 'It knows where he shot from, not how close the defender was.'
    },
    'cbb.faced': {
      keys: ['cbb.sos', 'cbb.def_faced'], name: 'Who he has faced', kind: 'context',
      ask: 'Has he played anybody yet?',
      tldr: 'The longer the bar, the tougher the teams he has played.',
      why: 'One team opens with five easy home games and another flies to a tournament full of ranked teams. This is how good his opponents have been, by our own team ratings, so you know what his numbers are worth.',
      read: 'A longer bar means a tougher schedule.',
      proof: { text: 'It says nothing about how he played, and it isn’t meant to. The other bars on his card are already adjusted for it. This one shows how much there was to adjust.' },
      limit: 'It counts whole teams, not the man who guarded him.'
    },
    'cbb.settle': {
      keys: ['cbb.settle'], name: 'Settle points', kind: 'ahead',
      ask: 'Is this hot start real?',
      tldr: 'Probably not all of it. Until he has played enough, believe the mark and not the bar.',
      why: 'A college season is short, so one good week can carry a stat line for a month. We measured how much of each stat a player needs before it tells you more about him than about luck. Until then a mark on the bar shows where he is likely to end up.',
      read: 'Trust the mark over the bar while there is one.',
      proof: { title: 'How much of a three-point percentage to believe', unit: '%', rows: [['After 50 threes', '12', 1], ['After 100', '22', 1], ['After 200', '36', 1], ['After 355', '50', 1]],
        note: 'How often he shoots threes is the opposite: that settles in about 6 shots. So early on, believe the shot selection and doubt the percentage.' },
      limit: 'It is the likely answer, not a promise. Some players really do get better.'
    },
    'cbb.predictions': {
      keys: ['cbb.predictions'], name: 'Predictions', kind: 'ahead',
      ask: 'Who wins tonight, and by how much?',
      tldr: 'The team we give the better chance, by about the margin shown. Upsets still happen.',
      why: 'Every coming Division I game gets a score and a win chance, locked before tip and graded in public. It knows who is on each roster, who has been playing, home court, travel, and how much of a hot run was just threes going in.',
      read: 'A 75% favorite should lose one game in four. When it says 75, that is about what happens.',
      proof: { title: 'Typical miss on the final margin, 2025-26', unit: ' pts', low: 1, rows: [['Our predictions', '11.19', 1], ['The betting line', '11.17']],
        note: 'Lower is better. 4,766 games with a line. Over the last three finished seasons it picked the winner 73% of the time. Those seasons are a replay by a model built later. Games from late December 2026 on are locked before tip.' },
      limit: 'It doesn’t beat the betting line, and this season it started further behind. Don’t bet on it.',
      more: ['#predictions/accuracy', 'See the full record']
    },
    /* what comes next: March odds, best games, NBA chances and a player's What's next tab (research/cbb-next) */
    'cbb.march': {
      keys: ['cbb.march'], name: 'March odds', kind: 'ahead',
      ask: 'Is my team going to make it?',
      tldr: 'The percentage is our answer: how often they get in when we play the season out.',
      why: 'A record in December hides who you played and who is left. We play the rest of the season out thousands of times, league tournaments and Selection Sunday included, and count how often each team gets in.',
      read: '60% means they got in 6 times out of 10. It isn’t a promise: a 60% team misses out plenty.',
      proof: { title: 'At-large teams picked right, of 507 in 14 tournaments', unit: '', rows: [['Wins above bubble', '459', 1], ['Our team rating', '431'], ['Plain wins', '326']],
        note: 'Wins above bubble asks how many more games they won than a bubble team would have, against the same schedule. The odds were tested from December 29 of eight past seasons. A formula built from rating, results so far and league missed by 6% more, the AP poll by 28% more.' },
      limit: 'It doesn’t read injury news. For league tournaments and the Sweet 16 it does about as well as a formula that knows only the ratings, and December seeds miss by about two lines.'
    },
    'cbb.game': {
      keys: ['cbb.game'], name: 'Game score', kind: 'back',
      ask: 'Was that really the best game anyone has had?',
      tldr: 'The higher the number, the better the night, with the opponent and the building counted in.',
      why: 'Forty points on 35 shots against a bad team isn’t the same as thirty on 15 against a great one. This puts everything in his box score into one number, then adjusts for the opponent and the building.',
      read: '+15 means he was 15 points better than an average Division I player would have been that night.',
      proof: { title: 'How closely a team’s men add up to how well it played', unit: '', rows: [['Our game score', '.822', 1], ['The usual game score', '.788']],
        note: '1 would be a perfect match. 60,824 team games.' },
      limit: 'It can’t see good defense that leaves nothing in the box score, and one night says little about the next. About 1 game in 100 can’t be scored.'
    },
    'cbb.nba': {
      keys: ['cbb.nba'], name: 'NBA chance', kind: 'ahead',
      ask: 'Is he a pro?',
      tldr: 'The two percentages are our answer: his chance to play in the NBA, and his chance to stick.',
      big: ['71%', 'of the 100 players it liked most each year went on to play in the NBA. When it gave a player 75% or better, it said 88% on average, and 87% of them made it.'],
      why: 'Scorers get the headlines, but most top college scorers never play a minute in the NBA. This looks at every college player since 2009-10 and asks which of them made it, and what they looked like when they were here.',
      read: 'Two numbers: the chance he ever gets in an NBA game, and the chance he sticks for 1,000 minutes.',
      proof: { title: 'Of each season’s top 100, how many played in the NBA', unit: '', rows: [['This', '71', 1], ['Our player rating', '58'], ['Recruiting rank', '44'], ['Points a game', '31']],
        note: 'Seven seasons, 2018 to 2024, each rated with only what was known that spring. Around Christmas it is 66.' },
      limit: 'It has no wingspan, injuries or scouting. Teams draft on all three. We know the birthday of only about one player in five.'
    },
    'cbb.nextseason': {
      keys: ['cbb.nextseason'], name: 'Next season', kind: 'ahead',
      ask: 'How good will he be a year from now?',
      tldr: 'Most likely about where the dot is. The band shows how far off that could be.',
      why: 'Freshmen usually jump, seniors barely move, and a hot start usually cools. This puts his age, his class, his past seasons and this one together. The roster builder uses the same number.',
      read: 'The dot is our best guess and the band is where he most likely lands. Wide bands are honest: college players change a lot.',
      proof: { title: 'Typical miss on next season’s rating, looking ahead from December', unit: '', low: 1, rows: [['Our forecast', '1.83', 1], ['This season so far, pulled toward average', '1.95'], ['This season so far, as it is', '1.99']],
        note: 'Lower is better. 17,622 players who came back, whether or not they then played much. From a full season the miss is 1.67.' },
      limit: 'It can’t pick breakout players better than simply taking the best ones who haven’t broken out yet.'
    },
    'cbb.translate': {
      keys: ['cbb.translate'], name: 'In another league', kind: 'ahead',
      ask: 'He scores 18 in a small league. What is that worth in the SEC?',
      tldr: 'Usually a good deal less. Pick a league to see his likely numbers there.',
      why: 'Every spring coaches pay for numbers put up against weaker teams. Of 294 men who scored 15 or more and then moved up into a top league, 14% did it again.',
      read: 'Pick a league. You get his likely line there and the range around it.',
      proof: { title: 'Typical miss on points a game after a move', unit: '', low: 1, rows: [['Ours', '3.3', 1], ['The same, pulled toward average', '4.0'], ['The same as now', '4.4']],
        note: 'Lower is better. Looking ahead from December, 4,680 men who changed schools in eight summers, each summer forecast from earlier ones.' },
      limit: 'It is the average for men who did move there. It adds almost nothing on three-point percentage, and it can’t know his role or his new coach’s plans.'
    },
    'cbb.form': {
      keys: ['cbb.form'], name: 'Last five games', kind: 'ahead',
      ask: 'Is he heating up, or just hot?',
      tldr: 'If it’s the shooting, just hot. If it’s more minutes, some of it should last.',
      why: 'Everyone notices a hot streak. Few ask what is behind it. More minutes usually last, because that is a coach’s decision. Hot shooting doesn’t.',
      read: '“Up 2” means expect about two more a game than before the streak, not the whole jump.',
      proof: { title: 'Three-point % in the next five games', unit: '%', rows: [['The hottest shooters', '34.1', 1], ['The coldest shooters', '34.4', 1]],
        note: 'The hottest tenth had just made 49.2% and the coldest 21.2%. After that they shot the same.' },
      limit: 'It doesn’t know why his minutes went up. If a teammate is hurt, they go back when he does.'
    },
    'cbb.madeof': {
      keys: ['cbb.madeof'], name: 'Where a team’s rating comes from', kind: 'context',
      ask: 'What happens if they lose their best player?',
      tldr: 'The longer his bar, the more it hurts, though whoever replaces him wins a little of it back.',
      why: 'A team rating is one number for a dozen men. This splits it up: how good each man is, times how much he plays. A team with half its rating in one man is one ankle from trouble.',
      read: 'A bar of +8 means he accounts for 8 of the points per 100 possessions his team is better than average.',
      proof: { note: 'Added up, the men usually land within 2 points of our team rating. When they miss by more, the last row shows how much. The biggest single part we have: 13.8, Zach Edey in 2023-24. Cameron Boozer’s 13.7 in 2025-26 is next.' },
      limit: 'It is a split, not a forecast. If he goes out, someone else plays, so the team loses less than his whole bar.'
    },
    'cbb.homecourt': {
      keys: ['cbb.homecourt'], name: 'Home court', kind: 'context',
      ask: 'Is it really that hard to win there?',
      tldr: 'At most schools, no harder than anywhere else. Only a few are clearly tougher than average.',
      why: 'Every arena claims to be the toughest. We compared each school’s home games with what its rating said should happen, over every season we have.',
      read: '4 points means they play about 4 points better at home than on a neutral floor.',
      proof: { note: 'The average is 3.1 points, and most schools sit close to it. Real differences between schools are about 1.1 either way, so the range matters as much as the number.' },
      limit: 'Even with every season counted, most schools can’t be told apart. Only a few are clearly tougher than average. A team that travels badly also looks tougher at home.'
    },
    'cbb.wins': {
      keys: ['cbb.wins'], name: 'Wins they need', kind: 'ahead',
      ask: 'How many wins gets us in?',
      tldr: 'The “safe” number should do it. The “coin flip” number is about an even chance.',
      why: 'Twenty wins means one thing in the Big Ten and another in a small league. We play the rest of your team’s own schedule out thousands of times and look at which win totals got it in.',
      read: '“Coin flip” is the first total that got them in at least half the time. “Safe” is the first that did 9 times in 10.',
      proof: { title: 'Teams that finished exactly on the number and got in', rows: [['On our “safe” number', '100%', 1], ['On our “coin flip” number', '63%']],
        note: 'Asked on December 29 of eight past seasons, with only what was known that day: 58 teams and 89 teams. We had said 95% for the 58, so some year one will miss. Going by league and record alone missed by 44% more.' },
      limit: 'It counts wins over Division I teams before the league tournament. It moves as their schedule and rating do.'
    },
    'cbb.stakes': {
      keys: ['cbb.stakes'], name: 'Big games', kind: 'ahead',
      ask: 'Does tonight actually matter?',
      tldr: 'The bigger the gap between winning and losing, the more it matters.',
      why: 'Some big names are playing for nothing and some quiet games decide a season. This shows each team’s chance of making the tournament if it wins, and if it loses.',
      read: 'Win 80%, lose 61% means tonight is worth 19 points of their odds.',
      proof: { note: 'We checked 50,120 past team games. Results moved who got in 1.10 times as much as we said they would, where 1 is exact.' },
      limit: 'It doesn’t read injury news, and for a team on the bubble nearly every game is worth about the same.'
    },
    'cbb.winchance': {
      keys: ['cbb.winchance'], name: 'Win chance', kind: 'ahead',
      ask: 'Is this game over?',
      tldr: 'Only when one team’s chance is almost all of it. The number shows how close it is to that.',
      big: ['83%', 'of the teams we gave an 85% chance went on to win. Of the teams we gave 15%, 16% did.'],
      why: 'A ten-point lead means one thing at the half and another with a minute left, and it means less against a team that was supposed to win. This turns the score, the clock, who has the ball and who’s better into one number.',
      read: '92% means teams in that spot win about 92 times out of 100.',
      proof: { title: 'Average error on 2,180 games it had never seen (lower is better)', rows: [['Our win chance', '.325', 1], ['Score and clock alone', '.410']],
        note: 'Teams it gave 15% won 16% of the time. Teams it gave 85% won 83%. The last two minutes are played out one possession at a time.' },
      limit: 'It can’t see fouls to give, timeouts left or who is hurt, and it is only as good as our prediction before the game.'
    },
    'cbb.freshmen': {
      keys: ['cbb.freshmen'], name: 'Freshmen, re-ranked', kind: 'ahead',
      ask: 'Which freshmen did everyone miss?',
      tldr: 'The ones ranked far higher here than they were as recruits.',
      why: 'Recruiting rankings are made before anyone plays a college game. By Christmas there is something better to go on: what they have done. This lines up the two.',
      read: '4th, and 172nd as a recruit, means only three freshmen have done more this season and 171 were ranked ahead of him in high school.',
      proof: { title: 'How well each one matched the final order (1 is perfect)', rows: [['Our ranking at Christmas', '.85', 1], ['The recruiting ranking', '.44']],
        note: 'Top-100 recruits, the last nine finished seasons.' },
      limit: 'It counts playing time, so a good freshman stuck on a great bench sits low. For next season, the recruiting rank still tells you a little.'
    },
    'cbb.improved': {
      keys: ['cbb.improved'], name: 'Most improved', kind: 'back',
      ask: 'Did he get better, or just get more shots?',
      tldr: 'The men on this list got better at each possession, not just busier.',
      big: ['8 of 25', 'names on a Christmas list are usually still on it at the end, so the order moves. As a group they are real: a year later, 63% of the gain was still there.'],
      why: 'Scoring jumps when a bench player starts. This asks something harder: per possession, how much better is he than players like him usually are a year later?',
      read: '+5 means we think he will finish 5 points per 100 possessions better than we would have expected. The lucky part of a hot start is already taken off.',
      proof: { note: 'It is real: the season after, the 25 most improved still had 63% of the gain. It is also early: only 8 of the 25 on a Christmas list are usually still on it at the end.' },
      limit: 'A rising team lifts everybody on it a little. Read it as a group of risers, not an exact order.'
    },
    'cbb.portal': {
      keys: ['cbb.portal'], name: 'The portal class', kind: 'back',
      ask: 'Did we win the portal?',
      tldr: 'The higher your number, the more your transfers have given you so far.',
      why: 'Portal rankings come out before anyone has played. This adds up what the transfers have done since they arrived, and sets it beside what they did before and what we expected of them.',
      read: '+10 means the transfers account for 10 of the points per 100 possessions their team is better than average.',
      proof: { note: 'Tested on 7,494 moves. Our guess for each man missed by .92 points, against 1.04 for assuming he does the same as at his old school.' },
      limit: 'It says what happened, not who is good at this. Schools that beat expectation one year are no likelier to do it the next.'
    },
    'cbb.real3': {
      keys: ['cbb.real3'], name: 'Real three-point percentage', kind: 'ahead',
      ask: 'He’s shooting 57% from three. Is he really that good?',
      tldr: 'Almost certainly not. Expect him to make about this share from here.',
      big: ['1.8 points', 'is how far off we usually are on a shooter’s true percentage at Christmas. His own percentage is off by 7.4.'],
      why: 'A few dozen threes are mostly luck. This number uses his earlier seasons, his free throws and his role as well as this season.',
      read: '38% means: from today on, expect him to make about 38 of every 100.',
      proof: { title: 'Typical miss on the rest of his season, in points', rows: [['Real three-point percentage', '1.8', 1], ['His percentage so far', '7.4']], less: 1, note: 'Nine seasons, as of December 23. Men at 45% or better on 30 or more tries had been shooting 48.5%. The rest of the way they shot 36.5%.' },
      limit: 'It doesn’t know who was guarding him, or that he changed his shot over the summer.'
    },
    'cbb.slow': {
      keys: ['cbb.slow'], name: 'Who a defense slows down', kind: 'ahead',
      ask: 'Is he about to face a team that shuts down big men?',
      tldr: 'The further below zero, the more that defense takes away from men at his position.',
      big: ['10% less', 'is what centers went on to score against the defenses we expected to be hardest on them. We had said 12% less.'],
      why: 'Some defenses really do take shots away from one position. This compares every player with his own usual, so a team that only faced weak scorers gets no credit for it.',
      read: '−13% for centers means: expect a center to score about 13% less than he usually does.',
      proof: { title: 'How well each one repeats after February 1 (1 is perfect, 0 is luck)', rows: [['Shots, by position: guards', '.39', 1], ['Shots, by position: centers', '.23'], ['Points, by position: centers', '.12'], ['Making centers miss', '.03']], note: 'Fifteen seasons. The estimates were then scored on five seasons they had not seen.' },
      limit: 'Most of it is just being a good defense against everyone. One night is still mostly the player and luck, and we don’t have who guarded him.'
    },
    'cbb.beat': {
      keys: ['cbb.beat'], name: 'Who beats a team', kind: 'back',
      ask: 'Does anybody have this team’s number?',
      tldr: 'Hardly ever. A huge night against a team says next to nothing about the next one.',
      big: ['+0.3', 'is all that was left the next time the teams met, for men who had beaten their usual by 8 or more. That is about what they did against anybody.'],
      why: 'It shows who has hurt them this season, each man next to his own usual, so a star having a normal night doesn’t count and a bench player’s best night does.',
      read: '0.5 → 10.7 means: he is usually 0.5 points better than an average D1 player, and that night he was 10.7 better.',
      proof: { title: 'Men who had a big night against a team: how far above their usual?', unit: ' pts', rows: [['That night', '9.7'], ['The next time against that team', '0.3', 1], ['Another night, against somebody else', '0.2']], note: '4,355 men over 15 seasons, in game score.' },
      limit: 'It is what happened, not a forecast. Each position at the top has our forecast for the next game under it. We don’t have who guarded him.'
    },
    'cbb.roster': {
      keys: ['cbb.roster'], name: 'Next season’s roster', kind: 'ahead',
      ask: 'If this transfer comes here, how good are we?',
      tldr: 'Add him and watch the team rating. The change is our rough guess at what he is worth to you.',
      why: 'Every spring the whole roster is up for grabs. This adds up what each man should give next season, shares out the minutes, and turns it into a team rating. Change a name and see what moves.',
      read: '+15 means 15 points per 100 possessions better than an average D1 team.',
      proof: { title: 'Typical miss on next season’s team rating, looking ahead from December', rows: [['The roster builder', '4.8', 1], ['This season’s rating alone', '6.1']], less: 1, note: '3,573 teams over 10 seasons. The rating alone is pulled toward average first, which helps it.' },
      limit: 'Players change a lot over a summer, so the range is wide. One transfer’s effect is a rough guess, and one freshman’s failed our test, so recruits are left out.'
    },
    /* ---------- CFB Savant ---------- */
    'cfb.epa': {
      keys: ['cfb.qb_epa_db', 'cfb.qb_total_epa', 'cfb.qb_pd_epa', 'cfb.qb_sd_epa', 'cfb.qb_rush_epa', 'cfb.qb_rush_value', 'cfb.qb_twomin', 'cfb.qb_doubt', 'cfb.qb_mid8', 'cfb.qb_tot_epa', 'cfb.qb_press_epa', 'cfb.qb_clean_epa', 'cfb.qb_shot_epa', 'cfb.qb_uc_epa', 'cfb.qb_nh_epa',
        'cfb.rb_epa_rush', 'cfb.rb_rec_value', 'cfb.rb_shot_epa', 'cfb.rb_uc_epa', 'cfb.wr_epa_tdb', 'cfb.wr_epa_tgt', 'cfb.wr_epa_short', 'cfb.wr_epa_deep', 'cfb.te_epa_tdb', 'cfb.te_epa_tgt', 'cfb.te_epa_short', 'cfb.te_epa_deep'],
      name: 'EPA, points added', kind: 'back',
      ask: 'Did those yards actually help his team score?',
      tldr: 'Above zero, yes: his plays moved his team closer to scoring.',
      why: 'Five yards on third and 4 keeps a drive alive. Five yards on third and 15 gets you a punt. The box score calls them the same. EPA asks how many points his team could expect before the play and after it, and gives him the difference.',
      read: 'It is in points. Above zero, his plays moved his team closer to scoring.',
      proof: { title: 'How well one season matches the next, same school', rows: [['Receivers, per team dropback', '.41', 1], ['Quarterbacks, per dropback', '.37', 1], ['Running backs, per rush', '.26', 1]],
        note: 'Higher is better; 1 would be a perfect match. The model behind it had never seen 2025, and every group of plays there came out within 0.13 points of what it expected.' },
      limit: 'His line, his receivers and his play-caller are in there too. When a player transfers, much less of it comes with him.'
    },
    'cfb.tepa': {
      keys: ['cfb.off_epa', 'cfb.def_epa', 'cfb.off_epa_db', 'cfb.def_epa_db', 'cfb.off_epa_rush', 'cfb.def_epa_rush', 'cfb.off_twomin', 'cfb.def_twomin', 'cfb.off_mid8', 'cfb.def_mid8', 'cfb.shot_epa', 'cfb.uc_epa', 'cfb.def_run_l', 'cfb.def_run_m', 'cfb.def_run_r', 'cfb.def_qb', 'cfb.def_rb', 'cfb.def_wr', 'cfb.def_te', 'cfb.off_expl', 'cfb.def_expl'],
      name: 'EPA, team', kind: 'ahead',
      ask: 'Are they good, or have they just had good bounces?',
      tldr: 'Above zero on offense and below zero on defense, they are good, however the scores bounced.',
      why: 'Final scores swing on a tipped ball or a long punt return. EPA grades every play by how much it helped a team score, so a team that wins ugly and a team that loses close get judged on the whole game.',
      read: 'It is in points per play. High is good for an offense and low is good for a defense.',
      proof: { title: 'What a team’s first eight weeks say about its later games', rows: [['EPA, adjusted for opponents', '.54', 1], ['EPA, not adjusted', '.48', 1]],
        note: 'Higher is better; 1 would be a perfect match with later margins. 4,211 later games. That test used all of a team’s plays. The smaller splits, like two-minute or runs to one side, bounce around much more.' },
      limit: 'It needs about five games before an offense’s number is more team than luck, and a little longer for a defense.'
    },
    'cfb.cpoe': {
      keys: ['cfb.qb_cpoe'], name: 'Completion % over expected', kind: 'back',
      ask: 'Is he accurate, or does he just throw it short?',
      tldr: 'Above zero, he’s accurate: he completes more than an average passer would on the same throws.',
      why: 'A quarterback can complete 70% by dumping it off all day. This works out how often an average college passer would complete each throw he tries, from how far, which side and what down, and keeps the difference.',
      read: '+3 means he completes 3 more passes in every 100 than an average passer would on the same throws.',
      proof: { text: 'We checked the model on games it had not seen. Whatever chance it gave a group of throws, they were caught within 2 points of that.' },
      limit: 'It can’t see drops or how open the receiver was. The throws have only been charted since late in 2025, so there isn’t much history yet.'
    },
    'cfb.yacoe': {
      keys: ['cfb.wr_yacoe', 'cfb.te_yacoe'], name: 'YAC over expected', kind: 'back',
      ask: 'Is he hard to bring down, or was he just wide open?',
      tldr: 'Above zero, he has gained more after the catch than an average receiver would have.',
      why: 'A screen pass comes with free yards and a sideline fade comes with none. This works out how far an average receiver would run after each catch and keeps what he did beyond that.',
      read: 'It is in yards per catch. Above zero, he makes more out of the ball than most.',
      proof: { title: 'Typical miss when guessing the yards after a catch', unit: ' yds', low: 1, rows: [['Our model', '7.14', 1], ['Guessing the average', '7.27']],
        note: 'Lower is better, and this is a small edge. Most of what happens after a catch is hard to see coming.' },
      limit: 'It takes a lot of catches to mean much. Read it as what he did, not what he will do.'
    },
    'cfb.tdoe': {
      keys: ['cfb.qb_tdoe', 'cfb.rb_tdoe', 'cfb.wr_tdoe', 'cfb.te_tdoe'], name: 'Touchdowns over expected', kind: 'back',
      ask: 'Is he a scorer, or does he get the easy ones?',
      tldr: 'Above zero, he scored more than an average player with the same chances. It is often a hot year.',
      why: 'A back who gets every carry from the 1 will pile up touchdowns. This counts how many an average player would have scored from the same spots, and shows you the difference.',
      read: '+4 means four more touchdowns than an average player with the same chances.',
      proof: { text: 'Fitted on 2014 to 2024. After we allowed for a small league-wide change in 2025, every group of plays scored within 1 in 100 of what it said.' },
      limit: 'Touchdowns are streaky. A big number is more often a hot season than a new skill.'
    },
    'cfb.wpa': {
      keys: ['cfb.qb_wpa', 'cfb.rb_wpa', 'cfb.wr_wpa', 'cfb.te_wpa'], name: 'Win probability added', kind: 'back',
      ask: 'Who showed up when it mattered?',
      tldr: 'Whoever is highest here: his plays moved his team’s chance of winning the most.',
      why: 'A touchdown up 40 changes nothing. A third-down catch in a tie game changes everything. This adds up how much each of his plays moved his team’s chance of winning.',
      read: 'It is in wins. +1 means his plays added up to one whole win.',
      proof: { text: 'The win chances behind it hold up: on 2025, a season it had not seen, every group came true within 3 points of what it said.' },
      limit: 'It depends on being in close games, which he doesn’t control. For how good he is, use EPA.'
    },
    'cfb.disrupt': {
      keys: ['cfb.dl_disrupt_epa', 'cfb.lb_disrupt_epa', 'cfb.db_disrupt_epa', 'cfb.dl_sack_epa', 'cfb.lb_sack_epa', 'cfb.dl_int_epa', 'cfb.lb_int_epa', 'cfb.db_int_epa', 'cfb.dl_cov_epa', 'cfb.lb_cov_epa', 'cfb.db_cov_epa'], name: 'Points a defender takes away', kind: 'back',
      ask: 'How many points did he take off the board?',
      tldr: 'About this many. On throws he was covering, a lower number is the good one.',
      why: 'Tackles pile up for players on bad defenses. This counts the plays that hurt an offense, sacks, tackles for loss, break-ups and interceptions, and turns them into points it didn’t get.',
      read: 'More is better, except on throws he was credited with covering, where lower is better.',
      proof: { title: 'How steady a lineman’s disruption value is within a season', rows: [['Every sack counts the same', '.56', 1], ['Each sack at its own value', '.46', 1]],
        note: 'Higher is better; 1 is all skill and 0 is all luck. We tried it both ways and kept the steadier one for disruption value.' },
      limit: 'It can’t see good coverage that made the quarterback look somewhere else. Interceptions are mostly luck in one season.'
    },
    'cfb.kicks': {
      keys: ['cfb.k_fgoe', 'cfb.k_ko_epa', 'cfb.p_poe', 'cfb.ret_epa', 'cfb.st_epa', 'cfb.st_ko', 'cfb.st_kr', 'cfb.st_pu', 'cfb.st_pr', 'cfb.st_fg'], name: 'Kicking game over expected', kind: 'back',
      ask: 'Is he good, or were the kicks easy?',
      tldr: 'Above zero, he did better than average on the same kicks. One season is still mostly luck.',
      why: 'Making ten in a row from 25 yards is not the same as making eight of ten from 45. This compares every kick, punt and return with what usually happens from the same spot.',
      read: 'Above zero is better than average. The team rows are in points a game.',
      proof: { text: 'Be careful with it. A typical college kicker tries 17 field goals a season, and it takes about 133 before his number is as much him as luck.' },
      limit: 'It tells you who has kicked well, not who will.'
    },
    'cfb.fourth': {
      keys: ['cfb.fd4_goe', 'cfb.fd4_follow', 'cfb.fd4_eplost'], name: 'Fourth-down calls', kind: 'back',
      ask: 'Is the coach giving points away?',
      tldr: 'Check points given up: the lower it is, the less his choices have cost his team.',
      why: 'Punting on fourth and 1 feels safe, and often it isn’t. For every fourth down we work out what going for it, kicking and punting are each worth, then look at what the coach did.',
      read: 'Points given up is the one to check: how much his choices cost his team a game, against the best call each time.',
      proof: { text: 'Another public model and ours agree on 74% of 2025’s fourth downs. The rest are close calls or places where reasonable people differ, mostly in field-goal range.' },
      limit: 'The model doesn’t know his kicker is hurt or his line is getting pushed around. The coach does.'
    },
    'cfb.proe': {
      keys: ['cfb.qb_proe', 'cfb.proe'], name: 'Pass rate over expected', kind: 'style',
      ask: 'Do they throw because they want to, or because they are losing?',
      tldr: 'Above zero, they want to: they pass more than most teams would in the same spots.',
      why: 'Teams that are behind throw a lot, so a plain pass rate mostly tells you the score. This compares every call with what an average team does in the same spot, and leaves the coach’s taste.',
      read: 'Above zero, they pass more than the situation asks for. Below zero, they would rather run.',
      proof: { text: 'It doesn’t say who is good. It is there so you can read the rest: a quarterback in a run-first offense gets fewer chances to pile up numbers.' },
      limit: 'It is the team’s habit, not the player’s.'
    },
    'cfb.value': {
      keys: ['cfb.value', 'cfb.allsavant'], name: 'College Savant value', kind: 'back',
      ask: 'Who has earned it?',
      tldr: 'Whoever is highest here. He has added the most points over a replacement at his position.',
      why: 'All-America votes lean on famous schools and highlights. Savant value adds up what a man has done at his own position, in points, after allowing for who he played. It has no idea what helmet he wears.',
      read: 'It is points above a replacement at his position. More plays and better plays both push it up.',
      proof: { title: 'Major position-award winners we had on our own teams', unit: '%', rows: [['On our first team', '44', 1], ['On one of our three', '71', 1]],
        note: '163 winners. The awards were never used to build it, so agreeing with them is a check, not the goal.' },
      limit: 'It looks back. It holds up best from year to year for quarterbacks and pass rushers, and worst for corners, safeties, kickers and punters.'
    },
    'cfb.heisman': {
      keys: ['cfb.heisman'], name: 'Savant Heisman', kind: 'back',
      ask: 'Who would win it if nobody voted?',
      tldr: 'The man at the top: he has had the most valuable season in the country so far.',
      why: 'The real Heisman goes to the best story on a winning team. This one is only the numbers: who has added the most points above a replacement at his position, against the schedule he actually played.',
      read: 'First on this list has had the most valuable season in the country so far.',
      proof: { text: 'It isn’t built to guess the vote. The real winner was first here in four of the last 10 seasons, and in the top five in seven of them.' },
      limit: 'It is almost always a quarterback, because he touches every play. Great receivers and running backs finish lower than voters have them.'
    },
    'cfb.power': {
      keys: ['cfb.power'], name: 'Power rating', kind: 'ahead',
      ask: 'Who would win if they played tomorrow?',
      tldr: 'The team with the higher rating, by about the difference between the two.',
      why: 'Records lie. An 8-1 team that beat nobody can be worse than a 6-3 team that played everybody. The power rating is how many points better than an average team they are, after allowing for the schedule.',
      read: 'Take one team’s rating away from the other’s and you have our guess at the score on a neutral field.',
      proof: { title: 'Typical miss on the final margin', unit: ' pts', low: 1, rows: [['Our rating', '12.90', 1], ['ESPN’s FPI', '12.65'], ['The betting line', '12.34']],
        note: 'Lower is better. 7,511 games, 2016 to 2025, each one guessed from earlier games only. It picked the winner 72.5% of the time, the same as FPI.' },
      limit: 'It is a little behind FPI and the betting line, most of all in September. Don’t bet on it.'
    },
    'cfb.playoff': {
      keys: ['cfb.playoff'], name: 'Playoff odds', kind: 'ahead',
      ask: 'Is this team going to make the playoff?',
      tldr: 'The percentage is our answer: how often they get in when we play the season out.',
      why: 'Everybody argues about who is in. We play out the rest of the season thousands of times with our power ratings, build the bracket by the real rules each time, and count how often a team gets there.',
      read: '65% means the team made the field in 65 of every 100 seasons we played out.',
      proof: { title: 'We said 60 to 70%. How often did it happen?', unit: '%', rows: [['What we said', '65', 1], ['What happened', '72']],
        note: 'Replayed week by week for 2016 to 2025. That was the widest miss of any group. Over all of them, the average miss was 0.8 points.' },
      limit: 'It was graded on the field our own résumé ranking would pick, not on the committee’s. People on a committee can always surprise you.'
    },
    'cfb.resume': {
      keys: ['cfb.resume'], name: 'Résumé ranking', kind: 'back',
      ask: 'Who has earned a playoff spot?',
      tldr: 'The teams at the top. A bubble team would have the hardest time matching their records.',
      why: 'The best team and the most deserving team are not always the same one. This asks a single question about every team: would a team on the edge of the playoff have won as many games against that schedule?',
      read: 'A lower percentage is better. 3% means a bubble team would match that record 3 times in 100.',
      proof: { text: 'It doesn’t guess future games, so there is no forecast to grade. It counts wins and schedule only. Running up the score never helps.' },
      limit: 'It says who deserves it, not who would win. For that, use the power rating.'
    },
    'cfb.adjust': {
      keys: ['cfb.adjust'], name: 'Adjusting for opponents', kind: 'ahead',
      ask: 'Did he do it against anybody good?',
      tldr: 'Leave it on Adjusted and that is already counted: every number allows for who he faced.',
      why: 'One college team opens with three easy home games while another plays three ranked teams. Without a fix, you are comparing schedules, not players. This moves every number up or down for who was on the other side.',
      read: 'Leave it on Adjusted. Raw is there if you want to see what the box score said.',
      proof: { title: 'What a team’s first eight weeks say about its later games', rows: [['Adjusted for opponents', '.54', 1], ['Raw', '.48']],
        note: 'Higher is better; 1 would be a perfect match with later margins. 4,211 later games. Adjusted won at every week we tried.' },
      limit: 'It grades whole teams. If the other side’s best corner was out that day, it doesn’t know.'
    },
    'cfb.faced': {
      keys: ['cfb.faced'], name: 'Schedule faced', kind: 'context',
      ask: 'Has he played anybody yet?',
      tldr: 'The higher his team’s schedule ranks, the more yes.',
      why: 'College schedules are wildly uneven. This is how good his team’s opponents have been, by our own ratings, so you know what his numbers are worth.',
      read: 'A higher rank means a harder schedule.',
      proof: { text: 'It says nothing about how he played, and it isn’t meant to. The bars are already adjusted for it. This shows how much there was to adjust.' },
      limit: 'It counts whole teams, not the man across from him.'
    },
    'cfb.settle': {
      keys: ['cfb.settle'], name: 'Settle points', kind: 'ahead',
      ask: 'Is this hot start real?',
      tldr: 'Probably not all of it. Until he has played enough, believe the diamond and not the bar.',
      why: 'Three big Saturdays can make anyone look like a star. We measured how much of each stat a player needs before it tells you more about him than about luck. Until then a diamond on the bar shows where he is likely to end up.',
      read: 'Trust the diamond over the bar while there is one. Stripes mean there is too little to go on yet.',
      proof: { title: 'How much of a quarterback’s EPA per dropback to believe', unit: '%', rows: [['After 50 dropbacks', '18', 1], ['After 100', '31', 1], ['After 224', '50', 1], ['After 400', '64', 1]],
        note: 'A full-time starter gets to 224 about halfway through the season.' },
      limit: 'It is the likely answer, not a promise. Some players really do get better.'
    },
    /* ---------- International Savant ---------- */
    'intl.rapm': {
      keys: ['intl.rapm', 'intl.rapm_o', 'intl.rapm_d'], name: 'RAPM', kind: 'ahead',
      ask: 'Does he make his team better, or does he just play with stars?',
      tldr: 'Above zero, it’s him: his team does better with him out there, whoever he plays with.',
      why: 'EuroLeague teams share the ball, so the best player often doesn’t lead anyone in scoring. RAPM goes through every stretch of every game, looks at the other nine players out there, and works out how much of the score was him.',
      read: '+5 means his team does about 5 points better per 100 possessions because he is out there.',
      proof: { text: 'We kept part of 2026-27 out of it, then had it guess the score of each stretch of play. In the EuroLeague and the EuroCup it came closer than the box score did, and closer than on/off.' },
      limit: 'It uses up to five seasons, so it is slow to notice a player who just changed. Next Gen’s is built on a few short tournaments and is much shakier.'
    },
    'intl.box': {
      keys: ['intl.bi'], name: 'Box impact', kind: 'back',
      ask: 'What does his box score say he is worth?',
      tldr: 'Above zero, more than an average player. It sees offense far better than defense.',
      why: 'Europe’s official number, PIR, adds up the good and takes away the bad, one point each. But a steal is worth more than a rebound. This weighs each thing by how much it helped teams outscore people.',
      read: 'Zero is about average. Higher is better.',
      proof: { title: 'How much of a player’s real impact the box score can see', unit: '%', rows: [['Offense', '44', 1], ['Defense', '16', 1]],
        note: 'Measured against RAPM. It reads offense far better than defense, because box scores do too.' },
      limit: 'It jumps around from year to year. When RAPM is there, trust RAPM.'
    },
    'intl.onoff': {
      keys: ['intl.onoff_luck'], name: 'Luck-adjusted on/off', kind: 'back',
      ask: 'Is his team really better with him, or did the other team just go cold?',
      tldr: 'One season of this can’t tell you. It is mostly luck, so look at RAPM instead.',
      why: 'On/off compares the score with him on the floor and with him on the bench. Opponents sometimes just miss their threes, and he gets the credit. This version evens that out.',
      read: '+6 means his team has been 6 points per 100 possessions better with him on the floor than without him.',
      proof: { text: 'Don’t lean on it. Early-season on/off told us almost nothing about a player’s last 10 games (.05 in the EuroLeague, where 1 would be a perfect match). It would take more than 10,000 possessions to settle, and nobody plays that many in a season.' },
      limit: 'It can’t tell him apart from the four men he shares the floor with. RAPM can.'
    },
    'intl.shotmk': {
      keys: ['intl.shotmk'], name: 'Shot-making', kind: 'back',
      ask: 'Is he a great shooter, or does he just take easy ones?',
      tldr: 'Above zero, it’s him: he makes more than an average player would on the same shots.',
      why: 'A center who only dunks can lead the league in field goal percentage. This works out how an average player in the same competition would do on exactly his shots, and keeps the difference.',
      read: '+5 means he makes 5 more shots in every 100 than an average player would.',
      proof: { text: 'Whatever chance it gave a group of shots, they went in within about 1 point of that.' },
      limit: 'It knows where he shot from, not how close the defender was. It is only a little sharper than using distance alone.'
    },
    'intl.faced': {
      keys: ['intl.sos'], name: 'Opponent strength', kind: 'context',
      ask: 'Has he played anybody yet?',
      tldr: 'Above zero, yes: his opponents have been tougher than average.',
      why: 'Schedules are uneven until everyone has played everyone, and EuroCup groups never do. This is how good his opponents have been, by our own team ratings.',
      read: 'Above zero means a harder schedule than average.',
      proof: { text: 'It says nothing about how he played, and it isn’t meant to. The other bars are already adjusted for it. We tested that adjustment on 1,635 pairs of seasons, and it helped with all 16 stats we tried.' },
      limit: 'It counts whole teams, not the man who guarded him.'
    },
    'intl.team': {
      keys: ['intl.team'], name: 'Adjusted team ratings', kind: 'ahead',
      ask: 'Who is actually the best team?',
      tldr: 'The one rated highest here, after allowing for who each team played and where.',
      why: 'A team that has played the bottom half at home will look better than it is. This allows for who each team played and where, and puts what is left in points.',
      read: '+8 means 8 points better than an average team in the competition per 100 possessions.',
      proof: { title: 'Typical miss on EuroLeague games it had not seen', unit: ' pts', low: 1, rows: [['Adjusted rating', '9.19', 1], ['Plain net rating', '9.38']],
        note: 'Lower is better. The gap is small and it keeps showing up: ours was closer in 69 of 77 seasons across three competitions.' },
      limit: 'It rates the season so far. It doesn’t know who got hurt last night.'
    },
    'intl.settle': {
      keys: ['intl.settle'], name: 'Settle points', kind: 'ahead',
      ask: 'Is this hot start real?',
      tldr: 'Probably not all of it. Until he has played enough, believe the diamond and not the bar.',
      why: 'EuroLeague players take fewer shots than NBA players, so one good month can carry a stat line. We measured how much of each stat a player needs before it tells you more about him than about luck. Until then a diamond on the bar shows where he is likely to end up.',
      read: 'Trust the diamond over the bar while there is one.',
      proof: { title: 'How many he needs before it is as much him as luck, EuroLeague', rows: [['Free throws, for free-throw %', '34', 1], ['Threes, for three-point %', '316', 1]],
        note: 'Shorter is faster. You can believe a free-throw percentage in weeks. A three-point percentage takes longer than most players’ whole season.' },
      limit: 'It is the likely answer, not a promise. Some players really do get better.'
    },
    /* ---------- NBA Coaching Savant ---------- */
    'bcs.talent': {
      keys: ['bcs.w_talent'], name: 'Wins above talent', kind: 'back',
      ask: 'Did he win with what he was given?',
      tldr: 'Above zero, yes: he won more games than his roster looked good for.',
      why: 'Anyone can win 55 games with three All-Stars. Before each season we work out how many games his roster should win from what those players did the year before. This is how many more, or fewer, he won.',
      read: '+5 means five more wins over 82 games than the roster looked good for.',
      proof: { title: 'Typical miss when guessing a team’s net rating', unit: ' pts', low: 1, rows: [['From the roster’s talent', '3.52', 1], ['From last season’s team', '3.94']],
        note: 'Lower is better. This is how good the bar he has to clear is: 718 team seasons, 2002-03 to 2025-26.' },
      limit: 'It doesn’t say he will do it again. A good season on this number says almost nothing about his next one (.04, where 1 would be a perfect match). Health, breakout players and luck are all in it.'
    },
    'bcs.market': {
      keys: ['bcs.w_market', 'bcs.w_spread'], name: 'Wins above the market', kind: 'back',
      ask: 'Did his team surprise the people with money on it?',
      tldr: 'Above zero, yes. But doing it one season says nothing about the next.',
      why: 'Betting lines are the hardest expectation in sports to beat. They already know about the stars and the injuries. This counts how many more games he won than they said he would.',
      read: '+5 means five more wins over 82 games than the sportsbooks expected.',
      proof: { text: 'We checked if coaches who beat it one season beat it the next. They don’t: the match is about zero. That is what you would expect if the market learns fast.' },
      limit: 'It is a record of surprises, not a skill you can count on next year.'
    },
    'bcs.net': {
      keys: ['bcs.adj_net'], name: 'Luck-adjusted net', kind: 'back',
      ask: 'How good was his team once you take out the shooting luck?',
      tldr: 'This many points better than the other team per 100 possessions. Below zero is worse.',
      why: 'Opponents who miss open threes make any coach look like a defensive genius. This gives them average shooting from three and at the line, and looks at what is left.',
      read: '+5 means 5 points better than the other team per 100 possessions, with that luck evened out.',
      proof: { text: 'Some of what it takes out is real. Defenses have a little say in how opponents shoot, so look at it next to the plain net rating, not in place of it.' },
      limit: 'It is mostly about the players. For the coach’s part, look at wins above talent.'
    },
    'bcs.script': {
      keys: ['bcs.stability', 'bcs.chosen_dev'], name: 'Sticking to the rotation', kind: 'style',
      ask: 'Does he trust his plan, or change it every night?',
      tldr: 'High stability means he trusts his plan. High chosen deviation means he keeps changing it.',
      why: 'Fans can tell when a coach has a short leash. We learn when each player usually checks in and out, then count how often the coach goes off that script when no injury, foul trouble or blowout made him.',
      read: 'High stability means you can set your watch by his substitutions. High chosen deviation means he experiments.',
      proof: { text: 'It is partly him. Going off script matches from one season to the next at .23 with the same team, where 1 would be a perfect match.' },
      limit: 'It says how he coaches, not how well. It can’t see that a player was tired or had a sore knee.'
    },
    'bcs.lineups': {
      keys: ['bcs.closes_best', 'bcs.overplay', 'bcs.left_table'], name: 'Using his best players', kind: 'back',
      ask: 'Were the right five on the floor?',
      tldr: 'The closer to zero, the more often he had his best players out there.',
      why: 'It is the argument after every loss. We rate every player he had available, then check who closed the close games, who played more than he had earned, and how much time went to weaker groups.',
      read: 'Lower is better on all three. Zero would mean he always used the best he had.',
      proof: { title: 'How well one season matches the next, same team', rows: [['Overplayed minutes', '.51', 1], ['Closing-five talent gap', '.47', 1], ['Lineups left on the table', '.24', 1]],
        note: 'Higher means it is more of a habit; 1 would be a perfect match. With a new team they drop to about .15 or less, so a lot of it is the roster he has.' },
      limit: 'It goes by our ratings of the players. He may know something they don’t, like who is guarding whom.'
    },
    'bcs.adjust': {
      keys: ['bcs.halftime', 'bcs.run_stop', 'bcs.ato_vs'], name: 'In-game adjustments', kind: 'back',
      ask: 'Do his halftime talks and timeouts actually work?',
      tldr: 'Some nights, but almost none of it carries over to the next season.',
      why: 'TV loves a halftime adjustment. This compares his team after the break, or after a timeout, with what usually happens at that point in a game, because runs cool off by themselves.',
      read: 'For stopping runs, lower is better. For the other two, higher is better.',
      proof: { title: 'How well one season matches the next, same team', rows: [['After timeouts', '.08', 1], ['Stopping runs', '.06', 1], ['Halftime', '.02', 1]],
        note: 'Higher is better; 1 would be a perfect match. These are close to zero. We looked for the coach who always wins the third quarter and didn’t find him.' },
      limit: 'It is what happened. Don’t expect the same next season.'
    },
    'bcs.aging': {
      keys: ['bcs.aging', 'bcs.aging_young'], name: 'Beating the aging curve', kind: 'back',
      ask: 'Do players get better when he coaches them?',
      tldr: 'Above zero, they did better than their age said they would. It usually doesn’t carry over.',
      why: 'A 21-year-old should improve and a 34-year-old should slip. We know about how much, from every player before them. This shows whether his players did better than their age said they would.',
      read: 'Above zero, his players came out ahead of what is normal for their age.',
      proof: { text: 'It doesn’t carry over. A year above the curve is usually followed by a slightly worse one (-.15, where 1 would be a perfect match). Use it to see where a good year came from, not to guess the next.' },
      limit: 'The training staff, a new role and plain luck are all in there with him.'
    },
    'bcs.tempo': {
      keys: ['bcs.tempo_ctl'], name: 'Tempo control', kind: 'style',
      ask: 'Who decides how fast the game goes?',
      tldr: 'The closer to 100, the more it’s him. The closer to 0, the more it’s the other team.',
      why: 'When a fast team plays a slow one, somebody gets their way. This looks at every game and asks whose usual pace it ended up closer to.',
      read: '100 means the game was played at his pace. 0 means it was played at the other team’s.',
      proof: { text: 'It is a style number and it is tied to matchups. We haven’t tested it as a forecast, so we don’t call it one.' },
      limit: 'Getting your pace is not the same as winning.'
    },
    /* ---------- CBB Coaching Savant ---------- */
    'cbcs.roster': {
      keys: ['cbcs.w_roster', 'cbcs.net_roster', 'cbcs.w_resources'], name: 'Wins above the roster', kind: 'back',
      ask: 'Did he win with what he had?',
      tldr: 'Above zero, yes: his team got past what the roster looked good for.',
      why: 'Some coaches get five-star recruits and some get whoever is left. Before each season we work out how good his roster should be, from what those players did the year before and how highly his freshmen were rated. This is how far he got past that.',
      read: '+3 means three more wins than the roster looked good for, against the schedule he played.',
      proof: { title: 'Typical miss when guessing how good a team will be', unit: ' pts', low: 1, rows: [['From the roster', '6.27', 1], ['From last season’s team', '7.04']],
        note: 'Lower is better, in points per 100 possessions. This is how good the bar he has to clear is: 4,588 team seasons.' },
      limit: 'It doesn’t say he will do it again. A good season on this number says about nothing about his next one at the same school. Health and luck are in it too.'
    },
    'cbcs.market': {
      keys: ['cbcs.w_spread'], name: 'Wins above the spread', kind: 'back',
      ask: 'Did his team surprise the people with money on it?',
      tldr: 'Above zero, yes. But doing it one season says nothing about the next.',
      why: 'Betting lines are the hardest expectation in sports to beat. This counts how many more games he won than they said he would.',
      read: '+3 means three more wins than the lines expected.',
      proof: { text: 'We checked if coaches who beat it one season beat it the next. They don’t: over 3,453 pairs of seasons the match is about zero.' },
      limit: 'It is a record of surprises, not a skill you can count on next year.'
    },
    'cbcs.net': {
      keys: ['cbcs.net', 'cbcs.ortg', 'cbcs.drtg'], name: 'Adjusted team rating', kind: 'back',
      ask: 'How good are his teams, whoever they play?',
      tldr: 'The higher the number, the better. Zero is an average Division I team.',
      why: 'A 25-win team in a small league and an 18-win team in the SEC are hard to compare. This is how many points better than the other team they were per 100 possessions, after allowing for every opponent.',
      read: 'Zero is an average Division I team. The best team in the country usually ends up around +30 or higher.',
      proof: { title: 'How well one season matches the next', rows: [['Same school', '.85', 1], ['New school', '.51', 1]],
        note: 'Higher is better; 1 would be a perfect match. Most of a good program stays at the school when the coach leaves.' },
      limit: 'It rates his teams, not him. For his part, look at wins above the roster.'
    },
    'cbcs.script': {
      keys: ['cbcs.stability', 'cbcs.chosen_dev'], name: 'Sticking to the rotation', kind: 'style',
      ask: 'Does he trust his plan, or change it every night?',
      tldr: 'High stability means he trusts his plan. High chosen deviation means he keeps changing it.',
      why: 'We learn when each player usually checks in and out, then count how often the coach goes off that script when no injury, foul trouble or blowout made him.',
      read: 'High stability means you can set your watch by his substitutions. High chosen deviation means he experiments.',
      proof: { text: 'It is a loose habit so far. Going off script matches from one season to the next at .17 at the same school, where 1 would be a perfect match. Full lineups only start in 2023-24, so there isn’t much to go on yet.' },
      limit: 'It says how he coaches, not how well. It can’t see that a player was sick or had a sore knee.'
    },
    'cbcs.lineups': {
      keys: ['cbcs.closes_best', 'cbcs.overplay', 'cbcs.left_table'], name: 'Using his best players', kind: 'back',
      ask: 'Were the right five on the floor?',
      tldr: 'The closer to zero, the more often he had his best players out there.',
      why: 'It is the argument after every loss. We rate every player he had, then check who closed the close games, who played more than he had earned, and how much time went to weaker groups.',
      read: 'Lower is better on all three. Zero would mean he always used the best he had.',
      proof: { title: 'Overplayed minutes: how well one season matches the next', rows: [['Same school', '.51', 1], ['New school', '.42', 1]],
        note: 'Higher means it is more of a habit; 1 would be a perfect match. This one follows a coach. The other two are newer and we know less about them.' },
      limit: 'It goes by our ratings of the players. He sees them in practice and we don’t.'
    },
    'cbcs.adjust': {
      keys: ['cbcs.halftime', 'cbcs.run_stop', 'cbcs.ato_vs'], name: 'In-game adjustments', kind: 'back',
      ask: 'Do his halftime talks and timeouts actually work?',
      tldr: 'Some nights, but almost none of it carries over to the next season.',
      why: 'TV loves a halftime adjustment. This compares his team after the break, or after a timeout, with what usually happens at that point in a game, because runs cool off by themselves.',
      read: 'For stopping runs, lower is better. For the other two, higher is better.',
      proof: { title: 'How well one season matches the next, same school', rows: [['After timeouts', '.05', 1], ['Stopping runs', '.04', 1], ['Halftime', '.04', 1]],
        note: 'Higher is better; 1 would be a perfect match. These are close to zero, so read them as what happened, not as a gift he has.' },
      limit: 'It can’t see what he said in the huddle. Don’t expect the same next season.'
    },
    'cbcs.dev': {
      keys: ['cbcs.dev', 'cbcs.dev_young', 'cbcs.dev_hs', 'cbcs.dev_tr'], name: 'Player development', kind: 'back',
      ask: 'Do players get better when they play for him?',
      tldr: 'Above zero, they improved more than normal. Look for it over several seasons, not one.',
      why: 'Every recruit is told he will improve. Most sophomores do, wherever they go. This compares how much his players improved with how much players of the same class and level usually do.',
      read: 'Above zero, his players improved more than normal. It is in points per 100 possessions.',
      proof: { text: 'Be careful with it. One season matches the next at .08, where 1 would be a perfect match. One big year is not proof of a system; look for the coach who does it over and over.' },
      limit: 'It can’t tell teaching from picking the right players in the first place.'
    },
    'cbcs.portal': {
      keys: ['cbcs.portal_hit', 'cbcs.recruit_hit'], name: 'Portal and recruit hit rate', kind: 'back',
      ask: 'Do the players he brings in work out?',
      tldr: 'Above zero, yes: they did better than players like them usually do.',
      why: 'Every coach wins the press conference in April. This checks back: how did his new players do, next to what players with the same numbers or the same ranking usually do?',
      read: 'Above zero, his additions beat what was expected of them.',
      proof: { title: 'How well one season matches the next, same school', rows: [['Transfers', '.11', 1], ['Freshmen', '.02', 1]],
        note: 'Higher is better; 1 would be a perfect match. Finding good transfers may be a small skill. For freshmen, there is no sign of one.' },
      limit: 'It is only a few players a year, so one star or one bust can swing it.'
    },
    'cbcs.march': {
      keys: ['cbcs.t_seed', 'cbcs.t_prob'], name: 'March, against expectations', kind: 'back',
      ask: 'Is he a March coach?',
      tldr: 'Above zero, he has won more in March than expected. For most, it’s only a handful of games.',
      why: 'A 1 seed in the Sweet 16 did its job. A 12 seed there is a story. This counts his tournament wins against what his seed, or our own odds for each game, said he should get.',
      read: '+1 means one more win every trip than expected.',
      proof: { text: 'It is worth a look because it is fair to small schools. But most coaches have played a handful of tournament games, and one buzzer-beater can move it.' },
      limit: 'It is what he has done in March, not a forecast for the next one.'
    },
    'cbcs.tempo': {
      keys: ['cbcs.tempo_ctl'], name: 'Tempo control', kind: 'style',
      ask: 'Who decides how fast the game goes?',
      tldr: 'The closer to 100, the more it’s him. The closer to 0, the more it’s the other team.',
      why: 'When a fast team plays a slow one, somebody gets their way. This looks at every game and asks whose usual pace it ended up closer to.',
      read: '100 means the game was played at his pace. 0 means it was played at the other team’s.',
      proof: { text: 'It is a style number and it is tied to matchups. We haven’t tested it as a forecast, so we don’t call it one.' },
      limit: 'Getting your pace is not the same as winning.'
    },
    /* ---------- NFL Coaching Savant ---------- */
    'nflc.waa': {
      keys: ['nflc.waa', 'nflc.mov_oe'], name: 'Wins above expectation', kind: 'back',
      ask: 'Did he win more than he should have?',
      tldr: 'Above zero, yes: he won more than the betting lines expected.',
      why: 'The betting line already knows how good his quarterback is. So we add up the wins the lines expected of him, and see how many he really got. It is the fairest way we have to compare a coach with a star roster and one without.',
      read: '+10 means ten more wins over his career than the lines expected.',
      proof: { text: 'We checked if a coach who beats it one season beats it the next. Over 617 pairs of seasons the match is about zero. A long career above the line is an achievement. One good year is mostly a good year.' },
      limit: 'It tells you who has done it, not who is about to.'
    },
    'nflc.fourth': {
      keys: ['nflc.go_oe', 'nflc.d4_follow', 'nflc.d4_follow_p', 'nflc.d4_lost_g', 'nflc.d4_rash'], name: 'Fourth-down calls', kind: 'style',
      ask: 'Is he brave, or is he giving games away?',
      tldr: 'The less win probability he gives away, the better his calls, brave or not.',
      why: 'Every coach on TV is either gutsy or crazy, depending on whether it worked. This ignores how it worked out. It asks what the numbers said to do at the time, and what he did.',
      read: 'Win probability given away is the cost of his choices each game, so lower is better.',
      proof: { title: 'Fourth-down aggression: how well one season matches the next', rows: [['Same team', '.40', 1], ['New team', '.11', 1]],
        note: 'Higher means it is more of a habit; 1 would be a perfect match. A bold coach tends to stay bold while he stays put.' },
      limit: 'The win chances come from nfl4th, a public model. It doesn’t know that his kicker is hurt.'
    },
    'nflc.tells': {
      keys: ['nflc.pred_own', 'nflc.tell'], name: 'Tells', kind: 'style',
      ask: 'Can the defense guess what is coming?',
      tldr: 'The higher the number, the easier his plays are to guess.',
      why: 'If a team only runs when the tight end lines up on the left, somebody will notice. We play the other side: guess run or pass on every snap from nothing but how he lined up on all his other ones.',
      read: 'Lower is harder to read. His own tells is the part that is only him, not something the whole league does.',
      proof: { text: 'Every guess is made without peeking at the play itself. We haven’t tested whether being easy to read costs points, so we don’t say it does.' },
      limit: 'Some great offenses are easy to read and just run it better than you can stop it.'
    },
    /* ---------- Media Savant ---------- */
    'media.heat': {
      keys: ['media.heat'], name: 'Heat', kind: 'ahead',
      ask: 'Was that take brave, or obvious?',
      tldr: 'Heat is how unlikely our model thought it was. At 90 heat, it gave him a 10% chance that day.',
      why: 'Saying LeBron will be good is free. Saying a skinny rookie will outplay a whole draft class is not. Heat tells the two apart, so being right means more when hardly anyone would have said it.',
      read: 'Near 0, nearly everyone would have agreed. At 50 it was a coin flip. Above 85, our model thought he was dead wrong.',
      proof: { text: 'We checked the odds behind it on 49,740 test claims from every summer since 1990. When our model said about 35%, it happened 36% of the time.' },
      limit: 'It is our model’s view of a take, not the public’s. One that everybody hated can still run cool if the numbers liked it.'
    },
    'media.expected': {
      keys: ['media.expected'], name: 'What the odds said', kind: 'back',
      ask: 'Is he good at this, or just lucky?',
      tldr: 'Add up the odds on all his takes. Beat that total by a lot and he sees things others miss.',
      why: 'Being right half the time means nothing until you know how hard the takes were. Someone who only says safe things should be right a lot. This counts how many an average guesser would get from the very same takes.',
      read: 'Right more often than the odds said is good. A gap of a few takes can be luck, and the page says so when it is.',
      proof: { text: 'Over a hundred takes, luck alone moves the total by four or five either way. We only call it skill past twice that.' },
      limit: 'It counts only takes our model can price. Who signs where, or who buys a team, is right or wrong with no odds on it.'
    },
    /* ---------- NBA GM Savant ---------- */
    'gm.gva': {
      keys: ['gm.gva', 'gm.gva_at_time', 'gm.gva_turned_out'], name: 'Wins added', kind: 'back',
      ask: 'Did he leave the place better than he found it?',
      tldr: 'Above zero, yes: his teams won more, or he left more behind, than an average GM would have.',
      why: 'A GM can win for three years by trading away the next ten, and another can lose for three years and leave behind a champion. This counts both: how good his teams were, plus what he left behind, minus what he was handed on day one. Draft luck comes out, and so does what his contracts cost.',
      read: 'Zero is an average GM in the same chair. Above zero, he added wins.',
      proof: { text: 'The biggest choice in it is how to judge what he left: as it looked that day, or as it turned out. We tried every mix on how 126 GMs’ later moves went, and none was better than another. So the blended score counts half of each.' },
      limit: 'It looks back. Coaching and health are in it, and for a GM still in office the seasons ahead are a projection.'
    },
    'gm.blended': {
      keys: ['gm.blended', 'gm.dec_blended'], name: 'Wins and titles together', kind: 'back',
      ask: 'Would you rather have good teams or a title?',
      tldr: 'You don’t have to choose. This score counts both, and a slider lets you weigh them yourself.',
      why: 'Some GMs win 50 games every year and never a ring. Others tear it down for one run at it. This puts both in one number, and the slider under the rankings lets you say how much a title is worth to you.',
      read: 'Slide to wins only or titles only and watch who moves. A GM who stays near the top either way has no argument against him.',
      proof: { text: 'There is no right setting, so there is nothing to test. We set it where wins and titles count the same.' },
      limit: 'It is a choice, not a measurement. Reasonable people will pick a different spot.'
    },
    'gm.titles': {
      keys: ['gm.titles_added', 'gm.titles_turned_out', 'gm.titles_expected', 'gm.dec_titles', 'gm.playoff_luck'], name: 'Title chances', kind: 'back',
      ask: 'Did he build champions, or did he get lucky?',
      tldr: 'Expected titles show how good a shot he gave his teams. The rest is playoff luck.',
      why: 'Rings depend on a healthy May and a few bounces. We play every season out 10,000 times, on its real schedule and bracket, and count how often his team wins it all. That tells you how good a shot he gave them, whether or not it went in.',
      read: 'An expected title of 1.5 means his teams were good enough to win one and a half. Playoff luck is what he really won, minus that. Titles added counts half of each.',
      proof: { title: 'How far off the title chances were', low: 1, rows: [['Our title chances', '.024', 1], ['Every team the same', '.034'], ['The best record always wins', '.040']],
        note: 'Lower is better. Graded on 43 seasons, and our favorite won 22 of them. Its weak spot is teams with a 15 to 30% chance: they should have won about 13 titles and won 9.' },
      limit: 'It rates the team he had, not everything he tried to do. It doesn’t know who got hurt in the playoffs.'
    },
    'gm.day': {
      keys: ['gm.moves_then', 'gm.titles_then', 'gm.at_time', 'gm.trades_at', 'gm.easy_picks', 'gm.class_value'], name: 'Graded on the day', kind: 'back',
      ask: 'Was it a good move, or did it just work out?',
      tldr: 'If the grade on the day is high, it was a good move, however it ended.',
      why: 'Hindsight makes everyone a genius. This grades a move with only what anyone could have known that day, from models that had never seen what came next. A smart bet that lost still gets a good grade.',
      read: 'Look at it next to how it aged. A big gap between the two is luck, good or bad.',
      proof: { title: 'Drafting: does a GM’s first half match his second?', rows: [['Graded on the day', '.33', 1], ['As it turned out', '-.03', 1]],
        note: 'Higher is better; 1 would be a perfect match. On the day, good drafters stay good, which mostly means they don’t pass on the player everyone had next. How the picks turned out doesn’t repeat at all.' },
      limit: 'It can’t see a private workout or a medical report. The team could.'
    },
    'gm.hindsight': {
      keys: ['gm.turned_out', 'gm.drafting', 'gm.trades_out', 'gm.fa', 'gm.resign', 'gm.cost_fa', 'gm.cost_resign'], name: 'How it aged', kind: 'back',
      ask: 'Who won the trade?',
      tldr: 'The team above zero. It got more from the players and picks than it gave up.',
      why: 'Everyone argues about it on the day and nobody goes back to check. This does. It adds up what every player and pick really gave the teams that got them, for as long as they had them.',
      read: 'Above zero, he got more than he gave up, or more than that spot in the draft usually brings.',
      proof: { text: 'It is the real result, and it is not a sign of what he will do next. We split every GM’s moves in half, and the ones whose picks or trades turned out well in one half did no better in the other.' },
      limit: 'Recent moves are still mostly a projection. Give them time.'
    },
    'gm.luck': {
      keys: ['gm.pick_luck'], name: 'Luck in the draft', kind: 'back',
      ask: 'Was that a great pick, or the one everybody would have made?',
      tldr: 'The more teams that would have made the same pick, the less credit he gets for it.',
      why: 'Winning the lottery the year Victor Wembanyama comes out isn’t scouting. This works out how likely another GM in that spot was to take the same player, and takes that much of what he became out of the score.',
      read: 'A first pick every draft board had first counts as about 92% obvious, so the GM keeps about 8% of it. It works both ways: a bust anyone would have taken is mostly forgiven.',
      proof: { text: 'The chances come from how often real GMs took the best player left on the boards, by how early the pick was and whether the boards agreed. They count the past; they don’t predict anything.' },
      limit: 'Older drafts have few boards on file, so some obvious picks from the 1980s and 1990s still get too much credit.'
    },
    'gm.payroll': {
      keys: ['gm.payroll'], name: 'Payroll', kind: 'back',
      ask: 'Did he build it, or just outspend everyone?',
      tldr: 'Below zero, he outspent people, and the wins that money should buy come off his score.',
      why: 'Anyone can win more by spending more. This takes off the wins that extra money should have bought, and it charges each contract to the GM who signed it, so nobody pays for the mess he was handed.',
      read: 'Below zero, his contracts cost more than the league’s average and he has to win that much more to break even. Above zero, he spent less.',
      proof: { text: 'We checked the price on every team since 2005-06. Extra payroll has brought about 63% of the wins it says, and all of them since 2017-18. We charge it whole; at 63%, most GMs in office would move three places or fewer.' },
      limit: 'Salaries before 2005-06 aren’t on file, so nobody is charged for those seasons.'
    },
    'gm.whatif': {
      keys: ['gm.whatif'], name: 'What if', kind: 'back',
      ask: 'Where would he rank without his best move?',
      tldr: 'Take the move out and his new rank shows right away.',
      why: 'Every GM has one move people bring up. Take it out and see if the rest holds up. Or take out the worst one and see what it really cost him.',
      read: 'Turn a move off and his wins, titles and rank change on the spot. If he hardly moves, it was never about that one deal.',
      proof: { text: 'It is arithmetic on the same grades, not a forecast, so there is no result to test it on.' },
      limit: 'It takes out one move and what came of it. It can’t know what he would have done instead.'
    },
    'gm.classes': {
      keys: ['gm.classes'], name: 'How draft classes have played', kind: 'back',
      ask: 'Was that a bad pick, or a bad year to have one?',
      tldr: 'Check the class first: some years were loaded and some had very little.',
      why: 'Some drafts are loaded and some are thin, and a GM doesn’t get to choose his year. This lines up every class since 2014 by what its players have really given.',
      read: 'Higher means a better class. One still inside its first five seasons is an estimate, from where older classes stood at the same point.',
      proof: { text: 'We also tried to call the next class early. Of ten readings we tried in December on past drafts, none told a strong class from a weak one better than luck would, so we give none.' },
      limit: 'It is in no grade. College numbers before a draft are a weak guide to a whole class.'
    },
    'gm.coach': {
      keys: ['gm.coach'], name: 'Results under his coaches', kind: 'back',
      ask: 'Did his coaches win more than they should have?',
      tldr: 'Above zero, yes. But it changes a lot from year to year, so it isn’t in his ranking.',
      why: 'A roster says roughly how many games a team ought to win. This adds up how far his coaches finished above or below that, while he had them.',
      read: 'Above zero, his teams won more than their talent said.',
      proof: { text: 'Go easy on this one. When we checked, a coach’s number one season said almost nothing about his next (.04, where 1 would be a perfect match). So it isn’t part of his ranking.' },
      limit: 'It says how it went, not how well he picks coaches.'
    },
    /* ---------- NBA Draft Savant ---------- */
    'draft.signals': {
      keys: ['draft.signals'], name: 'Predictive signals', kind: 'ahead', test: 'Checked against the NBA careers that followed',
      ask: 'Which college numbers actually matter?',
      tldr: 'Box Plus/Minus and age, read together. Steals, blocks and length tell you much less.',
      why: 'Draft night is full of numbers, and most of them say nothing about the NBA. We took every first-round pick from 2010 to 2021, added up how much he gave his team over his first five seasons, and checked which numbers saw it coming.',
      read: 'Start with Box Plus/Minus and age, together. Two prospects with the same numbers? Take the younger one.',
      proof: { title: 'How well each one lined up with the NBA career', rows: [['Box Plus/Minus, among men the same age', '.35', 1], ['Where he was picked', '.31'], ['Being young, at the same Box Plus/Minus', '.25', 1], ['Steals', '.11', 1], ['Blocks', '.09', 1], ['Standing reach', '.04', 1], ['Wingspan', '.01', 1]],
        note: 'Higher is better; 1 would be a perfect match. First-rounders only, so teams had already weighed most of this. That is one reason length looks small here: the long prospects who can play are already picked high.' },
      limit: 'None of these is close to a sure thing. The draft is hard, and even the pick itself only gets .31.'
    },
    'draft.faced': {
      keys: ['draft.sos'], name: 'Schedule strength', kind: 'context',
      ask: 'Who did he do it against?',
      tldr: 'The higher the percentile, the tougher his college team’s opponents were.',
      why: 'Twenty points a game in the Big 12 and twenty in a small league are different things. This is how hard his college team’s schedule was, by our own team ratings.',
      read: 'A higher percentile means tougher opponents.',
      proof: { text: 'It says nothing about how he played, and it isn’t meant to. Look at it before you compare two prospects from different leagues.' },
      limit: 'It is his team’s schedule, not the men who guarded him.'
    },
    /* ---------- UFC Savant ---------- */
    'ufc.elo': {
      keys: ['ufc.elo'], name: 'Savant rating', kind: 'ahead', test: 'Tested on fights it had not seen',
      ask: 'A real contender, or fed easy fights?',
      tldr: 'The higher the rating, the better the wins. It is a rough guide to who wins next.',
      why: 'Two fighters can both be 8-1, one against contenders and one against beginners. The rating goes up more for beating someone good and more for a finish, so it knows the difference.',
      read: 'Everybody starts at 1500. A 100-point gap makes the better fighter about a 64% favorite.',
      proof: { title: 'Picking the winner when both had 3 or more UFC fights', unit: '%', rows: [['The better UFC record', '57.9'], ['Our rating', '55.3', 1], ['A coin flip', '50']],
        note: '3,361 fights since 2010. Simply taking the fighter with the better UFC record did a bit better than our rating, and we would rather you know that.' },
      limit: 'It knows who a fighter beat and not how the styles match up. Its odds are honest, but they rarely stray far from even.'
    },
    'ufc.faced': {
      keys: ['ufc.sos'], name: 'Opponent rating', kind: 'context',
      ask: 'Who were those wins against?',
      tldr: 'The higher the average, the better the fighters on the other side.',
      why: 'A highlight reel against beginners looks the same as one against champions. This is the average rating of everyone a fighter has faced, as they were on the night.',
      read: 'Everybody starts at 1500, so an average well above that means the opponents were good.',
      proof: { text: 'It says nothing about how those fights went, and it isn’t meant to. Look at it before you believe the striking numbers.' },
      limit: 'It is built on our rating, so it knows only what happened in the UFC.'
    }
  };

  var BY = {};
  Object.keys(ENTRIES).forEach(function (id) { ENTRIES[id].keys.forEach(function (k) { BY[k] = id; }); });

  /* ---------- the icon ---------- */
  var BULB = '<svg viewBox="0 0 20 20" aria-hidden="true"><circle class="disc" cx="10" cy="10" r="9.25"/><path class="ink" d="M10 4.7a4 4 0 0 0-2.35 7.25c.45.33.7.75.7 1.25h3.3c0-.5.25-.92.7-1.25A4 4 0 0 0 10 4.7Z"/><path class="ink" d="M8.6 15.3h2.8"/></svg>';
  /* drawn, not typed: a letter sits where its font puts it, so it is never quite in the middle of its circle */
  var INFO = '<svg viewBox="0 0 20 20" aria-hidden="true"><circle class="disc" cx="10" cy="10" r="9.25"/><circle class="dot" cx="10" cy="5.8" r="1.65"/><path class="stem" d="M10 9.7v4.9"/></svg>';
  var esc = function (t) { return String(t).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/"/g, '&quot;'); };

  /* each page's own colours and type; the last value is NBA Savant's. A page can set --why-mark (the bulb) or --why-main (our bars) */
  var SKIN = ':host{--w-bg:var(--surface,#fff);--w-ink:var(--ink,var(--text,#191B1F));--w-mut:var(--muted,#4E535B);--w-line:var(--line,var(--border,#E1E0DC));--w-track:var(--track,#E9E8E4);'
    + '--w-main:var(--why-main,var(--navy,var(--hue,var(--turf,#22395A))));--w-mark:var(--why-mark,var(--gold,var(--flag,var(--hue,#C2A263))));'
    + '--w-disp:var(--disp,var(--font,Georgia,serif));--w-body:var(--body,var(--font,system-ui,sans-serif));--w-mono:var(--mono,var(--fig,ui-monospace,monospace))}';
  var ICON = SKIN + ':host{display:inline;white-space:nowrap;letter-spacing:0;line-height:0}:host([hidden]){display:none}'
    + 'button{all:unset;position:relative;box-sizing:border-box;cursor:pointer;display:inline-flex;align-items:center;vertical-align:calc(.3em - 8.5px);margin-left:5px;-webkit-tap-highlight-color:transparent}'
    + 'button::after{content:"";position:absolute;inset:-12px var(--why-r,-12px) -12px var(--why-l,-11px)}'
    + 'svg{width:17px;height:17px;display:block;fill:none;stroke-linecap:round;stroke-linejoin:round}'
    + '.disc{fill:var(--w-mark)}.ink{stroke:#191B1F;stroke-width:1.35}'
    + ':host([lt]) .ink{stroke:#fff}'
    + 'button:focus-visible{outline:2px solid var(--w-main);outline-offset:3px;border-radius:10px}'
    + '@media (hover:hover){button:hover{filter:brightness(1.08)}}';

  var INFOCSS = SKIN + ':host{display:block;line-height:0}svg{width:100%;height:100%;display:block;fill:none;stroke-linecap:round}'
    + '.disc{fill:var(--w-main)}.dot{fill:var(--why-dot,var(--gold,var(--flag,#fff)))}.stem{stroke:var(--why-stem,#fff);stroke-width:2.5}';

  /* ---------- the card ---------- */
  var CARD = SKIN + ':host{all:initial}'
    + 'dialog{box-sizing:border-box;border:0;padding:0;color:var(--w-ink);background:var(--w-bg);font:400 15px/1.5 var(--w-body);width:min(460px,calc(100vw - 32px));max-height:min(86vh,760px);border-radius:16px;box-shadow:0 24px 70px rgba(10,16,24,.34);overflow:hidden}'
    + 'dialog[open]{display:flex;flex-direction:column}dialog::backdrop{background:rgba(14,18,24,.46)}'
    + '.top{display:flex;align-items:center;gap:9px;padding:15px 12px 0 22px;flex:none}'
    + '.top .i{line-height:0}.top .i svg{width:20px;height:20px;fill:none;stroke-linecap:round;stroke-linejoin:round}.disc{fill:var(--w-mark)}.ink{stroke:#191B1F;stroke-width:1.35}.lt .ink{stroke:#fff}'
    + '.top p{margin:0;flex:1;font:600 12px/1.3 var(--w-body);color:var(--w-mut)}'
    + '.x{all:unset;box-sizing:border-box;width:40px;height:40px;display:grid;place-items:center;border-radius:20px;cursor:pointer;color:var(--w-mut)}.x svg{width:14px;height:14px;stroke:currentColor;stroke-width:2;fill:none;stroke-linecap:round}'
    + '.x:focus-visible,a:focus-visible,.how:focus-visible{outline:2px solid var(--w-main);outline-offset:2px}'
    + '.in{overflow:auto;overscroll-behavior:contain;padding:4px 22px 24px}'
    + 'h2{margin:0;font:600 25px/1.16 var(--w-disp);letter-spacing:-.005em;text-wrap:balance}h2:focus{outline:0}'
    + 'h2::after{content:"";display:block;width:54px;height:3px;background:var(--w-mark);margin:12px 0 14px}'
    + '.tl{font-weight:600;font-size:16px;line-height:1.4;margin:0 0 12px}'
    + 'p{margin:0 0 14px;text-wrap:pretty}'
    + '.big{margin-bottom:16px;padding:12px 14px;border-radius:12px;background:var(--w-track);font-weight:500}.big b{display:block;font:700 32px/1.1 var(--w-disp);color:var(--w-main);margin-bottom:3px}'
    + 'h3{margin:0 0 3px;font:600 13px/1.35 var(--w-body);color:var(--w-ink)}'
    + '.pf{border-top:1px solid var(--w-line);padding-top:16px;margin-top:2px}'
    + '.k{display:flex;flex-wrap:wrap;align-items:baseline;gap:2px 8px;margin:0 0 12px}.k b{font:600 15px/1.3 var(--w-body)}.k span{font-size:13px;line-height:1.35;color:var(--w-mut)}'
    + '.b{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:2px 10px;margin:0 0 9px;font-size:14px;line-height:1.3}.b i{grid-column:1/3;height:12px;border-radius:4px;background:var(--w-track);overflow:hidden}.b i u{display:block;height:100%;border-radius:4px;background:var(--w-mut);opacity:.5}'
    + '.b.us i u{background:var(--w-main);opacity:1}.b.us{font-weight:600}.b em{font:500 14px/1.3 var(--w-mono);font-style:normal}'
    + 'h3.t{margin:0 0 9px}.n{font-size:13px;line-height:1.45;color:var(--w-mut);margin:11px 0 16px}'
    + 'a.more{display:block;color:var(--w-main);font-weight:600;padding:10px 0;margin:0 0 6px;text-underline-offset:3px}'
    + '.how{all:unset;box-sizing:border-box;display:block;width:100%;text-align:center;cursor:pointer;font:600 14px/1.2 var(--w-body);border:1px solid var(--w-line);border-radius:10px;padding:13px 10px;margin-top:4px}'
    + '@media (max-width:640px){dialog{width:100%;max-width:100%;margin:auto 0 0;max-height:88dvh;border-radius:18px 18px 0 0}.in{padding-bottom:calc(24px + env(safe-area-inset-bottom))}}'
    + '@media (prefers-reduced-motion:no-preference){dialog[open]{animation:up .24s cubic-bezier(.22,.8,.3,1)}@keyframes up{from{transform:translateY(26px);opacity:0}}}';

  var bars = function (p) {
    var num = p.rows.map(function (r) { return parseFloat(r[1]); }), max = p.unit === '%' ? 100 : Math.max.apply(null, num);
    return p.rows.map(function (r, i) {
      var w = Math.max(1.5, 100 * num[i] / max);
      return '<div class="b' + (r[2] ? ' us' : '') + '"><span>' + esc(r[0]) + '</span><em>' + esc(r[1] + (p.unit || '')) + '</em><i><u style="width:' + w.toFixed(1) + '%"></u></i></div>';
    }).join('');
  };
  function card(e, how) {
    var k = KIND[e.kind], p = e.proof;
    return '<h2 id="h" tabindex="-1">' + esc(e.ask) + '</h2>' + (e.tldr ? '<p class="tl">' + esc(e.tldr) + '</p>' : '') + (e.big ? '<p class="big"><b>' + esc(e.big[0]) + '</b> ' + esc(e.big[1]) + '</p>' : '') + '<p>' + esc(e.why) + '</p><h3>How to read it</h3><p>' + esc(e.read) + '</p>'
      + '<section class="pf"><p class="k"><b>' + esc(k[0]) + '</b><span>' + esc(e.test || k[1]) + '</span></p>'
      + (p.text ? '<p>' + esc(p.text) + '</p>' : (p.rows ? '<h3 class="t">' + esc(p.title) + '</h3>' + bars(p) : '') + '<p class="n">' + esc(p.note) + '</p>')
      + (e.more ? '<a class="more" href="' + esc(e.more[0]) + '">' + esc(e.more[1]) + '</a>' : '')
      + '<h3>What it can’t tell you</h3><p>' + esc(e.limit) + '</p></section>'
      + (how ? '<button type="button" class="how">How it’s calculated</button>' : '');
  }

  var host, dlg, from;
  function build() {
    host = document.createElement('div'); host.id = 'wce-why-card';
    var s = host.attachShadow({ mode: 'open' });
    s.innerHTML = '<style>' + CARD + '</style><dialog aria-labelledby="h"><div class="top"><span class="i">' + BULB + '</span><p></p><button type="button" class="x" aria-label="Close"><svg viewBox="0 0 14 14" aria-hidden="true"><path d="M2 2l10 10M12 2 2 12"/></svg></button></div><div class="in"></div></dialog>';
    document.body.appendChild(host);
    dlg = s.querySelector('dialog');
    dlg.addEventListener('click', function (ev) {
      if (ev.target === dlg || ev.target.closest('.x') || ev.target.closest('a.more')) return dlg.close();
      if (ev.target.closest('.how')) { var f = from; dlg.close(); if (f && f.isConnected) explain(f); }
    });
  }
  /* the page's own definition of the stat: the row the icon sits in opens it when its label is tapped */
  function label(el) { return el.closest && el.closest('.rl'); }
  function explain(el) { var l = label(el); if (!l) return; var r = l.closest('.row'), n = r && r.nextElementSibling; if (!(n && n.classList.contains('expl'))) l.click(); }
  function open(key, el) {
    var e = ENTRIES[BY[key]]; if (!e) return false;
    if (!host) build();
    from = el || null;
    host.shadowRoot.querySelector('.i').classList.toggle('lt', light(document.body));
    dlg.querySelector('.top p').textContent = 'Why you should care: ' + e.name;
    dlg.querySelector('.in').innerHTML = card(e, !!(el && label(el)));
    if (!dlg.open) dlg.showModal();
    dlg.querySelector('.in').scrollTop = 0; dlg.querySelector('h2').focus({ preventScroll: true });
    return true;
  }
  /* a page whose mark colour is dark (CBB Savant's navy) gets a white bulb on it */
  function light(el) { var c = getComputedStyle(el); return !c.getPropertyValue('--gold').trim() && !c.getPropertyValue('--flag').trim() && !!c.getPropertyValue('--hue').trim(); }

  function Why() { return Reflect.construct(HTMLElement, [], Why); }
  Why.prototype = Object.create(HTMLElement.prototype, { constructor: { value: Why } });
  Object.setPrototypeOf(Why, HTMLElement);
  Why.prototype.connectedCallback = function () {
    if (this.shadowRoot) return;
    var key = this.getAttribute('k'), e = ENTRIES[BY[key]], me = this;
    if (!e) { this.hidden = true; return; }
    this.setAttribute('on', ''); this.setAttribute('data-html2canvas-ignore', '');   // `on`: the page may let a name wrap for it. A saved picture can't be tapped
    if (light(this)) this.setAttribute('lt', '');
    var s = this.attachShadow({ mode: 'open' });   // &#8288; (a word joiner) keeps the icon on the same line as the last word of the name
    s.innerHTML = '<style>' + ICON + '</style>&#8288;<button type="button" aria-haspopup="dialog" aria-label="Why you should care about ' + esc(e.name) + '" title="Why you should care">' + BULB + '</button>';
    /* the row under the icon has taps of its own */
    this.addEventListener('click', function (ev) { ev.stopPropagation(); ev.preventDefault(); open(key, me); });
    this.addEventListener('keydown', function (ev) { ev.stopPropagation(); });
  };
  customElements.define('wce-why', Why);

  function Info() { return Reflect.construct(HTMLElement, [], Info); }
  Info.prototype = Object.create(HTMLElement.prototype, { constructor: { value: Info } });
  Object.setPrototypeOf(Info, HTMLElement);
  Info.prototype.connectedCallback = function () {
    if (!this.shadowRoot) this.attachShadow({ mode: 'open' }).innerHTML = '<style>' + INFOCSS + '</style>' + INFO;
  };
  customElements.define('wce-i', Info);

  window.wceWhy = { entries: ENTRIES, by: BY, kinds: KIND, has: function (k) { return !!BY[k]; }, open: open, card: card };
})();
