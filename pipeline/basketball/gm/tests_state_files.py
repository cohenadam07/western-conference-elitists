"""
tests_state_files.py — every file the refresh opens in out/ is one the cloud has (B634), and what a model is fitted with is in the
repo, not in out/ (B635). Both found on Dec 30, 2026.

GitHub's runner starts from the stored state (state_bundle.py), not from a full out/ folder. The first live run of 2.0.1 stopped
because contract_grades.py opened out/snapshots.json, which the bundle leaves out; every test before it had run where the file was
lying around. Here the code is read, not run: the scripts gm_update.rebuild() starts, in its order, and every module they import.
Each file they name in out/ must be
  - in the stored state (STATE below), and not one the bundle leaves out, or
  - written by a script that has started by then in the same run.

    python3 tests_state_files.py            # no state, no network: runs on every PR (npm run check:gm-rules)
"""
import ast, collections, functools, json, os, sys, unittest
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import state_bundle as SB  # noqa: E402

DIRS = [HERE, os.path.join(HERE, '..'), os.path.join(HERE, '..', 'contracts'), os.path.join(HERE, '..', 'contract_value'),
        os.path.join(HERE, '..', '..', '..', 'tools', 'savant-value')]
# What a run reads from the stored state before (or without) making it itself: each was in the state 2.0.0 left on GitHub. A file new to
# this list has to be put into that state first, or made earlier in the run.
STATE = {'br_execs.json', 'espn_tx.json', 'fo_events.json', 'fo_pending.json', 'games.json', 'ledger_hold.json', 'playoff_data.json', 'results.json',
         'wiki_drafts.json', 'wiki_events.json',                                    # sources, fetched before the rebuild or sent from the Mac
         'at_time_regraded.json', 'titles_at_time_regraded.json', 'frozen_titles_at_time.json',     # kept from run to run by the script that reads it
         'gm_spells.json', 'title_odds.json', 'title_refs.json'}                    # the last run's, until this one has made its own
# read by nothing in a refresh: (module, function) -> why
BY_HAND = {('gm_market.py', 'projections'): 'the discount-rate study, only with GM_DISCOUNT=1',
           ('br_tx.py', 'main'): "the Mac's own fetch of Basketball-Reference's transactions"}

# (script, file) it reads back after a module in another folder has written it there
HANDED = {('contract_grades.py', 'contract_grades.json'): 'gm_model.main(OUT) writes it to the folder it is handed'}


def run_scripts():
    """The scripts gm_update.rebuild() starts, in its order, and the ones gm_refit.py starts in turn."""
    def named(name, function):
        tree = ast.parse(Path(HERE, name).read_text())
        f = tree if function is None else next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == function)
        S = sorted((n.lineno, n.col_offset, n.value) for n in ast.walk(f) if isinstance(n, ast.Constant) and isinstance(n.value, str)
                   and n.value.endswith('.py') and ' ' not in n.value and os.path.exists(os.path.join(HERE, n.value)))
        return list(dict.fromkeys(x[2] for x in S))
    out = []
    for s in named('gm_update.py', 'rebuild'):
        out += [s] + (named(s, None) if s == 'gm_refit.py' else [])
    return out


def path_of(module):
    return next((os.path.realpath(p) for d in DIRS if os.path.exists(p := os.path.join(d, module + '.py'))), None)


class Module:
    """A module cut into its functions and the code that runs when it is imported ('' here; under __name__ == '__main__', 'main:')."""

    def __init__(self, name, src):
        self.name, self.parts = name, collections.defaultdict(lambda: dict(reads=[], writes=set(), uses=set(), imports=set()))
        self.paths = {}                                             # F = os.path.join(OUT, 'x.json'): F -> x.json
        self.alias = {}                                             # the name a module goes by here -> the module
        self.mine = os.path.exists(os.path.join(HERE, name))       # elsewhere OUT is another folder, and GM_OUT this one
        for n in ast.parse(src).body:
            if isinstance(n, ast.Assign) and self.file(n.value) and isinstance(n.targets[0], ast.Name):
                self.paths[n.targets[0].id] = self.file(n.value)    # a path alone opens nothing
            else:
                self.cut(n, '')

    def file(self, n):
        """'x.json' for os.path.join(OUT, 'x.json') or a name given to it at the top of the module, or None."""
        if isinstance(n, ast.Name):
            return self.paths.get(n.id)
        if isinstance(n, ast.Call) and getattr(n.func, 'attr', '') == 'join' and len(n.args) == 2 and isinstance(n.args[1], ast.Constant):
            folder = n.args[0].id if isinstance(n.args[0], ast.Name) else getattr(n.args[0], 'attr', '')
            if '.' in str(n.args[1].value) and folder in (('OUT', 'GM_OUT') if self.mine else ('GM_OUT',)):
                return n.args[1].value

    @staticmethod
    def use(n):
        """('GR', 'f') for GR.f, (None, 'f') for f."""
        if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name):
            return n.value.id, n.attr
        if isinstance(n, ast.Name):
            return None, n.id

    def cut(self, n, part):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for x in n.decorator_list + n.args.defaults:
                self.cut(x, part)
            for x in n.body:
                self.cut(x, n.name if not part or part == 'main:' else part)
            return
        if isinstance(n, ast.If) and not part and '__main__' in ast.dump(n.test):
            for x in n.body:
                self.cut(x, 'main:')
            return
        if isinstance(n, ast.ClassDef):
            for x in n.body:
                for y in (x.body if isinstance(x, ast.FunctionDef) else [x]):
                    self.cut(y, part or n.name)                     # all of a class counts once its name is used
            return
        P = self.parts[part]
        if isinstance(n, ast.IfExp) or isinstance(n, ast.If):       # 'x if os.path.exists(f) else y': f may be missing
            asked = {self.file(x.args[0]) for x in ast.walk(n.test) if isinstance(x, ast.Call) and getattr(x.func, 'attr', '') == 'exists' and x.args}
            if asked - {None}:
                P['uses'] |= {u for x in ast.walk(n) if (u := self.use(x))}
                return
        if isinstance(n, ast.Import):
            for a in n.names:
                P['imports'].add(a.name)
                self.alias[a.asname or a.name] = a.name
        elif isinstance(n, ast.ImportFrom) and n.module:
            P['imports'].add(n.module)
            P['uses'] |= {(n.module, a.name) for a in n.names}
        elif self.use(n):
            P['uses'].add(self.use(n))
        if isinstance(n, ast.Call):
            f = getattr(n.func, 'id', getattr(n.func, 'attr', ''))
            mode = n.args[1] if len(n.args) > 1 else next((k.value for k in n.keywords if k.arg == 'mode'), None)
            if f == 'open' and n.args and self.file(n.args[0]) and isinstance(mode, ast.Constant) and str(mode.value)[:1] in 'wax':
                P['writes'].add(self.file(n.args[0]).removesuffix('.tmp'))
                return
            if f == 'replace' and len(n.args) == 2 and self.file(n.args[1]):
                P['writes'].add(self.file(n.args[1]))
                return
            if f == 'exists':
                return                                              # asking whether it is there opens nothing
            if self.file(n):
                P['reads'].append((self.file(n), n.lineno))
        for c in ast.iter_child_nodes(n):
            self.cut(c, part)


@functools.lru_cache(maxsize=None)
def module(path):
    with open(path) as f:
        return Module(os.path.basename(path), f.read())


def reached(script, extra=()):
    """(reads, writes) of a script: its own code, what runs when a module is imported, and every function that code uses, by name,
    however far down. A function handed about in a variable (control_model's G is gm5) is looked for in every module loaded."""
    mods, todo, done, loose, stand_in = {}, [], set(), set(), {m.name: m for m in extra}

    def load(m, parts):
        m = stand_in.get(m.name, m)
        if m.name not in mods:
            mods[m.name] = m
            todo.extend((m.name, p) for p in parts)
    load(module(os.path.realpath(os.path.join(HERE, script))), ['', 'main:'])
    while todo:
        k = todo.pop()
        if k not in done and k[1] in mods[k[0]].parts:
            done.add(k)
            M, P = mods[k[0]], mods[k[0]].parts[k[1]]
            for i in P['imports']:
                if path_of(i) and i + '.py' not in mods:
                    load(module(path_of(i)), [''])
            for of, f in P['uses']:
                to = k[0] if of is None else M.alias.get(of, of) + '.py'
                if to in mods:
                    todo.append((to, f))
                elif of and of.isupper():
                    loose.add(f)
        if not todo:
            todo.extend((m.name, p) for m in mods.values() for p in m.parts if p in loose and (m.name, p) not in done)
    reads = [(f, m, line) for m, p in done if (m, p) not in BY_HAND for f, line in mods[m].parts[p]['reads']]
    return reads, {f for m, p in done for f in mods[m].parts[p]['writes']}


def missing(scripts=None, state=None, extra=()):
    """What a run would open and not find: 'script: file (module line)'. extra: modules that stand in for ours in a test."""
    state, bad, made = STATE if state is None else state, set(), set()
    for s in scripts or run_scripts():
        reads, writes = reached(s, extra)
        for f, m, line in reads:
            if not f.endswith('.tmp') and f not in made | writes and (s, f) not in HANDED and \
                    (f not in state or f in SB.LEAVE_OUT):
                bad.add(f'{s}: {f} ({m} line {line})')
        made |= writes | {f for x, f in HANDED if x == s}
    return sorted(bad)


class StateFiles(unittest.TestCase):
    def test_every_file_a_refresh_opens_is_there(self):
        self.assertEqual(missing(), [])

    def test_it_reads_the_run(self):
        """The order comes from gm_update.py itself, and the reading reaches what a script imports, and what that imports."""
        S = run_scripts()
        self.assertGreater(len(S), 25)
        for a, b in (('proj.py', 'contract_grades.py'), ('contract_grades.py', 'grade.py'), ('grade.py', 'gm5.py'), ('gm5.py', 'build_page.py')):
            self.assertLess(S.index(a), S.index(b))
        opened = {(f, m) for f, m, _ in reached('contract_grades.py')[0]}
        self.assertIn(('model_seasons.json', 'gm_market.py'), opened)         # through gm_model.py, in the contracts folder
        self.assertIn(('pay_buys.json', 'trade_pay.py'), {(f, m) for f, m, _ in reached('holding.py')[0]})     # gm5, payroll, trade_pay
        self.assertIn('gm_spells.json', reached('gm5.py')[1])

    def test_the_failure_of_december_30_is_caught(self):
        """gm_market.py as it was in the first live run of 2.0.1 (contract_grades.py stopped on it), cut to the lines that matter."""
        market = Module('gm_market.py', "def snapshot_index():\n    return json.load(open(os.path.join(GM_OUT, 'snapshots.json')))\n")
        model = Module('gm_model.py', "import gm_market as M\ndef build(T):\n    M.snapshot_index()\ndef main(out):\n    build(0)\n")
        self.assertTrue(any('snapshots.json' in x for x in missing(['contract_grades.py'], extra=(market, model))))

    def test_a_file_made_too_late_is_caught(self):
        """The two waiting behind it: holding.py imports gm5.py, which read what pickluck.py makes later, and what pay_buys.py makes."""
        gm5 = Module('gm5.py', "PICK_LUCK = json.load(open(os.path.join(OUT, 'gm_pick_luck.json')))\n")
        self.assertIn('holding.py: gm_pick_luck.json (gm5.py line 1)', missing(extra=(gm5,)))
        self.assertTrue(any('pay_buys.json' in x for x in missing(['holding.py', 'pay_buys.py'])))
        self.assertEqual([x for x in missing(['pick_owner.py', 'pay_buys.py', 'holding.py']) if 'pay_buys.json' in x or 'pick_luck' in x], [])

    def test_no_function_is_defined_twice(self):
        """The second silently replaces the first. No other check on a pull request runs gm5.py on real data, so only a full rehearsal saw it."""
        twice = set()
        for s in run_scripts():
            names = [n.name for n in ast.parse(Path(HERE, s).read_text()).body if isinstance(n, (ast.FunctionDef, ast.ClassDef))]
            twice |= {f'{s}: {n}' for n in names if names.count(n) > 1}
        self.assertEqual(sorted(twice), [])

    def test_nothing_in_the_list_is_left_out_of_the_bundle(self):
        self.assertFalse(STATE & SB.LEAVE_OUT)

    def test_a_model_fitted_with_other_settings_is_refitted(self):
        """B635: the forecast's settings lived in out/, so the cloud had 2.0.0's (alpha 100) and the machine 2.0.1 was built on had its own
        (1000). They are in the repo now, and a stored fit made with any others is not taken as up to date."""
        import gm_refit as R
        import proj
        S = proj.settings('proj')
        fit = lambda **k: {'version': proj.VERSION + '@2026', 'k': {'1': {**S, **k}, '2': dict(S)}}
        self.assertTrue(R.as_now('proj', fit(), proj.VERSION))
        self.assertFalse(R.as_now('proj', fit(alpha=S['alpha'] / 10), proj.VERSION))
        self.assertFalse(R.as_now('proj', fit(), 'proj-9.9'))
        self.assertTrue(R.as_now('picks', {'version': 'p-1@2026', 'form': 'log-linear', 'window': proj.settings('picks')['window']}, 'p-1'))
        self.assertFalse(R.as_now('picks', {'version': 'p-1@2026', 'form': 'log-linear', 'window': 99}, 'p-1'))
        for f in ('proj.py', 'picks.py', 'instream.py'):
            self.assertNotIn('_hp.json', Path(HERE, f).read_text(), f)


if __name__ == '__main__':
    unittest.main()
