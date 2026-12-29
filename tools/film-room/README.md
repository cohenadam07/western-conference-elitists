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

Before it could be more than a preview: a ledger row for its numbers, the times checked, a refresh for new games, and Adam's go.
