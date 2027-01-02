"""Each season's ratings as they stood on a set of mornings (forecast.py's own, earlier games only), and its day by day replay. Saved in /tmp/w/march/snap."""
import sys, os, time, pickle
sys.dont_write_bytecode=True
sys.path.insert(0,'/home/user/western-conference-elitists/pipeline/college')
import pandas as pd, forecast as F
W='/tmp/w/march/snap/'; os.makedirs(W,exist_ok=True)
def days(T,gm):
    y=int(T[:4]); d=[x.date().isoformat() for x in pd.date_range(f'{y}-12-01',f'{y+1}-03-10',freq='7D')]+[f'{y}-12-29']
    pre=sys.modules['cbbt'].table('games',[T]); pre=pre[(pre.postseason==0)].date.max()+pd.Timedelta(days=1)
    return sorted(set(d+[pre.date().isoformat()])),pre.date().isoformat()
sys.path.insert(0,'/tmp/w/lib'); import cbb as cbbt; sys.modules['cbbt']=cbbt
for T in (sys.argv[1:] or [s for s in cbbt.SEASONS if s>='2015-16'][::-1]):
    p=W+T+'.pkl'
    if os.path.exists(p): continue
    t=time.time(); S=F.Season(T); ds,sel=days(T,S.gm); last=S.gm.date.max(); out={}
    if T=='2026-27': ds=[d for d in ds if d<='2026-12-29']; sel=None
    for d in ds:
        r,lg,lt=S.morning(d); r2,_,_=S.morning(d,F.ridge); o=S.parts.on(d); ix=[S.parts.teams.get(x,-1) for x in r.index]
        P=pd.DataFrame([list(o[0][i])+list(o[1][i]) if i>=0 else [0]*22 for i in ix],index=r.index,columns=F.PART_COLS)
        out[d]=dict(r=r,net2=r2.net,lg=lg,lt=lt,parts=P,prior={k:v[0]-v[1] for k,v in S.prior(d).items()})
    rep=F.replay(T,season=S); pickle.dump(dict(season=T,sel=sel,snaps=out,clean=S.clean,gm=S.gm,replay=rep),open(p,'wb')); print(T,sel,len(rep),round(time.time()-t),'s',flush=True)
