"""Everything in this folder from scratch, in order (about 45 minutes on one core). Reads /tmp/w (see lib/cbb.py) and the repo, writes /tmp/teams and the JSON here.
roster_test.py also needs the site forecast's ratings on set mornings: run ../march/snap.py first (it writes /tmp/w/march/snap)."""
import os, subprocess, sys
H=os.path.dirname(os.path.abspath(__file__)); os.makedirs('/tmp/teams',exist_ok=True)
if not os.path.isdir('/tmp/w/march/snap'): subprocess.run([sys.executable,H+'/../march/snap.py'],check=True)
for f in ('facts','check_facts','home','home2','home3','home4','asof','roster_test','roster_test2','confs','twins','twins_test','out'):
    print('==',f,flush=True); subprocess.run([sys.executable,'-B',f'{H}/{f}.py'],check=True,cwd=H)
