# Film Room (preview)

One college game, UConn at Michigan on Nov 6, 2026, where a tap on a stat, shot, area or five plays those possessions from
the official full replay on YouTube. The page is `public/film-room.html`: not linked anywhere, not indexed, not a release.

- **Video:** YouTube's own player, on the official March Madness channel. WCE never downloads, copies or reads the video,
  draws nothing over it and never charges to watch it. NFL videos refuse to play on other sites (checked Dec 29, 2026).
- **Plays:** `python3 tools/film-room/build.py` pulls ESPN's plays, the men on the floor and the box score, and stops if they
  don't agree man by man. The two places ESPN disagrees with itself are listed in `KNOWN` and in the page's footer.
- **Times:** first guesses, from the real time ESPN logged each play and the replay's chapter marks. The replay cuts most
  breaks, so a guess can be a minute or more off. A person fixes it with "Fix the time": pause while the clock is running and
  type what it says. One reading corrects the plays up to the next long stoppage. "Copy my times" gives the list to put in
  `anchors` in `build.py`; until then the readings stay on that person's own device.
- **Check:** `npm run check:film-room`.

Before it could be more than a preview: a ledger row for its numbers, the times checked, a refresh for new games, and Adam's go.
