#!/Library/Frameworks/Python.framework/Versions/3.13/bin/python3
"""wce-ssd-backup — copies the irreplaceable parts of the WCE SSD back to the Mac, every night.

Run by ~/Applications/WCE Jobs.app ("ssd-backup") after wce-ssd-guard.sh has checked that WCE is
really mounted. Control Room id: wce-ssd-backup. Set up Dec 6 2026.

What it backs up (from the SSD, through the old paths, which are links into /Volumes/WCE):
  Basketball-Savant/espn-cache          raw ESPN copies (NBA and CBB)
  Basketball-Savant/out/cbb/archive     the CBB raw archive tars
  Basketball-Savant, uncommitted work   whatever `git status` lists as modified or untracked; an
                                        untracked folder whole, files git ignores included (a
                                        screenshot in contracts_work/shots/ is work), except
                                        espn-cache/ (above) and the caches cache_contracts/, cache_gm/
  College-Football-Savant/archive, raw  the CFB archive tars and raw files
  wce-spurs, wce-film                   the whole folders (local-only repos, uncommitted work)

Where:   ~/WCE-Backup/current/<same path>      the backup
         ~/WCE-Backup/replaced/<date>/<path>   a version the backup replaced, kept 30 days
         ~/WCE-Backup/HELD.txt                 files held back on the last run (see below)
         ~/WCE-Backup/last-run.json            the last run's numbers
         ~/Library/Logs/wce-ssd-backup.log

Rules:
  - Incremental: a file is copied when it is new, or its size or modification time changed.
  - Never deletes from current/. A file deleted on the SSD stays in the backup.
  - A changed file's old version moves to replaced/<date>/ and is kept 30 days; replaced/ folders
    older than 30 days are the only thing this job ever deletes.
  - A file that became empty, or lost more than half its size (and at least 4 KB), is not copied:
    it is listed in HELD.txt and the light goes red. To accept the new version, put its path
    (as listed) on a line of ~/WCE-Backup/accept-shrink.txt; the next run copies it, keeps the old
    version in replaced/, and takes the line out.
  - Every new or changed file is copied to a temporary name with copyfile(3) (data, permissions,
    times, extended attributes, ACLs), then read back and checked against the SSD's file by
    SHA-256 before it takes its place.
  - Skips with a red light, copying nothing, if the copy would leave the Mac under 10 GB free
    (10 GiB, as df -h counts). The guard has already refused if WCE isn't really mounted.
  - Seeding: where a file is missing from the backup and <folder>.pre-ssd on the Mac still holds
    the same size and time, it is cloned from there (APFS, no extra space) instead of copied, then
    checked against the SSD's file by SHA-256 like any other. That is how the first backup fit under
    the 10 GB floor; once the .pre-ssd originals are gone it never happens.
  - Once a week (when the last full check is over 7 days old, so also on the first run) every file
    in the backup is re-checked against the SSD by SHA-256. --verify-all forces it.
"""
import ctypes, ctypes.util, datetime as dt, fcntl, hashlib, json, os, shutil, subprocess, sys, time

HOME = os.path.expanduser('~')
DEST = os.path.join(HOME, 'WCE-Backup')
CUR, REP = os.path.join(DEST, 'current'), os.path.join(DEST, 'replaced')
LOG = os.path.join(HOME, 'Library/Logs/wce-ssd-backup.log')
JOB = 'wce-ssd-backup'
CR = os.path.join(HOME, 'western-conference-elitists/.worktrees/savant-bot/.github/scripts/control-room.sh')
MIN_FREE = int(os.environ.get('WCE_BACKUP_MIN_FREE_TEST', 10 * 1024 ** 3))  # override: tests only
KEEP_DAYS = 30
SHRINK_MIN_BYTES = 4096
GIT_SKIP = ('espn-cache/', 'cache_contracts/', 'cache_gm/')
SETS = [  # (folder under ~, parts; '' = the whole folder; 'GIT' = uncommitted work)
    ('Basketball-Savant', ['espn-cache', 'out/cbb/archive', 'GIT']),
    ('College-Football-Savant', ['archive', 'raw']),
    ('wce-spurs', ['']),
    ('wce-film', ['']),
]

libc = ctypes.CDLL(ctypes.util.find_library('c'), use_errno=True)
libc.copyfile.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_void_p, ctypes.c_uint32]
COPYFILE_CLONE = 1 << 24  # clone when it can (same APFS volume), else copy; data, stat, xattrs, ACL


def log(msg):
    line = f"{dt.datetime.now():%Y-%m-%d %H:%M:%S} {msg}"
    print(line, flush=True)
    with open(LOG, 'a') as f:
        f.write(line + '\n')


def checkin(state, detail):
    if not os.path.exists(CR):
        return
    env = dict(os.environ, WCE_SOURCE='mac', PYTHON=sys.executable)
    try:
        for line in open(os.path.join(HOME, '.config/wce/control-room.env')):
            line = line.strip()
            if '=' in line and not line.startswith('#'):
                k, v = line.split('=', 1)
                env[k.removeprefix('export ').strip()] = v.strip().strip('"\'')
    except OSError:
        pass
    subprocess.run(['bash', CR, JOB, state, detail[:290]], env=env, capture_output=True, timeout=60)


def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb', buffering=0) as f:
        while b := f.read(4 << 20):
            h.update(b)
    return h.hexdigest()


def key(st):
    return (st.st_size, st.st_mtime_ns // 1000)


def free_bytes():
    s = os.statvfs(HOME)
    return s.f_bavail * s.f_frsize


def git_uncommitted(root):
    out = subprocess.run(['git', '-C', root, 'status', '--porcelain=v1', '-z', '--untracked-files=normal'],
                         capture_output=True, check=True).stdout.decode('utf-8', 'surrogateescape').split('\0')
    paths, i = [], 0
    while i < len(out):
        e = out[i]; i += 1
        if len(e) < 4:
            continue
        code, p = e[:2], e[3:]
        if code[0] in 'RC':
            i += 1  # the rename's old path follows
        if 'D' in code and code != '??':
            continue
        if not p.startswith(GIT_SKIP):
            paths.append(p)
    return paths


def sources():
    """Every entry to back up: {relative path under current/: (kind, absolute source path)}."""
    found, missing = {}, []
    for folder, parts in SETS:
        root = os.path.realpath(os.path.join(HOME, folder))
        for part in parts:
            if part == 'GIT':
                for p in git_uncommitted(root):
                    full = os.path.join(root, p.rstrip('/'))
                    if not os.path.lexists(full):
                        continue
                    add(found, folder, root, full)
                    if os.path.isdir(full) and not os.path.islink(full):  # an untracked folder: all of it
                        for dirpath, dirnames, filenames in os.walk(full, followlinks=False):
                            for name in dirnames + filenames:
                                add(found, folder, root, os.path.join(dirpath, name))
                continue
            top = os.path.join(root, part) if part else root
            if not os.path.lexists(top):
                missing.append(os.path.join(folder, part))
                continue
            for dirpath, dirnames, filenames in os.walk(top, followlinks=False):
                for name in dirnames + filenames:
                    add(found, folder, root, os.path.join(dirpath, name))
    return found, missing


def add(found, folder, root, full):
    st = os.lstat(full)
    kind = 'link' if os.path.islink(full) else 'dir' if os.path.isdir(full) else 'file' if os.path.isfile(full) else None
    if kind:
        found[os.path.join(folder, os.path.relpath(full, root))] = (kind, full, st)


def replaced_path(rel, now):
    p = os.path.join(REP, now.strftime('%Y-%m-%d'), rel)
    if os.path.lexists(p):
        p += now.strftime('.%H%M%S')
    return p


def seed_for(rel, st):
    """The .pre-ssd original of a file, if it has the same size and time as the SSD's."""
    folder, rest = rel.split('/', 1)
    cand = os.path.join(HOME, folder + '.pre-ssd', rest)
    try:
        if os.path.isfile(cand) and not os.path.islink(cand) and key(os.lstat(cand)) == key(st):
            return cand
    except OSError:
        pass
    return None


def put_file(rel, src, st, origin, now, stats):
    """Copy (or clone from origin) to a temp name, check by SHA-256 against src, then move into place."""
    dst = os.path.join(CUR, rel)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    tmp = os.path.join(os.path.dirname(dst), '.wce-backup-tmp-' + os.path.basename(dst))
    if os.path.lexists(tmp):
        os.unlink(tmp)
    if libc.copyfile(os.fsencode(origin), os.fsencode(tmp), None, COPYFILE_CLONE) != 0:
        raise OSError(ctypes.get_errno(), f'copyfile failed for {rel}')
    if sha(tmp) != sha(src) or key(os.lstat(tmp)) != key(os.lstat(src)):
        os.unlink(tmp)
        raise ValueError(f'checksum or size/time mismatch after copying {rel}')
    if os.path.lexists(dst):
        rp = replaced_path(rel, now)
        os.makedirs(os.path.dirname(rp), exist_ok=True)
        os.rename(dst, rp)
        stats['replaced'] += 1
    os.rename(tmp, dst)
    stats['cloned' if origin != src else 'copied'] += 1
    stats['bytes_cloned' if origin != src else 'bytes_copied'] += st.st_size


def main():
    args = set(sys.argv[1:])
    seed = True
    vfile = os.path.join(DEST, 'last-full-verify')
    verify_all = '--verify-all' in args or not os.path.exists(vfile) or time.time() - os.path.getmtime(vfile) > 7 * 86400
    os.makedirs(CUR, exist_ok=True); os.makedirs(REP, exist_ok=True)
    lock = open(os.path.join(DEST, '.lock'), 'w')
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        log('another backup is running; this one stops'); return 0
    now = dt.datetime.now(); t0 = time.time()
    checkin('start', 'backing up the SSD\'s irreplaceable parts to the Mac')
    log(f'start{" (with a full SHA-256 check)" if verify_all else ""}')
    try:
        found, missing = sources()
    except Exception as e:
        log(f'FAILED reading the SSD: {e}'); checkin('failure', f'could not read the SSD: {e}'); return 1
    if missing:
        msg = 'missing on the SSD: ' + ', '.join(missing)
        log('FAILED ' + msg); checkin('failure', msg + ' (nothing was copied)'); return 1

    accept = set()
    acc_file = os.path.join(DEST, 'accept-shrink.txt')
    if os.path.exists(acc_file):
        accept = {l.strip() for l in open(acc_file) if l.strip() and not l.startswith('#')}

    todo, held, need = [], [], 0
    for rel, (kind, src, st) in sorted(found.items()):
        dst = os.path.join(CUR, rel)
        if kind == 'dir':
            os.makedirs(dst, exist_ok=True)  # empty folders too
            continue
        if kind == 'link':
            target = os.readlink(src)
            if not os.path.lexists(dst) or not os.path.islink(dst) or os.readlink(dst) != target:
                todo.append((rel, kind, src, st, src))
            continue
        if not os.path.lexists(dst):
            origin = (seed and seed_for(rel, st)) or src
            todo.append((rel, kind, src, st, origin))
            if origin == src:
                need += st.st_size
            continue
        dst_st = os.lstat(dst)
        if not os.path.isfile(dst) or os.path.islink(dst):
            held.append((rel, 'is a file on the SSD but not in the backup')); continue
        if key(dst_st) == key(st):
            continue
        shrank = st.st_size == 0 < dst_st.st_size or (
            st.st_size < dst_st.st_size / 2 and dst_st.st_size - st.st_size >= SHRINK_MIN_BYTES)
        if shrank and rel not in accept:
            held.append((rel, f'{dst_st.st_size:,} -> {st.st_size:,} bytes')); continue
        todo.append((rel, kind, src, st, src)); need += st.st_size

    free = free_bytes()
    if free - need < MIN_FREE:
        msg = (f'skipped: copying {need / 1e9:.2f} GB would leave the Mac {(free - need) / 1024**3:.1f} GB free, '
               f'under the {MIN_FREE / 1024**3:.0f} GB floor (nothing was copied)')
        log(msg); checkin('failure', msg); return 0

    stats = dict(copied=0, cloned=0, replaced=0, bytes_copied=0, bytes_cloned=0, links=0)
    errors = []
    for i, (rel, kind, src, st, origin) in enumerate(todo):
        try:
            if kind == 'link':
                dst = os.path.join(CUR, rel)
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                if os.path.lexists(dst):
                    rp = replaced_path(rel, now); os.makedirs(os.path.dirname(rp), exist_ok=True)
                    os.rename(dst, rp); stats['replaced'] += 1
                os.symlink(os.readlink(src), dst); stats['links'] += 1
            else:
                put_file(rel, src, st, origin, now, stats)
        except FileNotFoundError:
            continue  # deleted on the SSD while this ran
        except Exception as e:
            errors.append(f'{rel}: {e}'); log(f'ERROR {rel}: {e}')
        if i % 500 == 499 and free_bytes() < MIN_FREE:
            errors.append('stopped: the Mac went under 10 GB free during the run'); log(errors[-1]); break

    verify_bad = []
    if verify_all:
        for rel, (kind, src, st) in sorted(found.items()):
            if kind != 'file' or any(rel == h[0] for h in held):
                continue
            dst = os.path.join(CUR, rel)
            try:
                if not os.path.isfile(dst) or sha(dst) != sha(src):
                    verify_bad.append(rel)
            except FileNotFoundError:
                pass
        log(f'verify-all: {sum(1 for k in found.values() if k[0] == "file")} files checked by SHA-256, '
            f'{len(verify_bad)} mismatched')
        open(vfile, 'w').write(now.isoformat(timespec='seconds') + '\n')

    pruned = 0
    cutoff = (now - dt.timedelta(days=KEEP_DAYS)).strftime('%Y-%m-%d')
    for d in sorted(os.listdir(REP)):
        if len(d) == 10 and d < cutoff:
            shutil.rmtree(os.path.join(REP, d)); pruned += 1

    if accept:
        done = {t[0] for t in todo}
        left = [a for a in accept if a not in done]
        with open(acc_file, 'w') as f:
            f.write(''.join(a + '\n' for a in left))
    with open(os.path.join(DEST, 'HELD.txt'), 'w') as f:
        f.write(''.join(f'{r}\t{why}\n' for r, why in held))

    nfiles = sum(1 for k in found.values() if k[0] == 'file')
    total = sum(k[2].st_size for k in found.values() if k[0] == 'file')
    summary = dict(at=now.isoformat(timespec='seconds'), seconds=round(time.time() - t0), files=nfiles,
                   bytes=total, held=len(held), errors=len(errors), verify_mismatches=len(verify_bad),
                   pruned_days=pruned, mac_free_gb=round(free_bytes() / 1024**3, 1), **stats)
    json.dump(summary, open(os.path.join(DEST, 'last-run.json'), 'w'), indent=1)
    log('done ' + json.dumps(summary))

    tonight = (f"{stats['copied']} copied ({stats['bytes_copied'] / 1e6:.0f} MB)"
               + (f", {stats['cloned']} cloned from .pre-ssd" if stats['cloned'] else '')
               + (f", {stats['replaced']} old versions kept 30 days" if stats['replaced'] else ''))
    base = (f'{nfiles:,} files, {total / 1e9:.2f} GB backed up; tonight {tonight}'
            + ('; full SHA-256 check: all match' if verify_all and not verify_bad else ''))
    if errors or verify_bad or held:
        parts = []
        if held:
            parts.append(f'{len(held)} held (shrank or emptied, not copied): ' + '; '.join(r for r, _ in held[:3])
                         + ' (see ~/WCE-Backup/HELD.txt)')
        if errors:
            parts.append(f'{len(errors)} failed: ' + '; '.join(errors[:2]))
        if verify_bad:
            parts.append(f'{len(verify_bad)} mismatched the SSD: ' + '; '.join(verify_bad[:2]))
        checkin('failure', ' | '.join(parts) + ' | ' + base)
        return 1
    checkin('success', base)
    return 0


sys.exit(main())
