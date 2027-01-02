"""Everything in this folder, in order (about 20 minutes, 11 of them the second simulator). Needs round one's march/make.py and games/base.py + score.py run first
(/tmp/w/march, /tmp/w/gw) and /tmp/w/lib/cbb.py. The repository is only read (MARCH points at round one's code). Working files: /tmp/w/stakes. python3 make.py"""
import subprocess,sys,os
H=os.path.dirname(os.path.abspath(__file__)); E=dict(os.environ,OMP_NUM_THREADS='1',PYTHONDONTWRITEBYTECODE='1')
for f,arg,env in (('runs.py',[],{}),('need.py',[],{}),('stakes.py',[],{}),('week.py',[],{}),('publish.py',[],{}),('second.py',['0'],{'N':'2000'}),('second.py',['1'],{'N':'2000'}),('second.py',[],{}),('hand.py',[],{}),('without.py',[],{}),('without_test.py',[],{})):
    print('=====',f,*arg,flush=True); subprocess.run([sys.executable,'-W','ignore',f,*arg],cwd=H,env={**E,**env},check=True)
