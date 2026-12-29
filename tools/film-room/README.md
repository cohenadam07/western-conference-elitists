# Film Room (private demo)

One college game, UConn at Michigan on Nov 6, 2026, where a tap on a stat, shot, area or five plays those possessions from
the official full replay on YouTube. The page is `public/film-room.html`: not linked anywhere, not indexed, not a release.

- **Video:** YouTube's own player, on the official March Madness channel. WCE never downloads, copies or reads the video,
  draws nothing over it and never charges to watch it. NFL videos refuse to play on other sites (checked Dec 29, 2026).
- **Plays:** `python3 tools/film-room/build.py` pulls ESPN's plays, the men on the floor and the box score, and stops if they
  don't agree man by man. The two places ESPN disagrees with itself are listed in `KNOWN` and in the page's footer.
- **Demo:** the page opens on four stories (`tour` in `build.py`, every number counted from the clips it plays). A tap on any
  stat, shot, area or five in the other tabs still works.
- **Times:** first guesses, from the real time ESPN logged each play and the replay's chapter marks. The replay cuts most
  breaks, so a guess can be a minute or more off. A person fixes them at `/film-room.html?check=1`, which queues the clips the
  four stories use: find the play, tap "This is the moment". Each one also moves the plays around it. "Copy my times" gives
  the list for `anchors` (clock readings) and `pins` (single plays) in `build.py`; until then they stay on that person's
  device and the demo ignores them. A clip nobody has checked says so on the page.
- **Who can open it:** previews ask for a Vercel login. Anyone else needs a share link made in Vercel, which can expire or be
  revoked. This repo is public, so the page's code and ESPN's play data can be read on GitHub. Never put a team's film,
  tags or name here.
- **Check:** `npm run check:film-room`.

Before it could be more than a preview: a ledger row for its numbers, the times checked, a refresh for new games, and Adam's go.
