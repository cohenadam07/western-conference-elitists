"""Runs everything from scratch, about 25 minutes on 2 cores. Needs /tmp/w/lib/cbb.py and /tmp/w/data (the college tables). Nothing is written outside this folder and /tmp/w."""
import subprocess,sys,os
H=os.path.dirname(os.path.abspath(__file__)); E=dict(os.environ,OMP_NUM_THREADS='2',OPENBLAS_NUM_THREADS='2')
for c in (['nba_get.py'],['features.py'],['nba_chance.py','test','calib','why','ablate','now','second'],['next_season.py','test','facts','now'],['best_for_age.py'],['second_check.py']):
    print('==',*c,flush=True); subprocess.run([sys.executable,'-u',os.path.join(H,c[0])]+c[1:],check=True,env=E)
