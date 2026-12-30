"""
nba_answers.py: is NBA.com answering this Mac? Asked before the tracking pull starts, and watched while it runs.

Dec 29 2026: the Mac was on a VPN, which NBA.com ignores. Every table waited out six tries and kept its last good copy, so the pull
would have run for hours and then published Dec 25's tables again with nothing red. Now one small table is asked for first; if it
does not come, or if tables stop coming part way, the pull ends, publishes nothing, and its light in the Control Room says why.
"""
import time

WHY = "NBA.com is not answering this Mac (a VPN does this; turn it off and run it again); nothing was published"
EXIT = 4
IN_A_ROW = 4          # tables in a row on their last good copy. One or two happens on a good night


def answers(ask, tries=3, wait=20, sleep=time.sleep):
    """True once ask() gives a table with rows; False after `tries` failures."""
    for i in range(tries):
        try:
            if len(ask()):
                return True
        except Exception as e:  # noqa
            print(f"  NBA.com, try {i + 1} of {tries}: {type(e).__name__}")
        if i + 1 < tries:
            sleep(wait)
    return False


class Watch:
    """Told after each table how many have been kept from an earlier run so far."""

    def __init__(self, limit=IN_A_ROW):
        self.limit, self.seen, self.row = limit, 0, 0

    def after(self, stale):
        self.row = self.row + (stale - self.seen) if stale > self.seen else 0
        self.seen = stale
        if self.row >= self.limit:
            print(f"  {self.row} tables in a row kept their last good copy")
            stop()


def stop():
    print(WHY)
    raise SystemExit(EXIT)        # not an Exception, so no step of the refresh can swallow it


def season_log(season, timeout=30):
    from nba_api.stats.endpoints import leaguegamelog
    return leaguegamelog.LeagueGameLog(season=season, timeout=timeout).get_data_frames()[0]
