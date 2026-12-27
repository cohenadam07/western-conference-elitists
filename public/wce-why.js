/* WCE's "why you should care" icon: one small mark beside every number we work out ourselves, and one card behind it that
   tells someone who has never heard of the stat why it is worth their time. (WHY-CARE.md)

     <wce-why k="nba.rapm3"></wce-why>

   `k` is the page and the stat. A stat that is not ours has no entry and the tag shows nothing, so a page can put the tag
   on every row. If this script doesn't arrive, the tag is empty and the page is as it was.

   Every number below has a source in tools/why/sources.mjs, and `npm run check:why` fails on one that doesn't, on one that
   no longer matches its source, and on a new stat nobody has said is ours or not. Say what a test showed, including when
   the stat lost. Never "beats Vegas", never "beats BPR". */
(function () {
  'use strict';
  if (!window.customElements || customElements.get('wce-why')) return;

  /* kind: ahead = tested on games it had not seen, and it helps there; back = a fair account of what happened;
     context = how hard the job was, not how well it was done.
     proof: rows are [label, value, 1 if it is ours], drawn as bars; or text alone when there is nothing to compare. */
  var KIND = {
    ahead: ['Looks ahead', 'Tested on games it had not seen'],
    back: ['Looks back', 'A fair account of what has happened, not a forecast'],
    context: ['Context', 'How hard the job is, not how well he does it']
  };

  var ENTRIES = {
    /* ---------- NBA Savant ---------- */
    'nba.rapm': {
      keys: ['nba.rapm3', 'nba.orapm3', 'nba.drapm3'], name: '3-year RAPM', kind: 'ahead',
      ask: 'Does he make his team better, or does he just play with stars?',
      why: 'Plus-minus gives all five men on the floor the same credit, so a role player beside a superstar looks great. RAPM goes through every stretch of every game, looks at the other nine players out there, and works out how much of the score was him.',
      read: '+5 means an average lineup would do about 5 points better per 100 possessions, roughly one game, with him in it.',
      proof: { title: 'Guessing how lineups would do in games it had not seen', rows: [['3-year RAPM', '.096', 1], ['One-season RAPM', '.082', 1], ['BPM, last season', '.081'], ['On/off, this season', '.049']],
        note: 'Higher is better. Every score is small because one stretch of play is short and mostly luck. What counts is the order, and 3-year RAPM came first in all 21 seasons we tested, 2005-06 to 2025-26.' },
      limit: 'It says how much he helps, not why. And when a player changes teams, it forecasts him about as well as Savant value does, not better.'
    },
    'nba.rapm1': {
      keys: ['nba.rapm1', 'nba.orapm1', 'nba.drapm1'], name: 'Season RAPM', kind: 'back',
      ask: 'How much has he helped this season alone?',
      why: 'The same idea as 3-year RAPM: take out the teammates and the opponents and see what is left. This one only looks at this season, so it notices a player who just got a lot better or worse. The price is more luck in the number.',
      read: 'Give it about 2,450 possessions, around 35 games for a starter. Before that it is more luck than player.',
      proof: { title: 'How well each one matches the same player three seasons later', rows: [['3-year RAPM', '.51', 1], ['One-season RAPM', '.33', 1]],
        note: 'Higher is better; 1 would be a perfect match. 5,023 pairs of player seasons.' },
      limit: 'When the two RAPMs disagree, lean on the 3-year one.'
    },
    'nba.value': {
      keys: ['nba.allsavant'], name: 'Savant value', kind: 'back',
      ask: 'How much would his team miss him?',
      why: 'Points per game only counts what he scores. Savant value adds up the scoring, the passing, the rebounding, the defense and how often he plays, and compares it with a back-end rotation player at his position. The answer is in points, so you can put any two seasons side by side.',
      read: '+300 means he has been worth 300 more points to his team this season than a back-end rotation player at his position would have been.',
      proof: { title: 'How much worse NBA teams were without him', unit: ' pts a game', rows: [['Worth 0 to 2 a game', '1.3', 1], ['Worth 2 to 4', '2.5', 1], ['Worth 4 to 6', '3.7', 1], ['Worth more than 6', '6.7', 1]],
        note: '2,920 times a regular missed five or more games, 1997-98 to 2025-26, with home court and opponents evened out. Only 54 of those men were worth more than 6. It uses the box score part of his value, because the rest has already seen the games he missed.' },
      limit: 'It is a total for this season, so missed games cost him. BPM did a little better on this test, and at guessing how teams will do next season (a typical miss of 2.55 points a game, against 2.77).'
    },
    'nba.onoff': {
      keys: ['nba.onoffadj'], name: 'Luck-adjusted on/off', kind: 'back',
      ask: 'Is his team really better with him, or did the other team just go cold?',
      why: 'On/off compares the score with him on the floor and with him on the bench. The trouble is that opponents sometimes just miss their threes, and he gets the credit. This version gives every opponent average shooting from three and at the line, so one cold month doesn’t make him a stopper.',
      read: '+6 means his team has been 6 points per 100 possessions better with him on the floor than without him.',
      proof: { title: 'Guessing how lineups would do in games it had not seen', rows: [['3-year RAPM', '.096', 1], ['Luck-adjusted on/off', '.049', 1]],
        note: 'Higher is better. On/off is the easier number to picture; RAPM is the better one to trust.' },
      limit: 'It can’t tell him apart from the four men he shares the floor with. That is the job RAPM does.'
    },
    'nba.shotq': {
      keys: ['nba.xefg'], name: 'Shot quality', kind: 'context',
      ask: 'Is he getting good looks, or living on hard shots?',
      why: 'Two players can both shoot 50% when one gets layups and the other takes contested jumpers. This says how an average NBA shooter would do on exactly the shots he takes, so you can see how hard his job is before you judge how well he does it.',
      read: '55% means an average shooter would have an effective field goal percentage of 55% on his shots. Read it next to shot-making.',
      proof: { text: 'We trained it on 2013-14 to 2024-25 and graded it on 2025-26, a season it had never seen. Whatever chance it gave a group of shots, they went in within 2 points of that.' },
      limit: 'It knows where he shot from and what kind of shot it was. It can’t see how close the defender was.'
    },
    'nba.shotmk': {
      keys: ['nba.shotmk'], name: 'Shot-making', kind: 'back',
      ask: 'Is he a great shooter, or does he just take easy ones?',
      why: 'A center who only dunks can lead the league in field goal percentage. Shot-making takes out how easy the shots were and leaves the part that is his touch.',
      read: '+5 means he shoots 5 points better, in effective field goal percentage, than an average player would on the same shots.',
      proof: { title: 'How much of the number to believe', unit: '%', rows: [['After 100 shots', '16', 1], ['After 530', '50', 1], ['After 1,200', '69', 1]],
        note: 'Hot and cold spells are big. It takes about 530 shots before the number tells you more about him than about luck.' },
      limit: 'It is not a forecast after a hot week. The bar is striped until he has 210 shots.'
    },
    'nba.matchup': {
      keys: ['nba.mtchc', 'nba.mtchc_score', 'nba.mtchc_create', 'nba.mtch'], name: 'Matchup difficulty', kind: 'context',
      ask: 'Does he guard the stars, or hide from them?',
      why: 'Holding a bench player to 8 points is not the same as holding a superstar to 25. This looks at who he actually guards, possession by possession, and how dangerous those players are.',
      read: 'A high percentile means his coach keeps giving him the hardest jobs.',
      proof: { text: 'Coaches decide this one, and that is why it is worth a look: it shows who they trust. It settles after about 1,500 to 1,700 matchup possessions.' },
      limit: 'It says how hard his job is, not how well he does it.'
    },
    'nba.ddiff': {
      keys: ['nba.ddiff'], name: 'Defender difficulty', kind: 'context',
      ask: 'Is he doing this against good defenders?',
      why: 'Stars draw the other team’s best defender every night, and role players get the ones left over. This is how good the men guarding him are, weighted by how long each one was on him.',
      read: 'A high percentile next to good scoring numbers means the scoring was earned the hard way.',
      proof: { text: 'It takes about 2,700 matchup possessions to settle, so early in a season it mostly tells you who he has happened to play.' },
      limit: 'It grades the defenders on their season as a whole, not on the night they guarded him.'
    },
    'nba.hunted': {
      keys: ['nba.mhunt', 'nba.mhunt_exp'], name: 'Isolation targeting', kind: 'context',
      ask: 'Do other teams go looking for him on defense?',
      why: 'In the playoffs you hear that a player is being hunted. This counts it: how often he gets isolated, compared with how often the men he guards isolate anyone.',
      read: 'Above zero, teams pick on him more than his assignments explain. Below zero, they stay away.',
      proof: { text: 'It holds up from season to season, so it is a real habit of the teams he faces. But being picked on did not mean a worse defense when we tested it.' },
      limit: 'It shows what opponents think of him. They can be wrong.'
    },
    'nba.syn': {
      keys: ['nba.syn'], name: 'Shot-making by play type', kind: 'back',
      ask: 'Is he good at the plays he actually runs?',
      why: 'An isolation is a harder way to score than a cut to the rim, so comparing raw points between the two isn’t fair. This grades him against everyone else who runs each kind of play, then counts the ones he runs most the most.',
      read: '50 is an ordinary scorer on his mix of plays. Higher is better.',
      proof: { text: 'We haven’t tested it as a forecast, so we don’t call it one. Use it to see where his points come from and whether he is good at it.' },
      limit: 'It can’t see how good the pass was that set him up.'
    },
    'nba.wpa': {
      keys: ['nba.wpa'], name: 'Win probability added', kind: 'back',
      ask: 'Does he do it when the game is on the line?',
      why: 'A basket in a tie game with a minute left matters more than one when you are up 25. This adds up how much his team’s chance of winning moved while he was on the floor, so the big moments count the most.',
      read: 'It is in wins. +2 means his team’s chances rose by two wins’ worth, over the season, with him out there.',
      proof: { text: 'It is a running total of what happened, and everyone on the floor shares it. We haven’t tested it as a forecast, so we don’t call it one.' },
      limit: 'Big moments are partly luck. For how good he is, use RAPM.'
    },
    'nba.projections': {
      keys: ['nba.projections'], name: 'Projections', kind: 'ahead',
      ask: 'What will he do from here?',
      why: 'Last season’s average is the guess everybody makes. Ours looks at three seasons, trusts each stat only as much as it has earned, allows for his age, and folds in this season a little more with every game.',
      read: 'It is his likely average per game, not his best night. Start with it when you set a lineup or make a trade.',
      proof: { title: 'Typical miss on points per game', unit: ' pts', low: 1, rows: [['Our preseason projection', '2.39', 1], ['Same as last season', '2.52'], ['Ours after 10 games', '1.90', 1], ['Season average after 10 games', '2.27']],
        note: 'Lower is better. Tested on 4,191 player seasons. The edge is small in October and bigger once games are played.' },
      limit: 'It doesn’t know about a trade, a new coach or an injury nobody has reported.'
    },
    'nba.vers': {
      keys: ['nba.vers'], name: 'Positional versatility', kind: 'context',
      ask: 'Can his coach put him on anybody?',
      why: 'A defender who can take a guard on one play and a center on the next lets a team switch everything. This measures how evenly his time is split between guards, forwards and centers.',
      read: '100 means he guards all three equally. Near 0 means one position only.',
      proof: { text: 'It settles after about 1,100 matchup possessions.' },
      limit: 'It says where he is used, not whether he holds up there.'
    },
    'nba.settle': {
      keys: ['nba.settle'], name: 'Settle points', kind: 'ahead',
      ask: 'Is this hot start real?',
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
      why: 'Great receivers, a great line and a soft schedule make any quarterback look better. Adjusted EPA goes play by play and takes out the defense, the receivers, the blocking, the down and distance, the play call and the weather. What is left is much closer to him.',
      read: 'It is in points per dropback. A starting quarterback drops back about 35 times a game, so +0.10 is about 3.5 points a game.',
      proof: { title: 'Telling you how a quarterback will do on a new team', rows: [['Adjusted EPA', '.31', 1], ['Plain EPA', '.23']],
        note: 'Higher is better; 1 would be a perfect match with his next season. 78 quarterbacks who changed teams.' },
      limit: 'Across all quarterbacks, plain EPA forecasts next season just as well (.35 each), because most of them keep the same help.'
    },
    'nfl.adjrb': {
      keys: ['nfl.epacarx'], name: 'Adjusted EPA, running backs', kind: 'back',
      ask: 'Is it the back, or is it the blocking?',
      why: 'Put an average back behind a great line and he looks like a star. This takes out the defenses he faced, his line, everyone else who blocks for him and how many men were waiting near the line, and keeps the part that is his.',
      read: 'It is in points per carry, and zero is an average back in the same spots.',
      proof: { text: 'We made up seasons where we already knew how good every back was, and had the number find them. It landed 9% closer to the truth than plain EPA.' },
      limit: 'It doesn’t forecast next season. A back’s own share of his EPA is small, and one season of it is mostly luck.'
    },
    'nfl.adjrec': {
      keys: ['nfl.epasnx'], name: 'Adjusted EPA, receivers', kind: 'back',
      ask: 'How much does he really give the offense?',
      why: 'Yards don’t tell you if a catch was on third and 12 or in garbage time. This counts what each throw to him did for his team’s chances of scoring, takes out the defense and the situation, and spreads it over every pass play he ran, not just the ones that came his way.',
      read: 'It is in points per pass play. Getting open and being thrown to counts, because a receiver nobody targets adds nothing.',
      proof: { text: 'One season matches the next at .33 for wide receivers and .38 for tight ends, where 1 would be a perfect match. Part of it is the player and a good part is luck.' },
      limit: 'His quarterback is still in it. When we took him out, the number got worse, so a great passer helps him here.'
    },
    'nfl.adjdef': {
      keys: ['nfl.covepa', 'nfl.rushepa', 'nfl.rsepa'], name: 'Points a defender saves', kind: 'back',
      ask: 'How many points does he take off the board?',
      why: 'Sacks and interceptions are rare and tackles can mean anything. This turns what a defender does, the hurries, the hits, the throws at him, the runs he stops, into points the offense didn’t get, for every play he was out there.',
      read: 'For pass rush and run stops, higher is better. For coverage, lower is better, and below zero means throwing at him cost the offense.',
      proof: { title: 'How well one season matches the next', rows: [['Pass rush', '.43', 1], ['Run stops', '.33', 1], ['Coverage', '.11', 1]],
        note: 'Higher is better; 1 would be a perfect match. Each bar is the lowest position in its group, 2013 to 2025. Coverage bounces around for everyone, so read it over more than one season.' },
      limit: 'For next season, plain pressure rate is the steadier guide (.53 or better). Use this for how much the pressure was worth.'
    },
    'nfl.adjkick': {
      keys: ['nfl.fgpax', 'nfl.fgoe', 'nfl.pepax'], name: 'Kicking over expected', kind: 'back',
      ask: 'Is he good, or were the kicks easy?',
      why: 'A kicker who only tries from 30 yards indoors can go a season without a miss. This compares every kick with what an average leg does from the same spot, so the long ones into the wind count for what they are.',
      read: 'Above zero, he is giving his team more than an average kicker or punter would.',
      proof: { title: 'How well one season matches the next', rows: [['Punters', '.13', 1], ['Kickers', '.10', 1]],
        note: 'Higher is better; 1 would be a perfect match. These are low, and that is the lesson: last year’s perfect kicker is not a safe bet.' },
      limit: 'It tells you who has kicked well, not who will.'
    },
    'nfl.adjsched': {
      keys: ['nfl.epadbadj', 'nfl.epacaradj'], name: 'Opponent-adjusted EPA', kind: 'back',
      ask: 'Did he do it against anybody good?',
      why: 'Football seasons are short, so one player can see five bad defenses while another sees five great ones. This moves his number up or down for who he faced.',
      read: 'If it is higher than his plain EPA, his schedule was harder than most.',
      proof: { text: 'It is the simplest fix we make, and the fairest one early in a season, when schedules are most lopsided.' },
      limit: 'It only fixes the schedule. Adjusted EPA also takes out his teammates, the situation and the weather.'
    },
    'nfl.value': {
      keys: ['nfl.sav', 'nfl.allsavant'], name: 'NFL Savant value', kind: 'back',
      ask: 'Who has really had the best season?',
      why: 'All-Pro votes lean on names and highlights. Savant value adds up what a man has done at his own job, in points, and holds him to the men who play the same position. A guard gets the same fair look as a quarterback.',
      read: 'It is the points he has been worth this season above a replacement at his position. More plays and better plays both push it up.',
      proof: { title: 'Our picks who made the AP All-Pro first or second team', unit: '%', rows: [['Savant value', '54', 1], ['Our old method', '38']],
        note: '2018 to 2024. The voters’ picks were never used to build it, so agreeing with them is a check, not the goal.' },
      limit: 'It is about this season only. Players who miss games fall behind, even great ones.'
    },
    'nfl.faced': {
      keys: ['nfl.sosp', 'nfl.sosr', 'nfl.sospr', 'nfl.soso'], name: 'Who he has faced', kind: 'context',
      ask: 'Has he had it easy?',
      why: 'Football seasons are short, so schedules are never even. This is how good the teams he has played were in all their other games. Check it before you believe a hot start or give up on a cold one.',
      read: 'For a man on offense, lower means tougher defenses. For a defender, higher means tougher offenses.',
      proof: { text: 'It says nothing about how he played, and it isn’t meant to. For the version that has already fixed his number for it, use Adjusted EPA.' },
      limit: 'It counts whole teams. If the other side’s best man was out that day, it doesn’t know.'
    },
    'nfl.line': {
      keys: ['nfl.linescore'], name: 'His line’s grade', kind: 'back',
      ask: 'How good is the line he plays on?',
      why: 'Linemen don’t have points or yards, so most sites say nothing about them. This grades the five of them together: how often the quarterback goes down, how often he gets hit, and how often the runs work.',
      read: '50 is an average line, and 100 is the best in the league at all three.',
      proof: { text: 'It is an average of three things that happened. We haven’t tested it as a forecast, so we don’t call it one.' },
      limit: 'It is the grade for the line, not for him, and a quarterback who holds the ball drags it down.'
    },
    'nfl.settle': {
      keys: ['nfl.settle'], name: 'Settle points', kind: 'ahead',
      ask: 'Is this hot start real?',
      why: 'Three big games can make anyone look like a star. We measured how much of each stat a player needs before it tells you more about him than about luck. Until then a mark on the bar shows where he is likely to end up.',
      read: 'Trust the mark over the bar while there is one. Stripes mean there is too little to go on yet.',
      proof: { text: 'Some numbers tell the truth fast and some don’t. A receiver’s share of the targets settles in two games. What he does with each target, in EPA, takes about 300, and nobody has seen more than 203 in a season since 2013.' },
      limit: 'It is the likely answer, not a promise. Some players really do get better.'
    },
    /* ---------- CBB Savant ---------- */
    'cbb.rating': {
      keys: ['cbb.prtg', 'cbb.prtg_o', 'cbb.prtg_d'], name: 'Player rating', kind: 'ahead',
      ask: 'Who actually makes his team better?',
      why: 'Twenty points a game on a bad team and twelve on a great one are hard to compare. The rating puts every player in Division I on one scale: how many points he adds per 100 possessions, whoever he plays with and against.',
      read: '+8 means his team is 8 points per 100 possessions better with him than with an average Division I player in his place.',
      proof: { title: 'Picking the better of two teams, a season ahead', unit: '%', rows: [['Player ratings', '84.7', 1], ['Last season’s team', '80.9'], ['Points per game', '79.5']],
        note: 'We added up last season’s numbers for the men on each roster and asked which team would be better. 3,190 teams, 2017-18 to 2025-26. A coin flip gets 50%.' },
      limit: 'It uses this season only, so it is marked unsettled until he has played 10 games.',
      more: ['#ratings/why', 'See every team and test it yourself']
    },
    'cbb.value': {
      keys: ['cbb.value'], name: 'Savant value', kind: 'back',
      ask: 'Who has earned it?',
      why: 'No votes, no hype. Savant value adds up everything a man has produced this season, scoring, passing, rebounding, defense and playing time, and holds it against the men at his position.',
      read: 'It is points above a replacement-level player at his position. The more he does and the more he plays, the higher it goes.',
      proof: { title: 'How far off it was on next season’s teams', unit: ' pts', low: 1, rows: [['Savant value', '5.9', 1], ['Points', '6.7'], ['Points + rebounds + assists', '6.7'], ['Minutes only', '7.5']],
        note: 'Lower is better. The typical miss per 100 possessions on 3,541 teams, 2016-17 to 2025-26. It beat all three in every one of the 10 seasons.' },
      limit: 'It counts what he has done. For who is best right now and what comes next, use the player rating. Just knowing how good the team was last season also did a little better (5.7).'
    },
    'cbb.rapm': {
      keys: ['cbb.rapm', 'cbb.rapm_o', 'cbb.rapm_d'], name: 'RAPM', kind: 'back',
      ask: 'Is it him, or is it his teammates?',
      why: 'A walk-on can have a great plus-minus on a great team. RAPM looks at everybody else on the floor, on both sides, and works out how much of the score was him.',
      read: '+5 means his team does about 5 points better per 100 possessions because he is out there.',
      proof: { text: 'On stretches of play it had never seen, it guessed the score better than plain on/off or the box score alone. The gap is small.' },
      limit: 'One college season is not much to go on. Treat it as a hint, and start with the player rating.'
    },
    'cbb.box': {
      keys: ['cbb.bi'], name: 'Box impact', kind: 'back',
      ask: 'What does his box score say he is worth?',
      why: 'Points, rebounds, assists, steals and turnovers don’t all count the same. This turns the whole box score into one number: points added per 100 possessions.',
      read: 'Zero is an average player. Higher is better.',
      proof: { text: 'It matches from one season to the next at .48, where 1 would be a perfect match. It reads offense far better than defense, because box scores do too.' },
      limit: 'It can’t see good defense that doesn’t end in a steal, a block or a rebound.'
    },
    'cbb.onoff': {
      keys: ['cbb.onoff_luck'], name: 'Luck-adjusted on/off', kind: 'back',
      ask: 'Is his team really better with him, or did the other team just go cold?',
      why: 'On/off compares the score with him on the floor and with him on the bench. Opponents sometimes just miss their threes, and he gets the credit. This version evens that out.',
      read: '+10 means his team has been 10 points per 100 possessions better with him on the floor than without him.',
      proof: { text: 'It is the easiest impact number to picture, and the one that jumps around most. That is why the player rating and RAPM sit next to it.' },
      limit: 'It can’t tell him apart from the four men he shares the floor with.'
    },
    'cbb.shots': {
      keys: ['cbb.xefg', 'cbb.shotmk'], name: 'Shot quality and shot-making', kind: 'context',
      ask: 'Is he a great shooter, or does he just take easy ones?',
      why: 'Shot quality is how an average player would do on the shots he takes. Shot-making is how much better he does than that. Together they split a shooting percentage into the looks and the touch.',
      read: 'High shot quality means good looks. High shot-making means he makes the hard ones too.',
      proof: { text: 'We graded it on 2025-26. Whatever chance it gave a group of shots, they went in within about 1 point of that.' },
      limit: 'It knows where he shot from, not how close the defender was.'
    },
    'cbb.faced': {
      keys: ['cbb.sos', 'cbb.def_faced'], name: 'Who he has faced', kind: 'context',
      ask: 'Has he played anybody yet?',
      why: 'One team opens with five easy home games and another flies to a tournament full of ranked teams. This is how good his opponents have been, by our own team ratings, so you know what his numbers are worth.',
      read: 'A longer bar means a tougher schedule.',
      proof: { text: 'It says nothing about how he played, and it isn’t meant to. The other bars on his card are already adjusted for it. This one shows how much there was to adjust.' },
      limit: 'It counts whole teams, not the man who guarded him.'
    },
    'cbb.settle': {
      keys: ['cbb.settle'], name: 'Settle points', kind: 'ahead',
      ask: 'Is this hot start real?',
      why: 'A college season is short, so one good week can carry a stat line for a month. We measured how much of each stat a player needs before it tells you more about him than about luck. Until then a mark on the bar shows where he is likely to end up.',
      read: 'Trust the mark over the bar while there is one.',
      proof: { title: 'How much of a three-point percentage to believe', unit: '%', rows: [['After 50 threes', '12', 1], ['After 100', '22', 1], ['After 200', '36', 1], ['After 355', '50', 1]],
        note: 'How often he shoots threes is the opposite: that settles in about 6 shots. So early on, believe the shot selection and doubt the percentage.' },
      limit: 'It is the likely answer, not a promise. Some players really do get better.'
    },
    'cbb.predictions': {
      keys: ['cbb.predictions'], name: 'Predictions', kind: 'ahead',
      ask: 'Who wins tonight, and by how much?',
      why: 'Every coming Division I game gets a score and a win chance, locked before tip and graded in public. It knows who is on each roster, who has been playing, home court, travel, and how much of a hot run was just threes going in.',
      read: 'A 75% favorite should lose one game in four. When it says 75, that is about what happens.',
      proof: { title: 'Typical miss on the final margin, 2025-26', unit: ' pts', low: 1, rows: [['Our predictions', '11.19', 1], ['The betting line', '11.17']],
        note: 'Lower is better. 4,766 games with a line. Over the last three finished seasons it picked the winner 73% of the time. Those seasons are a replay by a model built later. Games from late December 2026 on are locked before tip.' },
      limit: 'It doesn’t beat the betting line, and this season it started further behind. Don’t bet on it.',
      more: ['#predictions/accuracy', 'See the full record']
    }
  };

  var BY = {};
  Object.keys(ENTRIES).forEach(function (id) { ENTRIES[id].keys.forEach(function (k) { BY[k] = id; }); });

  /* ---------- the icon ---------- */
  var LOOKS = {
    bulb: '<svg viewBox="0 0 20 20" aria-hidden="true"><circle class="disc" cx="10" cy="10" r="9.25"/><path class="ink" d="M10 4.3a4 4 0 0 0-2.35 7.25c.45.33.7.75.7 1.25h3.3c0-.5.25-.92.7-1.25A4 4 0 0 0 10 4.3Z"/><path class="ink" d="M8.6 14.9h2.8"/></svg>',
    word: '<b>WHY?</b>',
    mark: '<svg viewBox="0 0 20 20" aria-hidden="true"><path class="q" d="M7.2 6.6c.2-1.7 1.3-2.7 2.9-2.7 1.7 0 2.9 1 2.9 2.5 0 2.3-2.8 2.3-2.8 4.4"/><circle class="dot" cx="10.2" cy="13.3" r="1.05"/><path class="rule" d="M4 17.4h12"/></svg>'
  };
  var look = function () { var l = document.documentElement.getAttribute('data-why-look'); return LOOKS[l] ? l : 'bulb'; };
  var esc = function (t) { return String(t).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/"/g, '&quot;'); };

  /* each page's own colours and type; the last value is NBA Savant's */
  var SKIN = ':host{--w-bg:var(--surface,#fff);--w-ink:var(--ink,var(--text,#191B1F));--w-mut:var(--muted,#4E535B);--w-line:var(--line,var(--border,#E1E0DC));--w-track:var(--track,#E9E8E4);'
    + '--w-main:var(--navy,var(--hue,var(--turf,#22395A)));--w-mark:var(--gold,var(--flag,var(--hue,#C2A263)));'
    + '--w-disp:var(--disp,var(--font,Georgia,serif));--w-body:var(--body,var(--font,system-ui,sans-serif));--w-mono:var(--mono,var(--fig,ui-monospace,monospace))}';
  var ICON = SKIN + ':host{display:inline-block;vertical-align:-3px;margin-left:5px;line-height:0}:host([hidden]){display:none}'
    + 'button{all:unset;position:relative;box-sizing:border-box;cursor:pointer;display:inline-flex;align-items:center;-webkit-tap-highlight-color:transparent}'
    + 'button::after{content:"";position:absolute;inset:-12px -12px -12px -11px}'
    + 'svg{width:17px;height:17px;display:block;fill:none;stroke-linecap:round;stroke-linejoin:round}'
    + '.disc{fill:var(--w-mark)}.ink{stroke:#191B1F;stroke-width:1.35}'
    + ':host([lt]) .ink{stroke:#fff}'
    + '.q{stroke:var(--w-main);stroke-width:2}.dot{fill:var(--w-main)}.rule{stroke:var(--w-mark);stroke-width:2.4}'
    + 'b{font:600 9px/1 var(--w-mono);letter-spacing:.06em;color:var(--w-ink);border:1px solid var(--w-mark);border-bottom-width:2.5px;border-radius:4px;padding:2.5px 4px 2px}'
    + ':host([word]){vertical-align:1px}'
    + 'button:focus-visible{outline:2px solid var(--w-main);outline-offset:3px;border-radius:10px}'
    + '@media (hover:hover){button:hover{filter:brightness(1.08)}}';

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
    + 'p{margin:0 0 14px;text-wrap:pretty}'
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
    return '<h2 id="h" tabindex="-1">' + esc(e.ask) + '</h2><p>' + esc(e.why) + '</p><h3>How to read it</h3><p>' + esc(e.read) + '</p>'
      + '<section class="pf"><p class="k"><b>' + esc(k[0]) + '</b><span>' + esc(k[1]) + '</span></p>'
      + (p.text ? '<p>' + esc(p.text) + '</p>' : '<h3 class="t">' + esc(p.title) + '</h3>' + bars(p) + '<p class="n">' + esc(p.note) + '</p>')
      + (e.more ? '<a class="more" href="' + esc(e.more[0]) + '">' + esc(e.more[1]) + '</a>' : '')
      + '<h3>What it can’t tell you</h3><p>' + esc(e.limit) + '</p></section>'
      + (how ? '<button type="button" class="how">How it’s calculated</button>' : '');
  }

  var host, dlg, from;
  function build() {
    host = document.createElement('div'); host.id = 'wce-why-card';
    var s = host.attachShadow({ mode: 'open' });
    s.innerHTML = '<style>' + CARD + '</style><dialog aria-labelledby="h"><div class="top"><span class="i">' + LOOKS.bulb + '</span><p></p><button type="button" class="x" aria-label="Close"><svg viewBox="0 0 14 14" aria-hidden="true"><path d="M2 2l10 10M12 2 2 12"/></svg></button></div><div class="in"></div></dialog>';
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
    if (look() === 'word') this.setAttribute('word', '');
    var s = this.attachShadow({ mode: 'open' });
    s.innerHTML = '<style>' + ICON + '</style><button type="button" aria-haspopup="dialog" aria-label="Why you should care about ' + esc(e.name) + '" title="Why you should care">' + LOOKS[look()] + '</button>';
    /* the row under the icon has taps of its own */
    this.addEventListener('click', function (ev) { ev.stopPropagation(); ev.preventDefault(); open(key, me); });
    this.addEventListener('keydown', function (ev) { ev.stopPropagation(); });
  };
  customElements.define('wce-why', Why);

  window.wceWhy = { entries: ENTRIES, by: BY, kinds: KIND, has: function (k) { return !!BY[k]; }, open: open };
})();
