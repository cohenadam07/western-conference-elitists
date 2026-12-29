# Film Room (private demo)

One college game, UConn at Michigan on Nov 6, 2026, where a tap on a stat, shot, area or five plays those possessions from
the official full replay on YouTube. The page is `public/film-room.html`: not linked anywhere, not indexed, not a release.

- **Video:** YouTube's own player, on the official March Madness channel. WCE never downloads, copies or reads the video,
  draws nothing over it and never charges to watch it. NFL videos refuse to play on other sites (checked Dec 29, 2026).
- **Plays:** `python3 tools/film-room/build.py` pulls ESPN's plays, the men on the floor and the box score, and stops if they
  don't agree man by man. ESPN's play-by-play and box score differ on two things: who missed two technical free throws (its box
  score and a game story say McKenney, `SHOOTER`) and one Thiam assist (`KNOWN`). The page's footer says both.
- **Demo:** the page opens on four stories (`tour` in `build.py`, every number counted from the clips it plays). A tap on any
  stat, shot, area or five in the other tabs still works.
- **Times:** ESPN logs the real time of every play, within 2 seconds of the game clock on 116 of 124 live exchanges. Between
  long breaks the replay is taken to run in real time, so each of the game's 15 stretches needs one number. A person gives it
  at `/film-room.html?check=1` by typing one game-clock reading; the demo's clips sit in 12 stretches. "Copy my times" gives the
  list for `anchors` in `build.py` (and `pins`, single clips set by hand). Until then the times stay on that person's device,
  the demo ignores them, and its clips say their start is estimated. YouTube's own chapters are automatic and rough: they only
  feed the first guess.
- **Who can open it:** previews ask for a Vercel login. Anyone else needs a share link made in Vercel, which can expire or be
  revoked. This repo is public, so the page's code and ESPN's play data can be read on GitHub. Never put a team's film,
  tags or name here.
- **Check:** `npm run check:film-room`.

## A real game tagged by software (`/film-demo.html`)

Two whole Division III games: Dickinson at Gettysburg, women, Feb 7, 2017 (`gettysburg-2017`), and Franklin & Marshall at Gettysburg,
men, Feb 18, 2015 (`gettysburg-2015`, `?game=gettysburg-2015`). Both films are by Community Media of South Central PA, CC BY-ND 3.0, and
play whole and unchanged from the Internet Archive; the page only moves to each play. That licence covers the film, not the
schools' or players' own rights, so ask the station before showing it to buyers. Not linked, not indexed, not a release.

- `games/<id>/log.json` is the school's own play-by-play and box score (`open_game.py ID PAGE.html`, read by `align/sidearm.py`).
- `games/<id>/clips.json` is `align/lineup.py FILM log.json`. Nobody typed in or moved a time.
- `open_game.py` builds `public/film-room/<id>.json` and stops unless all 12 stats of every player equal the box score. To add a game, add it to
  `GAMES` there and to `GAMES` in the page.
- **How close, women's game (Dec 29, 2026; the men's is under "A score but no clock" below):** of 38 random shots compared with the film by eye, 36 were within about 2 seconds. In the other two the
  official log itself was 8 and 10 seconds off; one of them is now marked unsure, the other can't be told from the scoreboard.
  Of 12 random rebounds and turnovers, 9 were right, one was 3 seconds early and two could not be judged from the film.

## Lining up a team's own video (`align/`)

`python3 tools/film-room/align/lineup.py VIDEO PBP.json > clips.json`, with nothing typed in by a person. Needs `pip install
rapidocr-onnxruntime opencv-python-headless scipy` (free, runs on an ordinary computer) and ffmpeg.

- **`read.py`** finds the game clock and the scores on screen by itself (a clock is the text that counts down in real time) and
  reads them four times a second. It also reads a scoreboard on the gym wall while the camera pans.
- **`fit.py`** matches that to the play-by-play through cuts, replays, halftime and clock corrections. The baskets must change the
  score on screen at the logged times, or it refuses. Each clip gets a likely error and a sure or unsure mark; a play the film
  skips is reported missing. With no play-by-play it lists baskets and whistles only: no names, no misses.
- **`sidearm.py`** turns a college athletics site's box score page into the play-by-play, and stops if its points don't add up.
- **A score but no clock in the graphics:** `read.py` finds the score by how its digits change and, if they are made of lit bars, reads
  them bar by bar. Then it looks for the arena clock above the baskets and follows it as the camera moves. What it follows must prove
  that it runs (a 2011 banner reads as 0:11), and the whole game settles whether a 1 was a 7.
  Proven on a second whole game, Franklin & Marshall at Gettysburg, men, Feb 18, 2015 (same station and licence): every score right to the
  final 62-76, 234 of 245 logged plays placed, 169 marked sure. Of 24 random shots watched on the final version, 22 were within about
  2 seconds, one about 3 off and one 4 to 5 off (the log's own time). With known clock readings hidden from it in 14 patterns, all 66
  plays it still called sure were within 2 seconds. It takes about 11 minutes to read a 68 minute film.
- **When the log runs late:** nobody posts a basket before it goes in. If scores keep going up before the logged time, `place()` times
  baskets by the score instead, splits the difference where the two disagree by a few seconds, and keeps a miss ahead of its putback.
- **`noscore.py`** is the fallback for film with no readable scoreboard: camera movement and whistles. Proven on invented film only.
- **`testvideo.py`** draws eight test films with known truth. **`test_align.py`** and **`test_noscore.py`** are the checks.
- **What limits it:** the play-by-play. A miss or turnover logged 10 seconds late gives a clip 10 seconds late, and nothing on the
  scoreboard shows it. School operators also post scores late, about 3 seconds on the
  first real game, 40 at worst on the college one. `place()` learns each film's habit and marks a basket unsure when the score is later than that.
- **Allowed film only:** a team's own, with permission, or openly licensed. Never YouTube. No team film, log or clip goes in this repo.

Before it could be more than a preview: a ledger row for its numbers, the times checked, a refresh for new games, and Adam's go.
