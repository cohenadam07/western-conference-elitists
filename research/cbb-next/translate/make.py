"""Runs everything in order (about 5 minutes, under 2 GB). Working files go to /tmp/w/translate."""
import subprocess,sys,os
os.chdir(os.path.dirname(os.path.abspath(__file__)))
for f in ('data','dev','levels','selection','test','lists','final','second'): print('==',f,flush=True); subprocess.run([sys.executable,f+'.py'],check=True)
