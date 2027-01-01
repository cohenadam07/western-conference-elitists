# Media Savant

Grades what media personalities say about the NBA. The page is `public/media-savant.html` (`/media-savant`); its data is `public/media/`.

1. **Takes** are typed in by hand, one file a person, in `takes/`: exact words, the day, the link, and a claim that can be checked. Nothing is
   collected by a script, and no take is paraphrased. The standing readings ("out" means below our forecast over three seasons, "star" means a
   top 30 season within five) are at the top of `claims.py`. File a take's reading **before** looking up how it came out, and never change it after.
2. **The chance** it had that day comes from `claims.py`, on GM Savant's player values and forecasts (`base.py`, `fit.py`, `price.py`) and team
   records and lines (`teams.py`). Heat is 100 minus the chance. Takes no model prices are kind `fact`: right or wrong, no heat.
3. **The page's file** comes from `build.py`.

```
python3 base.py                      # the player table, from files in this repo and the Data Room  (~/gmw, or $MEDIA_WORK)
python3 fit.py proj 1985 2026        # the forecast of each summer, on seasons finished by then; also instream 2001 2026, picks 1990 2026
python3 build.py bill_simmons        # 15 seconds
python3 test_takes.py                # every result again, with other numbers (npm run check:media)
python3 test_price.py published      # our forecasts against GM Savant's own
python3 test_price.py 1990 1998      # the chances on past summers; then `sum`
```

Live takes move with the season: run `build.py` and `test_takes.py` to grade them again. There is no job for it yet, so the page says what day it
was graded. To add a person: a file in `takes/`, then `build.py`, which also keeps `public/media/index.json`.
