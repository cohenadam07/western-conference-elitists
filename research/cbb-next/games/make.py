"""Everything from scratch, about 5 minutes: python3 make.py"""
import subprocess, sys, os
H=os.path.dirname(os.path.abspath(__file__))
for f in ['base','score','baseline','lists','form','form_list','steady','big','names']:
    print('=====',f,flush=True); subprocess.run([sys.executable,'-W','ignore',os.path.join(H,f+'.py')],check=True)
