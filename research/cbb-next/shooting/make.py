"""Everything, from scratch, in order (about 12 minutes). Needs /tmp/w/lib/cbb.py and the Data Room tables in /tmp/w/data."""
import subprocess,sys,os; H=os.path.dirname(os.path.abspath(__file__)); os.environ.update(OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',PYTHONDONTWRITEBYTECODE='1')
S=[f'{y}-{str(y+1)[2:]}' for y in range(2015,2027)]
for a in (['base.py'],['choose_a.py','3'],['choose_a.py','f'],['shape.py'],['test_a.py','3'],['test_a.py','f'],['score_a.py','3'],['score_a.py','f'],['facts_a.py'],['freeze.py'],
          ['daily.py','2026-27','2026-12-28','real_shooting-2026-27.json'],['check.py'],['hand.py'],['teams_replay.py',*S],['teams_test.py'],['teams_luck.py'],['teams_fit.py'],['teams_facts.py'],['teams_second.py'],['teams_now.py']):
    print('\n==',*a,flush=True); subprocess.run([sys.executable,*a],cwd=H,check=True)
