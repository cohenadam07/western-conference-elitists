/* savant-paid-guide.js: what every contract number means, how to use it and what it can't tell you, in one place.

   Read by the Value tab (a stat's row, and its guide), WCE Lab (the guide beside a stat) and the AI connector
   (nba_contract_value hands these words out with the numbers). Change a sentence here and all three change.

     RULES           what to know before reading any of them
     MONEY           pay, worth, new deals: {label, unit, since, what, how, use, not}
     TEAM            team payrolls, the same shape
     per(key, card)  one stat per $1M of pay, the same shape. `card` is {label, what} from the card's own explainer, so
                     a stat is described once on the site and never twice

   tools/savant-paid/guide.mjs requires an entry for every number the site or the connector shows. */
(function (root) {
  'use strict';
  var SP = root.SavantPaid || (typeof require === 'function' ? require('./savant-paid.js') : null);

  var RULES = [
    ['The model’s view', 'Salaries are facts. Worth and new-deal prices are a model’s estimates with a known miss, so say “the model has him at”, and give the range or the usual miss. Do not call a contract good, bad, overpaid or underpaid as if it were settled.'],
    ['Worth looks back, a new deal looks ahead', 'Worth prices the play in the season shown. A new deal prices the seasons after it, with age, size and minutes in, and no missed games for anyone. A 36-year-old can be worth more than his pay today and much less on a new contract. Answer “is he earning his money?” with worth and “what should his next contract be?” with a new deal.'],
    ['Best and worst contracts', 'Say which seasons. Every season is priced by itself, by the same rule for everyone: a rookie who is not good yet is behind his pay this season, and ahead of it only in the later seasons he should be good in. “This season alone” is one season. The whole contract is every season left added up. It starts today: the rest of this season and every season after it, an extension that has not started included, on what he should be by then. Games already missed and pay already received are not in it. Give both when they point different ways, give the extension on its own when he has one waiting, and give his place among contracts paid like his: over the whole league, big deals fill both ends.'],
    ['Options', 'A season somebody can end early does not count for worth minus pay. A team option can only help the team, a player option can only cost it, and a season both sides must agree to counts as nothing. So a star’s last season on a player option adds little even when he should be worth more than it pays: he would leave.'],
    ['Stars and young players', 'New-deal and whole-contract prices give players under 27 room to grow, high-usage starters most, read from their best season of the last three as well as the latest. Every worth is priced by championships: a star’s points cost more than the same points spread over three good players, because only five can play. Carrying more of the offense than others at his position counts for a little on top, as far as he makes his shots. That is why the best players can be worth far more than the most anyone may be paid, 35% of the cap. Worth by wins, where every point costs the same, is given beside this season’s worth. This season’s worth has no room to grow in it.'],
    ['How good, how much, and for a title', 'Three questions, three numbers. “Who is better?” is points added per game: missed games don’t count against him. “Is he worth his money?” is worth, which counts only the games he has played, so a steady starter who never misses one can pass a star who does. “Who would you want to win a title?” is championship value. Never rank how good players are by worth.'],
    ['Two title numbers', 'Championship value puts every player on the same contender, so it compares players. The title chance he adds to his team is this season, on the team he has: what its chance is tonight, less what it would be without him. A star on a team out of the race adds almost nothing there, and that says nothing about him. Never add the two, and say which one it is.'],
    ['Likely ranges', 'How good he is, worth and championship value each come with a range that holds 8 in 10 players a season later. When two ranges mostly overlap, say the players are close, not that one is better.'],
    ['Two methods', 'Worth reads one rating: his box score (BPM and Savant value), then only what his lineups did beyond it (for a center, also how opponents shoot when he defends), then how often he starts. Beside it is worth by VORP alone, which reads only the box score. When the reading is “apart”, give both numbers and trust neither alone.'],
    ['Rookie and minimum deals', 'The league sets that pay, by draft slot or years of service. Good players on them always come out far ahead, so compare them with each other, not with players who negotiated.'],
    ['Missed games', 'The salary is paid either way, so games missed lower worth and every per-$1M number this season. A low number can mean he was hurt, not that he played badly: check his games. Seasons ahead are different: new deals and whole contracts forecast no missed games for anyone, so a player who is hurt often is priced as if he can play. Say so when you quote one. For “what if he had not been hurt?” there are two numbers with injuries ignored, the whole contract and this season. They are a what-if: always give the usual number beside them.'],
    ['Per $1M is about volume', 'It is a season total divided by pay. It rewards playing a lot on a small salary, so stars on maximum deals sit low against the whole league. Compare a player with the salaries closest to his (the default), and use his card for how good he is.'],
    ['Stay inside one season', 'A dollar bought more in 2005 than now, because the salary cap has grown several times over. Compare per-$1M numbers and dollar worth within a season. Across seasons, use shares of the cap.'],
    ['The season under way', 'Per $1M divides by the pay earned so far, not the full salary. Worth and how good he is count his last three seasons too, at less weight, because a few months of shooting settle little; “this season alone” is beside it.'],
    ['Below zero', 'Some counts can be negative (points against an average shooter, makes saved, on/off). A loss ranks behind every gain, by the size of the loss, since dividing it by a bigger salary would make it look smaller.'],
    ['Blank is not zero', 'A blank means the season did not track the stat, no salary is on file, or the salary was under a full season’s minimum (0.77% of the cap). Two-way contracts do not count on the cap and have no number.'],
    ['Low sample', 'Marked when less than half of the evidence on a player is his own NBA play. The rest is the average at his position, so say the number is early and give the range.'],
    ['Not in any of it', 'How good he is comes from the regular season only. A point counted about the same in the playoffs when we tested it, and from his own playoffs a new deal reads only his minutes. Nothing here knows about medical reports, how he fits a team, tax and apron costs, or money he brings in off the court.'],
    ['Not the same as GM Savant', 'GM Savant grades a front office’s decision on what was known the day it was made. Worth here is about one player’s season, and a whole contract is priced from today, so the two can disagree on the same deal, most of all on the very best players. Each prices a point on its own forecast, so those can differ too.']
  ];

  var VIEW = 'The model’s view, not a verdict.';
  var MONEY = {
    salary: {label: 'Salary', unit: '$', since: '1984-85', what: 'What his team’s books carry for him that season.', how: 'From ESPN, Basketball-Reference and Patricia Bender’s lists, compared with each other and with the CBA. The Contract tab on his card says how each one was checked.',
      use: 'The pay side of every number here.', not: 'Take-home pay, or money a former team still owes him.'},
    capshare: {label: 'Salary, share of the cap', unit: '% of the cap', since: '1984-85', what: 'His salary as a share of that season’s salary cap.', how: 'Salary ÷ salary cap.',
      use: 'Comparing pay from different years. A first-year maximum is 25%, 30% or 35%, by years of service.', not: 'His share of the team’s payroll, which usually runs well over the cap.'},
    yrsleft: {label: 'Years left on his deal', unit: 'seasons', since: 'live', what: 'Seasons left on his contract, this one included.', how: 'Counted from the contract on file. Option years count.',
      use: 'How long a team is tied to him.', not: 'Guaranteed years: an option can end the deal early. An extension that has not started is counted.'},
    moneyleft: {label: 'Money left on his deal', unit: '$', since: 'live', what: 'Salary still to come on his contract, all of this season’s included.', how: 'The seasons on file added up. Option years count.',
      use: 'The size of the commitment a team takes on in a trade.', not: 'Guaranteed money (that has its own number), or what is left to pay this season.'},
    moneysure: {label: 'Guaranteed money left', unit: '$', since: 'live', what: 'What his team has to pay him from this season on, whatever happens.', how: 'The seasons nobody can end early, plus any part of the others that is guaranteed. A player option is left out, because it is not the team’s choice.',
      use: 'What a team is stuck with at the least.', not: 'The most he can cost: a player option can add to it.'},
    yearnet: {label: 'This season alone, worth minus pay', unit: '$, + or −', since: '2005-06', what: 'What this one season of his contract gives or costs his team: what he is worth over a full season at how he is playing, less his salary for it. ' + VIEW,
      how: 'Worth over a full season less salary. Nothing from later seasons is in it, so a rookie is priced on what he is now, not on what he may become.',
      use: 'Who is earning this season’s money. The best and worst contracts, one season at a time.', not: 'His whole contract, which adds up every season left. Games he missed are not held against him here (worth minus pay does that). Men under a quarter of their team’s games have none.'},
    dealnet: {label: 'Whole contract, worth minus pay', unit: '$, + or −', since: 'live', what: 'What his contract gives or costs his team from today to its last season: what he should be worth in the rest of this season and every one after it, less what it pays, an extension that has not started included, in today’s dollars. ' + VIEW,
      how: 'The rest of this season is his worth for the games he should still play, less the pay for the games his team has left. Games already missed and money already paid count for nothing here. Each later season is the new-deal forecast for that season (level × minutes, priced by championships as worth is, with age, room to grow and the chance he is out of the league in it, with no missed games forecast for anyone, some of it (a third of next season, less further out) read from what the players most like him went on to be worth) less that season’s salary. The cap grows from the league’s projection at the same rate every year. Team options count only when they help, player options only when they hurt, partly guaranteed seasons for no less than the guarantee, each priced on how far forecasts move by then. Pay and worth are each a share of that season’s cap, put in this season’s dollars, so a later salary doesn’t count for more only because the cap is higher.',
      use: 'The best and worst contracts in the league, as contracts. Ranks run over every salary of a full season’s minimum or more.', not: 'What a trade would bring, or who is good: a short deal can’t lose or gain as much as a long one, and rookie and minimum pay is set by the league. How this season has gone so far is worth minus pay.'},
    dealworth: {label: 'Whole contract, worth', unit: '$', since: 'live', what: 'What he should be worth from today to the end of his contract, added up. ' + VIEW, how: 'His worth for the games he should still play this season plus the forecast for each season after it, each as a share of its season’s cap and put in this season’s dollars.',
      use: 'Setting beside the money left on his deal.', not: 'What he will earn, or his worth past the end of the contract. Money left has all of this season’s pay in it and option seasons are in both in full, so one less the other is not the net number.'},
    extnet: {label: 'Extension not started, worth minus pay', unit: '$, + or −', since: 'live', what: 'The part of his whole contract that has been signed and has not begun. ' + VIEW, how: 'As the whole contract, over the extension’s seasons only.',
      use: 'Judging an extension apart from the deal he is on now. Blank for everyone without one waiting.', not: 'A grade of the decision to sign it: that is what was known then, and GM Savant’s job.'},
    dealnetwell: {label: 'Whole contract, injuries ignored', unit: '$, + or −', since: 'live', what: 'What his contract would give or cost his team if nobody had lost a game hurt in the last three seasons: what he should be worth over every season left if he is healthy again, less what it pays. ' + VIEW,
      how: 'As the whole contract, with every game players lost hurt in the last three seasons played at the minutes they had been getting, and all 82 games this season for everyone. How good he is when he plays stays as it is. A player who has not played this season is taken at what next season would be worth.',
      use: 'What if he had not been hurt, or what if he gets healthy? Set it beside the whole contract: the gap is what his injuries take off.', not: 'A forecast. It came closer than the usual one for past players who were hurt and then healthy, and further off once the ones who were not are counted too. Healthy players can come out a little lower, because the league still adds up to what it is paid.'},
    worthwell: {label: 'Worth this season, injuries ignored', unit: '$', since: 'live', what: 'What this season would be worth if nobody had lost a game hurt: all 82 games for everyone, at the minutes he had been getting. ' + VIEW, how: 'As worth over a full season, except that a man whose minutes injuries have cut gets the ones he had been getting, and one who has not played yet is taken at what next season would be worth.',
      use: 'Comparing an injured player’s season with everyone else’s, at his price.', not: 'What his team has had from him (worth), or a forecast of the games he will play.'},
    worth: {label: 'Worth, missed games counted', unit: '$', since: '2005-06', what: 'What his play is worth in salary if the goal is a championship: how much likelier he makes a title, at a price that adds up to what the whole league is paid. ' + VIEW, how: 'His points a game over an average player at his position go on a contender for a full season, in place of a player any team can have for nothing (1.4 points a game under an average starter, two per 100 possessions). So minutes earn next to nothing by themselves: a player well under the average is worth little however much he plays. That number comes from winning, not from pay: when 1,761 regulars sat out, the men behind them were 1.2 per 100 under average, and teams pay as if it were about six. A man who carries more of the offense than others at his position counts for a little more, .12 of a point a game for each point of usage, which suits 1,654 contracts since 2006 best inside the little that winning allows, and only as far as he makes his shots: it fades as his true shooting falls under the average there, and is gone three points under it. Carrying less costs nothing. The title model behind championship value says how much likelier a title gets. Each point of title chance costs the same, set so the whole league is worth what the whole league is paid. A player who missed games gets the share he played. Never under the lowest full-season minimum if he played. His last three seasons count in how good he is. While a season is under way the games played count as they were and the ones left are forecast, last season’s games counting a little.',
      use: 'Whether his play is keeping up with his pay this season.', not: 'Who is better: missed games pull it down, so compare players on worth over a full season. Nor what he would sign for next (a new deal), or whether his contract is a good one (the whole contract).'},
    addpg: {label: 'Points added per game', unit: 'points a game, + or −', since: '2005-06', what: 'How good he is: what his team gains in a game he plays, over an average player at his position in the same minutes. ' + VIEW,
      how: 'His rating per 100 possessions × his minutes a game ÷ 48. The rating starts from his box score (BPM and Savant value, this season and his last three: a possession last season counts 0.3 of one now, then 0.12, then 0.05). Then it adds what his lineups did beyond what the box scores of all ten men on the floor said, over six seasons, each one back counting half, held toward nothing until there are enough possessions. Luck on threes and free throws is taken out, and half of opponents’ luck on twos away from the rim. For a center it also counts how opponents shoot when he is the one defending, against their usual. The share of games he starts adds a little. Ranked from 800 minutes on a full season’s footing, past seasons counted.',
      use: 'Who is better. This is the ranking of players, and it does not punish missed games.', not: 'How much he has given his team so far (worth), or a gap between neighbors: the likely range is wide, so players a few places apart are close to even.'},
    titleodds: {label: 'Championship value', unit: 'points of title chance, + or −', since: '2005-06', what: 'How much likelier a contender would be to win the title with him in place of an average player at his position. +15 means a team with a 12% chance would have about 27%. ' + VIEW, how: 'His rating per 100 possessions over the average at his position × the minutes he would play in a playoff game (from his minutes, his games and how good he is) = points a game. Those go through GM Savant’s title model on the eight strongest teams of each of the last ten finished seasons, and the change in title chance is averaged.',
      use: 'Who moves a good team closest to a title. Best for comparing stars, and stars with good starters.', not: 'What he should be paid, or his own team’s title odds: a weak team gains less from the same player. It does not know fit, matchups or who is hurt today.'},
    homeodds: {label: 'Title chance he adds to his team', unit: 'points of title chance, + or −', since: 'live', what: 'His own team’s chance of this season’s title as things stand, less its chance without him the rest of the way. ' + VIEW,
      how: 'Each team’s strength from here is its point margin so far (who and where it played taken out), leaning on its players’ ratings from last season until there are enough games. Men who missed time and are back count in full; men listed out count from the day ESPN lists. The rest of the schedule, the play-in and every series are then played 20,000 times. Without him, his team is worse by what teams have really lost when a man with his rating and minutes sat.',
      use: 'How much this season’s race hangs on him.', not: 'Who is better (points added per game) or who would help a contender most (championship value): it depends on his team, so a star on a weak one is near zero. It does not know trades to come, matchups or how a team would adjust. In 20 past seasons, 28 games in, favorites won 10 titles where this said 8 or 9.'},
    worthvorp: {label: 'Worth, by VORP', unit: '$', since: '2005-06', what: 'The second opinion: worth with VORP alone, a box-score rating, in place of our rating. ' + VIEW, how: 'As worth, with VORP, put on the same scale, for how good he is.',
      use: 'A check on worth. Close together, trust them more. Far apart, say both.', not: 'A better number than worth. Teams pay by the box score about as closely as by worth, but worth tells the next season’s results better.'},
    worthfull: {label: 'Worth over a full season', unit: '$', since: '2005-06', what: 'What he would be worth if he played all 82 games at the level and minutes he plays now, and so did everyone else. ' + VIEW, how: 'As worth, with every player’s minutes and points put on 82 games. The price of a title chance is set again, so the league still adds up to what it is paid. A man who rarely misses a game can come out a little under his worth.',
      use: 'Comparing players at their price with missed games taken out. Set it beside worth, which is what he has delivered.', not: 'What his team has had from him, or what he will sign for. On 1,522 past contracts it came as close to the next salary as worth (an average miss of 3.3% of the cap for both), and no closer for men who missed three games in ten. No one under a quarter of his team’s games is ranked.'},
    worthnow: {label: 'Worth, this season alone', unit: '$', since: '2005-06', what: 'Worth on that season’s play and nothing before it. ' + VIEW, how: 'As worth, without his past seasons in how good he is.',
      use: 'How much of his worth is this season and how much is his record.', not: 'A settled number early in a season. A hot or cold month moves it a lot.'},
    surplus: {label: 'Worth minus pay', unit: '$, + or −', since: '2005-06', what: 'What his play was worth less what he was paid. ' + VIEW, how: 'Worth − salary.',
      use: 'Who gives a team the most beyond his salary. A gap smaller than the usual miss is too close to call.', not: 'The contract as a whole: it is this season only. Nor skill. Rookie and minimum deals fill the top because the league sets that pay, and an injured star sits at the bottom.'},
    surplusrank: {label: 'Rank by worth minus pay', unit: 'place', since: '2005-06', what: 'His place in the league by worth minus pay, 1 being the most.', how: 'Among every salary of 0.77% of the cap or more that season, players who never played included.',
      use: 'Where his contract stands this season.', not: 'A ranking of players.'},
    reading: {label: 'How to read his gap', unit: 'word', since: '2005-06', what: 'Whether worth minus pay means anything: “gap” is bigger than the model’s usual miss, “even” is inside it, “apart” means the two methods disagree.', how: 'The usual miss grows with worth, from about 0.7% of the cap at the bottom to 11.9% at the top, measured on real contracts. “Apart” is more than 5% of the cap between the two methods, or one on each side of his pay.',
      use: 'What to say first. “Even” is “too close to call”; “apart” is “our two methods disagree”.', not: 'A grade on the player, or on the team that signed him.'}
  };
  [1, 2, 3, 4, 5].forEach(function (n) {
    MONEY['deal' + n] = {label: n === 1 ? 'Worth next season' : 'New ' + n + '-year deal, a year', unit: n === 1 ? '$' : '$ a year', since: 'live',
      what: (n === 1 ? 'What a new one-year deal from next season would be worth.' : 'What a new ' + n + '-year deal from next season would be worth, a year.') + ' ' + VIEW,
      how: 'How good he should be × how much he should play, priced by championships: how much likelier he makes a title on a contender' + (n === 1 ? '' : ', averaged over the ' + n + ' seasons') + '. Built on his stats over up to eight seasons (a full season counts for more than a short one), every other stat on file over his whole career at a small weight each, 3-year RAPM, age, height, minutes, draft slot for his first three seasons, and how his minutes changed in his last three playoffs. No missed games are forecast for anyone, so it is what he is worth when he can play. Players under 27 get room to grow, and past 30 the best hold on longer than the rest. A third of next season’s price, and less of each one after it, comes from a second model that reads what the players most like him went on to be worth. Each season is priced at the cap it will be played under: the league’s projection, then the same growth every year.',
      use: 'What to offer him, with the range beside it: 1 in 10 players forecast like him landed under the low end and 1 in 10 over the high end.',
      not: 'What he will sign for: rules, agents and other bidders decide that, and a new contract can’t start above 35% of the cap (or 5% more than his last salary, if that is higher).' + (n === 1 ? '' : ' Not the whole deal either: multiply by ' + n + ' for the total.')};
  });
  MONEY.nextmin = {label: 'Minutes next season, forecast', unit: 'minutes', since: 'live', what: 'Minutes a game next season, when he can play.', how: 'From his minutes in the games he could play over three seasons, age, level, size, every stat on file over his whole career at a small weight each, and how his minutes changed in his last three playoffs. Past 34 a game only part of what that says counts, as it has for past stars. No missed games are forecast for anyone. The chance he is out of the league or loses his place is inside it, so most read a little under what they play now.',
    use: 'How much of a new deal’s price is playing time.', not: 'A forecast of how many games he will play.'};
  MONEY.nextlvl = {label: 'Level next season, forecast', unit: 'points per 100 possessions', since: 'live', what: 'How good he should be next season against the average player at his position.', how: 'A regression on his stats over up to eight seasons (a full season counts for more than a short one, by how much luck is in each stat) and, at a small weight each, every other stat on file over his whole career, taught on how well teams did with each player on the floor.',
    use: 'The skill half of a new deal’s price. 0 is an average player at his position; about 20 players a season are forecast at +3 or better.', not: 'A BPM or an on/off: it is a forecast that uses both.'};
  var MOVES = {
    age: ['Age', 'Against the same player at 27'],
    titles: ['Priced by championships', 'What pricing by title chances adds to pricing by wins. It adds for the best players, because only five can play, and takes a little off everyone else'],
    floor: ['Beyond his box score', 'How his team does with him on the floor, teammates and opponents held equal (RAPM), against players with stats like his'],
    health: ['Coming back from a tear', 'What playing a little below himself the season after a torn ACL, Achilles or knee tendon takes off. Missed games themselves are not forecast. It never adds'],
    playoffs: ['Playoff minutes', 'How his minutes changed when the playoffs started, over his last three, against no change'],
    height: ['Height', 'Against the average height at his position'],
    draft: ['Draft slot', 'Against a No. 30 pick. It fades out after his third season']
  };

  var TEAM = {
    payroll: {label: 'Payroll', unit: '$', what: 'Every salary the team’s books carry that season, waived players still being paid included.', how: 'Added up from the salaries on file. Blank when one is missing.', use: 'Who spends the most.', not: 'Cash paid out, or the luxury tax on top.'},
    payshare: {label: 'Payroll, share of the cap', unit: '% of the cap', what: 'Payroll as a share of that season’s salary cap.', how: 'Payroll ÷ salary cap.', use: 'Comparing spending across years.', not: 'A limit: most teams run over 100%.'},
    overtax: {label: 'Payroll over the tax line', unit: '$, + or −', what: 'Payroll, as the luxury tax counts it, minus the tax line. Below zero is room under it.', how: 'Payroll − tax line.', use: 'Which teams pay tax, and how close the rest are.', not: 'The bill itself, which grows faster than the overage.'},
    taxbill: {label: 'Luxury tax bill', unit: '$', what: 'What the team owed in luxury tax. Finished seasons only.', how: 'The reported bill where there is one, else worked out from the CBA’s rates.', use: 'The real cost of a payroll: add it to payroll.', not: 'A forecast for the season under way.'},
    deadcap: {label: 'Dead money', unit: '$', what: 'What the books still carry for players the team has waived. The season under way only.', how: 'Waived players’ charges added up.', use: 'How much of a payroll buys nobody on the floor.', not: 'Money for injured players, who are still on the team.'},
    payperwin: {label: 'Payroll per win', unit: '$', what: 'Payroll divided by wins. While a season is under way, the part of the payroll paid so far.', how: 'Payroll ÷ wins.', use: 'How much each win cost.', not: 'How well a team is run. A bad, cheap team can look thrifty.'}
  };

  // ---- one stat per $1M -------------------------------------------------------------------------------------------
  var VOLUME = ['Who gives the most of it for the money, among players paid about the same.', 'How good he is at it. Minutes count as much as skill.'];
  var TRIES = ['How many tries his pay buys.', 'Makes, or whether they were good shots. Read it beside the percentage on his card.'];
  var ROLE = ['The job he does for his pay.', 'Good or bad. It says how he is used, and his coach decides much of that.'];
  var TIME = ['How much of the season his pay buys.', 'How well he played in it.'];
  var ABOVE = ['Shooting skill and volume together. Zero is an average shooter, so any plus is a gain.', 'All of his scoring: an average shooter who scores a lot shows zero here.'];
  var SAVES = ['Defense on shots, for the money. Zero is what those shooters usually make.', 'All of his defense. It moves a lot from year to year, and depends on whom he guards and who is behind him.'];
  var BOX = ['All-around production for the money, from the box score. Zero is an average player for the BPM kinds.', 'Defense that never reaches a box score. It is a rating turned into a season total, not something counted.'];
  var FLOOR = ['How his team did with him on the floor, for the money.', 'His own doing alone: the players he shares the floor with are in it. RAPM takes them out.'];
  var RAPM = ['What he adds for the money with teammates and opponents held equal.', 'A precise number. One season of RAPM has a wide range, which his card gives.'];
  var LOOKS = ['How good his shots are, times how many he takes: what an average shooter would get from them.', 'What he made. The gap between the two is his shot-making.'];
  var MOMENT = ['How much he moved games that were in doubt, for the money.', 'A skill that carries over. It depends on how many close games his team plays.'];
  var BAD = ['The cost side: how many of these come with his pay.', 'A ranking. More is worse, and players who handle the ball most have the most, so it is shown without a color.'];
  function list(s) { var o = {}; s.split(' ').forEach(function (k) { o[k] = 1; }); return o; }
  var GROUPS = [
    [list('tp3a fta rimfreq pntfreq midfreq c3rate trfreq pu_fga pu_3pa cs_3pa ltc_freq selfcr pb75'), TRIES],
    [list('usg mi48 tch75 fct75 top75 dpt elb75 post75 pnt75 pass75 drvpass drv bsh75 bshrej bshrs bss75 bssroll bsspop bssslip bssghost swr mhunt mhunt_faced mhunt_exp bsdhov bsdhun bsdhsw bsdsdrop bsdssw bsdsbl rebdef75 rebch75 rimc75'), ROLE],
    [list('mpg avail startp closep q4sh'), TIME], [list('ts efg shotmk nfgx n3px'), ABOVE], [list('rim oppfg dfgall dfg3 dfg2 dfg10 dfg15'), SAVES],
    [list('gmsc ws48 bpm obpm dbpm vorp'), BOX], [list('onoff onoffadj onoffo onoffd'), FLOOR], [list('rapm1 orapm1 drapm1'), RAPM], [list('xefg nxfg'), LOOKS],
    [list('wpa lev levo levd levob levsh levcr levrb levto'), MOMENT]
  ];
  // what one stat needs said that its group doesn't
  var ALSO = {
    asttov: 'Assists minus turnovers, so it can fall below zero for finishers.', selfcr: 'It counts shots taken with a defender within 4 feet, not shots he made for himself.', usg: 'Shots, trips to the line and turnovers added up.',
    dfg3: 'The noisiest one here: whether opponents’ threes go in is mostly their luck.', dfg15: 'Noisy: long jumpers are mostly the shooter’s luck.', levto: 'Almost always below zero. Closer to zero is better.',
    mhunt: 'Above zero, offenses went at him more than his assignments explain.', rebch75: 'Chances, not rebounds.', rimc75: 'Shots he defended there, whether or not they went in.', boom: 'Against his own average, so a role player can have many.',
    xefg: 'A model’s guess for the shots he took.', nxfg: 'The NBA model’s guess for the shots he took.', ptsc75: 'A point he assisted counts in full for him and for the scorer, so players’ totals overlap.', astpts75: 'The scorer gets these points too, so players’ totals overlap.',
    pga75: 'The scorer gets these points too, so players’ totals overlap.', scrpts75: 'The scorer gets these points too, so players’ totals overlap.', stk75: 'Steals plus blocks. Do not add it to either.', closep: 'Only games within 10 points with five minutes left count.',
    vorp: 'Already a season total against a replacement player, not an average one.', gmsc: 'Hollinger’s Game Score added up over his games.', ws48: 'Win shares: a share of his team’s wins, so it is easier to earn on a good team.'
  };
  // how the count is rebuilt from the card, by savant-paid.js kind
  var HOW = {
    p75: '{L} × his possessions ÷ 75', pg: '{L} × his games', n: 'his season’s own count, the one behind {L}', sum: '{L}, already a season total', pct: '{L} × his {of}', pmin: '{L} × his minutes', x: '{L} × his {of}',
    x100: '{L} × his matchup possessions ÷ 100', pts: '2 × {L} × his {of}', over: '2 × ({L} − the league’s) × his shooting attempts', r48: '{L} × his minutes ÷ 48', p100: '{L} × his possessions ÷ 100', save100: '−{L} × his possessions ÷ 100',
    save: '−{L} × the shots he defended', share: '{L} × his {of}', tr: '2 × {L} × his transition shots', plays: 'his shooting attempts + turnovers', ato: 'his assists − turnovers'
  };
  // what a share or an average is a share or an average of
  var OF = {tp3: 'threes taken', tp2: 'twos taken', ft: 'free throws taken', p3pt: 'points', ppaint: 'points', pmr: 'points', uast: 'made shots', uast3: 'made threes', startp: 'games', closep: 'close games', boom: 'games', bust: 'games', ftrbl: 'games',
    rimfreq: 'shots', pntfreq: 'shots', midfreq: 'shots', ltc_freq: 'shots', trfreq: 'shots', blka: 'shots', nxfg: 'shots', nfgx: 'shots', xefg: 'shots', shotmk: 'shots', rimfg: 'shots at the rim', pntfg: 'short mid-range shots', midfg: 'mid-range shots', ast_rim: 'makes at the rim',
    c3rate: 'threes taken', n3px: 'threes taken', c3pct: 'corner threes taken', ab3pct: 'above-the-break threes taken', pu_efg: 'pull-up shots', pu_3p: 'pull-up threes taken', cs_efg: 'catch-and-shoot shots', cs_3p: 'catch-and-shoot threes taken', ltc_efg: 'late-clock shots',
    wo3p: 'wide-open threes taken', op3p: 'open threes taken', tg3p: 'contested threes taken', dpt: 'touches', postpts: 'post touches', elbpts: 'elbow touches', drvpts: 'drives', drvfg: 'shots on drives', drvft: 'drives', drvpass: 'drives', drvast: 'drives', drvtov: 'drives', astpass: 'passes',
    bshrej: 'ball screens used', bshrs: 'ball screens used', bssroll: 'ball screens set', bsspop: 'ball screens set', bssslip: 'ball screens set', bssghost: 'ball screens set', boxtm: 'box outs', livetov: 'turnovers', stlint: 'steals', blkret: 'blocks',
    bsdhov: 'screens defended on the ball handler', bsdhun: 'screens defended on the ball handler', bsdhsw: 'screens defended on the ball handler', bsdsdrop: 'screens defended on the screener', bsdssw: 'screens defended on the screener', bsdsbl: 'screens defended on the screener'};
  var DRIVES = list('drvpts drvfg drvft drvpass drvast drvtov');
  function cap1(t) { return t.charAt(0).toUpperCase() + t.slice(1); }

  /* One stat per $1M, or null for a stat that has no such number (`why` says why). card: {label, what, first}. */
  function per(k, card) {
    var q = SP.spec(k);
    if (!q || !SP.counts(k)) return null;
    card = card || {};
    var g = q.bad ? BAD : (GROUPS.filter(function (x) { return x[0][k]; })[0] || [0, VOLUME])[1], L = card.label || k, short = SP.SHORT.stats.indexOf(k) >= 0;
    return {label: cap1(q.what) + ' per $1M', unit: q.what + ' per $1M of pay', since: card.first > '1984-85' ? card.first : '1984-85',
      what: cap1(q.what) + ' for each $1M he was paid.' + (card.what ? ' It comes from ' + L + ' on his card. ' + card.what : ''),
      how: 'His season total ÷ his salary in millions. The total is ' + HOW[q.kind].replace('{L}', L).replace('{of}', OF[k]) + '. While a season is under way, for each $1M paid so far.',
      use: g[0], not: g[1],
      also: (ALSO[k] || '') + (q.signed && !/zero/i.test(g[0] + g[1] + (ALSO[k] || '')) ? ' Below zero is a loss.' : '') + (DRIVES[k] ? ' Left out of seasons where the NBA’s two drive tables disagree.' : '') + (short ? ' From 2002-03 to 2006-07 some games’ play-by-play is missing, so the count runs short.' : '') || null,
      signed: q.signed, more_is_worse: q.bad};
  }
  /* Why a stat on the card has no per-$1M number, in a sentence; null when it has one. */
  function why(k, labelOf) {
    var s = SP.STATS[k];
    if (!s || SP.counts(k)) return null;
    if (s[0] === 'same') return 'It is the same count as ' + labelOf(s[1]) + ', so ask for that one.';
    return SP.WHY[s[1]] + ', so dividing it by pay means nothing. The Value tab ranks it against players paid like him instead.';
  }
  function trim(o) { if (o.also) o.also = o.also.trim(); return o; }

  var api = {RULES: RULES, OF: OF, HOW: HOW, ALSO: ALSO, GROUPS: GROUPS, MONEY: MONEY, TEAM: TEAM, MOVES: MOVES, VIEW: VIEW, per: function (k, c) { var o = per(k, c); return o && trim(o); }, why: why};
  root.SavantPaidGuide = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(typeof window !== 'undefined' ? window : globalThis);
