# College Basketball Savant 1.7.0

## Player rating (1.10.0, Dec 27, 2026; Adam picked "Beside Savant value, as its own stat")

How many points per 100 possessions better than an average D1 player a man makes his team, at any position, split into
offense and defense that add up to it. Stats `prtg`, `prtg_o`, `prtg_d`; the Player ratings page (`/cbb-savant#ratings`, where
the Leaders tab opens); a tile and "What his rating is made of" on the card; Leaders, the Lab and the connector,
which says what it is and when to use it (`RATING_GUIDE`, api/_value-guide.js; Adam, Dec 27). Savant value, the All-Savant Teams and every past honour are untouched.

- **Code:** `pipeline/college/player_rating.py` (its docstring is the method), weights in `seed/player_rating.json`.
- **Always against all of D1** (`C.POOL`).
- **This season only** (Adam, Dec 27: "I don't like that it leans on last year. Could we just have it be unsettled?"). A first version
  blended in up to 700 possessions of last season. Leaving it out costs, on the next two weeks' games and in points a game: .6 to .7 in
  mid-November, .3 on Dec 1, .2 through December, .15 in January, under .1 from February; and .06 on the whole next season (12.28 against
  12.22, worse in 9 of 10 seasons). Team strength leaves last season out too: `ratings.own` puts one average game of doubt in its
  place until game 13, which halves the cost of the first two weeks. The site's own team ratings keep their prior. Recruiting stars stay, less
  the more he plays: without them the first week is .35 worse, and from January nothing changes.
- **Unsettled under 10 games** (`C.GAMES_SETTLE`, one test for every page: `unsettled()` in `public/savant-cbb.js`). Regulars of nine
  seasons, against their own rating at season's end: typically 3.2 points off after 2 games, 2.3 after 5 or 6, 1.7 after 10 (77% within 2),
  1.3 after 13 to 15. "Likely to settle at" is his games of it and two of the average (`C.GAMES_PULL`).
- **A rate, not a total.** A man at 55% of the minutes can rank above a star at 90%, so the page ranks only men on at
  least half their team's minutes (`RATED_SHARE`, savant-cbb.js; the page and the connector share it) and shows each man's share. Minutes and usage are already in
  the rating; adding more of either gains .003 at best over ten seasons.
- **Tests** (weights from earlier seasons only, next season's games by who played, nothing else known; average miss in
  points per 100, 2025-26 / 2026-27 through Dec 23): this 12.64 / 13.12; our own stand-in for EvanMiya's published recipe
  12.93 / 13.47; team net rating alone 13.14 / 13.87; RAPM 13.17 / 13.98; Savant value's rate 13.53 / 14.34; box impact
  13.65 / 14.59; points 14.09 / 15.01. BPR itself was never read (the site's terms bar it): never write that we beat it.
- **The trap found on the way:** crediting a program's strength to every man on the team halves what the men who made it
  are worth, and rates a man leaving a weak team about 4 points too high. Only men with no season behind them get it.
- **Fans** (every qualified player, ties at 15th counted in)**:** 46 of the 91 AP All-Americans of 2020-21 to 2025-26 are in its top 15 that
  season (Savant value: 37; the rating times possessions, the Top 20 page's list: 53).
- **Why it matters** (`#ratings/why`; Adam, Dec 26: sites "don't really explain why you should care"). `rating_proof.py` guesses every team
  from its men's ratings the season before and who played, beside points per game and last season's team. Over 3,190 teams, 2017-18 to
  2025-26, with weights from earlier seasons only: the better of two teams 84.7% of the time (points 79.5, last season's team 80.9), typical
  miss 5.88 per 100 (8.25, 7.14). 2026-27 through Dec 23: 84.7%, 6.18. It runs .5 low on freshmen, .3 high on juniors and seniors and 1.3 high on
  top-tenth men on weak teams; transfers and positions are too close to call. `rating.mjs` fails if a sentence on the page stops being true.
  `rating-proof.json.gz` is rebuilt once a summer (`rating_proof.py build DIR`, after `player_rating.py fit`), `rating-proof-now.json.gz` every refresh.
- **Known soft spots:** defense beyond steals, blocks and rebounds; high-usage guards run about half a point high; it is
  low on one-year scorers who pass and defend little (Dalton Knecht 2023-24 is 47th of the men who played half their team's minutes; he was 120th while his Northern Colorado season counted).
- **Shipped** on Adam's go, Dec 27, 2026 (PR 361), after 1.9.0, with the 15 finished seasons rebuilt in the same change (`build.py --revalue`,
  cbb-bundles as COLLEGE_HOME, no raw data) and a refresh for the season in progress. It and `college_value.py` share features: a change to Savant
  value's features, settle points or positions means `player_rating.py fit` again. Each summer: `fit DIR`, then `rating_proof.py build DIR`.

### The tabs, and the lists (Dec 29, 2026; in review)

Adam, Dec 28: "kill all savant and use our new ratings for best seasons so far", and "follow logic on how to organize each tab and then each tab within
each tab". Dec 29, after going through the preview beside the live page: the best seasons are "just called savant value", the ratings say
"(predictive)", the teams come from "a best seasons metric ... compared to their own position", and Compare stays a tab. Later that night: "instead of
saying All American so far, can we just say All Savant so far", with a Player of the Year. Each page is a tab, then
a question. The one table they all come from is `TABS` in `05h-lists.js`:

| Tab | Inside it, in order | The question |
|---|---|---|
| Leaders | Player ratings `#ratings` | Who's the best? |
| | Savant value `#savant-value`, `#savant-value/position` | Who's having the best season? |
| | All-Savant `#all-savant` | Who's the best at each position? |
| | Stat leaderboard `#leaders`, `#leaders/<stat>` | Who leads in what? |
| Teams | Team ratings `#teams` | Who's the best team? |
| | How they play `#teams/style` | How do they win? |
| Predictions | Games `#predictions` | Who wins next? |
| | How accurate? `#predictions/accuracy` | How good are we? |
| Compare | `#compare/<id>/<season>/<id>/<season>` | any two player seasons, one man's own two included |

- **A player** has Overview, Shooting, Games and Career; **a team** has Overview, Lineups and How they play (`PTABS`, `TTABS`; `#player-<id>/<season>/<tab>`).
  Changing the season keeps the tab. The home screen is the CBB Savant name: top teams, Savant value, the All-Savant first team, the player
  ratings (predictive), RAPM and box impact leaders, the next games.
- **Old addresses.** `#top-20` and `#best-seasons` are sent on to Savant value, `#all-americans` (Dec 29, 2026 only) to All-Savant, `#teams/schedule` to Team ratings
  (`MOVED`). Every other old address still opens its page.
- **The older All-Savant Teams are off this page.** The tab of that name picks by the new Savant value at each position, for the country or any
  conference and class together (`allAmericans(doc).cut(conf, cls)`). The connector's
  `cbb_all_savant_team` uses the same code (see "Who reads it" below).
- **The Player of the Year** (`playerOfYear`) is the most Savant value in the country, at any position, so it is not measured from his own position the way the teams are.
  One winner (Adam, Dec 30, 2026, on a few hours of co-winners: "We can't be having co winners every year"). When others are within 3% of the top total it goes to whoever of them was
  better per possession, by one rule for every season, conference and class, and the card says so. Close so far: 2018-19 (Williamson over Winston), 2020-21 (Garza over Mobley)
  and 2022-23 (Edey over Nowell and Jackson-Davis). Only a near-perfect tie is shared, totals less than 1 point apart: Murray and Tshiebwe in 2021-22 (271.9 and 271.6).
  A check, never a target: the Wooden winner is first in 3 of our 14 finished seasons with one, and in the top five in 11.
- **Who do they slow down?** (`slowCard`, `05t-night.js`; `pipeline/college/next_matchups.py`): points and shots against each position beside each man's usual, on a team's How they play tab and under
  What he was up against. Only what repeated is shown: a defense changes who gets shots, it does not make one position miss more (`research/cbb-next/matchups/RESULTS.md`).
- **Accolades** (`public/cbb/accolades.json.gz`): run `node tools/savant-cbb/accolades.mjs` when a season ends or a finished one is rebuilt; a check fails until then. NBA player pages (`collegeHonours` in `scripts/lib/player-pages.mjs`) and NBA Draft Savant (`cbbHonours`) show the same All-Savant honors from this file, for finished seasons and without the AP's; its `short`, `conf` and `conf27` hold their words. `honours.json`, `allsavant/` and `draft_honours` in `links.json` go by the older value and no page reads them.
- **How a season finished** (`public/cbb/finish/<season>.json.gz`): when a season ends, run `python3 pipeline/college/finishes.py pull <season>` (ESPN's tournament games and records, then every season rebuilt and checked). `seed/vacated.json` is typed from the NCAA's Division I records book: look for new rows each summer. `tools/savant-cbb/finishes_check.py` compares every result with CBB Coaching Savant's, which come from Wikipedia's brackets; its `KNOWN` list is where Coaching Savant is the one that is wrong.
- **What each tournament game was** (`public/cbb/rounds/<season>.json.gz`, "Sweet 16" or "Big Ten final" on the game lists): written with the finishes, from the bracket and ESPN's note, which have to agree. While a season is on, the nightly build writes it from the notes alone (`finishes.live_rounds`).
- **Real awards** (`public/cbb/awards.json.gz`): add the season to `tools/savant-cbb/awards-src.json` (the NCAA's Award Winners book, and ESPN's own list by player id) and each league's Player of the Year to `conference-poy.json`. All-conference teams and the leagues' other awards: `python3 pipeline/college/conference_awards.py pull <season>` (Wikipedia, about ten articles a minute), type the lists it lacks or disputes from the leagues' announcements into `pipeline/college/seed/conference_award_books.txt`, then `python3 pipeline/college/conference_awards.py read` and read every line it prints. Then run `node tools/savant-cbb/awards.mjs`. Kept apart from `accolades.json.gz`, which the connector, the NBA pages and Draft Savant read: those show our All-Savant honors only. `tools/savant-cbb/finishes.mjs` fails when a finished season lacks any of these files.
- **Stat titles** (`public/cbb/titles.json.gz`): add the season's NCAA champions to `tools/savant-cbb/ncaa-leaders.json` (the Records book, Annual Individual Champions), then run `node tools/savant-cbb/titles.mjs`. Conference titles are worked out from the game logs by the NCAA's rules; rerun it after a finished season is rebuilt. Its rules and the cases it leaves open are at the top of the script.
- **Back to where you were** (`05p-back.js`): every page opened is a stop with its menus, its open rows and how far down it was. The pill at the top, and the browser's
  own Back, bring all of it back, after a reload too.
- **A night against his usual** (`against`, `05r-games.js`): a row of the game log opens on that game beside the average of his other games against D1 teams this season. It takes 3.
  Every number of that night has a page of its own (`#night-<season>/<game>/<player>`, `night` and `gameScores`, `05t-night.js`): his usual, where the night ranks among his games, his game score, the
  team with him on the floor and off it, and what the other defense is good at.
  **Splits** come from the pipeline (per 70 or 100) or from the game log (`logSplits`: result, margin, the opponent's defense, lately, days off, starter or bench; per 40 minutes, because the log has no possessions).
- **On/off is a card, not a percentile** (Dec 29, 2026). The top 100 men by player rating have a median of 201 possessions off the floor so far this season, 33 of the 100 have a
  negative on/off, and two halves of a season agree at about .08. The card says what happened and how far luck alone could move it (`onOffMargin`: 90%, 1.17 points a possession,
  measured on 759,390 of them; resampling whole games of 919 men gave the same width), and sends the reader to RAPM. The parts of on/off get no bars either.
- **Ages.** T-Rank's file has no birthdate for most newcomers, and many of the ages on file since 2018-19 are stand-ins: exactly .30, an October 15 birthday, for 9% that season, 45% in 2022-23 and 71% in 2025-26.
  `ageOf` leaves those out. Where no birthday is on file the profile says "About 19" (`roughAge`): 19 as a freshman, a year older for every year in college, with a tiny icon that says so (`ageLine`; a real age has none). On 4,171 men whose birthdays are on file it is within a
  year 94% of the time (Dec 30, 2026). It is his class again, so it is only shown: no pool, filter or stat may read it, and `notes.mjs` fails if one does. ESPN lists birthdates for about 3% of players, school rosters for
  none, and the sites with more forbid copying them. "Same class" replaced "Same age" as a pool.
- **Teams** is one wide table on a computer, its columns in named groups; a phone shows one group at a time, picked from the title (`TC`, `TV` in
  `05i-teams.js`). A check fails if a number is in no group. **Gap** is how many places higher we have a team than the betting market does
  (`withMarketGap`, `public/savant-cbb.js`), among teams with a closing line. It is in places because the market's ratings sit closer to the middle (their
  spread is about four fifths of ours), so in points we would look higher on nearly every good team.
- **"Opponent adjusted"** is said wherever a number is: the team tiles and table, the player ratings, the percentile rows (`adjWord`).
- **Every stat opens** on what it is, how it is worked out, from when and from where (`exRow` for rows, `kpiName` for tiles, `05m-explain.js`; the words are the
  registry's). The light bulb is still why it matters.
- **A roster shows a rating for every man who has one.** It used to leave out anyone on under half his team's minutes (5 of Arizona's 10 on Dec 29) and anyone
  past the 13th man. Now a man who isn't ranked shows his number with his share of the minutes, and a man with none says "Hardly played".
- **Career** draws his rating, his Savant value, his shots and twelve parts of his game by season, and what moved his rating since last season
  (`05n-career.js`). It loads his other seasons only when the tab is open.
- **Small print** is behind an "i" beside a card's title (`tuck`, `05h-lists.js`; Adam, Dec 28: "a lot of like fine text I think we should eliminate or
  hide"). What a reader must not miss carries the class `keep` and stays out: a small sample, a stat not tracked, the pool the percentiles are ranked
  in. A new note in a card is tucked away by itself unless it has `keep`. The Predictions pages are not touched by it.
- **On the live page and not here:** the All-Savant Player of the Year (No. 1 on Savant value answers it, except in a close season) and percentile bars beside each name on the leaders list.

The questions on Player ratings and Savant value are Adam's wording. No player is featured up there (Adam, Dec 28: "Why is just Dior Johnson and big?"): any
row opens on that player's place on each list (`places`, `public/savant-cbb.js`), drawn as the sliders of the CBB Savant mark. The look is Liquid Glass in CBB
Savant's own colours, Adam's pick on Dec 28 out of eight mock-ups: every panel is glass over the mark drawn large, and its two dots slide when the
tab changes. "How the lists differ" opens a sheet on how the numbers are built and what each is for:

- **The rating is the better guide to how good a team will be:** next season's games, 12.28 against 13.03 for the older Savant value's rate (above).
- **Savant value is who had the best season.** The All-Savant teams are the same number, counted against a man's own position.

### Savant value at his position, and the All-Savant teams (Dec 29, 2026; in review)

    (player rating - its recruiting part - what the average D1 man at his position rates) x full-game possessions / 100        `positionSeasons`

The average is weighted by possessions, over everyone at the position, men who don't qualify included, and is worked out for each season. In 2026-27 so far: guards
-0.09, wings -0.94, forwards +0.34, centers +1.11. A team is two guards, two wings or forwards and a center; a man makes one national team
(`allAmericans`). A conference with nobody ranked at a position gives the seat to its next best man, and the card says so. A freshman seat stays empty.

- **Against the AP, a check and never a target:** 128 of the 226 AP All-Americans of those 15 seasons are on our three teams, against 79 for total points and 100 for the older
  Savant value (`lists.mjs` counts them on every run).
- **Which zero:** five were tried (none, the average D1 man at his position, the average and the median qualified man, the 25th percentile). They tie on the AP
  check. The average man was kept because it means the same thing as Savant value's own zero.

### Savant value is the rating times playing time (Dec 28, 2026; in review)

Adam, Dec 28: "what is the point of savant value if it isn't predictive and we have a better metric for who has had a better season?", then "I wanted
savant value to be the all American teams replacement with no bias or voting. Just who were the best players based on their analytics." So Savant value is now

    (player rating - its recruiting part) x full-game possessions / 100        `seasonValue`, public/savant-cbb.js

points over an average D1 player. It ranks the Savant value page. Recruiting stars come out because a high
school ranking is no part of what a man did this season. They stay in the player rating, where they help call next season.

- **Against the AP, a check and never a target:** 133 of the 226 AP All-Americans of our 15 finished seasons, 2009-10 to 2025-26, are in its top 15 that year, against 70 for total points,
  101 for the older Savant value and 116 for the rating alone (`lists.mjs` counts them on every run). Picked as three teams by position: 128, 79 for points and 100 for the older one.
- **Team credit stays in.** Without his team's strength the three teams' matches fall from 127 to 102 and 39 of 225 picks come from teams outside our top 100, against 6.
- **The cost:** it adds up over a season, so stars who miss games slip. The Wooden winner is its first man in 4 of 14 seasons (the older value: 5) and our Player of the Year in 6. It has
  Cassius Winston 2.6 points over Zion Williamson in 2018-19, close enough that the award goes to Williamson, the better man per possession.
- **Why the older value went.** It was box score value over a replacement at his position. Its one win was on absences: 6,502 times a regular missed three
  games or more, it tracked what his team lost at r .174, the rating at .145. That gap is the rating's credit for being on a good team. Take that part out and the rating is at
  .178, level with it (gap -.004, 95% -.013 to .005). The pages no longer make the claim.
- Its ten box-score features are still what the rating is built from (`college_value.features`), and its rate still feeds the predictions.

**Who reads it (Dec 29, 2026).** The published tables still store the older number, so everything that reads one puts the new one in first, with one
function: `withSeasonValue` (and `withValueWords` for the registry's words) in `public/savant-cbb.js`. A table that says `value_basis` is left alone.
`lists.mjs` fails if a file under `scripts/lib`, `api` or `pipeline/dataroom` reads a season without it.
- CBB Savant's pages, the site's home page tile (the All-Savant 1st Team, `scripts/lib/tile-data.mjs`) and the Lab (`scripts/lib/lab-data.mjs`).
- CBB Coaching Savant's list of men who transferred out, through the Python twin `pipeline/college/season_value.py`, held to the page's code for every man
  of every season. It shows from the first nightly build after the merge. Its **returning production stays on points over a replacement**: with the zero at an
  average D1 man, 1,201 of 4,951 team-seasons had nobody left to count; see `coaching/config.py`.
- The prediction model and the coaching roster model keep the older rate (`vparts.rate`), which they were fitted on.

**The AI connector** (3.17.0) and its raw tables (`cbb.player_stats`, `cbb.coaching_roster_moves`) switch in a commit of their own, because every connector change needs
Adam's yes: revert that one commit and the rest stands. `cbb_all_savant_team` returns the teams and Player of the Year it picks, and a profile's honours are the page's
Accolades (`accolades.json`; the season in progress is worked out on the spot). The raw tables of past seasons are rewritten by the first refresh after the merge. The
connector also takes from the page who is in his fifth year (`years/`), real ages against rough ones, and the conferences' 2026-27 names; `tools/savant-cbb/connector.mjs`
runs the page's own functions beside it.

**What a season counts for (Dec 30, 2026, `pipeline/college/full_games.py`, B644).** Adam asked how Zion Williamson was not Player of the Year, and two flaws came out.
Through 2021-22 a game is left out for both teams when either box score does not add up, so Williamson had 31 of 33 games; a side whose own box adds up now gets it back,
with its possessions and what it does to the men's ratings (the rating worked out twice by its own code, without the lost games and with them, and only the difference used). And the credit for
sitting out blowouts came from lineups, so it existed only from 2024-25; it now comes from minutes and final scores, one rule for every season. Each season table carries the result as
`full`; the displayed player rating and stats are not touched and still leave the lost games out until past seasons are rebuilt. After merging a season table that lacks `full`, run
`python3 pipeline/college/full_games.py fill public <season>`; `test_full_games.py` fails until then.

### The Savant value list (`#savant-value`; Best seasons for a day, and the Top 20 page, `#top-20`, in 1.11.0)

Adam's pick, Dec 26, 2026: the best seasons at any position, by the player rating times possessions played. Since Dec 28 the number is Savant value
(above), which is the same thing with the recruiting part of the rating taken out. The counts below are from before that. The number is
rating x full-game possessions / 100, points over an average D1 player in the same playing time, worked out on the page by `topSeasons` in `public/savant-cbb.js` from the published tables, so it needs no column, no rebuild and no refresh of its
own. Its test is `tools/savant-cbb/top20.mjs`. All qualified players count (30% of team minutes): possessions already hold
a part-timer down, so the ranking page's 50% floor isn't used here.

The first version measured from the 25th percentile of the qualified (-2.7) instead of from an average player. On the
All-Americans the two tie (53 of 91 in the top 15 each way; 62 against 63 in the top 20), but it paid a man about 2.7 points
per 100 possessions for being on the floor at all, which in December put volume over quality: Quentin Coleman, third in the country by
rating, was 24th, and Andrej Stojakovic, sixth, was 29th. Checked Dec 27, 2026 against KenPom's published top 10, Hoops HQ, Bleacher
Report, the Field of 68, Statboy and the betting market. Who is still off it is off for playing time in games still undecided (Vokietaitis, 29 minutes; Ngongba and Mercy Miller, 28 or fewer;
Kharchenkov and Stokes, three games missed) or for the rating (Haugh, Dedan Thomas Jr.).

Blowouts (Adam, Dec 27, 2026: "you could play low minutes because you're blowing out opponents right?"). Over 2020-21 to 2025-26 a man who
plays 33 minutes in close games plays 31 when his team wins by 16 to 20, 28 by 26 to 30 and 24 by more than 40. Counting only possessions
outside garbage time, as the draft did, made it worse: the game itself got shorter for a team that wins big, and Coleman and Stojakovic
(Illinois, 8 of 11 games decided by more than 15) lost a fifth of their total. So a game counts in full, at the share he plays while it is undecided:
`poss_g x [on_poss / (on_poss + off_poss)] / [on_poss_g / (on_poss_g + off_poss_g)]`, all published columns. No lineups before
2024-25, so those seasons used `poss_g` as it is (until Dec 30, 2026, when `full_games.py` above took over in every season). On the All-Americans it ties the draft (53, 62 and 65 in the top 15, 20 and 25, both ways): it is there because
it is fair, not because it predicts better. Against what regulars play in games decided by 10 or fewer, on teams with more than 35% blowouts (2022-23 to 2025-26), it is 1.4 minutes
low where raw minutes are 2.6 low: coaches rest stars before garbage time starts. A league-wide curve by final margin gets closer on average (0.4 low) but hands every star
the same minutes back whatever his own coach does (Coleman 32 a game; he plays 27 in his close ones), and needs a stored column, so it isn't used.

It replaced "overall value" (Savant value's rate plus what a position is worth, PR 359's first version), which was built
and never shipped: 36 of the 91 AP All-Americans of 2020-21 to 2025-26 in its top 15, against 53 for this one.

## Predictions (1.9.0, Dec 26, 2026)

The Predictions tab (`/cbb-savant#predictions`, `#predictions/accuracy`) gives every coming D1 game a margin, a score and
a win chance. `pipeline/college/forecast.py` is the model (its docstring is the method) and `predictions.py` the page's
data. The ratings the site shows (`ratings.py`) say how a team has played, and every adjusted stat reads them, so they are
untouched.

### How far off it is

Typical miss is the root of the mean squared error of the margin, in points. Every season is predicted with weights fitted
on earlier seasons only, each day from what was known that morning.

| Season | Games | Site's ratings | This model | On games with a line: model | Closing line |
|---|---|---|---|---|---|
| 2018-19 | 5,600 | 11.61 | 11.14 | 11.13 | 11.15 |
| 2019-20 | 5,328 | 11.78 | 11.17 | 11.15 | 11.15 |
| 2020-21 | 3,948 | 12.04 | 11.55 | 11.55 | 11.50 |
| 2021-22 | 5,475 | 11.44 | 11.02 | 11.01 | 11.00 |
| 2022-23 | 5,715 | 11.67 | 11.13 | 11.13 | 11.13 |
| 2023-24 | 5,726 | 11.74 | 11.16 | no lines | |
| 2024-25 | 5,764 | 11.91 | 11.23 | no lines | |
| 2025-26 | 5,752 | 12.12 | 11.36 | 11.19 | 11.17 |
| **2023-24 to 2025-26** | 17,242 | **11.92** | **11.25** | | |
| 2026-27 through Dec 23 | 2,234 | 13.65 | 11.98 | 11.98 | 11.75 |

- November 11.98, later 11.05. It picks the winner in 73.0% of games. On 2025-26's 4,766 games with a line it picks 70.9%, the line 70.8%.
- **It does not beat the closing line.** Over 30,748 games of past seasons it is .007 points worse (95% range −.017 to .029),
  but most of those are the seasons its settings were chosen on, and some old lines are wrong. This season it is 0.26 worse,
  most of it in the first two weeks.
- Win odds over 2023-26: favorites said to win 55.0, 64.8, 74.8, 84.8 and 95.4% won 55.7, 64.7, 75.1, 86.5 and 96.0%.
  So far this season they are looser: 70 to 80% favorites won 70% of 322 games.
- Total points: 17.09 against the line's 16.81.

### Beside EvanMiya, KenPom and Torvik

EvanMiya's blog graded the three on Oct 6, 2026 (blog.evanmiya.com, "CBB Supercomputers Square Off"; Adam sent the
images). Its rules, on our replay: scores rounded to whole numbers, every D1 game.

| Season | This model (games) | EvanMiya (games) | Best blend of the three |
|---|---|---|---|
| 2023-24 | 11.17 (5,726) | 11.343 (5,698) | 11.306 |
| 2024-25 | 11.23 (5,764) | 11.382 (5,727) | 11.330 |
| 2025-26 | 11.37 (5,752) | 11.526 (5,732) | 11.478 |

- The two sets of games are as hard as each other: calling every game even misses by 15.6 in both.
- **Theirs were logged before the games. Ours is a replay**, by a model built after those seasons. Say so wherever this is quoted.
- **Preseason order** against final league standings (`forecast.standings`, 94 leagues, 1,090 teams; lower is better):
  this model .842, EvanMiya .858, KenPom .860, Torvik .889. **Call it level, not ahead.** Our past rosters are the men who
  went on to play. With the 50 or so regulars a season who were on ESPN's roster and never played put back in, ours is
  .848, and chance alone moves that by about .04 either way. (Seniors and graduates on ESPN's old rosters who never
  appeared again are left out: ESPN had not taken them off.)
- KenPom and Torvik over the same three seasons: **11.43 and 11.51**, read off two of the post's charts, which agree to
  within .01 (KenPom 11.432 and 11.430, Torvik 11.507 and 11.505). EvanMiya's three seasons together: 11.417. Ours by the
  same rules: 11.26 (`predictions.py published`).
- What a perfect preseason would still miss: with every man's value and minutes known, .69. Newcomers cost as much as
  returners: knowing either group exactly is worth about .07.

### Other sites on How accurate (Dec 28)

The card at the top of `#predictions/accuracy`. Its file, `rivals.json.gz`, holds one typical miss a site, never a pick.

| Source | What we show | Updates | Its terms |
|---|---|---|---|
| ESPN (BPI) | its margin on our graded games, if it stopped changing before tip | every refresh | Disney's terms allow personal use and bar automated reading; the site already reads ESPN's feed for every game. Only the season's score is shown |
| Closing line | as before, on the same games as ESPN | every refresh | |
| EvanMiya, KenPom, Torvik | the scores in EvanMiya's Oct 6, 2026 post, credited, linked and dated | no: a new post would have to be typed in (`PUBLISHED`) | EvanMiya's and KenPom's bar automated reading and competing use, so nothing is read from them |
| Haslametrics, COOPER, Macfax, Massey, TeamRankings | nothing | | no published score for every game was found |

- 2026-27 through Dec 23, the 2,217 games all three have: **ours 12.01, ESPN 12.34, the line 11.74** (before the replay was rerun on Dec 29: 11.98 on all 2,233 games with a line). Ours less ESPN is
  −.32 (95% range −.46 to −.19). Winners are level, 75.3% each. Ours is a replay; ESPN's was saved that morning.
- Six games are left out because ESPN's number changed after tip, eleven because it had none or there was no line.
- `rivals` refuses to write under 90% of the graded games, if ESPN's margins do not follow the line (sides swapped), or if
  two ways of adding up differ. The page then keeps the last comparison, with its dates, and the Predictions light goes red.
- Past seasons have no ESPN score here: its old projections would have to be read again game by game, about 17,000 requests.

### Limits

- Settings were chosen on 2018-19 to 2022-23. The 2023-26 seasons had been looked at once with an earlier version, so they
  are not perfectly unseen. 2026-27's results were seen while the model was built and used to choose nothing. They were looked at again for each round of ideas below.
- The past seasons are a replay. Only the locked games are predictions made in public.
- Its worst games are this season's openers, where big favorites win by more than it says: the gap between the top
  conferences and the rest has grown from 17.4 points in 2022-23 to 24.1.
- It does not read injury news. It reacts once a regular has missed a game. In the first game one of a team's top three men
  (worth 2 or more per 100) misses, about 4% of games, that team falls 1 to 2 points short of what is said. ESPN's free
  injury lists for college teams are empty. The first game back, a team does about 1.5 points better than said. Telling the
  model who sat out before every game of 2023-24 to 2025-26 moves its typical miss by .005, so injury news would help
  single games and not the record. The leagues' official availability reports are not used: no terms allowing it were found.
- About two thirds of this season's gap to the line is in games where a team had played two or fewer. A team's first game is
  forecast without its roster. With it, openers of eight past seasons go from 12.61 to 12.23 (the men who went on to play,
  so a little flattered). For next fall: read ESPN's preseason rosters, which its public address serves by season.
- This season, where it and the line are 4 or more points apart, it had the right side in 45% of 175 games.
- Betting lines are never an input. Learning from past lines would have been worth .02 to .05.

### Tried on 2018-19 to 2022-23, no real gain, left out

Weighing recent games more, a blowout trim, separate luck for offense and defense, two-point luck, turnovers, a prior
that fades faster for teams with few returners, distance to neutral floors, home court by month, weights that favor recent
seasons, gradient boosting (11.244 against the linear step's 11.232), and averaging in a second kind of model: a running Elo rating,
the players added up, or trees (Dec 25; none moves 2023-24 to 2025-26 by more than .007, and Elo makes it worse). Mixing
in the closing line beat the line by .02 in 2025-26 and lost to it by .06 this season.

**Preseason (Dec 25).** In: small trees on each man's forecast beyond the ridge line (his miss 3.37 to 3.31 per 100 over
2023-26), what is known of newcomers (school's level, age, size, from abroad, a few minutes last season), a team's best man,
best three and bench, minutes missed last season, last season's finish and the three seasons before the last three. Out:
RAPM, on-off, ESPN's BPI, moving leagues, average age, trees or a kernel in place of the team step, fitting within leagues.

**Matchups (Dec 25).** Change in the typical miss on 2023-24 to 2025-26; the error of each is about .001 to .005.

| Idea | Change |
|---|---|
| Every style against every style (121 pairs: threes against three-point defense, and so on) | +.0001 |
| How a team did against opponents of today's style | .0000 |
| An earlier meeting this season; meetings in past seasons | −.0005; .0000 |
| Coach against coach | .0000 |
| Guards, wings and bigs against the other side's defenders, spot by spot | −.0016 to +.0006 |
| Height, overall and by spot; age; best player; bench | −.0004 to +.0021 |
| Shot zones against shot zones, the nearest thing to play types, even with whole-season numbers | +.002 to +.005 |
| **What each rating is made of (`Parts`)** | **−.011, in** |
| **Coaches' records against the preseason forecast, and the player-by-player preseason** | **−.016, in** |

Rest beyond a back-to-back (2 to 10 or more days off) moves nothing. A back-to-back costs about 1.7 points.

### Which games fool it (Dec 26)

45,542 games, 2018-19 to 2026-27, each split into what was known before and what happened.

- **Threes are 34% of the miss**, twos 22%, turnovers 10%, rebounds 10%, free throws 4%; 80% can be explained. In the worst
  5% (22 points or more off) the team that beat the number shot 44.1% from three, its opponent 24.6%, the average being 33.8%.
  In 1,912 upsets of favorites by 8 or more: underdog 39.1%, favorite 29.0%. Had both teams shot as they usually do from
  three, the typical miss would be 9.13. That is hindsight, not something to predict with.
- **Three-heavy games are wilder, not biased.** Typical miss by fifths of the threes both teams usually take and allow: 10.85,
  11.05, 11.38, 11.49, 11.43 (six seasons). The gap is what shot counts alone imply: 12.6 more squared points expected, 11.6 seen.
- **A miss size of its own for each game: tried, left out.** Trained on earlier seasons, tested on 30,666 games from 2021-22 on.
  Three-point attempts alone change the log loss of the win odds by -.015 per 1,000 games, give or take .039, and the odds by
  0.2 points on average. With pace, mismatch and fouls the odds get worse (+.195, give or take .084), and knowing the attempts
  in advance does not help either. The 80% range gets slightly more honest: it holds 81.9% of the calmest fifth and 79.8% of the
  most three-heavy now, 80.6% of both after. That is 13.9 points either way against 14.6, too little to mark a game as harder to call.
- No style of team beats its number on average, and no team keeps doing it: a team's average miss in one half of a season says
  nothing about the other half (correlation .00), and the spread between teams is what luck gives (2.04 against 2.03).
- Favorites from the top conferences have beaten others by about a point more than said in the last four seasons. Correcting
  for it is worth under .01.

### Checks

- **No look-ahead.** `forecast.py leak` deletes the future and scrambles the day's own results: on 12 dates from 2018 to
  2026 no prediction moves at all. `test_forecast.py` repeats it on two dates, and plants a leak to prove the test sees one.
- **A second calculation.** `forecast.py second` refits every rating with a different solver: correlation .998 or better,
  typical miss within .05, and never more than 6.3 points apart on one game (2.8 after November).
- **The page's path.** `test_predictions.py` makes one past day's predictions through the page's code and gets the replay's.
- Old closing lines (before 2023-24) name the wrong favorite in 20 to 110 games a season. `forecast.closing` turns them
  round for these tests. The files on the site still have them wrong.

### How the record is kept

`predictions.py` runs after every college refresh and writes `public/cbb/predictions/`. Each coming D1 game is predicted
again by every run until an hour before tip; then its row in `locked-<season>.json.gz` never changes. The scoreboard
counts only those rows. Games before the first locked one are a replay, kept apart and labelled (the season list says "replay", and "How it works" says how it was made).

**"How accurate?"** (`05e-accuracy.js`) draws every graded game. `games-<locked or replay>-<season>.json.gz` holds one season in
columns: teams, day, neutral court, margin and win chance as predicted, final score, closing line (margins in tenths), threes
made and taken, and the miss of the team ratings alone over every game and over those with a line. `accuracy.json.gz` lists them. Each
refresh rewrites the locked file and refuses to publish if it disagrees with the scoreboard. The page opens on the replay
until 100 locked games are graded, then on the record, and never adds the two together.

ESPN corrects box scores days or weeks later. Every refresh grades the locked games again from today's files, and makes the replay
again when one of its games no longer has the season file's score, line or threes (`outdated`, B622).


- Void, never counted, and said on the page: a tip moved ahead of its lock, or a changed site or opponent. Finals with no
  locked row are counted and said too.
- A failed check writes nothing. The tab keeps its last good file, `cbb-predictions` goes red in the Control Room, and
  the rest of CBB Savant still publishes.
- **Shipped as 1.9.0** on Adam's go, Dec 26, 2026 (PR 351), after a `mode=dry` refresh: the cloud asks ESPN's scoreboard itself.
- **Each fall:** `forecast.py train <season>`, and `predictions.py past <the season just finished>` for its replay in the charts. The page refuses last season's weights.

## What's new in 1.7.0 (Dec 2026): 22 stats ESPN's play-by-play already held

| Stats | From | Low sample under |
|---|---|---|
| Height, weight (context bars) | 2009-10 | |
| Dunks, putbacks, transition scoring, transition FG%, assists at the rim, assists on threes, points created by assists, shot quality | 2022-23 | 50 located shots (shot quality) |
| On/off four factors, both ends: eFG%, turnovers, rebounds, free-throw rate | 2024-25 | 300 possessions on the floor |
| Late shot clock eFG% and share, rim protection (opponent FG% and rim share, on minus off) | 2025-26 | 150 opponent rim tries |

Also a "vs AP Top 25" split (the poll of the week the game was played) and, on team pages, who assists whom.

**Rules that decide a number**

- **Shot family** comes from ESPN's play type, or whole words after made/missed in the text. Players' names never count.
- **A shot at exactly the hoop** is ESPN's placeholder for "no location": it counts as a shot, never as a rim try.
- **"Late shot clock"** is a shot 20 or more seconds after the possession began or its last offensive rebound, dead-ball
  rebounds included. The feed has no shot clock, so this is an estimate, and the card says so.
- **On/off credit** belongs to the ten on the floor at the offense's first logged play, not at the rebound.
- **On-court splits** need play with him off the floor to compare against: 150 possessions, or 100 opponent rim tries.
  Most starters get there in midwinter, so in November and December many cards show no value. That is right.

- **On/off splits and rim protection settle slowly** (`audit/court_settle.py`): two halves of a season agree at 0.04 to 0.19,
  so nearly every one of these bars is marked as settling, read on the thinner side, as on/off has been since Dec 18.

**Checks, all in the refresh gate**

- `audit_shotstats.py`: every new count again by plain loops, and every published value against it, blanks included.
  118 counts by hand over five games, and AP, assist-pair and listed-size cases, in `tools/savant-cbb/shotstats-cases.json`.
- `sanity.py`: could the number be true? Bounds, coverage, drift against the last finished season, and identities.
- Outside sources: AP ranks equal ESPN's game pages (3,105 of 3,105); dunks within one of CollegeBasketballData for 272
  of 282 players once tip-in dunks are set aside; all 142,935 heights and weights equal ESPN's records.

**Finished seasons were rebuilt, and what else moved**

- **Positions, settle points and adjustment choices are the published ones.** `positions.py relabel` applies the
  published cuts. Solving new ones moves players in every season. Ten players at a cut changed position.
- **Class years are the published ones** (`identity.published_class`). ESPN keeps only a man's latest class and stops
  at Senior, so counting back from today would have moved 138 player seasons down a year.
- **2023-24 to 2025-26 take in the possession fixes of Dec 3 to 19** (B58, B115): possessions fall 0.3 to 0.4% and
  on/off moves by a median 0.1 (2024-25) and 0.4 (2025-26) points per 100. No team's points change. 24 more games
  count toward on/off, among them Kentucky-Duke of Nov 12, 2024.
- **Adjusted values appear only where the raw one does** (B132), so Savant value moves by a median 0.1 to 0.2 before
  2022-23, 0.2 through 2024-25, and 0.5 in 2025-26.
- **Two ESPN ids carry two men** (`aggregate.SHARED_ID_TEAMS`). Omer Yurtseven's page began at Tulane in 2013-14 and
  added 53 games together in 2016-17; A.J. Lawson's began at North Texas. Each now has his own schools only. The other
  two men have no id of their own on ESPN, so they have no page.
- **Play context still starts in 2025-26** (`context.FIRST_PLAYS`), whatever logs a re-run leaves on disk.

**Two faults in the Mac's full build, on `main` since December:** `positions.py` stopped on NBA Savant's four positions,
and `build.py` stopped at the index once finished seasons carried `final` (B59). The cloud's nightly run uses neither path.

**A man ESPN lists as not playing whose plays say he did gets his line from the plays** (B310): RJ Luis Jr. in LSU-ULM,
Nov 18, 2026, 11 points. The sanity check still names any shots by a man with no line and stops at four.

**A man listed in both teams' boxes is read once, for his own team** (B420): 15 games since 2009-10, six of them with both
teams whole in both boxes. His team is the one whose season roster has him, else the one he shoots for in the plays.
**A line ESPN writes twice, under two men, is read once** (B421): 18 team-games. The copy goes only where the plays never
have him and the box then equals the final score and a full game's minutes. Both are in `normalize.py`, tests in `test_b420.py`.

**Known gaps:** six of LIU's 2018-19 games stay under ESPN's second id for it, so LIU is short of them that season. ESPN has
no LIU box for them, and with them counted 97.91% of the season's games have a box that adds up; the site needs 98%.

# College Basketball Savant 1.6.0 and 1.6.1

## What's new in 1.6.1 (Dec 2026): ESPN's latest copy, on the Mac and in the cloud

ESPN revises a final for days, sometimes weeks. On Dec 3 2026, 37 of 1,780 games of 2026-27 differed between the
Mac's copy and the cloud's, and the site alternated between them (`pipeline/college/audit/espn-copies-2026-27.md`).

- **Each copy has a fingerprint**, a hash of exactly what the pipeline reads, part by part (`copies.py`,
  `<season>/raw-meta.json`).
- **Both machines ask again by one rule:** every run while a final is under a week old; every 20 hours up to 45 days
  while ESPN hasn't finished it or it failed the play-by-play gate; weekly otherwise.
- **A copy is never replaced by one that holds less** (no longer final, or a whole part gone). On the Mac the
  replaced copy is kept in `raw-replaced/`.
- **The cloud publishes every final's fingerprint** (`data/cbb-raw-manifest.json`, hashes only), and **the Mac checks
  it every morning** (7:17am ET, Control Room `cbb-copies`). It asks ESPN once about each game that differs and
  updates whichever side is behind; a game still differing the next morning turns the job red.
- **No publish while a re-fetch is overdue** (more than 36 hours past its interval, or asked for by name and never
  come).
- **Only the cloud publishes the season in progress:** a build on the Mac into the repo's `public/` leaves the
  current season's files as published.

Washington–Utah Tech and Quinnipiac–Maine leave on/off, lineups and RAPM once the cloud holds ESPN's latest copy:
ESPN's current box disagrees with its own play-by-play in both (Adam, Dec 3). They return when ESPN fixes them.

## What's new in 1.6.0 (Dec 3, 2026): lineups per side, and a repair that never decides which games count

PR #61. The full review is in `pipeline/college/audit/` (`pr61-round1-review.md`, `pr61-round2-review.md`,
`pr61-decision-a.md`, and every lineup change the repair adds in `pr61-round2-subs-added.md`).

- **Lineups are judged per side.** One team's broken substitution log used to take both teams out of their Rotation
  Maps; now each side passes or fails on its own (`season.py side_flags`), and a map names any game it leaves out.
- **The repair, within the play-by-play.** Where a side's men end up more than a minute off the box, `_repair` may move
  a change, but only one ESPN's play-by-play allows: never against the substitution log, and every change it makes or
  alters in a dead ball. It walks men in a fixed order (round 1 found ties going with Python's hash seed).
- **Determinism, every refresh.** `determinism.py` builds the season in progress twice under two hash seeds; every
  published file must be byte-identical or nothing publishes (`cloud_run.sh`, after the on/off gate; and at the end of
  `full_build.sh`). In the cloud it can also be run on any season (`mode=determinism`).
- **Rotation Maps keep the credit check:** a game that fails it has no side in `side-stints.json.gz`.

**In numbers** (main → 1.6.0, same ESPN copies): D1 games in on/off 4,871 → 4,871 (2024-25), 5,570 → 5,574 (2025-26),
1,362 → 1,369 (2026-27). All 11 added games come from per-side lineups; the repair adds none. Publish gate: 0 of
15,198, 14,958 and 15,060 published values off. Dead-ball checks identical to main. Players with 150+ possessions who
move: 12 / 107 / 110, median 0.30 / 0.88 / 4.10 per 100; the ten biggest are 2026-27 players in three of the added
games (Chansey Willis Jr., Kent St: +70.8 → +27.2). Flagg, Broome, Boozer, Dybantsa, Smith, Elyzee and UAB unchanged.

### Decided (Adam, Dec 3)

- **A.** A repaired side passes the same 90% clean-play check as every other side, on its lineups before the repair;
  box fit can't let a game in. Every gate reads the figures from before the repair (`before_repair`, `off_before`).
- **B.** Box fit keeps choosing among the allowed changes. Known limit, below.
- **C.** The 11 games per-side lineups add come in. Their live-play placements are a known limit, counted league-wide.
- **D.** The stray-play fix in the lineup engine is a later change of its own.

### Known limits

- **Box fit chooses among the allowed changes (B).** A move must improve the fit to the box minutes by 30 s to be
  tried, the best wins, and a side's repair stays only if it ends with at most 1 man more than a minute off. Every
  change is one the play-by-play allows, and none decides which games count.
- **Lineup changes in live play (C), league-wide, in every published lineup:** 213 of 67,774 changes in 2026-27
  (0.31%) and 721 of 256,561 in 2025-26 (0.28%); in 2024-25, 164 of 67,469 in the games with ESPN's substitution log
  (0.24%) and 35,976 of 140,627 in the games without it, whose lineups come from CBBD's on-floor data (it names who was
  on for each play, not when a substitution happened). In 2025-26 and 2026-27, 60–66% of the live ones are the engine
  putting a man on at his own first act (a foul on him, his shot) when ESPN logged his entry late or not at all. Main's code gives the
  same counts within a handful; the 11 added games contribute 5.
- **A correction can only start at a dead ball (D),** so a stray-row error runs on until the next one
  (A&M-Corpus Christi: Worsham wrongly on 8:48–8:14). The fix belongs in the engine.

## What's new in 1.5.2 (Dec 3, 2026): lineups and With/Without on D1 games only

On/off has always left out games against non-D1 teams; the Lineups tab, its pairs, With/Without, the
connector's `cbb_lineups` and the Data Room's `cbb.units` did not (Adam, Dec 3: drop them, to match on/off).
`build.py lineups()` now skips any game with a non-D1 team (`non_d1_games()`: the season's tables, or the
published games file where the cloud has only the season in progress).

- **Games taken out:** 197 of 5,068 lineup games in 2024-25, 515 of 6,085 in 2025-26, 347 of 1,707 in 2026-27
  so far (non-D1 games come early in the season).
- **With/Without now equals on/off.** A player's With/Without (him on against him off, from the team file's
  five-man rows) against his published on/off, players with 150+ on-court possessions: a median gap of 0.04
  and 1.21 per 100 in 2024-25 and 2025-26 before, 28% and 53% of players 1 or more apart, the worst 21.4 and
  75.1; now under 0.05 for every player. 2026-27 was 1.45 apart (52% by 1 or more, the worst 124.2) and is
  rebuilt by the next cloud refresh.
- **Only the lineup fields change:** 407 team files of the finished seasons (`units`, `fives`, `team_adj`),
  rebuilt with their published `generated` stamp; every other published file is byte-identical. The page and
  the connector say "D1 games, as on/off". The Data Room's `cbb.units` Parquet for 2024-25 and 2025-26 is
  rewritten from them after the merge (`parquet_publish.sh cbb <season>`).
- **Not changed:** RAPM already left these games out (the non-D1 side has no five, and RAPM needs five a side).
  Rotation maps still count them (they show who plays when, not how well), and now say so (Adam, Dec 3):
  "includes non-D1 games" on the page's map and in `cbb_rotation` (its text, and `includes_non_d1` in its
  structured answer).

## What's new in 1.5.1 (Dec 3, 2026): on/off credited right, and a gate on every refresh

Session 1 of the data audit, on branch `cbb-onoff-fix`. Errors below are page minus recount, per 100, players
with 150+ on-court possessions.

- **The bug.** `rebuild.py` credited a possession to every man on the floor at any of its events, but its points
  only to the five on the floor when they were scored. On/off took off-court possessions as the team's minus that
  inflated count, so on/off and luck-adjusted on/off ran high. Against a recount from the old stint table the page
  was off by a median 1.93, 3.09 and 4.67 in 2024-25, 2025-26 and 2026-27 (9%, 27% and 47% of players by 5 or
  more), mean bias +1.4 to +2.5.
- **The rule now, one rule** (Adam, Dec 3). A possession and its points go to the ten on the floor for the
  offense's first logged play, with substitutions made in the dead ball before it applied first; a possession
  that starts with free throws goes to the ten at the foul; free throws inside a possession already under way
  stay with the ten that started it. The offense's first logged play is its first shot, free throw or turnover,
  or the defensive rebound that gave it the ball; substitutions, timeouts and fouls are not plays here. The foul
  is looked for within `FOUL_GAP` (5 s, because ESPN's clock often runs between the whistle and the line). Player
  rows, stints, RAPM's stints and the possession log follow the one rule, so a recount from the stint table now
  equals the page to rounding (0.05).
- **Whose ten, when men change in a dead ball** (Adam's check, Dec 3). A possession goes to the ten who play it,
  with the dead ball's substitutions applied first, not the ten on the floor when the last one ended. UAB's 121
  such possessions in 2026-27 already did. League-wide two things in `_sub_blocks`, which decides where a
  stoppage's substitutions take effect, did not:
  - *A block ran on.* A balanced block of one team's subs ran past the next play whenever the other team's subs
    followed, so a later block at the same clock (after the second free throw) took effect before that free
    throw: the shooter was taken off, then "acted", and stayed on for the rest of the half in place of a man who
    was on. 94 men in 2026-27's possessions and 243 in 2025-26's were credited after the feed took them off, with
    nothing to say they had come back. It also cost whole games: the benched man fell short of his box-score
    minutes, the game failed the lineup gate, and its possessions left on/off. Fixed, the lineup tables hold 4,871,
    5,570 and 1,360 games (4,831, 5,405 and about 1,305 before, on the same games): Braden Smith gains two of
    Purdue's, Cameron Boozer one of Duke's.
  - *Subs logged on the wrong side of the play.* ESPN logs a stoppage's subs before the play that caused it (the
    and-one, an offensive foul) or after it (the rebound of the last free throw). A block now takes effect after
    the last play at its clock by a man it takes out, or at the first by a man it brings in, never past the team's
    next block at that clock nor before its previous one. Before, both men were credited and a third man on the
    floor was dropped (2026-27: Byrne rebounds for Lipscomb before "Byrne in, Jack out", and Martin, on the floor,
    lost the possession).
  The ten changed in 889, 5,270 and 1,933 possessions (0.4%, 0.6% and 0.8%). What the feed still leaves open is
  under Known limits below.
- **The check.** `rebuild.conservation()`, every game: every man's offensive and defensive possessions add to five
  times the team's, his on-court points for and against to five times the team's, and his stints to his row. A
  game that fails loses `lineup_ok` and is listed in `gates.json` (`onoff_audit`): 2, 16 and 1 games, every one a
  possession opening with four known men on one side. `audit_onoff.py` re-sums the tables on its own
  (`npm run check:audit-cbb-onoff`): the same sums, the stints against the rows in garbage time and out of it,
  and the possession log against the rows, so each possession's points sit on the ten it went to. Without that
  last one a rebuild giving the possession to the opening ten and the points to the ten on the floor when they
  were scored passed every sum (the review's mutant: 40 of 40 games; now it fails 40 of 40). The audit holds the
  credit consistent, not the choice of ten: a rebuild giving free throws to the ten at the line instead of at the
  foul would still pass, and only a recount from the raw feed sees that (the review's own tracker agreed with the
  new code on 360 games). Its `gate` mode runs first in `cloud_run.sh`'s `publish()`: on a failure
  nothing is staged or uploaded, `public/` and `data/` go back to the last commit, the Control Room gets a
  failure ("Not published, last good data kept: ..."), and the job exits 3.
- **The Mac's path is gated too.** `full_build.sh` runs the audit on the tables right after `season.py` and the
  gate on every season's published file at the end, and stops on either (`set -e`). `cloud_cbb.py bundle` and
  `coaching/cloud_cbcs.py bundle` run the audit first and write nothing (exit 3) when it fails, so a Mac rebuild
  that breaks the rule has no bundle to push to `cbb-bundles` or `cbcs-bundles`. `audit_onoff.py gate` takes
  seasons for that (`gate 2024-25 2025-26 2026-27`).
- **Rebuilt** from the raw archive: 2024-25, 2025-26 and 2026-27 (through Dec 2), RAPM, pages, percentiles,
  Savant value, All-Savant Teams, CBB Coaching Savant, the Data Room's tables. The value model's floor was refit
  on the new on/off (`floor_a` 1.3874 to 1.2073, `floor_b` 0.3246 to 0.3395, `gamma` 0.126 to 0.10665, `K` still
  3,200; its test RMSE 9.49 to 8.86). RAPM's lambda scan still picks 2,500. All-Savant Teams: 6, 5 and 6
  national and freshman places change hands in the three seasons, Player of the Year in none.
- **Per-70 rates move too.** They divide by a man's on-court possessions, which fell: points, assists and
  rebounds per 70 moved a median 0.7% in 2024-25 and 1.4-1.6% in 2025-26 and 2026-27 (90th percentile 3-7%).
- **After.** Against a recount at the start of each possession from this rebuild's possession log: median error
  0.03 in every season, nobody off by 5, bias 0.00 (the old page: 2.39, 3.12 and 5.32; 17%, 29% and 52% off by 5
  or more; bias +1.5 to +2.9). That recount uses this rebuild's lineups; the window checks above are what test
  them. Against the old code's own log (its lineups, FTs at the first shot): 0.42, 0.95 and 1.48. Against the old
  stint table: 1.98, 2.48 and 4.90, bias -0.04 to -0.68. That table gave a possession to the ten on the floor when
  the next team first acted, so a substitution in the dead ball after a basket took the possession while the
  points stayed with the ten that scored (UAB: 64 of 547 scoring possessions), and it carries the old lineups.

### Found along the way
- **The stint writer dropped points.** A stint of no seconds and no possessions was skipped even when it held a
  free throw (a technical's, with no possession open), so the stints lost a point the rows kept: 7 games in three
  seasons, caught by the new check, fixed.
- **RAPM was losing points to the same bug.** Under the old stints 2.0% (2024-25) and 4.2% (2025-26) of points
  sat in stint rows with no possessions, which RAPM drops; its league intercept was 103.1 against an actual
  106.6. Now 8 to 11 points a season are dropped and the intercept is 106.7. The stint margins are much less
  noisy: a constant's held-out RMSE went from 83.5 to 75.6.
- **A man on the floor at a foul for no time at all** is credited with the trip but is not in `aggregate.frame()`
  (it counts men who played). `onoff_table()` adds those possessions back (10, 9 and 5 player-games); the frame
  is untouched, so nobody gains a game played.

### Decided (Adam, Dec 3)
- **Free throws inside a possession already open** stay with the ten that opened it, not the ten at the foul,
  so a possession's points never split from it: about 0.9% of points (135 of 14,936 in 100 games of 2026-27).
- **Box impact's coefficients** stay as they were. Refit on the new stints they move a little (offense R² 0.427
  to 0.419, defense 0.107 to 0.123; `rapm.py fit 2024-25 2025-26`), but box impact is every season's card back to
  2013-14, so the old fit stays as RAPM's prior.
- **With/Without counts non-D1 games** (the Lineups tab, `cbb_lineups`), while on/off is D1 only (a median 1.75,
  2.10 and 6.09 apart for players on teams with a non-D1 game). Non-D1 games leave the lineup tables next, as a
  separate change.
- **A stoppage inside a possession, before the offense's first logged play** (an out-of-bounds, a non-shooting
  foul, a timeout, with substitutions): the possession goes to the ten after those substitutions, the ten on the
  floor for that first play. 2.2% of 2026-27's possessions. Kept as it is, no rebuild.

### Known limits (2026-27, as rebuilt Dec 3)
- **37 ambiguous substitutions.** A man logged out at one clock makes the credited play a second later, so the
  feed has him both on and off. He is credited (his own play puts him on the floor). Reaching past the clock to
  settle these was tested and not kept: it changed 470 possessions to fix about 25, and 11 more games failed the
  check. One more man (Feagles, 401918452) is credited until his next appearance, which is a sub-in, because no
  other five fits the feed.
- **3 games where the feed contradicts itself** (401920193, 401920748, 401911000): a man coming in acts before
  the man he replaced has left. Each keeps the five the substitutions give.
- **1 game demoted**: Tulane at Akron, Nov 14 (401919004). A Tulane possession opens with four known men, so its
  players' offensive possessions are 343 against 5 x 345; the game fails the check and leaves the lineup tables
  (2024-25: 2 games, 2025-26: 16, all the same kind).
- **710 free-throw trips with no foul logged** (of 20,118 possessions that start with free throws). Without the
  foul, the possession goes to the ten at the first free throw, so a substitution made at the foul counts before
  it (Rhode Island at UAB, 15:36 of the second half, is one).

### Not changed here
- **A clock tick between free throws splits one possession in two** (about 0.7 extra possessions a game), which
  moves team possession counts slightly. Not changed here.
- **2024-25 could now have play context** (its tables carry a possession log). Not added: the site says play
  context starts in 2025-26, and 2024-25's possession log was set aside while it built.
- **CBB Coaching Savant's `registry.py` should not run mid-season** without refreshing its reference records:
  run on Dec 3 against the Nov 6 snapshot it marked about 165 current coaches' records "vacated". The Nov 6
  registry was kept; `carry_current` gives new games their coach, as the cloud does every night.

## College Basketball Savant 1.4.0

1.4.0 ships with College Basketball Coaching Savant (branch `college-basketball-coaching-savant`, Nov 6, 2026). The
1.3.0 note follows it.

## What's new in 1.4.0

- **Head coach links.** A team page names its head coach of record and links to his College Basketball Coaching
  Savant page (`cbcs/links.json`).
- **After own timeouts** (Adam's decision, Nov 6). "After timeouts" counted the possession after either team's
  timeout although its label said the team's own. Now `rebuild.py` records who called the team timeout before each
  possession and whether ESPN logged the game's media timeouts, and the stat counts only the team's own timeouts,
  first action a shot or a turnover, garbage time out, games without logged media timeouts left out (where ESPN did
  not log them, the TV breaks come through as team timeouts). Renamed **After own timeouts**, the name College
  Basketball Coaching Savant uses for the same count; `check:savant-cbcoaching-shared` holds the two pages to one
  number and one name. A player's "Shots out of own timeouts" follows the same rule. The Data Room's
  `timeout_before` now reads `none`, `media`, `own` or `opponent`. In 2025-26, 19,288 possessions followed the team's
  own timeout and 8,433 the opponent's; Oklahoma goes from 1.171 on 82 possessions to 1.139 on 72. 2025-26 was
  re-run on the Mac (`season.py` into a scratch folder, then `context.py`): every other number in its 366 context
  files came out identical, so only the after-timeout fields and the `timeout_before` column were replaced. The
  season in progress follows on the next cloud refresh, which runs the new `rebuild.py`.
- **Rotation maps from the first game, labelled by sample.** The map has always kept every player with half a minute
  a game, so it is whole from game 1; it now says what it is based on ("Based on 3 games with clean lineups, through
  Nov 5. It updates after every game."), and a player's usual minutes ("on the floor in 3 games in 4") are named
  from 8 games (before that about two in five would not hold to the season's end, College Basketball Coaching
  Savant's measurement). A toggle shows the head coach's last season with a map, at whatever school he coached,
  with **Back** marking the players on this season's roster and the share of last season's minutes they played.
  The connector's `cbb_rotation` says "based on N games" and flags a map under 8 games.
- **The connector matches the page** (Nov 6, after the merge). `cbb_team_profile` returns the head coach of record
  (`head_coach`: id, name, interim, link to his coaching page) and `cbb_get_player_profile` the coaches whose systems
  used players most like him (`coaches_like_him`, match out of 100), from the same two College Basketball Coaching
  Savant files the page reads (`cbcs/links.json`, `cbcs/player-fits.json`). If those files cannot be read the answer
  says so and the rest stands. `check:savant-cbb` holds both to the files (broken on purpose twice, caught both).

Built overnight Nov 4-5, 2026 on branch `cbb-step1-context`: step one of making College Basketball Savant as deep as
Basketball Savant, using only what ESPN's play-by-play already gives us. The 1.2.0 note follows.

## What's new in 1.3.0

- **A possession log** in `rebuild.py`: one row per possession with how it began (after a made basket, a defensive
  rebound, a steal, a dead-ball turnover, made last free throws, a half's start), whether a team timeout or a media
  timeout came before its first action, its first action and when, its points, the margin and clock at its start, and
  both fives. It only records what the possession logic already decides: on 300 sampled 2025-26 games every existing
  output (player rows, team rows, stints, shots, gates) is byte-identical to the old code, the log has exactly one row
  per counted possession in all 600 team-games, and its points match the play-by-play's in 595 (the other 5 differ by
  1-3 points: free throws after a technical while the other team has the ball). "Start not logged" (where the feed
  missed how the previous possession ended) is 0.8% of possessions.
- **Each shot carries an estimated shot clock**: seconds since its possession began or since the last offensive
  rebound. The feed has no shot clock; every place that shows it says "estimated".
- **`context.py`** writes, per team-season, `cbb/ctx/<season>/<team>.json` (possession starts own and allowed with
  points, transition, after timeouts, clutch, the shot clock, 2-ft shot bins for the team, its opponents and each
  player, each player's clutch and after-timeout shooting and his clutch on-floor net, and the rotation map) and
  `cbb/ctx/<season>/league.json` (D1 baselines and every team's D1 rank). The Data Room gains
  `cbb/pos/<season>/<team>.json`, one row per possession. 2025-26 and 2026-27 have all of it; 2023-24 and 2024-25
  have rotation maps only (their stints are in `cbb-bundles`; their shots and possessions need `season.py` re-run on
  the Mac, where the CBBD lineup files live). `build.py` runs it for the merge season every night; a failure warns and
  leaves everything else.
- **Definitions.** Transition: a possession after a defensive rebound or a steal whose first shot, free throw or
  turnover comes within 8 seconds (rebuild.py's own transition window). After a timeout: run out of the team's own
  timeout (media timeouts are their own level), first action a shot or a turnover. Clutch: last 5 minutes, overtime
  included, within 5. Garbage time out of all of it. League baselines are D1 teams' own possessions.
- **Checks.** `context.mjs`: starts add up to possessions, team and league; bins to shots; players to team; every
  rotation map to 190-200 minutes a game; the connector to the files; rotation-only seasons say so. Oklahoma, Houston
  and Duke 2025-26 possessions and points equal `tg.pkl`'s non-garbage totals exactly.
- **Connector 3.5.0:** `cbb_play_context`, `cbb_shot_chart`, `cbb_rotation`; `cbb_player_splits` gains the shot
  clock and clutch; `cbb_data` gains the `possessions` table.

## Lineup history: no season before 2024-25 can be added

| Season | Lineup source | Games with clean lineups | Gate (court stats need about 80%) |
|---|---|---|---|
| 2025-26 | ESPN substitutions | 94.2% of D1 games | passes |
| 2024-25 | CBBD fives, ESPN subs from mid-February | 83.9% | passes |
| 2023-24 | CBBD fives | 52.9% | fails |
| 2022-23 and before | none (ESPN logged no substitutions; CBBD on-floor data starts 2023-24) | 0% | fails |

So on/off, lineups and RAPM stay 2024-25 on. 2023-24 gets a rotation map, which needs only the stints of the games
that pass (3,028), and says so.

# College Basketball Savant 1.2.0 (the 1.2 note)

Built Nov 2-3, 2026 on branch `college-savant-1.2`: the history back to 2002-03 that Adam asked for, of which two
seasons pass. The 1.1.0 and 1.0.0 notes follow below; value, the weight test, the AP check and every season's
teams are in `COLLEGE-ALL-SAVANT.md`.

## 2011-12 and 2012-13

ESPN has no player stats for about one D1 game in seven of these two seasons. Those games take the NCAA's own box scores,
from the files SportsDataverse publishes under CC BY 4.0 (Adam's yes, Jan 1, 2027: "Yes", with credit on the page). The
rules, the matching and the checks are at the top of `pipeline/college/ncaa_box.py`; tests in `test_ncaa_box.py`.

- **Box gate:** 99.9% of 5,399 D1 games and 99.8% of 5,466, from 85.5% and 85.8% on ESPN alone.
- **Schedule:** 55 games ESPN lists twice count once. 82 games only the NCAA lists (mostly the CBI and the CIT) are in.
- **Conferences** are each season's own (`seed/conferences_as_played.json`), the Great West included.
- **Checked against the NCAA's record book:** 35 of 37 national leaders agree on games and total. One is an assist
  off, and one lacks a game whose lines miss the final in both sources.
- **Two real turnover rates past 50%** (Justin Newton, 69 turnovers; Tom Maayan, 92) are on file in `sanity.COUNTED`, counted in two
  sources. 2013-14's defense faced is a rule change there too: the NCAA had hand-checking called that season.
- **The page credits SportsDataverse** at the foot of every view of these seasons (`box_from` in `index.json`).
- **Not rebuilt yet,** and needs the Mac: recruiting ranks and birthdates for men who played only in these seasons,
  CBB Coaching Savant's two seasons, and the later seasons' full rebuild (2013-14's ratings start from 2012-13's).

## What's new in 1.2.0

- **2009-10 and 2010-11, box-score tier,** with All-Savant Teams. Gates 98.2% and 98.7% of 5,393 and 5,390 D1 games;
  ages for 79% and 82% of players. Players of the Year: Jon Scheyer (2009-10) and Kemba Walker (2010-11).
- **2011-12 and 2012-13 were not on the site** (gates 87.2% and 86.6%) until Jan 2027 (see "2011-12 and 2012-13" above). Adam chose to ship the two passing seasons
  with the gap. Careers, the connector and the page skip them.
- **Nothing from 2002-03 to 2008-09 passes.** 2002-03 to 2005-06 were pulled from ESPN on Nov 2 (20,237 final games, none
  missing, 6 requests at a time, raw kept on the Mac). Gates by season are in `COLLEGE-ALL-SAVANT.md`. ESPN lists the
  players of the failing games with empty stats, the same today as in the archive. Before 2004-05 almost no game
  has a player box at all.
- **The value weights, refitted on 15 seasons** (5,318 team-seasons): held-out r 0.9055
  against team net rating (0.7757 for the first set). The weights barely moved from 1.1.0.
  AP overlap 94 of 226 names, 2009-10 to 2025-26.
- **AP check from 2009-10.** `ap_check.py` reads the older Wikipedia layout (teams by selector) for 2003 to 2008 too,
  ready for any season that later passes.

## Three negative results, recorded so nobody repeats them

1. **CBBD can't fill the missing box scores** (7 calls, Nov 2; `pipeline/college/cbbd_box.py`). Its `/games/players`
   has the same gaps as ESPN. 2008-09 shows the same players with the same lines (Stony Brook on Feb 27, 2009: the
   same 7 of 14 players, 42 of 57 points); 2012-13 has both teams for 22 of 321 failing games; 2002-03 has no
   player rows at all. Its rows are per team-game, so a 1,000-row reply holds about 480 games.
   `cbbd_box_plan.py` sizes the windows if a better source ever appears.
2. **T-Rank's files before 2022-23 have no birthdate column** (78 columns, the last a single digit; 2007-08 to 2021-22
   fetched once each, within ground rule 4). Refetching on Nov 9 won't help. Old ages come from CBBD rosters (which
   carry birthdates back to 2003), later seasons and Basketball Savant.
3. **The missing players can't be inferred.** ESPN still lists them, with empty stats, so the one-unknown rule from
   1.1 can't tell which man played, and these seasons have little or no play-by-play to name him.

## Found along the way

- `season.py` crashed on a season with no play-by-play at all (2004-05 and earlier); it now fills those columns empty.
- `team_fit.py`'s year-to-year test now skips pairs of seasons that aren't adjacent.
- **A namesake got a Draft card's honour.** The Draft Savant link matched schools by substring, so "texas" matched
  "northtexas", and Texas's Tristan Thompson (2010-11) showed a North Texas guard's All-Conference Savant. `links()` now
  takes an exact school first, and a partial one only when it's the sole candidate. `value.mjs` caught it.
- The Mac restarted at 11:56 PM on Nov 2 in the middle of the build; it was resumed from the site-file step.

---

# College Basketball Savant 1.1.0 (the 1.1 note)

Built Nov 2, 2026 on branch `college-savant-1.1`: history to 2013-14, schedule difficulty, and All-Savant Teams.
Value, the weight test, the All-America check and every season's teams are in `COLLEGE-ALL-SAVANT.md`. The 1.0.0
note follows below.

## What's new in 1.1.0

- **Seasons 2013-14 to 2021-22, box-score tier.** Player cards, schedule-adjusted percentiles, team ratings,
  leaders and compare. Shot zones, lineups, on/off and RAPM are "not tracked" in those seasons, on the card, in the
  explainers and in every `cbb_` answer (`tier: "box"`). 2006-07 to 2012-13 stay archived and off the site.
- **Quality splits** vs top-50, top-100 and NCAA tournament teams, by our own ratings. The field comes from the
  postseason games: 68 teams, except 2016-17 (66, ESPN lacks the two March 14 First Four games), 2020-21 (67, VCU's
  no-contest) and 2019-20 (none).
- **Adjustment confidence** on the card (Early, Firming, Firm), from games played and how linked a schedule is to
  the rest of D1 through non-conference games. Its error falls from 5.65 points at the fewest games to .52 at the most.
- **Schedule strength** in the player header: "Faced the 21st-toughest schedule among D1 guards".
- **All-Savant Teams** for every season, national 1st to 3rd, conference, All-Freshman and Player of the Year; honours
  on the card, career rows, player pages and Draft Savant prospect cards once final.
- **Connector:** `cbb_all_savant_team` (Adam approved it with the 1.1 request), and `cbb_get_player_profile` adds
  `savant_value`, `honours`, `schedule_strength`, `adjustment_confidence` and `quality_splits`. Same-name players
  resolve to the one who played that season, the better one if both did.
- **The check:** `tools/savant-cbb/value.mjs` holds the table, the JS math, the teams, honours, player pages, Draft
  Savant and the connector (by name, every national team player) to the Python. In `check:savant-cbb` and `check:savant`.

## The history gate

A box score and a matching final score on at least 98% of D1 games; games that miss are dropped. All nine pass.

| Season | D1 games | Strict | Recovered | Lines recovered | Ages | Tier |
|---|---|---|---|---|---|---|
| 2013-14 | 5,503 | 99.7% | 99.8% | 6 | 71% | box |
| 2014-15 | 5,495 | 99.6% | 99.6% | 0 | 54% | box |
| 2015-16 | 5,514 | 99.7% | 99.7% | 0 | 39% | box |
| 2016-17 | 5,520 | 99.0% | 99.6% | 31 | 28% | box |
| 2017-18 | 5,533 | 94.1% | 99.4% | 373 | 22% | box |
| 2018-19 | 5,600 | 86.6% | 98.0% | 1,056 | 26% | box |
| 2019-20 | 5,330 | 83.6% | 98.1% | 1,513 | 37% | box |
| 2020-21 | 3,948 | 84.8% | 98.1% | 1,107 | 55% | box |
| 2021-22 | 5,476 | 84.5% | 98.8% | 1,448 | 69% | box |
| 2022-23 | 5,715 | 86.1% | 99.0% | 903 | 99% | full |
| 2023-24 | 5,726 | 94.1% | 99.8% | 354 | 99% | full |
| 2024-25 | 5,764 | 99.8% | 99.8% | 0 | 99% | full |
| 2025-26 | 5,752 | 99.8% | 99.8% | 0 | 98% | full |
| 2026-27 | 8 | 100.0% | 100.0% | 0 | 60% | full |

ESPN has deleted some athlete records, leaving blank box rows, while its team totals and play-by-play still count
the player. `normalize.fill_missing` recovers them: one unknown shooter gets the team total minus everyone listed;
several get the play-by-play's lines, accepted only if the points add up exactly. Five box seasons, 2017-18 to
2021-22, pass only with it. **Cross-checked against CBBD's own player stats** in 2013-14, 2018-19 and 2021-22: r of .989
or more on all eleven stats tested (TS%, eFG%, usage, rebound share, FT rate, 3P%, FT%, minutes, points, rebounds,
assists), about 2,900 players a season. Three CBBD calls.

## Found along the way

- **Class was wrong on the live site since launch.** ESPN's season endpoint returns a player's latest class, not the
  class that season, so 2022-23 to 2024-25 showed today's class. `identity.py` now counts back from an anchor season.
  Checked on Wiggins, Young, Ayton, Brandon Miller, Braden Smith (Fr 2022-23, Sr 2025-26), Sheppard and Castle.
- **Ages in old seasons are thin.** T-Rank's 2013-14 to 2021-22 files had no birthdate this site could read, and
  ground rule 4 allows one fetch a week, so they weren't refetched. Ages there come from CBBD rosters, later seasons and
  Basketball Savant: 22-71% coverage (the Ages column above). Next allowed fetch: Nov 9. `torvik.py` now logs the
  last column's shape when nothing parses.
- **The value weights were refitted before launch** at Adam's request. See `COLLEGE-ALL-SAVANT.md`.

## Open items, 1.1.0

1. Old-season ages: refetch T-Rank's files from Nov 9 and see whether the birthdate column can be read.
2. Value loses to the old weights on next-season on/off (`COLLEGE-ALL-SAVANT.md`). Worth retesting once 2026-27 ends.
3. Zuby Ejiofor (St. John's) is a Wing by our positions, which puts him on the 1st team's wing slot.

---

# College Basketball Savant 1.0.0 (the launch note)

Built Nov 2, 2026 on branch `college-basketball-savant`. Adam reviewed it the same day; his decisions are in
the next section. Merged to main and live on wcehoops.com the same evening. Pipeline map: `pipeline/college/README.md`.

## Adam's decisions, Nov 2, and what changed

1. **Raw archive: private.** The monthly `cbb-raw-*` upload is gone, cron and step, and `archive.py` has no upload
   any more. The Mac keeps the raw files under `~/Basketball-Savant`, pulled every morning by `mac_pull.sh` and packed
   on the 1st. Nothing was ever uploaded. One thing beyond the ask: rung 2 pushed raw files to the public `cbb-data`
   branch if it ever fired, so they now travel encrypted, with `CBBD_API_KEY` as the passphrase since both ends
   already hold it. `check:savant-cbb` pins all of this.
2. **Positions: fixed.** Details under step 8 and below.
3. **Data checks: accepted.** Game-level exclusions for the final-score gate and 2024-25's stint minutes stand, and
   `COURT_MIN = 0.60` stays.
4. **RAPM: launched, labelled early.** "Early: pools 2024-25 onward and firms up as the season goes." On the
   card's Impact group and each RAPM row, the home leaders, all three explainers, and connector profile and
   leaderboard answers. `check:savant-cbb` pins it.
5. **Connector: approved.** All 11 tools and the 72,000-character upfront size.

## Launch, Nov 2

- **Merged:** `5765d2b6e`, with `cbb-bundles` pushed first so the cloud reads the new position scales.
- **All five checks passed before the merge and again before the fix below:** `check:savant` 208, `check:savant-cbb` 11,
  `check:savant-draft` 18, `check:whats-new` 9, `check:connector-coverage` 1.
- **A bug got through to live and was fixed within minutes.** Every lookup by name failed on the first deploy: profile, career,
  splits, team profile and lineups all returned an error, because `findPlayer` and `findTeam` misread what `topTier` returns.
  The check only ever called those tools by id, so it passed. Fixed in `dcffcb792`, and `check:savant-cbb` now asks by name
  wherever a tool takes one.
- **Confirmed live after the fix:** the page on desktop and phone with no page errors or side scroll, Cameron Boozer shown as a
  Big ("vs D1 bigs", 628 players) and AJ Dybantsa as a Wing, the RAPM label on the card and in connector answers, 61 connector
  tools with all 11 `cbb_` present, and name lookups answering on profile, career, splits, team profile, lineups, search,
  rankings and the dictionary.
- **Launchd:** `com.wcehoops.cbb-mac-pull` is loaded, 5:07am daily. The deployed script passed a dry run; the job itself has
  not run under launchd yet.
- **Nothing public:** no `cbb-raw-*` release exists and no `cbb-data` branch exists.
- **Cloud:** a no-commit dry run on main passed after the merge, with the new position code and bundle (run 41536881355, under
  2 minutes, 12 CBBD calls).
- **Not yet seen:** a scheduled refresh publishing to main. Until one lands, `data/cbb-refresh.json` does not exist, and the
  freshness alarm would fail on it.

## What shipped

- **The page:** `public/college-basketball-savant.html`, Framed sheet as in the prototype. Home, player
  cards, team pages, all-teams table, leaders, compare. Collapsible sidebar (`[`), bottom tabs on phones.
- **The data:** `public/cbb/`, 26 MB in 1,585 gzipped files, largest about 1 MB (limit 15 MB).
- **Seasons on the site:** 2022-23 through 2026-27. 10,346 players, 41 stats, each with an explainer.
- **The connector:** 11 `cbb_` tools in `api/_cbb.js`. Math shared with the page in `public/savant-cbb.js`.
- **The check:** `tools/savant-cbb/check.mjs`, wired into `check:savant`.
- **The refresh:** `college-basketball-savant-cloud.yml` with a slate watcher, a freshness alarm, a private raw
  archive on the Mac, and rungs 0 to 4 of the fallback ladder.
- **Draft Savant 1.1.0:** cross-links both ways, and `draft_cbb.py` for the 2027 class on. It replaces
  nothing yet: Draft Savant has no 2027 class.
- **Entry points:** nav, home card, AI connector list, SEO, sitemap, player pages, What's New, Control Room.

## What each season has

| Season | Box and card stats | Shot zones | On/off, lineups, RAPM |
|---|---|---|---|
| 2013-14 to 2021-22 (1.1.0) | Yes, box tier | Not tracked | Not tracked |
| 2022-23 | Yes | Yes (CBBD locations, 93%) | No lineup data exists |
| 2023-24 | Yes | Yes (CBBD locations, 94%) | **Dropped: failed the gate** |
| 2024-25 | Yes | Yes (99%) | Yes, 84% of D1 games |
| 2025-26 | Yes | Yes (100%) | Yes, 94% of D1 games |
| 2026-27 | Live | Yes | Yes |

The spec expected RAPM to pool four seasons. It pools two plus the current one. Measured Nov 2, ESPN logged
**no substitutions before mid-February 2025** and coordinates on only 10-20% of games, so ESPN alone would
have left one and a half seasons. CBBD's on-floor data rescued 2024-25 (4,055 games) and its locations
rescued shot zones for all three older seasons, about 390 calls.

## Every check and its result

Raw means every game; filtered means after the game-level exclusion in §5.

### Step 3: game pull

| | 2022-23 | 2023-24 | 2024-25 | 2025-26 | Gate |
|---|---|---|---|---|---|
| Play-by-play on D1 games | 98.5% | 98.57% | 98.06% | 99.79% | ≥ 98%: **pass** |
| Final score matches, raw | 98.61% | 98.58% | 99.04% | 99.93% | ≥ 99.5%: **three seasons miss raw** |
| Coordinates, on games used | 93.4% | 94.3% | 99.0% | 100% | Reported |

Games that miss the score are excluded from everything built on play-by-play, so what ships is 100% on this.
Judgment call, below.

### Step 4: rebuild

| | 2022-23 | 2023-24 | 2024-25 | 2025-26 | Gate |
|---|---|---|---|---|---|
| Box = play-by-play, raw | 95.5% | 98.7% | 98.95% | 99.43% | ≥ 99% |
| Box = play-by-play, filtered | **97.6%: FAIL** | 99.18% | 99.45% | 99.7% | ≥ 99% |
| Five on the floor, team-games | none | 99.3% | 99.5% | 99.6% | ≥ 95%: pass |
| Stint within 1 min of box, raw | none | **83.95%: FAIL** | 94.86%: narrow miss | 98.3% | ≥ 95% |
| Stint within 1 min, filtered | none | 95.7% (52% of games) | 97.4% (84%) | 99.1% (94%) | ≥ 95% |
| Team minutes 200 + 25 per OT | none | 99.9% | 100% | 99.97% | pass |
| Team-seasons within 2% of formula | 89.3% | 94.5% | 97.3% | 95.1% | Reported |

- **2022-23 fails the box gate,** so §3 applies: it keeps its card stats. It has no lineups to drop.
- **2023-24 fails the minutes gate,** so §3 applies: on/off, lineups and RAPM are gone from the site, and it
  is out of the RAPM pool. Adding its clean half was tested anyway: held-out RMSE 83.236 against 83.239.
- **Possessions:** "within 2%" is scored per team-season. One game's count moves 1.4% per possession, so a
  per-game bound can't hold (about 49% of team-games).

### Step 5: identity

| | 2022-23 | 2023-24 | 2024-25 | 2025-26 | 2026-27 |
|---|---|---|---|---|---|
| Players | 5,042 | 5,035 | 5,116 | 5,023 | 203 |
| With an age | 97.4% | 97.9% | 97.9% | 97.7% | 58.6% |

- Coverage is even across tiers: 98.1-99.3% high-major, 98.1-98.5% elsewhere, among players with D1 games.
- Ages outside 16-27: 2 men (Carson Brown, Corey Sands), left with no age.
- ESPN college id = NBA id spot check: 219 of 219 linked players in the NBA file have the same name.

### Step 6: against CBBD, 2025-26, 3,111 qualified players

All r ≥ .998 (TS, eFG, usage, FT rate, 3P%, FT%, minutes, points, rebounds, assists). Means match to the
decimal. Two gaps explained: TS% runs 0.6 lower because we use 0.475 FTA and CBBD uses 0.44, and CBBD's
`offensiveReboundPct` is the offensive share of a player's own rebounds (r = .9992), not OREB%.

### Step 7: team ratings, walk-forward from Dec 1

| | Games | Ours | BPI | Closing spread |
|---|---|---|---|---|
| 2023-24 | 4,241 | 9.10 | 9.04 | 8.81 |
| 2024-25 | 4,149 | 8.86 | 8.74 | 8.57 |
| 2025-26 | 4,496 | 9.06 | 8.97 | 8.81 |

Within 0.5 of BPI in every season: **pass.** Market rating built for all four seasons.

### Step 8

- **Opponent adjustment:** 491 players who changed levels. RMSE relative to raw: regression .9676,
  multiplicative .9701. **The regression wins** and beats raw. `mid_fg`, `pnt_fg` and `tov` did not beat raw on
  their own, so they stay raw.
- **Positions:** agreement with ESPN's listings **77.5% before, 80.8% after**. Shares match Basketball Savant's
  (40.7 / 34.1 / 25.2). Listed centers labelled Big: 85.7% to 97.9%.
  Score = 0.5 box + 0.3 height + 0.2 listed, in standard deviations, plus one rule: a forward or center 6'8" or taller who
  rebounds like a center (TRB% ≥ 15.2, the median of listed centers) is a big. That rule labels 1401 of the qualified
  seasons. The blend alone did not fix Boozer under any weighting: his 26% assist rate takes 0.92 off the estimate. The spec's
  team normalization is gone; it lowered agreement and pushed bigs down on tall rosters.
  Boozer is a Big and Dybantsa a Wing. **Worth a look:** Yaxel Lendeborg is a Wing in 2025-26 (Big the two years before) and
  Cooper Flagg a Big in 2024-25.
- **Settle points:** 26 stats measured. 3P% needs 596 attempts, FT% 32, three-point rate 6. Year-to-year 3P% came
  out at .17 and attempt rate at .77, against the research doc's .29 and .73.

### Step 9

- **xFG:** log-loss .6447 against .6538 distance-only, worst decile off by .011 on 2025-26, .007 on 2023-24,
  .009 on 2022-23. Trained on ESPN-located shots only: training on CBBD-located ones ran the top decile
  .048 hot. Arena terms: .64 home-road at the rim, .11 elsewhere, so only the rim term is applied.
- **Box impact:** R² .43 offense, .11 defense. Year-to-year r .48.
- **RAPM:** held-out RMSE 83.239, raw on/off 83.309, box impact alone 83.360: **pass.** Year-to-year r .82,
  inflated by overlapping pools. λ 2,500. Rebuilds in under a minute, so it runs nightly.
- **Measured, not assumed:** transition window 8 seconds, corner line ends at y = 8, lineup shrinkage 800 for
  fives and 1,800 for pairs. Threes and fours interpolated.

### Step 10: pools

Qualified players per finished season: 2,666-2,740 (guards 1,132-1,181, wings 875-998, bigs 572-624, high-major
555-596). Conference pools run 7-139 and same-age pools 20-1,173. Any pool under 20 widens and says so.

### Step 11: fallback ladder

| Rung | Test | Result |
|---|---|---|
| 0 Archive | Pack and verify Nov 2026 | Pass. Private, on this Mac only |
| 1 ESPN cloud | Runner dry run | See step 15 |
| 2 Mac | Forced dry run, from the deployed copy | Pass, one encrypted file in one parentless commit, decrypts to every file, not pushed |
| 3 CBBD | Two dates vs ESPN, 231 games | Scores 99.6%, shooters 99.8%, coordinates within 2 ft 98-99.9%, bias .05 ft, fives exact on 77% of plays (timing around stoppages) |
| 4 NCAA.com | Two dates, 80 games | FGA ratio 1.00, scores 90%, FGA lines 87.5%, names 80%. Thin: last resort only |

Rung 3 uses about 30 calls a month if ever needed. NCAA.com's daily count matched ESPN's D1 count within one game.

### Step 12: the page

Every value comes through `savant-cbb.js`. Chromium at 1440 and 390 across seven views: no JS errors from the
page (the `_vercel/insights` error is local-server only), no horizontal page scroll, sheet full width on phones,
every percentile names its pool. A few inline text links remain under 40px tall on phones.

Impeccable: footer line length fixed. Two `nested-cards` flags left: they are the Framed sheet Adam chose.
Taste Skill's app-screen rules were used as guidance; its scripts were not run.

### Steps 13, 14, 16

- `check:savant-draft`: pass, 18 of 18.
- `check:savant`: pass, 207 of 207, including `check:savant-cbb` 10 of 10.
- `check:connector-coverage`: pass. Upfront connector size raised from 63,000 to 72,000 characters, approved.
- `check:whats-new`: pass, 9 of 9.
- **`check:seo`: 5 of 6. Fails on `basketball-coaching-savant.html` only**, a panel-order failure already open on
  main. The new page passes. Left alone: it's another product's layout.
- `npm run lint`: fails on the bundled Flappy Hoops file only, as on main.

### Step 15: refresh

- **Merge-mode = full build:** byte-identical, 0 of 1,585 files differ, rechecked after the position change.
- **Runner dry run:** pass. A whole refresh on a GitHub runner in 2m 22s, ESPN reachable, nothing committed (run 41524412598). The first try failed on a missing folder and on T-Rank's 403; both fixed.
- **Heads up:** every nightly refresh rewrites all 100 `p/` shards, because comps are scaled across seasons. The bot's commits ship through the deploy batch, so this costs repo size, not deploys.

### Step 17: backfill

All 16 seasons are in the raw archive (2.9 GB in all). **None joins the site.** None reaches 98% play-by-play.

| Seasons | Play-by-play | Coordinates | Note |
|---|---|---|---|
| 2013-14 to 2021-22 | 88-98% | 15-27% | Box gate 96.5-99.4% |
| 2006-07 to 2012-13 | 32-68% | 0% | Almost nothing passes `pbp_ok` |

hoopR-mbb-data is ESPN-derived with the same fields, so direct ESPN pulls were used: they archive the raw
response and need no second parser. Coordinates before 2022-23 would need CBBD at about 150 calls a season.
These seasons carry box scores, which is what Draft Savant 2.0 needs most.

### Budgets

CBBD: 460+ calls this month, under the 600 cap. About 25 were wasted by an accidental second copy of the history
pull. One day failed and was not retried: Mar 5, 2023, so those games have no shot locations.
Torvik: the one URL, 10 seconds apart, not repeated within a week.

## The 20 most borderline players, 2025-26

The rule of 2025-26, replaced in December 2026 by ESPN's listing, height and three tie-breaks (`pipeline/college/positions.py`).
Qualified players nearest a cut. Team is the ESPN team id. Full report: `~/Basketball-Savant/out/cbb/positions/report.json`.

| Player | Team | Height | Listed | Label | Between | Distance |
|---|---|---|---|---|---|---|
| Cam Morris III | 2193 | 6'8" | F | Wing | Wing/Big | 0.000 |
| Josiah Sanders | 38 | 6'5" | G | Guard | Guard/Wing | 0.000 |
| Adrian Wooley | 97 | 6'4" | G | Guard | Guard/Wing | 0.001 |
| Jackson Hicke | 163 | 6'5" | G | Wing | Guard/Wing | 0.001 |
| Ernest Shelton | 2771 | 6'5" | G | Wing | Guard/Wing | 0.001 |
| Kaidon Rayfield | 2636 | 6'8" | F | Wing | Wing/Big | 0.001 |
| Maguire Mitchell | 85 | 6'5" | G | Wing | Guard/Wing | 0.001 |
| Nic Codie | 251 | 6'8" | F | Wing | Wing/Big | 0.002 |
| John Squire | 160 | 6'8" | F | Wing | Wing/Big | 0.002 |
| Nelson Lamizana | 2154 | 6'9" | F | Big | Wing/Big | 0.003 |
| Jalen Kampen | 2117 | 6'4" | G | Wing | Guard/Wing | 0.003 |
| Abdou Yadd | 2529 | 6'9" | F | Big | Wing/Big | 0.003 |
| Zion Obanla | 2379 | 6'8" | G | Wing | Wing/Big | 0.003 |
| Kur Teng | 127 | 6'5" | G | Wing | Guard/Wing | 0.003 |
| Lukas Walls | 2515 | 6'5" | G | Guard | Guard/Wing | 0.003 |
| Keishon Porter | 339 | 6'5" | G | Guard | Guard/Wing | 0.003 |
| Dasear Haskins | 2603 | 6'8" | F | Wing | Wing/Big | 0.004 |
| Amar Augillard | 270 | 6'5" | G | Wing | Guard/Wing | 0.004 |
| Jaden Daughtry | 2368 | 6'7" | F | Wing | Wing/Big | 0.004 |
| J.R. Leonard | 56 | 6'4" | G | Guard | Guard/Wing | 0.004 |

## March odds, best games, NBA chances and what comes next (Dec 29, 2026: a preview)

Tests, second calculations and what failed: `research/cbb-next/<study>/RESULTS.md`. Page code: `page-src/05j-next.js`. Checks: `tools/savant-cbb/next.mjs`.

- **How a game was won** (`05l-game.js`, `pipeline/college/next_wild.py`; study in `research/cbb-next/flow`). `#game-<season>/<gid>` draws both sides' chance to win
  at every possession, from 2025-26, with the low point, the biggest swing and everyone's single-game score. Any result on a player's or a team's page opens it. Big games has the
  wildest games, the comebacks and "Is my lead safe?" (any two teams, home or away, who has the ball). The page and the morning update work the chance out separately and `next.mjs` compares them. Only our own pregame
  prediction goes in, no betting line. `wild-<season>.json` is rebuilt each morning, `lead.json` by hand each fall
  (`pipeline/college/next_lead.py`): what happened to every lead, and the last two minutes of a game played out possession by possession from 153,299 real ones, which every win chance on the site
  blends into from 2:00 to 0:30. Test: `research/cbb-next/flow/ends.py`. Matchups use `pts` and `home_pts` in `march.json`, the March odds' own strengths.
- **Conference race** (`vRace` in `05j-next.js`). `#predictions/march/league` lists every league with its three likeliest winners; `#predictions/march/big-ten` and so on is
  one league: the table as it should end, chances to finish first and to win the tournament, and the six games left that say most about first place (`races` in
  `big-games.json`). The other views have addresses too (`/wins`, `/resume`). A team page's conference links to its race. Test: `research/cbb-next/march/race.py`.
- **Back** returns a reader to the same place in a list (`turnTo` in `05a-page.js`: each stop in the browser's history remembers how far down and how much was open).
- **Round two** (`05k-stakes.js`, `03h-stakes.css`; studies in `research/cbb-next/stakes` and `classes`). March odds has a "Wins they need" view;
  Predictions has Big games; Leaders has Risers (freshmen beside their recruiting rank, every class since 2009-10 but two, most improved, and what a
  recruit is worth); a team's Overview has wins needed, its biggest games left and its portal class. The three from the season odds share one set of runs.
  Dropped: a number for how much worse a team is without each man. A star's absence is worth about 2.5 points on average, and With / Without splits
  do not predict the next game he misses (r .01).
- **One chance a game.** The season odds are run on the Predictions tab's own margin for every game (`predictions.Model`, called by
  `next_march.known`), and a team's strength in a tournament is its rating plus the forecast's part for what the rating is made of. Before, the odds
  had a plainer model (rating and an average home court), and the two parted by 10 points or more in 1.9% of games. On 31,713 games after Dec 29,
  2017-18 to 2025-26, with weights from earlier seasons: where they were 8 or more points apart (1,697 games) the odds gave the side the forecast
  liked more 51.7%, the forecast 61.6%, and it won 59.2%. The season odds themselves were as good either way over eight past seasons (Brier sums:
  the field 224.5 and 224.5, league titles 184.1 old and 183.1 new). The gate stops a game more than 3 points from the Predictions tab.
- **What the committee looks at** (`likes` in `next_march.simulate`): wins above bubble, the results rating, and two counts of wins over good teams, each counted
  inside the run. Without the last two, teams outside the six big leagues got 1.7 fewer bids a season than we said. **Men who sat out** the last game count for a week in full,
  by half for two more, then not at all (`still_out`). `march.json` ends each row with `pts` (points better than an average team on a neutral floor, without
  the men who sat out) and its head has `home_pts`.
- **The numbers the page quotes about its own odds** are in `research/cbb-next/march/quotes.json`, with a fingerprint of the simulator they came from. Change the
  simulator or its settings' meaning and `test_next.py` stops until the past seasons are run again (how: top of `quotes.py`); `next.mjs` compares the page with the file.
- **Real shooting** (`shooters`; study in `research/cbb-next/shooting`): what a man would make from three and at the line over many tries. His
  makes, his earlier seasons and what shooters like him make, with an 80% range. None under the floor of tries the file names. On the page: Risers,
  Shooters (best, due to cool, due to heat up; the last two at 40 tries or more) and a card on top of a player's Shooting tab.
- **Roster builder** (`roster`; study in `research/cbb-next/roster`): every man's rating and minutes score for next season if he stays or moves, and
  the weights that turn a roster into a team rating; `project.mjs` does the sum in the browser. Typical miss 4.78 from December, 4.54 from the
  finished season (last season's rating, pulled in: 6.07 and 5.67), over 3,573 team seasons. The fit moves with the date: blending the two
  neighboring cuts missed by 4.65 on Jan 20 where a fit of its own missed by 4.65. A man counts for what he is (`b` is 1: a multiplier oversold every
  man), and his rating is the average of this model's and `next_players`', the same number his What's next tab shows (`next_roster.men`). It does not say who will leave. On the page: a team's Next season
  tab. It opens with everyone who has a year left but the men with a 90% chance or better at the NBA (`pros`), says who they are and that it is a what-if, shows a range on
  the men added (`change`), and warns above the highest call ever tested (`most`). Recruits are left out: one freshman's effect failed the test. A built team has
  its own link after `/build/`: nothing, or only men added, is the opening roster; `all` is everyone; the ids of the team's own men are changes from everyone. Under it, what the builder said about that team in each finished season and what
  happened (`roster-past`, made once a year by `research/cbb-next/roster/past.py DIR` after `next_freeze.py --work DIR`; the rosters are the men who ended up playing).
- **Outside the big leagues** (a choice in the conference menu of Player ratings): 849 men who moved up since 2016-17, ordered the December before. Top fifth
  by the rating: 36% rated +5 or better there; by points a game 19%; everyone 13%. A player's What's next tab can put him on any team in the builder.
- **NBA chances.** The pull-in at the top has terms of its own for juniors and seniors on "lasts". An age ending in .30 is a stand-in for the class, not a birthday: it counts only when it puts a man a year or
  more behind. Tests: round six of `research/cbb-next/future`.
- **Best games** counts men listed with no minutes in their team's total (`forecast.logs(listed=True)`), so one free throw by such a man no longer loses the game. About 1 game in 100 still has no box on file or one that does not add up.
- **What a team is made of.** `men` is the total of every man's points; what it leaves of the team's rating is a row of its own when over 2, and there is no card under 5 games. Twins carry how far off they are (last value).
  Returners, new transfers, freshmen and other newcomers (`oth`: junior college, Division II, abroad, or no earlier D1
  season on file) count each man once and add to 100. A man's points use the portal file's share: D1 games, minutes over 40 a game.
- **Most improved** has two ratings a season: without the recruiting part (`rating_last`, `rating_now`: what the gain is judged on) and as his page
  shows it (`page_last`, `page_now`). The gain is cooled: part of a gain so far is luck, so it is multiplied by what men have kept to the season's end (.78 in December, `gain` in the classes seed).
- **The translator** (`translate`) has a fit at each of the four dates too, on lines and team strengths as they stood then. `parts` holds one or two of them and their weights; the page adds the answers up.
- **How it is refreshed.** `college-basketball-next.yml` runs `pipeline/college/next_refresh.py` each morning (12:41 UTC, again at 15:11
  in case GitHub skips one), after the 10:29 rebuild and from the files it committed, plus ESPN's schedule. It rebuilds March odds
  (100,000 seasons, one fixed seed), wins above bubble, wins needed (`wins`) and biggest games (`big-games`) from those same seasons,
  best games, last five, NBA chances, next season, the translator's men, twins, freshmen and most improved (`risers`), the portal
  (`portal`) and this season's `made-` file. It also writes real shooting (`shooters`) and the roster
  builder (`roster`). Past seasons' `made-` files change once a year (`next_refresh.py --made 2025-26`), and so does each finished season's `best-games-of-` file (`--best 2025-26`; next.mjs fails when one is missing) and `ranks`, the rankings our own recruiting list lacks (`next_ranks.py --work DIR`), and `public/cbb/years/`, which men are in a fifth year of college or later (`class_years.py --work DIR`, B619), and `home` with `research/cbb-next/pack.py`.
- **Two more yearly files,** `freshmen-past` and `recruits`, once the season and the NBA's are over: `research/cbb-next/classes/make.py`
  (about 12 minutes; needs the working files of `future/` and `translate/`), then the `freshmen-past` and `recruits` lines of `pack2.py`.
  Move the years on first: the scripts in `classes/` name 2025, 2026 and 2026-27. `pack2.py` as a whole also writes the four daily
  files, so rerun the morning job after it.
- **Nothing is fitted in the morning.** What finished seasons taught is in `pipeline/college/seed/next/`. Each fall, when `CURRENT` moves:
  `python3 next_freeze.py S --work DIR` (about 15 minutes, needs pyarrow and the network) and `python3 next_lead.py` (20 seconds), then commit that folder and `lead.json.gz`. Until then the job stops
  and says so. March: 2015-16 on, committee habits from every tournament on file. Game values: 2009-10 to 2020-21. Players and
  translator: every finished season since 2009-10. The player models are fitted at four points of a season and blended by date. So is
  the rating a man is on pace for and what a transfer will end on; what was expected of him in spring does not depend on the date.
  Each list against the same list at season's end, 2017-18 on, by fits that had not seen the season:

  | Cut | Freshman top 25 | Most improved top 25 | Its gain, said and real | Portal top 10 |
  |---|---|---|---|---|
  | Dec 23 | 73% | 32% | 3.7, 3.7 | 72% |
  | Jan 20 | 79% | 45% | 4.2, 4.2 | 79% |
  | Feb 20 | 86% | 61% | 4.7, 4.6 | 84% |
  | Season's end | 90% | 72% | 5.0, 4.9 | 88% |
- **The gate** (`gate` in `next_refresh.py`; `test_next.py` breaks each check) runs before anything is written: the sums (76 in, one champion,
  one winner a league), ranges, records against the box scores, dates that go backward, D1 games the site's files lack, men or teams that
  drop out, and odds that move more than a team's new games explain (limits set from 30 weeks of three past seasons). Wins
  needed and biggest games must show the very odds on March odds, and a win and a loss must average to them; each school's transfers must
  add up, and every man who came must have left somewhere. Then `next.mjs` runs on the files. A failure keeps the last good ones and turns `cbb-next` red.
- **The connector:** `cbb_season_ahead` (`api/_cbb-ahead.js`, 3.18.0) answers March odds, NBA chances, next season's rating, real shooting, risers and best games,
  and (`api/_cbb-more.js`) the games to come, big, wild and comeback games, a lead's chance, another league and our accuracy, from these files;
  `cbb_team_profile` has the team cards (`api/_cbb-cards.js`). A lead's chance and the league sum are written twice, on the page and there. `season-ahead.mjs` runs the page's own lists beside it, and its accuracy lines must be on the page word for word: change one, change both.
- **Not covered:** March odds, wins needed and biggest games stop on the day of the first league tournament game, or March 1 if sooner, and the page keeps the last
  ones with their date: the simulator plays every tournament from its start, so it cannot use one that has begun. Nothing runs from
  April 15 to December 20, as the player models have not been tested earlier in a season.
- Not on the page on purpose: what drives a player's NBA chance (wrong for the men at the ceiling), breakout picks and
  similar-player forecasts (no better than the plain list), consistency, big-game scoring, 10-0 runs, halftime changes by team.

## Open items

1. Lendeborg and Flagg, above.
2. `check:seo` fails on `basketball-coaching-savant.html` only, and `npm run lint` on the bundled Flappy Hoops file only.
3. 2026-27 ages come from the Monday step, because T-Rank refuses GitHub's runners (403). Its file has only 99 rows so far, so
   same-age coverage for 2026-27 is 58.6% today and rises as the file fills.
4. Headshots: 97% of players overall (98.5-99.6% high-major, 97.3-98.8% elsewhere), far above the 66% in the spec's test. A sample
   of 300 was checked: real, unique photos. The rest show initials.
5. Birthdates: the main source is T-Rank's file. If it went away, same-age pools would lose most coverage.
6. NET: only 2025-26's final table could be read, 359 of 365 teams. Quads are "not tracked" for older seasons, and 2026-27 starts
   when NET publishes.
7. Lines: ESPN for 2022-23 and 2025-26, CBBD for 2023-24 and 2024-25.
8. CBBD portal rows were not used: transfers come from team changes in our own game tables.
9. Non-D1 games are in the game log and in no rate.
10. Trademark check on "Savant" before heavy promotion.

## Leagues of 2009-10 and 2010-11, and who won each tournament (B675, B676)

ESPN's team table for 2009-10 and 2010-11 leaves out four leagues (Ohio Valley, Southland, Big South, Great West), so 20 teams
a season read as a league they joined later. Their real leagues are in `pipeline/college/seed/conference_leagues.json`, from
ESPN's standings; every build reads them (`confrec.leagues`), and `put_leagues_right.py` put the published files right.
CBB Coaching's conference tournament, NIT and CBI results come from `pipeline/college/coaching/events.py`: a third-place game
never decides an event, and one called off has no champion. `pipeline/college/test_leagues.py` holds both.
