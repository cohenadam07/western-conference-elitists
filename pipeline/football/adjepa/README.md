# Adjusted EPA

`epadbx` (quarterbacks) and `epacarx` (running backs) on NFL Savant, 2013 on: a man's EPA per play with the help and the
hurdles around him taken out. It is the model's view, not a verdict. The other positions have their own, below.

    adjusted EPA = the plain EPA on his card + what each thing around him was worth, against an average play that season

| Part | Quarterbacks | Running backs |
|---|---|---|
| `def` | the eleven defenders, their coordinator, the box, the coverage and the rush | the same, without coverage |
| `rec` | receivers, tight ends and backs on the field | |
| `line` | the line, by the pressure it allows | the line, by yards gained near it |
| `blk` | | blocking by tight ends, receivers and other backs, by yards gained near the line |
| `sit` | down, distance, field position, score, clock, tempo, personnel | the same |
| `play` | play-action, screens, motion, RPO (charted since 2022) | not used: it made no difference |
| `wx` | wind, cold, rain, roof, surface | not used: it made no difference |
| `qb` | | the quarterback he runs beside |

A plus is EPA he gets back because he had it harder than average. The parts sit on the card as `ax` and add up to it.

**What it cannot see.** His own play-caller and team are in the model, so they are not mistaken for something else, but are
not taken out: the data cannot tell a quarterback who never changed teams from his offense. The line is the softest part.

## The other positions

`others.py`, on the cards since NFL Savant 2.5.0. Each is a total over the snaps (or kicks) the card shows.

| Row | Who | From | What it is | Taken out |
|---|---|---|---|---|
| `epasnx` | WR, TE, RB | 2016 | EPA of the throws to him, per pass play on the field | defense, situation, play design, weather, against the average target to his position |
| `covepa` | CB, S, LB | 2018 | EPA of the targets he was charted on, from catches, yards, touchdowns and interceptions, per pass snap | how good the passing games he faced were, weather |
| `rushepa` | ED, DI, LB | 2018 | EPA his hurries (.16), hits (.40) and sacks (1.63) took away, per pass snap | how easily the offenses he faced give up pressure |
| `rsepa` | every defender | 2016 | EPA lost on the failed runs he tackled, per run snap | nothing: allowing for who he faced did not hold up |
| `pepax` | P | 2013 | EPA per punt | spot, weather, return team |
| `fgpax` | K | 2013 | field goal points over expected, per try | distance, weather |

The parts of the first three and of kicks sit on the card as `axs`, a punter's as `ax`.

- **A receiver's quarterback is left in.** With him taken out, the number said less about the next season than plain EPA did,
  for men who changed teams as well.
- **A defender is given back only a small part of what he faced**: .11 of it for a corner, .08 a safety, .05 a linebacker,
  measured by comparing each man with himself in the same season (`validate.py`: .107 +- .008, .081 +- .008, .052 +- .006;
  rushers 1.83 +- .17, 1.69 +- .25 and 1.95 +- .24, set at 1.8). What he faced is judged from the other
  half of the games, so his own play is not in it.
- **Not built.** EPA allowed while a defender is on the field: it did not follow him to a new team (.03), even with his
  teammates taken out. Single offensive linemen: five men share every play and the data cannot split them.
- The charting comes out after the plays. A game nobody has charted (`pfr_charted.py`:
  no target, hurry or hit in it, whatever sacks it has) is left out for everyone in it. A man charted in a game
  where the lineups never list him keeps what he was charted with.

## How it works

One ridge regression for dropbacks and one for carries, on every play since 2013. Each man, defense and coach gets one
effect, pulled toward average until his plays insist. The line is different: linemen barely move EPA in any one season, so
they are rated on what they do (pressure, line yards), using only *other* games than the one being priced, and that
rating is turned into EPA by a fixed price (`LINE` in `spec.py`). On carries everyone else who blocks is rated the same way.

Snap counts come out a day or so after the plays. Until then a game borrows each team's last counted one, and before a
season's first counts the parts that need them are left out.

| File | What it does |
|---|---|
| `spec.py` | which effects, how strongly each is pulled in, the price of the line |
| `plays.py`, `design.py` | the plays, and who and what was there |
| `season.py` | the daily run for the season being played: a few seconds, numpy only |
| `check.py` | the gate: the same numbers by separate code from the raw files. It fails the refresh |
| `build_state.py`, `solve.py` | the yearly build from finished seasons |
| `patch_archive.py` | puts finished seasons into the published archive and touches nothing else |
| `validate.py` | does each part hold up on plays the model has not seen |
| `state.json.gz` | what past seasons taught the model; `season.py` starts from it |
| `others.py` | receivers, defenders, punters and kickers |
| `past.json.gz` | the finished seasons' numbers |

## Every August

The daily run needs a state built for the season it is in. Without one the refresh still runs, the stat is left off that
season's cards, and the run prints a warning.

    cd pipeline/football
    NFL_SEASONS=2013-2026 ./fetch.sh        # about 1 GB
    pip install scipy
    python3 adjepa/build_state.py 2027      # about 5 minutes on four cores
    python3 adjepa/patch_archive.py ../../public/football-savant-data.json
    python3 tests_adjepa.py

Last season's line-ups are published after the Super Bowl, so a season's numbers move a little when it is finished.

## How it was checked (December 2026)

**Plays the model had not seen.** Half-seasons from 2018 on, each predicted from earlier seasons and the other half of its
own (`validate.py 2026`). A slope of 1 means the part is the right size, and over 1 that it takes out too little. t is
how sure it is that those plays are predicted worse without the part; 2 is the usual bar.

| Part | Quarterbacks: slope | t | Running backs: slope | t |
|---|---|---|---|---|
| `def` | 0.88 | 6.2 | 0.96 | 7.4 |
| `rec` | 0.94 | 3.4 |  |  |
| `line` | 1.54 | 3.1 | 1.26 | 3.1 |
| `blk` |  |  | 1.86 | 3.4 |
| `sit` | 1.01 | 9.0 | 0.89 | 8.0 |
| `play` | 0.84 | 2.2 |  |  |
| `wx` | 1.23 | 3.8 |  |  |
| `qb` |  |  | 0.83 | 2.2 |

**Stress tests** (`research/nfl-adjusted-epa/stress/`, 2013 to 2026 week 15).

- *The same man with different help.* Within one half of one season, his plays go better by about as much as the model says
  when he has more help: quarterbacks' receivers .80 +- .19, line 1.66 +- .57; backs' line 1.24 +- .42, blockers 1.28 +- .70,
  quarterback .60 +- .39. This is the test that failed the first version of the backs' teammates, which were rated on EPA:
  .20 +- .33. They are rated on line yards since.
- *Scrambled.* With each team's men swapped for another team's from the same season, the receivers, line, blockers and
  quarterback parts tell nothing about unseen plays (every t under 0).
- *Made-up seasons* where the true answer is known, drawn from real situations and real luck. The adjusted number was off
  by 14% less than plain EPA for quarterbacks and 9% less for backs, and put men in a truer order in 37 of 40. That includes
  leagues where teammates made no difference, where good players had good teammates (for backs the order was then no better
  than plain EPA's), and where effects were half or twice what the model assumes. Even perfect knowledge of the help leaves
  most of the miss: it is luck.
- *Settings.* With any family of effects half or twice as free, ranks correlate at .99 or better; a man moves about one place.
- *Second calculation.* `check.py` on 2026: every man within .0001 EPA a play. For 2013 to 2025 all 20 million entries of the
  plays table were rebuilt by separate code and the fit solved by a different method: no differences.
- *Odd cases.* Opening weeks, no charting, late, missing or doubled snap counts, no coaches listed, a man missing from
  the player file, rows in another order, pandas 2 and 3.
- *Outside.* ESPN's QBR carries its own opponent adjustment (QBR less raw QBR). Ours for the defense agrees with it at .56
  over 506 quarterback seasons.

**What it does and does not say about next season.** Plain EPA the next year, measured from the league average:

| | Pairs | From plain | From adjusted |
|---|---|---|---|
| Quarterbacks, 200 dropbacks both years | 344 | .352 | .345 |
| Quarterbacks who changed teams, 100 dropbacks | 78 | .227 | .306 |
| Backs, 100 carries both years | 373 | .190 | .173 |
| Backs who changed teams, 50 carries | 129 | -.046 | -.025 |

For a quarterback on a new team the adjusted number is the better guide (the gain is .01 to .15 with 95% confidence). For
the rest it is an account of the season he had, not a better forecast. It is also less steady from odd to even
games than plain EPA (quarterbacks .45 against .48, backs .16 against .22), because the help he takes with him from game to
game is gone. A back's own part of his EPA is small, and one season of it is mostly noise.
