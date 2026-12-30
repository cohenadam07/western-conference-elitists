"""Every Python package a workflow's scripts import when they start is installed by that job, before the step that needs it.

On Dec 30 2026 (B645) the International Savant freshness alarm went red with fresh data behind it: PR 378 made
pipeline/intl/links.py import college/identity.py, which imports pandas, and the alarm's job installed only certifi. The
refresh installs pandas, so nothing else noticed. sparse_checkout_test.py holds the same line for the repo's own files; this
one reads the workflows the same way (its step, path and import rules) and looks at what comes from pip.

What a job has: the packages its earlier steps `pip install`, by name or from a requirements file, and what those bring with
them (BRINGS). What it needs: every import that runs as a script starts, followed through the repo's own modules, in the
scripts, `-c` code and inline blocks its steps run, and in the shell scripts they start where the folder can be worked out.
Not checked: an import inside a function (it may never run there), one in `try: ... except ImportError`, and commands
built from variables that cannot be resolved.

    python3 tools/audit/packages_test.py          (the Sparse checkouts workflow runs it)
"""
import ast
import os
import re
import sys
import unittest

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import sparse_checkout_test as S  # noqa: E402

# the name pip knows -> the name Python imports, where they differ
IMPORT_NAME = {'beautifulsoup4': 'bs4', 'pillow': 'PIL', 'pyyaml': 'yaml', 'scikit-learn': 'sklearn', 'python-dateutil': 'dateutil'}
# what a package always installs beside itself (its own required dependencies)
BRINGS = {'pandas': ['numpy', 'python-dateutil'], 'scikit-learn': ['numpy', 'scipy', 'joblib'], 'scipy': ['numpy'],
          'nba_api': ['numpy', 'pandas', 'requests'], 'requests': ['certifi', 'urllib3', 'idna']}
# a repo module this file could not place (its folder is added in a way it cannot work out) is not a package
OWN = {os.path.basename(p)[:-3] for p in S.TRACKED if p.endswith('.py')} | {os.path.basename(d) for d in S.TRACKED_DIRS}
PIP_FLAGS_WITH_ARG = {'-r', '--requirement', '-c', '--constraint', '-i', '--index-url', '--target', '-t', '--python-version'}


def dist(spec):
    m = re.match(r'[A-Za-z0-9][A-Za-z0-9._-]*', spec)
    return re.sub(r'[-.]+', '-', m.group(0)).lower() if m else None


def imports_of(d, seen=None):
    """The import names that installing `d` makes available."""
    seen = set() if seen is None else seen
    if d in seen:
        return set()
    seen.add(d)
    out = {IMPORT_NAME.get(d, d.replace('-', '_'))}
    for b in BRINGS.get(d, []):
        out |= imports_of(b, seen)
    return out


def installs(run, workdir=''):
    """The import names the `pip install` lines of a shell text make available."""
    out, cwd = set(), S._norm(workdir or '')
    for words in S._commands(S._heredocs(S.GH_EXPR.sub('GHEXPR', run))[0]):
        if words[0] == 'cd' and len(words) > 1:
            cwd = S._path(words[1], cwd, {}) or cwd
        at = next((i for i in range(len(words) - 1) if re.fullmatch(r'(.*/)?pip3?', words[i]) and words[i + 1] == 'install'), None)
        if at is None:
            continue
        i = at + 2
        while i < len(words):
            w = words[i]
            if w in ('-r', '--requirement') and i + 1 < len(words):
                p = S._path(words[i + 1], cwd, {})
                if p in S.TRACKED:
                    for line in S._read(p).splitlines():
                        d = dist(line.split('#')[0].strip())
                        out |= imports_of(d) if d else set()
                i += 2
            elif w in PIP_FLAGS_WITH_ARG:
                i += 2
            else:
                d = None if w.startswith(('-', '<', '>')) else dist(w)
                out |= imports_of(d) if d else set()
                i += 1
    return out


def at_start(tree):
    """The nodes that run when the module is loaded: everything but the insides of functions."""
    todo = list(tree.body)
    while todo:
        n = todo.pop(0)
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            continue
        yield n
        todo += list(ast.iter_child_nodes(n))


def not_main(tree):
    """The module without its `if __name__ == '__main__':` part, which an import does not run."""
    tree.body = [n for n in tree.body if not (isinstance(n, ast.If) and '__name__' in ast.unparse(n.test))]
    return tree


def packages(src, where, file_path, dirs, seen, cwd='', main=True):
    """[(package, why)]: sparse_checkout_test.py_needs, for the names that are not the repo's own and only what runs at the start."""
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return []
    if not main:
        tree = not_main(tree)
    env = {'__file__': os.path.join(S.ROOT, file_path)} if file_path else {}
    optional, pkg = S._optional_imports(tree), os.path.dirname(file_path) if file_path else ''
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            v = S._eval_path(node.value, env)
            if v is not None:
                env[node.targets[0].id] = v
    nodes = list(at_start(tree))
    for node in nodes:
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in ('insert', 'append')
                and ast.unparse(node.func.value) == 'sys.path' and node.args):
            v = S._eval_path(node.args[-1], env)
            rel = S._norm(os.path.relpath(os.path.abspath(os.path.join(S.ROOT, cwd, v)), S.ROOT)) if v is not None else '..'
            if not rel.startswith('..') and rel not in dirs:
                dirs.insert(0 if node.func.attr == 'insert' else len(dirs), rel)
    wants = []
    for node in nodes:
        if id(node) in optional:
            continue
        if isinstance(node, ast.Import):
            wants += [(a.name, dirs, False) for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            base = pkg
            for _ in range(node.level - 1):
                base = os.path.dirname(base)
            ds, mod = ([base], node.module) if node.level else (dirs, node.module)
            if mod:
                wants.append((mod, ds, bool(node.level)))
            wants += [(f'{mod}.{a.name}' if mod else a.name, ds, True) for a in node.names if a.name != '*']
    out = []
    for name, ds, own in wants:
        files = S._resolve(name, ds)
        top = name.split('.')[0]
        if files is None:
            if not own and top not in sys.stdlib_module_names and top not in OWN:
                out.append((top, f'{where} imports {name}'))
            continue
        for f in files:
            if f.endswith('.py') and f not in seen:
                seen.add(f)
                out += packages(S._read(f), f, f, dirs, seen, cwd, main=False)
    return out


def step_packages(run, workdir='', depth=0):
    """[(package, why)] for a step's text, through the shell scripts it starts."""
    real = S.py_needs, S.node_needs
    S.py_needs, S.node_needs = packages, lambda path, seen: []
    try:
        got = S.step_needs(run, workdir)
    finally:
        S.py_needs, S.node_needs = real
    out = []
    for what, why in got:
        if what.endswith('.sh'):
            if what in S.TRACKED and depth < 4:
                here = os.path.dirname(what) or '.'                   # `cd "$(dirname "$0")"`; the others go to the repo's root
                out += step_packages(re.sub(r'\$\(dirname "?\$0"?\)', here, S._read(what)), '', depth + 1)
        elif '/' not in what and '.' not in what and what not in S.TRACKED:
            out.append((what, why))
    return out


def jobs():
    """(file, job, [(run, working-directory)]) for every job of every workflow."""
    out, wdir = [], os.path.join(S.ROOT, '.github', 'workflows')
    for fn in sorted(os.listdir(wdir)):
        if not fn.endswith(('.yml', '.yaml')):
            continue
        with open(os.path.join(wdir, fn)) as f:
            d = yaml.safe_load(f)
        top = ((d.get('defaults') or {}).get('run') or {}).get('working-directory', '')
        for name, job in (d.get('jobs') or {}).items():
            wd = ((job.get('defaults') or {}).get('run') or {}).get('working-directory', top)
            out.append((fn, name, [(s['run'], s.get('working-directory', wd)) for s in job.get('steps') or [] if s.get('run')]))
    return out


def problems(fn, runs):
    have, bad, told = set(), [], set()
    for run, wd in runs:
        have |= installs(run, wd)
        for what, why in step_packages(run, wd):
            if what not in have and what not in told:
                told.add(what)
                bad.append(f'{fn}: {why}, and the job has not installed {what}')
    return bad


ALARM = """python3 - <<'PY'
import sys
sys.path.insert(0, "pipeline")
from intl import cloud_intl as CI
PY"""
REQ = 'pip install --quiet -r pipeline/college/requirements-cloud.txt certifi'


def p(*runs):
    return problems('x.yml', [(r, '') for r in runs])


class EveryJob(unittest.TestCase):
    def test_every_job_installs_what_its_scripts_import(self):
        bad = [b for fn, _, runs in jobs() for b in problems(fn, runs)]
        self.assertEqual(bad, [], '\n' + '\n'.join(bad))

    def test_it_sees_what_the_refreshes_import(self):
        # a check that follows nothing passes too: these jobs run pandas through a script, a shell script and inline code
        need = {}
        for fn, _, runs in jobs():
            need.setdefault(fn, set()).update(w for r, wd in runs for w, _ in step_packages(r, wd))
        for fn in ('basketball-savant-cloud.yml', 'college-basketball-savant-cloud.yml', 'college-football-savant-refresh.yml',
                   'football-savant-refresh.yml', 'international-savant-cloud.yml', 'international-savant-freshness.yml'):
            self.assertIn('pandas', need[fn], fn)


class TheDec30Case(unittest.TestCase):
    def test_it_would_have_caught_dec_30(self):
        self.assertEqual(p('pip install --quiet certifi\n' + ALARM),
                         ['x.yml: pipeline/college/identity.py imports pandas, and the job has not installed pandas'])
        self.assertEqual(p(REQ, ALARM), [])

    def test_installed_after_is_too_late(self):
        self.assertEqual(len(p(ALARM, REQ)), 1)


class TheRules(unittest.TestCase):
    def code(self, src):
        return p(f"python3 - <<'PY'\n{src}\nPY")

    def test_the_standard_library_and_optional_or_later_imports(self):
        self.assertEqual(self.code('import json, os.path\nfrom xml.etree import ElementTree'), [])
        self.assertEqual(self.code('try:\n    import pandas\nexcept ImportError:\n    pandas = None'), [])
        self.assertEqual(self.code('def f():\n    import pandas'), [])
        self.assertEqual(len(self.code('try:\n    import pandas\nexcept Exception:\n    pass')), 1)
        self.assertEqual(len(self.code('if True:\n    from pandas import DataFrame')), 1)

    def test_names_pip_and_python_spell_differently(self):
        self.assertEqual(installs('pip install "scikit-learn==1.9.0" beautifulsoup4 >/dev/null'),
                         {'sklearn', 'numpy', 'scipy', 'joblib', 'bs4'})
        self.assertEqual(installs('python3 -m pip install -q nba_api==1.12.0') & {'nba_api', 'pandas', 'requests', 'numpy'},
                         {'nba_api', 'pandas', 'requests', 'numpy'})

    def test_a_requirements_file(self):
        self.assertLessEqual({'pandas', 'numpy', 'sklearn', 'certifi'}, installs(REQ))
        self.assertEqual(installs('echo pip is not run here'), set())


if __name__ == '__main__':
    unittest.main(verbosity=1)
