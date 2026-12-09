"""Every workflow that checks out only some files (sparse-checkout) checks out everything its scripts import.

On Dec 4 2026 CBB Savant 1.6.1 added `import copies` to pipeline/college/espn_cbb.py. The College Basketball
freshness alarm checks out five files, not copies.py, so both its ESPN checks died on the import at every run from
Dec 5 and its light stayed red for a reason that had nothing to do with the data, while the finals it exists to
compare went unchecked. This test reads each such workflow, finds the Python and Node scripts its steps run
(`python3 <file>.py`, `node <file>.mjs`, and inline `python3 - <<'X'` blocks), follows their imports of the repo's
own modules, and fails for any one the sparse list leaves out.

    python3 tools/audit/sparse_checkout_test.py
"""
import ast
import fnmatch
import os
import re
import sys
import textwrap
import unittest

import yaml

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
SKIP_DIRS = {'node_modules', '.git', 'dist', '.worktrees', '.claude', '_to_delete', 'public'}


def repo_modules():
    """module name -> repo paths of the .py files with that name (any directory a script may put on sys.path)."""
    out = {}
    for d, dirs, files in os.walk(ROOT):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS and not x.startswith('.')]
        for f in files:
            if f.endswith('.py'):
                out.setdefault(f[:-3], []).append(os.path.relpath(os.path.join(d, f), ROOT))
    return out


MODS = repo_modules()


def covered(path, sparse):
    for pat in sparse:
        p = pat.rstrip('/')
        if path == p or path.startswith(p + '/') or fnmatch.fnmatch(path, pat):
            return True
    return False


def py_imports(src):
    names = set()
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.Import):
            names |= {a.name.split('.')[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names.add(node.module.split('.')[0])
    return names


def py_problems(src, where, sparse, seen):
    """Repo modules `src` imports (and theirs) that no sparse path holds."""
    bad = []
    for name in sorted(py_imports(src)):
        cands = MODS.get(name)
        if not cands:
            continue                                   # the standard library or an installed package
        have = [c for c in cands if covered(c, sparse)]
        if not have:
            bad.append(f'{where} imports {name} ({", ".join(sorted(cands))}), which the sparse checkout leaves out')
            continue
        for c in have:
            if c not in seen:
                seen.add(c)
                bad += py_problems(open(os.path.join(ROOT, c)).read(), c, sparse, seen)
    return bad


def node_problems(path, sparse, seen):
    bad = []
    src = open(os.path.join(ROOT, path)).read()
    for rel in re.findall(r"""(?:from\s+|import\s*\(\s*|import\s+)['"](\.{1,2}/[^'"]+)['"]""", src):
        dep = os.path.normpath(os.path.join(os.path.dirname(path), rel))
        if not covered(dep, sparse):
            bad.append(f'{path} imports {dep}, which the sparse checkout leaves out')
        elif dep not in seen and dep.endswith(('.mjs', '.js')) and os.path.exists(os.path.join(ROOT, dep)):
            seen.add(dep)
            bad += node_problems(dep, sparse, seen)
    return bad


def workflows():
    """(file, job, sparse paths, [step run scripts]) for every job whose checkout is sparse."""
    out = []
    wdir = os.path.join(ROOT, '.github', 'workflows')
    for fn in sorted(os.listdir(wdir)):
        if not fn.endswith(('.yml', '.yaml')):
            continue
        with open(os.path.join(wdir, fn)) as f:
            d = yaml.safe_load(f)
        for jname, job in (d.get('jobs') or {}).items():
            steps = job.get('steps') or []
            sparse = next((s['with']['sparse-checkout'] for s in steps
                           if str(s.get('uses', '')).startswith('actions/checkout') and (s.get('with') or {}).get('sparse-checkout')), None)
            if sparse:
                out.append((fn, jname, [x.strip() for x in sparse.splitlines() if x.strip() and not x.strip().startswith('#')],
                            [s['run'] for s in steps if s.get('run')]))
    return out


def problems(fn, sparse, runs):
    bad, seen = [], set()
    # a trailing "# note" is not a comment there: git reads it as part of the path, which then matches nothing
    bad += [f'{fn}: sparse path {p!r} has a trailing comment, which git reads as part of the path' for p in sparse if re.search(r'\s#', p)]
    for run in runs:
        for script in re.findall(r'\bpython3?\s+(?:-\S+\s+)*([\w./-]+\.py)\b', run):
            if not covered(script, sparse):
                bad.append(f'{fn}: runs {script}, which the sparse checkout leaves out')
            elif os.path.exists(os.path.join(ROOT, script)):
                bad += [f'{fn}: {b}' for b in py_problems(open(os.path.join(ROOT, script)).read(), script, sparse, seen)]
        for m in re.finditer(r"python3?\s+-\s*<<\s*'?(\w+)'?\n(.*?)\n\s*\1\s*$", run, re.S | re.M):
            try:
                src = textwrap.dedent(m.group(2))
                ast.parse(src)
            except SyntaxError:
                continue
            bad += [f'{fn}: {b}' for b in py_problems(src, 'an inline python block', sparse, seen)]
        for script in re.findall(r'\bnode\s+(?:--\S+\s+)*([\w./-]+\.m?js)\b', run):
            if not covered(script, sparse):
                bad.append(f'{fn}: runs {script}, which the sparse checkout leaves out')
            elif os.path.exists(os.path.join(ROOT, script)):
                bad += [f'{fn}: {b}' for b in node_problems(script, sparse, seen)]
    return bad


class SparseCheckouts(unittest.TestCase):
    def test_there_are_sparse_workflows_to_check(self):
        self.assertGreaterEqual(len(workflows()), 5)

    def test_each_sparse_checkout_holds_what_its_scripts_import(self):
        bad = []
        for fn, job, sparse, runs in workflows():
            bad += problems(fn, sparse, runs)
        self.assertEqual(bad, [], '\n' + '\n'.join(bad))

    def test_a_trailing_comment_in_the_list_is_caught(self):
        bad = problems('x.yml', ['pipeline/college/copies.py   # note'], [])
        self.assertEqual(len(bad), 1)

    def test_it_would_have_caught_dec_4(self):
        # the College Basketball freshness alarm's list as it was from Dec 4 to Dec 9 2026
        old = ['data/cbb-refresh.json', '.github/scripts/control-room.sh', 'tools/savant-cbb/freshness.py',
               'pipeline/college/config.py', 'pipeline/college/espn_cbb.py']
        bad = problems('college-basketball-savant-freshness.yml', old, ['python3 tools/savant-cbb/freshness.py --site x'])
        self.assertTrue(any('imports copies' in b for b in bad), bad)


if __name__ == '__main__':
    unittest.main(verbosity=1)
