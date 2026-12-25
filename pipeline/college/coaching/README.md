# College Basketball Coaching Savant — the pipeline

The engine behind `public/college-basketball-coaching-savant.html`: every men's Division I head coach, judged
from the floor up. Spec: *College Basketball Coaching Savant: the spec (v1, decisions made)*, Nov 5, 2026.
Shipping notes, every check and the review list: `COLLEGE-BASKETBALL-COACHING-SAVANT.md` at the repo root.

It builds on College Basketball Savant (`pipeline/college/`) and never re-pulls what it has: the ESPN raw
archive, `rebuild.py`'s lineups, stints, possessions and safe-lead rule, the season files' Savant value and
rate, College Savant's team ratings, and its cached CBBD rosters, recruits and lines.

## Where things come from

| module | what | source |
|---|---|---|
| `espn_coaches.py` | ESPN's season coaches: coach id, name, birthdate, team, W-L | ESPN core API, cached under `out/cbcs/espn-coaches/` |
| `wiki.py` | program histories (yearly records, coach lists, tables) and coach biographies (head and assistant stints) | Wikipedia's API, 50 titles a request, 1.1 s apart, raw cached under `out/cbcs/wiki/raw/` |
| `wiki_seasons.py` | team-season articles: head coach, interim tag, record, assistants | the same |
| `polls.py`, `tourney.py` | AP polls every week; NCAA Tournament games and seeds (checked against Wikipedia's bracket every year); NIT, CBI/CIT/Crown, conference tournaments | ESPN core API; the ESPN raw archive; Wikipedia |
| `eada.py` | men's basketball expenses, revenues and coach counts per school-year | U.S. Department of Education, Equity in Athletics |
| `games.py` | every game through College Savant's `rebuild.py`, plus team and media timeouts, challenges, fouls, live-ball turnovers, the timeout's caller on each possession, and shot zones twice: garbage out (`shots`) and garbage in (`zones`, how College Savant's shot diet counts them) | the ESPN raw archive, 2013-14 on |

## The engines

| module | what it computes |
|---|---|
| `registry.py` | one head coach per team-game: the infobox, the program list and ESPN, reconciled; split seasons cut by the running record; interims; every row sourced |
| `rosters.py` | where every player-season came from (returning, transfer, high school, JUCO or non-D1, international), his next stop, WCE's recruiting class score; the portal cross-check |
| `expect.py` | the roster model (the headline) and its out-of-sample test against last season's net and the preseason AP rank; AP context; wins above the spread |
| `develop.py` | change in Savant rate against D1's expectation for the class step and level |
| `rotation.py` | the Rotation Map on a 40-minute clock (halves from `config.PERIODS`), off-script causes, closing, early-foul sits |
| `units.py` | five-man units and pairs; lineups judged from their parts, and the test that labelled it unvalidated |
| `cts.py` | one coach-team-season: results, game management, identity, splits; ratings as of each game date |
| `fit.py` | profiles and coaches' systems; the portal test that decided the label ("similar players under him") |
| `modules.py` | percentiles, careers, comps, mentors, scouting lines (Basketball Coaching Savant's, copied) |
| `config.py` | the stat registry and the rules by season (timeouts, media windows, challenges, foul trouble) |
| `build.py` | the two-pass build; `--merge <season>` rebuilds one season against saved bundles |
| `cloud_cbcs.py` | the nightly refresh inside College Savant's cloud run, and the bundle the Mac pushes for it |

## Running it (the Mac)

```
python3 espn_coaches.py pull 2003 2027
python3 wiki.py all && python3 wiki_seasons.py fetch && python3 wiki_seasons.py parse && python3 wiki.py coaches
python3 polls.py pull 2003 2027 && python3 polls.py build
python3 tourney.py wiki && python3 tourney.py build
python3 eada.py download && python3 eada.py extract && python3 eada.py build
python3 games.py 2013-14 ... 2026-27          # about 30 s a season
python3 registry.py && python3 rosters.py && python3 expect.py && python3 develop.py && python3 fit.py
python3 build.py                               # full build, about 10 minutes; writes public/cbcs and out/cbcs/bundles
python3 build.py --merge 2026-27               # the season in progress only, about 2 minutes
python3 ../../../tools/savant-cbcoaching/assemble.py
python3 cloud_cbcs.py bundle <dir>             # then push <dir> to branch cbcs-bundles (Adam's call; see the notes)
```

Check: `npm run check:savant-cbcoaching` (also inside `check:savant`).

## Things that are not obvious

- **ESPN's TV timeouts.** In 0.1-2.6% of games a season ESPN logs no TV timeouts and the breaks come through
  as team timeouts; those games are left out of every timeout stat (`cts.py`), and the Data Room says which.
- **Challenges are read from the parenthetical.** ESPN's type id and the "charged with a timeout" clause each
  contradict it on part of 2025-26; the rule (a second challenge only after a win) sided with the parenthetical.
- **"Decided" is the last garbage run.** The safe-lead rule flags the final seconds of most close games;
  the Rotation Map's blowout cause starts at the final unbroken garbage run with a minute or more left.
- **Staff seasons are seasons, not stints.** A season the team-season infobox and his biography both list is one
  season (and two Wikipedia titles that redirect to one article are read once). Until Dec 18, 2026 both counted it
  twice, in "seasons on D1 staffs before it" and in each head coach's count under Lineage, which is what picks the
  suggested mentor; `build.staff_counts_hold` now stops a build whose printed count is not the seasons it lists.
- **A coach's biography can be linked only from a team-season page.** The infoboxes link some coaches by a title the
  program pages never use ("Jay Wright (coach)", "Frank Martin (basketball coach)"); until Dec 18, 2026 those 170
  articles were never fetched, so the two ids of one man could not be joined. `wiki.py coaches` reads them (after
  `wiki_seasons.py parse`), and `cloud_cbcs.py bundle` refuses while any linked title is unfetched. The 217
  unconfirmed team-seasons the fuller biographies add were reviewed and shipped with the Dec 21, 2026 rebuild (30
  coaches at 30 programs, each run inside his own biography's head stint and between the right neighbours). Build a bundle
  from a CBCS_OUT whose `bundles/` are cbcs-bundles' own: the Mac's `out/cbcs/bundles` are Dec 3's, from before the
  sec_poss fix.
- **A rebuild can change a coach's id.** The id is his article's title, so a program page that starts to link him gives
  him a new one. `registry.py` compares with the registry.json it is about to replace and writes `renamed`, which
  `load()` adds to its own moves: the old address and the stored bundles follow. So rebuild over a copy of the live
  bundle's registry.json, never an empty folder. After a rebuild, compare every team-season's coach and record with the
  live build's before pushing: the Dec 21 one would have cost Norm Roberts his 4-0 and Murry Bartow his 10-10.
- **A coach a program's list names without a link is joined at `load()`** (B125, Dec 2026). The plain row gets the
  name's own id with the team's (`pat-skerry-119`); `plain_moves` joins it to the one linked coach of that name at the
  team when they never share a season and its seasons sit within `PLAIN_GAP` (2) of his, or inside a head stint at the
  program in his biography. Anything else is held in `moved_held`. `registry.py` writes the same file every run: the
  name match used to pick between the two ids in set order.
- **A program list's record is one season's, once** (B170, Dec 2026, `wiki.py parse`). A yearly-record line whose
  season covers several years (Belmont's "1953–56 … 58–42 (.580)", a coach's whole tenure) gives no season a record;
  so does a line that links one season and shows another (Old Dominion's 2015-16 line shows "2014–15"). Two rows of
  one coach in one season add up only when their records differ: the same record twice is one season written twice
  (Florida State's 1971-72 in its season table and its Final Four table). It changes `wiki/programs.json`, which the
  Mac builds and the cloud receives in the bundles, so it reaches the pages with the Mac's next registry rebuild.
- **A season's games and stats follow its rows** (B183, Dec 2026). A fix that moves a season a time (B177, B179) or
  takes a row away leaves the id in two places it never reached: `who` (each game's coach) and the stored bundles'
  coach-team-seasons, keyed by id. `who_follows()`, last in `load()`, gives a game whose coach no longer coaches its
  team that season to the season's one coach; `build.follow_rows()`, in `load_bundle()` before `drop_removed()`, does
  the same for a stored coach-team-season, its team file and its Data Room rows. Bethune-Cookman's 2009-10 stats had
  stood on Oregon State's 1910-11 Clifford Reed. A season with two coaches or none is left (Ohio State 2023-24, Lamar
  2019-20 to 2021-22): a bundle cannot split its games again.
- **A season his own article gives him is his** (B177, Dec 2026). `stint_rows()`, in `load()` after the moves: a
  season inside a head-coaching stint the coach's own article gives, at that team, under his name or another form
  of it (B164's forms, his title's, or a given name one letter off: Navy's "John Perry" for Jon Perry), is his when
  the id it stands under has no biography of its own. An id left with nothing, or only with seasons next to his
  there, joins him (20 on Dec 20 2026: Don Eddy's 12 Eastern Illinois seasons, Jimmy Needles's ten as "James
  Needles", Herb McQuillan, J. W. Stewart); otherwise only the seasons move (Bethune-Cookman's 2002-03 to 2009-10,
  "Clifford Reed Jr.", from the id of Oregon State's 1910-11 Clifford Reed to Clifford Reed's). A stint's school is
  matched by name ("Bethune–Cookman", "St. Ignatius (CA) / San Francisco"). An id does not join him whole when what it
  keeps falls in a season he already has at another school (Iowa's 1906-07 "John Griffith", while John G. Griffith's
  article has him at Idaho; Iowa's 1908-09 and 1909-10 move by the season).
- **Three more ways one man is listed twice** (B178, Dec 2026). In `twice_moves()`, a title with no biography (and no
  other title's article) reads as no link when the other title has one: Chattanooga's 1915-16 "John Spiegel" joins
  Johnny Spiegel, whose article gives that season. Two unlinked spellings at one program whose seasons there are all
  the same, two or more, are one man: Albany's "G. Elliot Hatfield" and "G. Elliott Hatfield", 1936-37 to 1942-43.
  `inside_moves()`: an id whose seasons, all at one program, fall inside another id's run there, under a form of his
  name, neither with a biography and no season shared, joins it: High Point's 1963-64 "Thomas Quinn" (25-7) inside
  Tom Quinn's 1962-63 to 1965-66. The programs table loses Albany's seven doubled Hatfield rows (153 to 146).
- **A card's name keeps its article's Jr., II or III** (B187, Dec 2026). `title_suffix()`, last in `load()` so no fix
  that matches by name sees it: where the article's title (without its "(basketball)") is the card's name plus a
  generational suffix, the title is the name. John Thompson III's card had read "John Thompson" beside his father's
  "John Thompson, Jr.", and Jeff Capel III's "Jeff Capel" beside Jeff Capel II's. Four cards.
- **Other initials are another man** (B186, Dec 2026). `other_initials()`, after `non_d1()` in `load()`: a card named
  by initials holds a school's rows under other initials (the first ones differ), so the school's list names a second
  man, and those rows move to a plain id for him there. Seven: Purdue's 1902-03 "C.I. Freeman" (8-0) had stood on O. L.
  Freeman, Middle Tennessee's coach; Illinois's "T.E. Thompson" 1910-12 on H. M. Thompson; Cal's "E. H. Wright"
  1920-24 (60-20) on J. T. C. Wright, App State's coach in the same seasons. A nickname is not initials ("Tubby Graves").
- **A non-D1 team has no coaching season** (B185, Dec 2026). `non_d1()`, right after `clean()` in `load()`: a season at
  a team the site has no name for is a non-D1 team's, from ESPN's coach list of every team that played a D1 team (the
  Data Room's games call each "Non-D1"): its rows and its games' coach go, and a coach left with none is removed.
  `build.drop_non_d1()` takes the same teams out of every stored bundle. Dave Bliss had stood at "3238" (Southwestern
  Christian) 2019-20 to 2026-27, and Chris Beard at Angelo State in 2013-14; eleven non-D1 coaches had cards.
  `carry_current` had dropped them for the season in progress only (B110).
- **A coach at two schools in one season** (B182, Dec 2026). `two_schools()`, in `load()` after `other_table()`: where a
  man's own article gives him one school in a season and he stands on record there, a row at another school that its
  coach list alone gives him goes when that season has another coach (Fordham's list ran Nick Macarchuk to 2003 beside
  Bob Hill; his article and Stony Brook's seasons have him at Stony Brook from 1999; Fordham's 2002-03 games go to
  Bob Hill). A school his article never names, with no program row linking his article, whose seasons under his id
  are one unbroken run and meet at least two of the article's seasons elsewhere, is a namesake's and moves to a plain
  id (UC Davis's Bob Hamilton, 1967-68 to 1988-89, off Navy's Bob Hamilton, born 1941). One season where two of his
  article's stints meet is not enough (Rudy Lavik, 1927-28).
- **One season's record given twice** (B181, Dec 2026). `doubled_rows()`, in `load()` before `coach_list_fill()`: a
  team-season whose record stands twice, once for its coach and once for another man, keeps only the man the
  program's coach list gives it, when the list gives the other a tenure that misses the season and whose seasons
  inside it add up to the list's W-L for him exactly. Ole Miss's season list gave 1976-77 (11-16) and 1977-78
  (10-17) to Bob Weltlich and again to Cob Jarvis; the list gives Jarvis 1968 to 1976, 87-117, and his eight
  seasons there are 87-117. A season with games on record is left to the games' own coaches.
- **A season the coach list and the season list agree on** (B179, Dec 2026). `coach_list_fill()`, last in `load()`:
  a season whose season-list cell names the school, not a man (B167 takes those off: Niagara's 1979-80 to 2011-12
  read "Niagara University Purple Eagles"), goes to the man the program's own coach list gives it, only when the
  two lists agree on him: every season of his tenure is on record with a record, he is its only man, and the
  records add up to the coach list's W-L for him. On Dec 20 2026: Joe Mihalich, Niagara 1998 to 2013, 265-203 in
  both (12 seasons back); W. H. Britton, Tennessee 1926 to 1935, 80-73 in both (3). Lamar's Tic Price stays apart
  (the list says 112-113, the seasons 111-109), and no coach is made here: Niagara's Pete Lonergan, Andy Walker
  and Jack Armstrong have no rows there, so their seasons wait for the parse to read the coach list (`wiki.py`).
- **Another team's table on the season list** (B176, Dec 2026). `other_table()`, after `clean()` in `load()`, reads
  `wiki/programs.json`: Green Bay's men's season list holds its women's table too, so Carol Hammerle, Kevin Borseth,
  Matt Bollant and Kayla Karius stood as men's coaches beside the men's in 44 seasons and alone in 1973-74 to 1980-81.
  A coach the program's coach list never names, whose record beside a named man's always adds to more than 45
  games, goes from that team (only list-sourced rows, no games), when the list holds at least three such seasons;
  an emptied season goes to the coach list's man, record unknown; a coach left with none is removed. Only Green Bay
  matches. The parse behind it is in `wiki.py`.
- **A record over 45 games is no one season's** (B175, Dec 2026). `clean()` sets it to unknown (`games_over` keeps
  the count): 14 rows, Belmont's tenure lines, Florida State's and Stony Brook's seasons counted twice, Xavier's
  "161-12" for 1952-53. The registry's real seasons top out at 45 (Oregon 1944-45) and at 41 since 1946. B170 fixes
  the parse behind most of them; this holds until the Mac's next registry rebuild and after it.
- **His article's birthdate is his** (B173, Dec 2026). `too_young()` first sets each linked coach's birthdate to his
  article's where it gives one: the registry took one only when it made his entry and filled an empty one from ESPN,
  so 121 coaches had none and ESPN's placeholder 1900-01-01 made Jim Shaw 123.8 at his first head job. B168's ESPN
  rule now applies only to a coach whose article gives no birthdate. B174: an article whose man would be past 70 at
  the coach's first head season and lists no coaching is another man's (Kansas State's "Frank Root" leads to Frank K.
  Root, born 1856), and the coach loses the link, its birthdate and its birthplace.
- **A comma between two full names is two men** (B172, Dec 2026). `joined()` splits "Walter S. Brokaw, F. Bennett"
  (Drexel 1907-08) and "F. Bennett, G. Doughty" (1908-09) as it splits "A/B", when every part has two words, so
  "Joe Dean, Jr." stays one man; B128's rules follow (each half joins a coach the registry has at the team, or the
  season has no coach on record), except in a season with its games on record (Charlotte's 2017-18 "Mark Price,
  Houston Fancher"), whose games would lose their coach (B162). `unreverse()` turns Oakland's "Mitchell, Frederick"
  around.
- **Dashes written as `&ndash;` are dashes** (B171, Dec 2026, `wiki.py parse`). Five lists (William & Mary, Army,
  DePaul, George Mason, Loyola Maryland) write them that way, and none of their records was read; their seasons fell
  back to a bare year and each coach's seasons moved one season early (Mike Krzyzewski's Army years read 1974-75 to
  1978-79). A cell that gives each man's part of a season ("Tom Schneider (1–10)/Joe Boylan (1–15)") is two men.
  Like B170 it changes `wiki/programs.json`, so it reaches the pages with the Mac's next registry rebuild.
- **The plain name can be another form of his** (B169, Dec 2026). `plain_moves` also joins a plain row to the one
  linked coach at the team whose name B164's `same_man_name` reads as the same man ("Kenneth" and Kenny Blakeney,
  "Marcel" and Marc Guley) or whose own article's title gives that name (Colorado's "Frosty Cox" beside "Forrest Cox",
  title "Frosty Cox"), with B125's season checks. It reads the teams his rows give him, not only his "teams" list,
  which can miss one; a title with no biography behind it ("Brett Reed" at Lehigh) counts as no link; and a name with
  a suffix ("Sr.") joins only a coach with the same one.
- **One man listed twice in a season under two spellings is joined at `load()`** (B164, Dec 2026). A program's list
  and its article each give the season's coach; when one says "Bob Doak" and the other 'Robert "Bob" Doak',
  `twice_moves` joins them if the surnames are equal or one letter apart, no shared season has a record for each,
  and the given names agree (`SHORT`, an initial, a quoted nickname) with only one of the two linked, or both titles
  lead to one article. Charlie and Jay Spoonhour (UNLV 2003-04) stay two. The rest are held in `moved_held`.
- **A school's name is not a coach** (B167, Dec 2026). `not_a_person` also reads a cell that names a school
  ("Niagara University Purple Eagles" stood as Niagara's coach for 31 seasons, 439-463; "South Park Junior College",
  Lamar's old name) or a link's leftover brackets ("Normal School ]]" at Western Kentucky). Those seasons keep their
  record with no coach on record, as B128's "Lamar Cardinals" did. The rule reads the name without a bracketed part at
  its end, so "Duane Klueh (Indiana State)" stays a man.
- **A birthdate can't make a coach a boy** (B168, Dec 2026). ESPN's dateOfBirth gave seven of today's head coaches a
  birth in 2003 or 2004 (Mike Morrell's card said "first head job at 14.9"), and a program list's link can lead to a
  namesake's article (A. W. Hamilton, born 1980, had Vanderbilt's 1903-04: "first head job at -77.0"). `too_young`
  at `load()` drops a birthdate that is not his article's when it makes him under 22 at his first head season, and
  moves a head season that starts before his article's man was 17 to the one other coach of that name at the team,
  else to the name's own id with the team's. An id left with no season forwards to where they went.
- **Player rates are not fully schedule-adjusted**, so the roster model carries each returning or transferring
  player's old team's net beside his rate (R² .62 to .74). For a returner that includes last season's team.
- **No CBBD row leaves the Mac.** `public/cbcs` and the cloud bundle carry WCE's numbers only; the check scans
  every published file for CBBD's field names.
- **Pages are assembled, never edited.** `public/college-basketball-coaching-savant.html` is
  `tools/savant-cbcoaching/assemble.py`'s output; edit `page-src` and run it. `npm run check:page-src` fails on one
  byte of difference (College Savant's page and the NBA coaching page had drifted that way until Nov 6, 2026).

## One number per stat (Nov 6, 2026)

A stat this page shows under College Basketball Savant's name is College Savant's number: box rates count D1-against-D1
games and turnovers per box-estimated possession, zones count garbage time, clutch net is College Savant's possessions
and formula. Where the two measure different things the name differs and the stat's `what` says how (`config.py`).
`npm run check:savant-cbcoaching-shared` compares every shared figure for every team. One season is
pinned as part coached (Will Wade, McNeese 2023-24): there his record plus the games with no coach must equal CBB
Savant's, and his rates are left out. Any other season with games the coach list leaves without a coach fails. Every stat also carries a unit
(`U` in `config.py`), which the page, the Leaders boards, the scouting lines and the connector print.

After own timeouts (later that day) is one count on both pages: `rebuild.py` records who called the team timeout
before each possession (`ato_by`) and whether ESPN logged the game's media timeouts (`tv`), `games.py` takes the
caller from there, and both `context.py` and `cts.py` count the team's own timeouts whose possession starts with a
shot or a turnover, garbage time out, games without logged media timeouts left out.

## The season in progress (Nov 6, 2026)

- **New games get their coach in the cloud.** The nightly refresh does not run `registry.py`, so `build.py`'s
  `carry_current` gives a current-season game nobody is assigned to the team's coach of record (its latest assigned
  game's coach, else its one registry row). A mid-season coaching change still needs the Mac's `registry.py`.
- **The Rotation Map is whole from game 1.** A row needs 60 minutes under the coach, or 2 a lineup game before a
  season has 30 (`rotation.MAP_MIN_PER_GAME`); one game used to draw an empty map. The page draws usual-window
  outlines from 8 lineup games (`rotation.WINDOWS_FROM_GAMES`, measured: the share of minutes outlined after N games
  still in a window at the season's end is 58-62% after one game, 77-80% after eight), and offers his last season's
  map with the men on this season's roster marked.
