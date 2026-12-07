// wce-jobs — the launcher behind ~/Applications/WCE Jobs.app (Dec 6 2026).
//
// launchd runs this app for the six WCE Mac jobs that need the WCE SSD (five whose folders live on
// it, and the nightly backup of its irreplaceable parts to the Mac); the app runs
// ~/.config/wce/wce-ssd-guard.sh as its child process and waits for it. macOS lets a background job
// read an external drive only if the app responsible for it was allowed to ("Removable Volumes"), so
// the one grant Adam gives this app covers these jobs and nothing else: bash itself gets no access.
//
//   wce-jobs <job>     one of the six jobs below, with its fixed command (the first five copied
//                      from their original launchd plists); any other argument is refused
//   wce-jobs           (opened by hand) or `wce-jobs check`: the guard checks WCE and writes a probe
//                      file in ~/.config/wce/guard-test (a link to /Volumes/WCE/guard-test); no job runs
//
// Rebuilding changes the app's signature. On Dec 6 2026 launchd runs reached the SSD with no grant at
// all; if a rebuild ever loses that, the guard says "no permission to read WCE": open the app once by
// hand and click Allow. Source and build: pipeline/mac/ in the repo (install.sh), installed copy in
// ~/.config/wce/wce-jobs/.
#include <spawn.h>
#include <stdio.h>
#include <string.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
extern char **environ;
#define GUARD "/Users/adamcohen/.config/wce/wce-ssd-guard.sh"

static char *BASKETBALL_SAVANT_TRACKING[] = {"/bin/bash", "/Users/adamcohen/.config/wce/wce-ssd-guard.sh", "basketball-tracking", "--cd", "/Users/adamcohen/Basketball-Savant", "--log", "/Users/adamcohen/Basketball-Savant/logs/tracking.log", "/Users/adamcohen/Basketball-Savant", "--", "/bin/bash", "-c", "cp \"$HOME/western-conference-elitists/.worktrees/savant-bot/pipeline/basketball/publish_tracking.sh\" /tmp/wce_publish_tracking.sh && exec /bin/bash /tmp/wce_publish_tracking.sh", NULL};
static char *CBB_MAC_PULL[] = {"/bin/bash", "/Users/adamcohen/.config/wce/wce-ssd-guard.sh", "cbb-mac-pull", "/Users/adamcohen/Basketball-Savant", "--", "/bin/bash", "/Users/adamcohen/western-conference-elitists/.worktrees/savant-bot/pipeline/college/mac_pull.sh", NULL};
static char *GM_PULL[] = {"/bin/bash", "/Users/adamcohen/.config/wce/wce-ssd-guard.sh", "gm-mac-pull", "/Users/adamcohen/Basketball-Savant", "--", "/bin/bash", "-c", "S=/Users/adamcohen/western-conference-elitists/.worktrees/savant-bot/pipeline/basketball/gm/mac_pull.sh; if [ -f \"$S\" ]; then exec /bin/bash \"$S\"; else echo \"$(date '+%Y-%m-%d %H:%M:%S') GM Savant is not on main in savant-bot yet: nothing to do\"; fi", NULL};
static char *CONTRACTS_REFRESH[] = {"/bin/bash", "/Users/adamcohen/.config/wce/wce-ssd-guard.sh", "contracts-refresh", "/Users/adamcohen/Basketball-Savant", "--", "/bin/bash", "-c", "R=\"$HOME/western-conference-elitists\"; W=\"$R/.worktrees/contracts-bot\"; grep -qx '.worktrees/' \"$R/.git/info/exclude\" || echo '.worktrees/' >> \"$R/.git/info/exclude\"; git -C \"$R\" fetch -q origin main || exit 1; [ -d \"$W\" ] || git -C \"$R\" worktree add -q --detach \"$W\" origin/main || exit 1; git -C \"$W\" checkout -q -f --detach origin/main; S=\"$W/pipeline/basketball/contracts/refresh.sh\"; if [ -f \"$S\" ]; then exec /bin/bash \"$S\"; else echo \"$(date '+%Y-%m-%d %H:%M:%S') the Contract tab is not on main yet: nothing to do\"; fi", NULL};
static char *CFB_MAC_ARCHIVE[] = {"/bin/bash", "/Users/adamcohen/.config/wce/wce-ssd-guard.sh", "cfb-mac-archive", "/Users/adamcohen/College-Football-Savant", "--", "/bin/bash", "-c", "S=/Users/adamcohen/western-conference-elitists/.worktrees/savant-bot/pipeline/cfb/mac_archive.sh; if [ -f \"$S\" ]; then exec /bin/bash \"$S\"; else mkdir -p \"$HOME/College-Football-Savant/logs\"; echo \"$(date '+%Y-%m-%d %H:%M:%S') pipeline/cfb is not on main yet: nothing to do\" >> \"$HOME/College-Football-Savant/logs/cfb-mac.log\"; fi", NULL};
static char *SSD_BACKUP[] = {"/bin/bash", "/Users/adamcohen/.config/wce/wce-ssd-guard.sh", "wce-ssd-backup", "/Users/adamcohen/Basketball-Savant", "/Users/adamcohen/College-Football-Savant", "/Users/adamcohen/wce-spurs", "/Users/adamcohen/wce-film", "--", "/Library/Frameworks/Python.framework/Versions/3.13/bin/python3", "/Users/adamcohen/.config/wce/wce-ssd-backup.py", NULL};
static char *CHECK[] = {"/bin/bash", "/Users/adamcohen/.config/wce/wce-ssd-guard.sh", "wce-ssd-guard-test", "--check", "/Users/adamcohen/.config/wce/guard-test", NULL};
static const struct { const char *key; char **argv; } JOBS[] = {
  {"basketball-savant-tracking", BASKETBALL_SAVANT_TRACKING},
  {"cbb-mac-pull", CBB_MAC_PULL},
  {"gm-pull", GM_PULL},
  {"contracts-refresh", CONTRACTS_REFRESH},
  {"cfb-mac-archive", CFB_MAC_ARCHIVE},
  {"ssd-backup", SSD_BACKUP},
  {"check", CHECK},
};

static void note(const char *what, int rc) {
  char path[512]; snprintf(path, sizeof path, "%s/Library/Logs/wce-jobs.log", "/Users/adamcohen");
  FILE *f = fopen(path, "a"); if (!f) return;
  char t[32]; time_t now = time(NULL); strftime(t, sizeof t, "%Y-%m-%d %H:%M:%S", localtime(&now));
  if (rc == -1) fprintf(f, "%s %s: started\n", t, what); else fprintf(f, "%s %s: exited %d\n", t, what, rc);
  fclose(f);
}

int main(int argc, char **argv) {
  const char *want = (argc < 2 || strncmp(argv[1], "-psn", 4) == 0) ? "check" : argv[1];
  char **cmd = NULL;
  for (size_t i = 0; i < sizeof JOBS / sizeof JOBS[0]; i++) if (strcmp(JOBS[i].key, want) == 0) cmd = JOBS[i].argv;
  if (!cmd || argc > 2) { fprintf(stderr, "wce-jobs: not a WCE job: %s\n", want); note("refused", 64); return 64; }
  note(want, -1);
  pid_t pid; int st = 0;
  if (posix_spawn(&pid, cmd[0], NULL, NULL, cmd, environ) != 0) { perror("wce-jobs: spawn"); note(want, 71); return 71; }
  while (waitpid(pid, &st, 0) < 0) {}
  int rc = WIFEXITED(st) ? WEXITSTATUS(st) : 128 + WTERMSIG(st);
  note(want, rc);
  return rc;
}
