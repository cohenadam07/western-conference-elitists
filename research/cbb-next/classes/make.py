"""Runs everything in order (about 12 minutes, under 3 GB). Needs /tmp/w/data, /tmp/w/lib/cbb.py, and the working files of ../future (features.py) and ../translate (data.py). Working files go to /tmp/w/classes."""
import subprocess,sys,os
os.chdir(os.path.dirname(os.path.abspath(__file__)))
for f in (['data.py'],['features_cut.py','rest'],['base.py'],['idea1.py'],['idea1b.py'],['idea2.py'],['idea3.py'],['idea4.py'],['checks.py'],['final.py']): print('==',*f,flush=True); subprocess.run([sys.executable,*f],check=True)
