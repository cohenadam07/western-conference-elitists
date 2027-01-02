"""Rebuild everything in this folder, in order. Needs /tmp/w/lib/cbb.py and its data. About 6 minutes, under 2.5 GB."""
import subprocess,sys,os
os.environ.update(OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1'); os.chdir(os.path.dirname(os.path.abspath(__file__)))
for f in ('base','wp','wp_out','swing','control','runs','tired2','tired3','tired4','tired5','halves'):
    print('#####',f,flush=True); subprocess.run([sys.executable,'-W','ignore',f+'.py'],check=f not in ('tired3',))
