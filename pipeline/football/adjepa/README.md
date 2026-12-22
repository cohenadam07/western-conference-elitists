# Adjusted EPA

`epadbx` (quarterbacks) and `epacarx` (running backs) on NFL Savant, 2013 on: a man's EPA per play with the help and the
hurdles around him taken out. It is the model's view, not a verdict.

    adjusted EPA = the plain EPA on his card + what each thing around him was worth, against an average play that season

| Part | Quarterbacks | Running backs |
|---|---|---|
| `def` | the eleven defenders, their coordinator, the box, the coverage and the rush | the same, without coverage |
| `rec` | receivers, tight ends and backs on the field | the other skill players on the field |
| `line` | the line, by the pressure it allows | the line, by yards gained near it |
| `sit` | down, distance, field position, score, clock, tempo, personnel | the same |
| `play` | play-action, screens, motion, RPO (charted since 2022) | not used: it made no difference |
| `wx` | wind, cold, rain, roof, surface | not used: it made no difference |
| `qb` | | the quarterback he runs beside |

A plus is EPA he gets back because he had it harder than average. The parts sit on the card as `ax` and add up to it.

**What it cannot see.** His own play-caller and team are in the model, so they are not mistaken for something else, but are
not taken out: the data cannot tell a quarterback who never changed teams from his offense. The line is the softest part.
There is no receiver version: rated per target or per route, a receiver's adjusted EPA said less about his next season
than his plain EPA did (`research/nfl-adjusted-epa/`).

## How it works

One ridge regression for dropbacks and one for carries, on every play since 2013. Each man, defense and coach gets one
effect, pulled toward average until his plays insist. The line is different: linemen barely move EPA in any one season, so
they are rated on what they do (pressure, line yards), using only *other* games than the one being priced, and that
rating is turned into EPA by a fixed price (`LINE` in `spec.py`).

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

Half-seasons from 2018 on, each predicted from earlier seasons and the other half of its own (`validate.py 2026`).
A slope of 1 means the part is the right size.

| Part | Quarterbacks: slope | t | Running backs: slope | t |
|---|---|---|---|---|
| `def` | 0.88 | 6.2 | 0.95 | 7.5 |
| `rec` | 0.94 | 3.4 | 0.71 | 1.4 |
| `line` | 1.54 | 3.1 | 1.32 | 2.8 |
| `sit` | 1.01 | 9.0 | 0.89 | 8.0 |
| `play` | 0.84 | 2.2 |  |  |
| `wx` | 1.23 | 3.8 |  |  |
| `qb` |  |  | 0.84 | 1.7 |

t is how sure it is that unseen plays are predicted worse without the part; 2 is the usual bar. The backs' `rec` and `qb`
parts fall short of it.

- Second calculation: `check.py`, 2026 through week 15. Every man agrees to within .0001 EPA a play.
- Outside: ESPN's QBR carries its own opponent adjustment (QBR less raw QBR). Ours for the defense agrees with it at .56
  over 506 quarterback seasons.
- Next season's plain EPA for quarterbacks with 200 dropbacks both years: .370 from plain, .362 from adjusted
  (344 pairs); for those who changed teams, 100 dropbacks, .246 and .315 (77). For backs with 100 carries: .219 and .193 (373). It is an account of
  the season he had, not a better forecast of the next one, and 77 movers are too few to claim more.
