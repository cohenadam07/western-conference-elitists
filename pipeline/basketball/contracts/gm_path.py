"""gm_path.py — where NBA GM Savant's working files are (its transaction ledger, facts and grades; they are not in git).

GM_OUT if set; else this checkout's own (pipeline/basketball/gm/out); else the checkout the GM Savant Mac lane keeps in
step with the cloud (.worktrees/savant-bot: mac_pull.sh syncs it), which is what the refresh job's clean checkout of main
(.worktrees/contracts-bot) reads."""
import os

HERE = os.path.dirname(os.path.abspath(__file__))


def out(*parts):
    tries = [os.environ.get('GM_OUT'), os.path.join(HERE, '..', 'gm', 'out'),
             os.path.expanduser('~/western-conference-elitists/.worktrees/savant-bot/pipeline/basketball/gm/out')]
    for d in tries:
        if d and os.path.exists(os.path.join(d, 'ledger_events.json')):
            return os.path.normpath(os.path.join(d, *parts))
    raise SystemExit('GM Savant\'s working files are not on this machine: set GM_OUT (gm_path.py)')
