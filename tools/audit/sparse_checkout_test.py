"""Every workflow that checks out only some files (sparse-checkout) checks out everything its steps run and import.

On Dec 4 2026 CBB Savant 1.6.1 added `import copies` to pipeline/college/espn_cbb.py. The College Basketball
freshness alarm checks out a handful of files, not copies.py, so both its ESPN checks died on the import at every run
from Dec 5 and its light stayed red for a reason that had nothing to do with the data.

How it checks, so that it means what git and Python mean:
- **What is checked out** comes from git itself. Each workflow's list is applied with `git sparse-checkout set`
  (cone or not, as the workflow says) in a throwaway clone of HEAD that shares this repo's objects, and the files that
  land are the set. Pattern rules (`*`, `!`, a leading `/`, a missing `.py`) are git's, not this file's.
- **What a step needs**: the scripts its `run:` lines start (`python3 [flags] x.py`, `-m mod`, `-c CODE`, inline
  `python3 - <<'X'` blocks, `node [flags] x.mjs`, `bash x.sh`, `./x.sh`), after `cd`, `working-directory:` and simple
  `NAME=path` variables. A Python import is resolved the way Python resolves it: the script's own folder (or the
  working folder, for -m, -c and inline code), then every folder a module adds with `sys.path.insert/append` (worked
  out from `__file__`, `os.path` and `pathlib`), in order; a module found in none of them is the standard library or
  an installed package. Packages need their `__init__.py`; relative imports resolve from the module's package.
  Imports inside `try: ... except ImportError` are optional. Node follows its relative imports and require()s.
  A shell script must be checked out; what it runs is not followed.
- Also a problem: a script a step runs that is not in the repo at all, and a list line with a trailing comment (git
  reads it as part of the path).
Not followed: `uses:` actions, `npm run`/`npx`, commands built from variables it cannot resolve.

It reads HEAD's file list, so commit before running it. Needs git and pyyaml.

    python3 tools/audit/sparse_checkout_test.py
"""
import ast
import atexit
import os
import re
import shlex
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = subprocess.run(['git', 'rev-parse', '--show-toplevel'], cwd=HERE, capture_output=True, text=True,
                      check=True).stdout.strip()
TRACKED = set(subprocess.run(['git', 'ls-files'], cwd=ROOT, capture_output=True, text=True, check=True).stdout.splitlines())
TRACKED_DIRS = set()
for _p in TRACKED:
    _p = os.path.dirname(_p)
    while _p and _p not in TRACKED_DIRS:
        TRACKED_DIRS.add(_p)
        _p = os.path.dirname(_p)

PY_FLAGS_WITH_ARG = {'-W', '-X', '-Q'}
NODE_FLAGS_WITH_ARG = {'--import', '--require', '-r', '--loader', '--experimental-loader', '--test-name-pattern',
                       '--test-reporter', '--test-reporter-destination', '--env-file', '--conditions', '-C'}
SHELL_WORDS = {'then', 'else', 'elif', 'do', 'if', 'while', 'until', '!', '{', '}', 'time', 'exec', 'env', 'command',
               'nohup', 'sudo'}
GH_EXPR = re.compile(r'\$\{\{.*?\}\}')
HEREDOC = re.compile(r"(?<!<)<<(?!<)-?\s*(['\"]?)(\w+)\1")


# ---- what a list checks out: git's own answer -------------------------------------------------------------------

class _Checkout:
    def __init__(self):
        self.dir = tempfile.mkdtemp(prefix='sparse-check-')
        atexit.register(shutil.rmtree, self.dir, True)
        self.sha = self._git('rev-parse', 'HEAD', cwd=ROOT).strip()
        self._git('clone', '-q', '--no-checkout', '--shared', '--no-tags', ROOT, self.dir, cwd=ROOT)
        self.cache = {}

    def _git(self, *args, cwd=None, stdin=None):
        r = subprocess.run(['git', *args], cwd=cwd or self.dir, input=stdin, capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError(f"git {' '.join(args[:3])}: {r.stderr.strip()[:300]}")
        return r.stdout

    def files(self, patterns, cone):
        key = (tuple(patterns), cone)
        if key not in self.cache:
            self._git('sparse-checkout', 'set', '--cone' if cone else '--no-cone', '--stdin',
                      stdin=''.join(p + '\n' for p in patterns))
            self._git('checkout', '-q', '-f', '--detach', self.sha)
            got = set()
            for d, dirs, fs in os.walk(self.dir):
                dirs[:] = [x for x in dirs if x != '.git']
                got |= {os.path.relpath(os.path.join(d, f), self.dir) for f in fs}
            self.cache[key] = got
        return self.cache[key]


_CHECKOUT = None


def checked_out(patterns, cone=False):
    global _CHECKOUT
    if _CHECKOUT is None:
        _CHECKOUT = _Checkout()
    return _CHECKOUT.files(patterns, cone)


# ---- Python: what a file imports, resolved the way Python does ---------------------------------------------------

def _read(path):
    with open(os.path.join(ROOT, path)) as f:
        return f.read()


def _norm(p):
    p = os.path.normpath(p)
    return '' if p == '.' else p


# realpath and resolve() are read as abspath: following a symlink could take a path out of the repo's own tree.
_OS_PATH = {'join': os.path.join, 'dirname': os.path.dirname, 'abspath': os.path.abspath,
            'realpath': os.path.abspath, 'normpath': os.path.normpath}


def _val(n, env):
    """Evaluate the few expression forms a sys.path line is built from. Nothing is executed: anything else raises."""
    if isinstance(n, ast.Constant) and isinstance(n.value, (str, int)):
        return n.value
    if isinstance(n, ast.Name) and n.id in env:
        return env[n.id]
    if isinstance(n, ast.Call) and not n.keywords:
        f, args = ast.unparse(n.func), [_val(a, env) for a in n.args]
        if f.startswith('os.path.') and f[8:] in _OS_PATH:
            return _OS_PATH[f[8:]](*[os.fspath(a) for a in args])
        if f in ('Path', 'pathlib.Path'):
            return Path(*args)
        if f == 'str' and len(args) == 1:
            return os.fspath(args[0])
        if isinstance(n.func, ast.Attribute) and n.func.attr in ('resolve', 'absolute') and not args:
            return Path(os.path.abspath(_val(n.func.value, env)))
    if isinstance(n, ast.Attribute) and n.attr == 'parent':
        return Path(_val(n.value, env)).parent
    if isinstance(n, ast.Subscript) and isinstance(n.value, ast.Attribute) and n.value.attr == 'parents':
        return Path(_val(n.value.value, env)).parents[_val(n.slice, env)]
    if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Div):
        return Path(_val(n.left, env)) / _val(n.right, env)
    raise ValueError(ast.unparse(n))


def _eval_path(node, env):
    """A sys.path entry's value, if it can be worked out from os.path, pathlib, __file__ and module constants."""
    try:
        v = _val(node, env)
    except Exception:
        return None
    if isinstance(v, os.PathLike):
        v = os.fspath(v)
    return v if isinstance(v, str) else None


def _optional_imports(tree):
    """Import nodes inside a try whose handlers catch ImportError: optional by design. (A broad `except Exception`
    is error handling, not an optional dependency: the import failing is still a failure.)"""
    out = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Try):
            names = set()
            for h in node.handlers:
                for e in (h.type.elts if isinstance(h.type, ast.Tuple) else [h.type]):
                    names.add(getattr(e, 'id', None))
            if names & {'ImportError', 'ModuleNotFoundError'}:
                for stmt in node.body:
                    out |= {id(n) for n in ast.walk(stmt) if isinstance(n, (ast.Import, ast.ImportFrom))}
    return out


def _resolve(name, dirs):
    """'a' or 'a.b' -> the repo files Python would load for it, or None (the standard library or a package)."""
    parts = name.split('.')
    for d in dirs:
        base = _norm(os.path.join(d, parts[0]))
        if base + '/__init__.py' in TRACKED or (base in TRACKED_DIRS and base + '.py' not in TRACKED):
            need = [base + '/__init__.py'] if base + '/__init__.py' in TRACKED else []
            sub = base
            for p in parts[1:]:
                sub = os.path.join(sub, p)
                if sub + '.py' in TRACKED:
                    need.append(sub + '.py')
                    break
                if sub + '/__init__.py' in TRACKED:
                    need.append(sub + '/__init__.py')
                else:
                    break
            return need or [base + '/']               # a namespace package: some file under it
        if base + '.py' in TRACKED:
            return [base + '.py']
    return None


def py_needs(src, where, file_path, dirs, seen, cwd=''):
    """[(repo path needed, why)] for Python source `src` (at repo path file_path; None for inline code), run with
    sys.path `dirs` (extended in place by the module's own sys.path changes) from the working folder `cwd`."""
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return []
    env = {'__file__': os.path.join(ROOT, file_path)} if file_path else {}
    for node in tree.body:                             # module constants: HERE = os.path.dirname(...)
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            v = _eval_path(node.value, env)
            if v is not None:
                env[node.targets[0].id] = v
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in ('insert', 'append')
                and ast.unparse(node.func.value) == 'sys.path' and node.args):
            v = _eval_path(node.args[-1], env)
            if v is None:
                continue
            rel = _norm(os.path.relpath(os.path.abspath(os.path.join(ROOT, cwd, v)), ROOT))
            if not rel.startswith('..') and rel not in dirs:
                if node.func.attr == 'insert':
                    dirs.insert(0, rel)
                else:
                    dirs.append(rel)
    optional = _optional_imports(tree)
    pkg = os.path.dirname(file_path) if file_path else ''
    wants = []
    for node in ast.walk(tree):
        if id(node) in optional:
            continue
        if isinstance(node, ast.Import):
            wants += [(a.name, dirs) for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            if node.level:                             # relative: from the module's own package
                base = pkg
                for _ in range(node.level - 1):
                    base = os.path.dirname(base)
                mod = node.module.split('.') if node.module else []
                if mod:
                    wants.append(('.'.join(mod), [base]))
                wants += [('.'.join(mod + [a.name]), [base]) for a in node.names if a.name != '*']
            elif node.module:
                wants.append((node.module, dirs))
                wants += [(f'{node.module}.{a.name}', dirs) for a in node.names if a.name != '*']
        elif (isinstance(node, ast.Call) and ast.unparse(node.func) in ('importlib.import_module', 'import_module')
              and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
            wants.append((node.args[0].value, dirs))
    out = []
    for name, ds in wants:
        for f in _resolve(name, ds) or []:
            out.append((f, f'{where} imports {name}'))
            if f.endswith('.py') and f not in seen:
                seen.add(f)
                out += py_needs(_read(f), f, f, dirs, seen, cwd)
    return out


# ---- Node: relative imports and requires --------------------------------------------------------------------------

JS_IMPORT = re.compile(r"""(?:\bfrom\s*|\bimport\s*\(\s*|\bimport\s+|\brequire\s*\(\s*)['"](\.{1,2}/[^'"]+)['"]""")


def node_needs(path, seen):
    out = []
    for rel in JS_IMPORT.findall(_read(path)):
        dep = _norm(os.path.join(os.path.dirname(path), rel))
        for cand in (dep, dep + '.js', dep + '.mjs', dep + '.cjs', dep + '/index.js'):
            if cand in TRACKED:
                out.append((cand, f'{path} imports {rel}'))
                if cand not in seen and cand.endswith(('.js', '.mjs', '.cjs')):
                    seen.add(cand)
                    out += node_needs(cand, seen)
                break
        else:
            out.append((dep, f'{path} imports {rel}'))
    return out


# ---- a step's run: script, and what the shell starts --------------------------------------------------------------

def _heredocs(text):
    """-> (the text without heredoc bodies, [(the line that opened it, body)])."""
    lines, kept, docs, i = text.split('\n'), [], [], 0
    while i < len(lines):
        line = lines[i]
        m = HEREDOC.search(line)
        if m and not line.lstrip().startswith('#'):
            tag, body, i = m.group(2), [], i + 1
            while i < len(lines) and lines[i].strip() != tag:
                body.append(lines[i])
                i += 1
            docs.append((line, '\n'.join(body)))
            kept.append(line[:m.start()])
        else:
            kept.append(line)
        i += 1
    return '\n'.join(kept), docs


def _dedent(body):
    ls = [x for x in body.split('\n') if x.strip()]
    pad = min((len(x) - len(x.lstrip()) for x in ls), default=0)
    return '\n'.join(x[pad:] for x in body.split('\n'))


def _commands(text):
    """Simple commands in a shell text, as word lists: split on && || ; | ( ) and newlines."""
    out = []
    for line in re.sub(r'\\\n', ' ', text).split('\n'):
        if not line.strip() or line.lstrip().startswith('#'):
            continue
        try:
            lex = shlex.shlex(line, posix=True, punctuation_chars=';&|()<>')
            lex.whitespace_split = True
            lex.commenters = '#'
            toks = list(lex)
        except ValueError:
            continue
        cur = []
        for t in toks:
            if t and set(t) <= set(';&|()'):
                if cur:
                    out.append(cur)
                cur = []
            else:
                cur.append(t)
        if cur:
            out.append(cur)
    return out


def _path(tok, cwd, var):
    tok = re.sub(r'\$\{(\w+)\}|\$(\w+)', lambda m: var.get(m.group(1) or m.group(2), m.group(0)), tok)
    if not tok or '$' in tok or tok.startswith(('/', '~')):
        return None
    p = _norm(os.path.join(cwd, tok))
    return None if p.startswith('..') else p


def step_needs(run, workdir=''):
    """[(repo path needed, why)] for one step's run text."""
    shell_text, docs = _heredocs(GH_EXPR.sub('GHEXPR', run))
    needs, seen, cwd, var = [], set(), _norm(workdir or ''), {}

    def python(words, here):
        i = 1
        while i < len(words):
            t = words[i]
            if t in PY_FLAGS_WITH_ARG:
                i += 2
            elif t == '-c' and i + 1 < len(words):
                return py_needs(words[i + 1], 'python3 -c', None, [here], seen, here)
            elif t == '-m' and i + 1 < len(words):
                res = []
                for f in _resolve(words[i + 1], [here]) or []:
                    res.append((f, f'python3 -m {words[i + 1]}'))
                    if f.endswith('.py') and f not in seen:
                        seen.add(f)
                        res += py_needs(_read(f), f, f, [here], seen, here)
                return res
            elif t == '-' or t[0] in '<>' or t.startswith('2>'):
                return []
            elif t.startswith('-'):
                i += 1
            else:
                script = _path(t, here, var)
                if not script:
                    return []
                res = [(script, 'the step runs it')]
                if script in TRACKED and script not in seen:
                    seen.add(script)
                    res += py_needs(_read(script), script, script,
                                    [os.path.dirname(script)], seen, here)
                return res
        return []

    def node(words, here):
        i = 1
        while i < len(words):
            t = words[i]
            if t in NODE_FLAGS_WITH_ARG:
                i += 2
            elif t.startswith('-'):
                i += 1
            else:
                p = _path(t, here, var)
                if not p or not p.endswith(('.js', '.mjs', '.cjs')):
                    return []
                res = [(p, 'the step runs it')]
                if p in TRACKED and p not in seen:
                    seen.add(p)
                    res += node_needs(p, seen)
                return res
        return []

    for words in _commands(shell_text):
        if words and words[0] in ('export', 'local', 'readonly', 'declare'):
            words = words[1:]
            for w in words:
                if re.fullmatch(r'[A-Za-z_]\w*=\S*', w):
                    k, _, v = w.partition('=')
                    var[k] = v
            continue
        while words and (words[0] in SHELL_WORDS or re.fullmatch(r'[A-Za-z_]\w*=\S*', words[0])):
            if '=' in words[0] and len(words) == 1:    # NAME=value on its own line: a shell variable
                k, _, v = words[0].partition('=')
                var[k] = v
            words = words[1:]
        if words and words[0] == 'timeout':
            words = words[2:]
        if not words:
            continue
        cmd = words[0]
        if cmd == 'cd' and len(words) > 1:
            p = _path(words[1], cwd, var)
            if p is not None:
                cwd = p
        elif re.fullmatch(r'python(3(\.\d+)?)?', cmd):
            needs += python(words, cwd)
        elif cmd == 'node':
            needs += node(words, cwd)
        elif cmd in ('bash', 'sh', 'source', '.') and len(words) > 1 and not words[1].startswith('-'):
            p = _path(words[1], cwd, var)
            if p:
                needs.append((p, 'the step runs it'))
        elif cmd.endswith('.sh'):
            p = _path(cmd, cwd, var)
            if p:
                needs.append((p, 'the step runs it'))
    for line, body in docs:
        if re.search(r'\bpython(3(\.\d+)?)?\b', line):
            needs += py_needs(_dedent(body), 'an inline python block', None, [cwd], seen, cwd)
    return needs


# ---- the workflows ------------------------------------------------------------------------------------------------

def workflows():
    """(file, job, sparse list, cone, [(run, working-directory)]) for every job whose checkout is sparse."""
    out = []
    wdir = os.path.join(ROOT, '.github', 'workflows')
    for fn in sorted(os.listdir(wdir)):
        if not fn.endswith(('.yml', '.yaml')):
            continue
        with open(os.path.join(wdir, fn)) as f:
            d = yaml.safe_load(f)
        top_wd = ((d.get('defaults') or {}).get('run') or {}).get('working-directory', '')
        for jname, job in (d.get('jobs') or {}).items():
            steps = job.get('steps') or []
            co = next((s for s in steps if str(s.get('uses', '')).startswith('actions/checkout')
                       and (s.get('with') or {}).get('sparse-checkout')), None)
            if not co:
                continue
            w = co['with']
            cone = str(w.get('sparse-checkout-cone-mode', True)).lower() != 'false'
            wd = ((job.get('defaults') or {}).get('run') or {}).get('working-directory', top_wd)
            lines = [x.strip() for x in w['sparse-checkout'].splitlines() if x.strip() and not x.strip().startswith('#')]
            runs = [(s['run'], s.get('working-directory', wd)) for s in steps if s.get('run')]
            out.append((fn, jname, lines, cone, runs))
    return out


def problems(fn, sparse, runs, cone=False):
    bad = [f'{fn}: sparse line {p!r} has a trailing comment, which git reads as part of the path'
           for p in sparse if re.search(r'\s#', p)]
    have, told = checked_out(sparse, cone), set()
    for run, wd in runs:
        for path, why in step_needs(run, wd):
            if path in told:                           # one line per missing file: the first reason found
                continue
            told.add(path)
            if path.endswith('/'):
                if not any(h.startswith(path) for h in have):
                    bad.append(f'{fn}: {why} ({path}), which the sparse checkout leaves out')
            elif path not in TRACKED:
                bad.append(f'{fn}: {why} ({path}), which is not in the repo')
            elif path not in have:
                bad.append(f'{fn}: {why} ({path}), which the sparse checkout leaves out')
    return sorted(set(bad))


# ---- tests --------------------------------------------------------------------------------------------------------

FRESH = 'python3 tools/savant-cbb/freshness.py --site x --only cbb'
DEC4 = ['data/cbb-refresh.json', '.github/scripts/control-room.sh', 'tools/savant-cbb/freshness.py',
        'pipeline/college/config.py', 'pipeline/college/espn_cbb.py']           # the alarm's list, Dec 4 to Dec 9 2026
NOW = DEC4 + ['pipeline/college/copies.py']
COPIES = 'x.yml: pipeline/college/espn_cbb.py imports copies (pipeline/college/copies.py), which the sparse checkout leaves out'


def p(sparse, run, cone=False, wd=''):
    return problems('x.yml', sparse, [(run, wd)], cone)


def inline(src):
    return f"python3 - <<'PY'\n{src}PY"


class SparseCheckouts(unittest.TestCase):
    def test_there_are_sparse_workflows_to_check(self):
        self.assertGreaterEqual(len(workflows()), 5)

    def test_each_sparse_checkout_holds_what_its_steps_need(self):
        bad = []
        for fn, job, sparse, cone, runs in workflows():
            bad += problems(fn, sparse, runs, cone)
        self.assertEqual(bad, [], '\n' + '\n'.join(bad))


    def test_its_own_workflow_runs_on_every_file_type_it_reads(self):
        with open(os.path.join(ROOT, '.github', 'workflows', 'sparse-checkout-check.yml')) as f:
            on = yaml.safe_load(f)[True]                # YAML 1.1 reads the key `on` as True
        need = {'.github/workflows/**', '**/*.py', '**/*.mjs', '**/*.js', '**/*.cjs', '**/*.sh'}
        for event in ('pull_request', 'push'):
            self.assertLessEqual(need, set(on[event]['paths']), event)


class TheDec4Case(unittest.TestCase):
    def test_it_would_have_caught_dec_4(self):
        self.assertEqual(p(DEC4, FRESH), [COPIES])
        self.assertEqual(p(NOW, FRESH), [])

    def test_with_interpreter_flags_and_quotes(self):
        self.assertEqual(p(DEC4, 'python3 -W ignore -u tools/savant-cbb/freshness.py'), [COPIES])
        self.assertEqual(p(DEC4, 'timeout 60 python3 "tools/savant-cbb/freshness.py" --only cbb'), [COPIES])
        self.assertEqual(p(NOW, 'python3 -W ignore ./tools/savant-cbb/freshness.py'), [])


class PatternsMeanWhatGitMeans(unittest.TestCase):
    def test_a_path_missing_its_extension_covers_nothing(self):
        self.assertEqual(p(DEC4 + ['pipeline/college/copies'], FRESH), [COPIES])

    def test_a_bare_slash_covers_nothing(self):
        self.assertIn('x.yml: the step runs it (tools/savant-cbb/freshness.py), which the sparse checkout leaves out',
                      p(['/'], FRESH))

    def test_a_star_does_not_cross_folders(self):
        self.assertIn(COPIES, p(['tools/savant-cbb/freshness.py', 'pipeline/*.py'], FRESH))

    def test_a_negated_line_is_honoured(self):
        self.assertEqual(p(['tools/savant-cbb/', 'pipeline/college/', '!pipeline/college/copies.py'], FRESH), [COPIES])
        self.assertEqual(p(['tools/savant-cbb/', 'pipeline/college/'], FRESH), [])

    def test_a_trailing_comment_is_caught(self):
        self.assertEqual(len([b for b in p(NOW + ['data/x.json   # note'], FRESH) if 'trailing comment' in b]), 1)

    def test_cone_mode(self):
        self.assertEqual(p(['tools/savant-cbb', 'pipeline/college'], FRESH, cone=True), [])
        self.assertIn('x.yml: tools/savant-cbb/freshness.py imports config (pipeline/college/config.py), '
                      'which the sparse checkout leaves out', p(['tools/savant-cbb'], FRESH, cone=True))


class ImportsResolveAsPythonDoes(unittest.TestCase):
    def test_a_same_named_module_elsewhere_does_not_count(self):
        swapped = [x for x in NOW if x != 'pipeline/college/config.py'] + ['pipeline/cfb/config.py']
        self.assertIn('x.yml: tools/savant-cbb/freshness.py imports config (pipeline/college/config.py), '
                      'which the sparse checkout leaves out', p(swapped, FRESH))

    def test_a_package_needs_its_init(self):
        src = 'import sys\nsys.path.insert(0, "pipeline")\nfrom college import config\n'
        self.assertEqual(p(['pipeline/college/config.py'], inline(src)),
                         ['x.yml: an inline python block imports college (pipeline/college/__init__.py), '
                          'which the sparse checkout leaves out'])

    def test_optional_imports_are_not_needed(self):
        src = 'import sys\nsys.path.insert(0, "pipeline/college")\ntry:\n    import copies\nexcept ImportError:\n    copies = None\n'
        self.assertEqual(p([], inline(src)), [])
        broad = src.replace('ImportError', 'Exception')                 # error handling, not an optional import
        self.assertTrue(p([], inline(broad)))

    def test_a_module_off_the_path_is_the_standard_library(self):
        # pipeline/cfb/numbers.py and site.py exist, but code run from the repo root imports the standard library's
        self.assertEqual(p([], inline('import numbers, site, json\n')), [])
        self.assertTrue(p([], 'cd pipeline/cfb && python3 -c "import numbers"'))

    def test_pathlib_sys_path(self):
        src = 'import sys\nfrom pathlib import Path\nsys.path.insert(0, str(Path("pipeline") / "college"))\nimport copies\n'
        self.assertTrue(p([], inline(src)))

    def test_python_dash_m_and_dash_c(self):
        self.assertTrue(p([], 'python3 -c "import sys; sys.path.insert(0, \'pipeline/college\'); import copies"'))
        self.assertTrue(p([], 'cd pipeline/college && python3 -m copies'))
        self.assertEqual(p([], 'python3 -m pip install pyyaml'), [])


class WhatTheStepsRun(unittest.TestCase):
    def test_inline_blocks_in_every_form(self):
        body = "import sys\nsys.path.insert(0, 'pipeline/college')\nimport copies\n"
        for head in ("python3 - <<'EOF' || rc=$?", 'python3 - a b > out.json <<"PY"', 'python3 - <<EOF',
                     'if python3 - <<-PY; then'):
            tag = re.search(r"<<-?['\"]?(\w+)", head).group(1)
            self.assertTrue(p([], f'{head}\n{body}{tag}\necho done'), head)

    def test_a_shell_script_must_be_there(self):
        for run in ('bash .github/scripts/control-room.sh job start', '.github/scripts/control-room.sh job start',
                    'if true; then bash .github/scripts/control-room.sh job start; fi'):
            self.assertTrue(p([], run), run)
            self.assertEqual(p(['.github/scripts/control-room.sh'], run), [], run)

    def test_a_script_not_in_the_repo(self):
        self.assertEqual(p(NOW, 'python3 tools/savant-cbb/renamed.py'),
                         ['x.yml: the step runs it (tools/savant-cbb/renamed.py), which is not in the repo'])

    def test_cd_working_directory_and_variables(self):
        self.assertEqual(p(NOW, 'cd tools/savant-cbb && python3 freshness.py'), [])
        self.assertEqual(p(NOW, 'python3 freshness.py', wd='tools/savant-cbb'), [])
        self.assertEqual(p(DEC4, 'T=tools/savant-cbb\npython3 $T/freshness.py'), [COPIES])   # only if T resolves
        self.assertEqual(p(DEC4, 'python3 $UNSET/freshness.py'), [])                            # unknown: not guessed
        self.assertEqual(p(DEC4, 'export T=tools/savant-cbb\npython3 ${T}/freshness.py'), [COPIES])

    def test_node_follows_its_imports(self):
        self.assertIn('x.yml: tools/accents/connector.mjs imports ../../scripts/lib/savant-api.mjs '
                      '(scripts/lib/savant-api.mjs), which the sparse checkout leaves out',
                      p(['tools/accents/connector.mjs'], 'node --no-warnings tools/accents/connector.mjs'))


if __name__ == '__main__':
    unittest.main(verbosity=1)
