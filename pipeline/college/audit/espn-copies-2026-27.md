# ESPN 2026-27: how the Mac's and the cloud's copies differ, and why (Dec 3 2026)

Step 5 of the 1.5.1 on/off audit. Every game id, both fingerprints and which copy matched ESPN are in `espn-copies-2026-27.json` next to this file; no raw ESPN data is in the repo. Proposed fix below; Adam approved building it on Dec 3, and dropping Washington–Utah Tech and Quinnipiac–Maine from on/off until ESPN fixes them.

**Bottom line.** 37 of the 1,780 games differ between the two copies, and the main reason is that ESPN keeps revising finals after they end. The Mac never re-fetches a final, so it keeps whatever version it first caught. The cloud re-fetches each game only until UTC day D+3, where D is the game date. ESPN's latest version matches the cloud for 26 games, the Mac for 5, and neither for 6.

Only two games differ in anything that feeds on/off:
- Washington–Utah Tech (401925941)
- Quinnipiac–Maine (401923304)

In both, the play-by-play is identical between the copies. What changed is the box score: ESPN revised it after the cloud's window closed, and the new box no longer agrees with ESPN's own play-by-play. Main's play-by-play gate therefore fails on the Mac's copy, which is also ESPN's current version. The game drops out of on/off, lineups and RAPM for all four teams, and that produces the 48-player difference.

The Mac holds the newer version of those two games only by accident. Its days.json froze Nov 19 as SCHEDULED after two failed pulls, so it only fetched them on Dec 2.

### How I narrowed it (all checked)
I ran main's own code on the Mac copy: `season._one` per game, then `context.build`. The pipeline code is the cbb-onoff worktree, whose `pipeline/college` is identical to origin/main. I compared the output against origin/main's published 2026-27 files, from 0c9ced845d, the latest cloud data commit.

- **Per-possession table, play context, flags:** this covers the possession tables in `pos/` (start, end, points, both lineups), the play context in `ctx/` (shot bins, clock, rotation, starts) and the per-game flags in `games/`. All are identical for 1,778 games. The two exceptions are the games above, where only the pbp_ok and lineup_ok flags flip.
- **Box scores:** the per-player game logs in `t/` (minutes and every box stat) differ in 37 games.
- **Game list:** the same 1,780 ids on both sides. The cloud heartbeat's game list equals the Mac's raw/ folder. There is no cbb-data branch, so the Mac's files never reached the cloud through rung 2.

I then fetched ESPN for those 37 games only, 4 at a time, between 18:01:45 and 18:01:47 UTC on Dec 3. All returned 200.

- **Mac copy:** I compared it directly with ESPN today, section by section.
- **Cloud copy:** I can't download it, so I re-ran main's code with ESPN-today's version swapped into those 37 games and compared the result with what the cloud published.

**Parts ignored as volatile:** news, article, videos, standings, pickcenter, odds, againstTheSpread, broadcasts and meta; in the header, links, timeValid and week; for the competition, broadcasts and recent; for competitors, record, rank and logos.

**Parts compared:**
- header status, scores, linescores, ESPN's box and play-by-play source flags, neutral site, conference flag
- every box line: all stats, starter, didNotPlay, active
- team stats
- every play, every field, matched by play id, including added and removed plays
- gameInfo, leaders, winprobability

**No score or status differences anywhere.** Every Mac file is header STATUS_FINAL with completed=true. No substitution or lineup rows differ anywhere: the lineups in the possession table are identical for every game that passes the play-by-play gate.

### The differing games
"Mac fetch" is the file's mtime, in ET, with hours after tip. "Revised" is bounded by the Mac fetch and the cloud's own publication history: 295 cloud commits of `t/2026-27`, and the published value flips between consecutive re-pulls.

**A. The cloud matches ESPN today; the Mac's copy is stale (26 games)**

| id | date | teams | Mac vs ESPN today | Mac fetch | revised |
|---|---|---|---|---|---|
| 401911469 | 11-02 | San José St–UTSA | MIN ±1 on 2 lines; attendance, officials | 11-02 17:07 (+2.1h) | +2.1–3.0h |
| 401911707 | 11-02 | Tennessee St–Murray St | MIN on 6 lines; attendance, officials | 11-02 14:11 (+2.7h) | +2.7–6.5h |
| 401921173 | 11-02 | IU Indy–Miami (OH) Middletown | ESPN box was "basic" with no minutes, now "full"; MIN on 4 lines | 11-02 14:11 (+3.2h) | after +3.2h |
| 401921423 | 11-02 | Queens–Winthrop | box "basic" → "full"; MIN on 8 lines | 11-02 13:05 (+4.1h) | +4.1–9h |
| 401926830 | 11-02 | Hofstra–St. Joseph's LI | MIN on 12 lines | 11-02 14:11 (+2.7h) | after +2.7h |
| 401929384 | 11-02 | Mercer–Reinhardt | MIN on 6 lines; a Reinhardt 8-minute line became DNP | 11-02 13:05 (+2.1h) | after +2.1h |
| 401924895 | 11-07 | New Mexico–N. Arizona | MIN on 6 lines; conferenceCompetition true → false | 11-07 20:52 (+2.9h) | +2.9–3.5h |
| 401926825 | 11-07 | George Washington–Hampton | MIN on 8 lines; conferenceCompetition; officials | 11-07 20:52 (+2.9h) | +2.9–3.5h |
| 401928817 | 11-07 | Purdue Fort Wayne–Albion | MIN on 12 lines; conferenceCompetition; venue, officials | 11-07 20:52 (+1.9h) | +2.5–4h |
| 401918053 | 11-08 | Houston–California | FGA/OREB on 2 lines (see note) | 11-09 07:19 (+10.8h) | +11–48h |
| 401909741 | 11-13 | Auburn–Arizona | BLK on 2 lines | 11-14 09:40 (+12.7h) | +13–65h |
| 401911197 | 11-13 | Fordham–LIU | FGA, 3PA, REB, TOV on 5 lines | 11-14 09:40 (+14.7h) | +15–70h |
| 401920693 | 11-14 | Vermont–Plattsburgh | a made 2 moved between two Vermont players | 11-16 05:07 (+40h) | +40–56h |
| 401920953 | 11-17 | S. Illinois–Liberty | REB, STL, BLK, TOV on 5 lines | 11-18 05:07 (+11h) | +11–21h |
| 401921742 | 11-18 | BYU–N. Colorado | BLK +1; a DNP became 0 minutes | 11-19 05:07 (+8h) | +8–49h |
| 401920922 | 11-20 | Mount St. Mary's–W. Michigan | a 1-minute line became DNP | 11-22 14:01 (+43h) | can't be bounded |
| 401909567 | 11-21 | Duke–Washington St | REB, AST, STL, BLK on 7 Duke lines | 11-22 14:01 (+15h) | +15–28h |
| 401921811 | 11-21 | LSU–Queens | BLK on 2 lines | 11-22 14:01 (+25h) | +25–38h |
| 401917542 | 11-22 | Seattle U–UC San Diego | PF on 2 lines | 11-23 05:07 (+7.4h) | +7–45h |
| 401918988 | 11-22 | Memphis–Evansville | MIN; a 1-minute line became DNP | 11-23 05:07 (+15h) | +15–30h |
| 401921176 | 11-22 | Md. Eastern Shore–IU Indy | MIN on 2 lines; a DNP became 2 minutes | 11-23 05:07 (+12.6h) | +13–51h |
| 401921192 | 11-29 | Bryant–Iona | MIN, AST, BLK on 6 lines | 11-30 05:07 (+13h) | +13–46h |
| 401928808 | 11-29 | Green Bay–North Dakota | STL, TOV, FGA on 4 lines | 11-30 05:07 (+15h) | +15–32h |
| 401906775 | 12-01 | Florida–Duke | REB, AST on 3 lines | 12-02 05:07 (+7.6h) | +7.6–17h |
| 401911460 | 12-02 | Nevada–Pacific | MIN on 2 lines | 12-02 23:56 (+1.9h) | +1.9–13h |
| 401917556 | 12-02 | Santa Clara–Fresno St | MIN on 1 line | 12-02 23:56 (+1.9h) | +1.9–13h |

Note on 401918053: ESPN today also blanks 286 play coordinates and sets pointsAttempted=0 on 149 shooting plays. Main's code doesn't read those, so I can't tell which version of them the cloud holds.

**B. The Mac matches ESPN today; the cloud's copy is stale (5 games)**

All five are Nov 19 games. The Mac fetched them Dec 2 at 23:57 ET, about 315 hours after tip, and its copy is identical to ESPN today in every compared part. The cloud's last re-pull of Nov 19 was its refresh on UTC Nov 22, last commit 23:53Z, about 70–72 hours after tip. So ESPN revised these between about day 3 and day 13.

| id | teams | what changed |
|---|---|---|
| 401911021 | St. Bonaventure–Buffalo | REB swapped between two Buffalo players |
| 401916318 | Ohio State–UMBC | STL on 3 Ohio State lines |
| 401923304 | Quinnipiac–Maine | 8 lines, e.g. Nas Hart REB 17 → 21; box now disagrees with the play-by-play, so the gate fails (15/19) |
| 401925941 | Washington–Utah Tech | a missed three moved off Wesley Yates III in the box only; box now disagrees with the play-by-play, so the gate fails (16/19) |
| 401928826 | Toledo–Robert Morris | REB, AST, STL on 7 lines |

For 401925941, ESPN today's box has Yates at 3-8 FG and 0-2 3P, while its play-by-play credits him with 9 FGA and 3 3PA. Main's gate requires at least 85% of box players' shooting lines to equal the play-by-play's.

**C. Neither copy matches ESPN today (6 games)**

The Mac caught an early version, the cloud caught a first revision, and ESPN revised again after the cloud's window.

| id | date | teams | detail | Mac fetch |
|---|---|---|---|---|
| 401917950 | 11-10 | Austin Peay–Livingstone | The Mac fetched before ESPN posted any box (boxscoreSource "none", all zeros, so box_ok fails). The cloud had the box by 11-12 07:03Z. ESPN today adds STL and PF on one line. | 11-11 05:07 (+9h) |
| 401918987 | 11-10 | Vanderbilt–Memphis (no play-by-play anywhere) | Mac has the old minutes. Since then, Jayden Reid AST 2 → 4 and STL 0 → 1; Vavers AST +1. | 11-11 05:07 (+10h) |
| 401920378 | 11-10 | Iowa–Virginia Tech (no play-by-play anywhere) | ESPN today differs from the cloud on 13 lines: Iowa minutes ±3 on 5 players; 2 free throws moved between Butta and Tyler Johnson; REB, STL. | 11-11 05:07 (+10h) |
| 401921165 | 11-03 | Missouri–Cleveland St | ESPN today differs from the cloud on 6 lines (assists; a 3PA and an OREB swapped). | 11-04 09:58 (+14h) |
| 401925062 | 11-02 | Nicholls–North American | Mac minutes from 2.2h after tip. ESPN today also has DREB +1 for Arop Arop. | 11-02 14:11 (+2.2h) |
| 401925079 | 11-14 | Little Rock–Northwestern St | ESPN today's box equals the cloud's, but neither the Mac nor the cloud had play-by-play. ESPN has since attached it: playByPlaySource "none" → "full", 998 plays of which only 662 are distinct, and it fails main's gate (3/20). | 11-16 05:07 (+33h) |

That the cloud had no play-by-play for 401925079 is an inference: its published shot bins equal those built from the Mac's 0-play file.

### Cause, with evidence
1. **ESPN revises finals after they end, from about an hour to more than 3 days later.** The cloud's commit history shows the values changing between its own consecutive re-pulls, so these are real edits on ESPN's side, not fetch errors. 11 of the 37 games (groups B and C) had a revision after day 3.
2. **The code treats a final as fixed on the Mac and re-pulls it for only about 3 days in the cloud.** Checked in the code:
   - `pull_summaries` only fetches finals not already on disk.
   - `cloud_cbb.refresh` deletes and re-pulls finals dated on or after today minus 3 days (UTC on the runner), on every refresh.
   - The 10:29 UTC `once --force` run guarantees a refresh at least once a day.
   - So the cloud's copy of game date D is ESPN as of its last refresh on UTC D+3; the Mac's is ESPN at first fetch.
3. **Some Mac fetches were early or partial, though none were before ESPN's "final" status.**
   - 12 games in the table were fetched 1.9–4.1 hours after tip, during the Nov 2 setup dry-runs (logged) and ad-hoc pulls on Nov 7 at 20:52 and Dec 2 at 23:56 (not in cbb-mac.log).
   - 4 were caught with incomplete ESPN data: no box (401917950), a "basic" box with no minutes (401921173, 401921423), or no play-by-play (401925079).
   - The rest were routine 5:07 ET pulls, 7–43 hours after tip, made before a later revision.
4. **Why the Mac's Nov 19 copies are 13 days late.**
   - cbb-mac.log shows the Nov 20 and Nov 21 pulls failed on DNS ("nodename nor servname provided") while requesting the scoreboards for 11-18 and 11-19.
   - The Nov 19 05:07 sweep had stored all 36 Nov 19 games as STATUS_SCHEDULED; `days.json.bak-onoff-20261202` still shows that.
   - `sweep` re-asks only days less than `refetch_days` (3) old. Its docstring says "whose every game is settled", but the code doesn't check that, so Nov 19 was never asked again.
   - Something outside the launchd job re-swept on Dec 2 at 23:56 and pulled all 36 at 23:57. I'm inferring from the backup's name that it was the on/off session; I didn't verify that.
5. **Why on/off differs.** On/off (`build.onoff_table`) uses only possessions from D1 games with clean lineups, so only the two group-B games that fail the gate can move it. 47 players on Washington, Utah Tech, Quinnipiac and Maine carry a published on/off, including Ryan Beasley (Washington) and DeAndre Williams (Maine). You counted 48; I didn't have your list.
6. **The live site has been alternating between the copies.** Mac-built commits on Nov 2–3 and on Dec 3 at 06:13Z and 08:12Z republished 2026-27 from the Mac's raw files, and the next cloud refresh put the cloud's values back.

### What I could not determine
- The cloud's version of parts it never publishes: team stats, gameInfo, non-shot play fields (for example, Houston–Cal's coordinates).
- Exact revision times beyond the bounds above.
- Whether 14 other Mac files, which agree with the cloud on everything published, have since been upgraded by ESPN. I didn't fetch them because they weren't candidates. Nine have a "basic" box: 401928619, 401925011, 401921181, 401926060, 401920680, 401917963, 401919810, 401920966, 401906763. Five have no play-by-play: 401928791, 401929181, 401929413, 401929182, 401928625.

### Proposed fix (as reported on Dec 3; approved, being built)
1. **One re-pull rule in `espn_cbb.py`, used by both machines.**
   - **Content hash per game:** a sha256 of canonical JSON over the compared sections listed above (header core, box score, plays, gameInfo). Raw bytes won't do, because odds and news change on every fetch.
   - **A small metadata file per season** (`raw-meta.json`) holding each game's hash, fetch time, ESPN's source flags and play count.
   - **When to re-pull:**
     - every final from the last 7 days, on every run;
     - "provisional" finals daily for up to 45 days: box source not "full", no play-by-play, no box minutes, or failing the gate;
     - the whole season weekly (about 2 minutes at today's size).
   - **Replacing a file:** only with a final response, and never with one that has less in it, such as an empty box or zero plays where there were plays. ESPN's newest isn't always fuller: today's Houston–Cal dropped fields. The Mac should keep replaced versions privately.
   - **Fix `sweep`:** re-ask any day that still has a non-final, non-postponed, non-canceled game, whatever its age. That alone would have prevented the Nov 19 gap.
2. **A manifest check.**
   - **Cloud:** each refresh writes `data/cbb-raw-manifest.json` (game id → hash, fetch time, source flags, play count) and commits it with the heartbeat. It holds hashes only, so it fits the no-raw-on-public-branches rule.
   - **Mac:** in `mac_pull.sh`, after its pull, read that manifest and hash its own raw files. For each game that differs or is missing, fetch ESPN once (at most 4 at a time):
     - ESPN equals the cloud: replace the Mac's copy;
     - ESPN equals the Mac: hand the game id to the cloud as a `workflow_dispatch` re-pull input;
     - ESPN equals neither: both re-pull.
   - **Alarms:** report the count and ids to cbb-mac.log and the Control Room, and go red if a game stays different two mornings in a row. Run the Mac's check after the 10:29 UTC cloud run, not before it.
   - **Publish gate:** the cloud refuses to publish if any game's hash is past its due date.
3. **One writer for the current season.** The Mac's build should publish only finished seasons, or refuse to publish 2026-27 when its hashes don't match the cloud manifest.
4. **A decision for you.** Holding ESPN's latest version will drop Washington–Utah Tech and Quinnipiac–Maine from on/off, lineups and RAPM, because ESPN's current box disagrees with its own play-by-play. Published on/off for those teams would move to the Mac's numbers (Beasley +51.6, Williams +9.2 in your run). Re-check those two games next week in case ESPN fixes its play-by-play too.
