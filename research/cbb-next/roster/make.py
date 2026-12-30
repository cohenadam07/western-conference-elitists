"""Everything, in order (about 3 minutes). Needs /tmp/w/classes/N2.pkl (../classes/make.py) and /tmp/w/data."""
import subprocess as sp,os; h=os.path.dirname(os.path.abspath(__file__)); os.makedirs('/tmp/w/roster',exist_ok=True)
for c in ('walk.py','marginal.py','score.py','checks.py','second.py','build.py','examples.py','hand.py'): print('==',c,flush=True); sp.run(['python3',c],cwd=h,check=True)
sp.run(['node','check.mjs'],cwd=h,check=True)
