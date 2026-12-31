"""Round one's season simulator (march/sim.py), run by run instead of on average: who won every game, every team's regular season wins and
league wins, who made the field, who finished first and who won the league tournament. The simulator's text is used as it is, with three lines
added that only copy out what it already worked out (each is checked to fit in exactly one place). Nothing about the odds changes."""
import sys,os; os.environ.setdefault('OMP_NUM_THREADS','1'); sys.dont_write_bytecode=True
MARCH=os.environ.get('MARCH','/home/user/western-conference-elitists/research/cbb-next/march'); W='/tmp/w/stakes/'; os.makedirs(W,exist_ok=True)
sys.path.insert(0,MARCH); sys.path.insert(1,'/tmp/w/lib')
src=open(MARCH+'/sim.py').read()
def add(old,new):
    global src
    assert src.count(old)==1,(src.count(old),old); src=src.replace(old,new)
add("champ=np.zeros((nc,k),int)\n","champ=np.zeros((nc,k),int); FIRST=np.full((nc,k),-1)\n")
add("np.add.at(acc['cfirst'],M[o[0]],1);","np.add.at(acc['cfirst'],M[o[0]],1); FIRST[q]=M[o[0]];")
add("inn=auto|isal\n","inn=auto|isal; KEEP(ids,sc,hwin,wins,cwin,inn,auto,FIRST,champ)\n")
S={'__name__':'simx_sim','__file__':MARCH+'/sim.py','KEEP':lambda *a: None}
exec(compile(src,MARCH+'/sim.py','exec'),S)
import numpy as np, pandas as pd
class Runs: pass
def run(P,N,a,seed=1,chunk=1000):
    """-> Runs: ids, sc (games to come), and by run: hw (games x runs, packed bits), w, cw (teams x runs), inn, auto, first, champ (packed bits)"""
    r=Runs(); B={k:[] for k in ('hw','w','cw','inn','auto','first','champ')}
    def keep(ids,sc,hwin,wins,cwin,inn,auto,FIRST,champ):
        n,k=wins.shape; r.ids,r.sc=list(ids),sc.reset_index(drop=True)
        f=np.zeros((n,k),bool); c=np.zeros((n,k),bool)
        for M,X in ((FIRST,f),(champ,c)):
            q,j=np.nonzero(M>=0); X[M[q,j],j]=True
        for x,v in (('hw',hwin),('inn',inn),('auto',auto),('first',f),('champ',c)): B[x].append(np.packbits(v,axis=1))
        B['w'].append(np.rint(wins).astype(np.uint8)); B['cw'].append(np.rint(cwin).astype(np.uint8))
    assert chunk%8==0; S['KEEP']=keep
    r.out=S['simulate'](P=P,N=N,seed=seed,chunk=chunk,**a)
    for x,v in B.items(): setattr(r,x,np.concatenate(v,1))
    r.t=r.out.t; del r.out; r.N=N; return r
def bits(x): return np.unpackbits(x,axis=-1)
