import sys,os,pickle,json,gzip,time
A='/home/user/western-conference-elitists/pipeline/football/adjepa'
sys.path.insert(0,A); os.environ['NFL_RAW']='/tmp/w/pr'; sys.dont_write_bytecode=True
import numpy as np,pandas as pd,scipy.sparse as sp
import build_state as B,design,plays as P,spec,season as S
from solve import History
def rhs(h,y):
    h.y=np.asarray(y,float)
    for s in h.gram:
        i=np.where(h.chunk==s)[0]; h.gram[s]=(h.gram[s][0],h.X[i].T@h.y[i])
def full(h,m,x,kind,y,yl,which=None):
    slope=spec.LINE[kind][1]; rhs(m,yl); hf=S.half(x.game_id); ks=sorted(m.gram)
    e=[m.fit([k for k in ks if k%1==0]),m.fit([k for k in ks if k%1])]
    block={p:np.zeros(len(x)) for p in spec.BLOCKERS[kind]}
    for k in(0,1):
        i=np.where(hf==k)[0]
        for p,ns in spec.BLOCKERS[kind].items(): block[p][i]=slope*sum(m.part(e[1-k],o,i) for o in ns)
    t=sum(block.values()); rhs(h,(y-t)-(y-t).mean()); b=h.fit(sorted(h.gram))
    return B.all_parts(h,b,block,kind),b,block
def base(kind,x,b):
    model=spec.LINE[kind][0]
    h=History(b,x.epa_.values,x.season.values,kind)
    m=History(b,S.outcome(x,model),x.season.values+.5*S.half(x.game_id),model)
    return h,m
