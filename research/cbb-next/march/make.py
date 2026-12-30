"""Everything in this folder from scratch, in order (about 25 minutes the first time: 12 of schedule requests, 8 of past ratings).
Needs /tmp/w/lib/cbb.py with the Data Room tables, and the site's repository (read only). Working files go to /tmp/w/march. python3 make.py"""
import subprocess, sys, os
H=os.path.dirname(os.path.abspath(__file__)); E=dict(os.environ,OMP_NUM_THREADS='1',PYTHONDONTWRITEBYTECODE='1')
for f,env in (('fetch.py',{}),('snap.py',{}),('ahead.py',{}),('resume.py',{}),('committee.py',{}),('backtest.py',{'N':'4000'}),('score.py',{}),('now.py',{'N':'20000'}),('check.py',{'N':'300'}),('wab.py',{}),('claims.py',{}),('claims_test.py',{}),('preseason.py',{})):
    print('=====',f,flush=True); subprocess.run([sys.executable,'-W','ignore',f],cwd=H,env={**E,**env},check=True)
