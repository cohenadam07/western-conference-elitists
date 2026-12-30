"""Every number the page prints about how good its odds are, from the shipped simulator's own past runs, saved as quotes.json with a fingerprint
of the simulator they came from. test_next.py stops when next_march.py's simulator is no longer that one, and next.mjs stops when the page says
something else. After a change to the simulator: stakes/redo/runs2.py for each season, stakes/redo/redo.py new score, need, stakes and race, then
    NEW=<folder of the runs> python3 quotes.py"""
import sys,os,json,pickle; sys.dont_write_bytecode=True; H=os.path.dirname(os.path.abspath(__file__)); R=os.path.join(H,'..','..','..'); sys.path[:0]=[H,os.path.join(R,'pipeline','college'),'/tmp/w/lib']
import numpy as np, pandas as pd, next_march as M
NEW=os.environ['NEW']; TEST=['2017-18','2018-19','2020-21','2021-22','2022-23','2023-24','2024-25','2025-26']; rng=np.random.default_rng(0)
F=pd.concat([pd.read_pickle(f'{NEW}{T}_12-29.pkl').assign(season=T).reset_index(names='team') for T in TEST],ignore_index=True); F['y']=F.y_inn.fillna(0)
pct=lambda v: round(100*float(v),1)
def said(x,p,y,cuts): return [[pct(q[p].mean()),pct(q[y].mean()),len(q)] for _,q in x.groupby(pd.cut(x[p],cuts,right=False),observed=True)]
def ci(num,den): i=rng.integers(0,len(num),(5000,len(num))); r=num[i].sum(1)/den[i].sum(1); return [round(float(v),3) for v in np.quantile(r,[.025,.975])]
def worse(what,base):
    """How much worse than the odds a baseline did: Brier, percent, with an interval by whole seasons, and the seasons ours won."""
    d=pd.read_pickle(f'{NEW}score_{what}.pkl'); a=((d[base]-d.y)**2).groupby(d.season).sum().values; b=((d.sim-d.y)**2).groupby(d.season).sum().values; return [round(100*(a.sum()/b.sum()-1),1),[round(100*(v-1),1) for v in ci(a,b)],int((a>b).sum())]
O=dict(model=M.fingerprint(),seasons=TEST,field=said(F,'inn','y',[0,.01,.05,.15,.3,.5,.7,.85,.95,1.01]),field_right=[int(sum(q.nlargest(int(q.y.sum()),'inn').y.sum() for _,q in F.groupby('season'))),int(F.y.sum())])
O['worse']={k:worse(*v) for k,v in dict(field=('inn','rating, results so far, league'),league=('ctitle','one line: share of the league'),s16=('S16','one line: share of the country'),f4=('F4','one line: share of the country'),title=('title','one line: share of the country'),field_rating=('inn','rating rank'),field_ap=('inn','AP poll')).items()}
r=pd.read_pickle(NEW+'race.pkl'); f=r.loc[r.groupby(['season','conf']).cfirst.idxmax()]; g=r.loc[r.groupby(['season','conf']).r.idxmax()]
O['race']=dict(races=r.groupby(['season','conf']).ngroups,said=said(r,'cfirst','alone',[-1,.02,.1,.25,.5,.75,1.01]),ours=int(f.top.sum()),best_rating=int(g.top.sum()),wins_miss=round(float((r.cw-r.lw).abs().mean()),2))
n=pd.read_pickle(NEW+'need.pkl'); O['wins']={k:[int(n[n.w==n[c]].y.sum()),int((n.w==n[c]).sum()),pct(n[n.w==n[c]].p.mean())] for k,c in (('coin','n50'),('safe','n90'))}
P=n.p; b=((n.b_league-n.y)**2).groupby(n.season).sum().values; a=((P-n.y)**2).groupby(n.season).sum().values; O['wins']['worse_league']=[round(100*(b.sum()/a.sum()-1)),[round(100*(v-1)) for v in ci(b,a)]]
F['rk']=F.groupby('season').pts.rank(ascending=False,method='first'); s=F[F.inn>=.5].copy(); s['line']=(s.groupby('season').seed.rank(method='first')-1)//4+1; s=s[s.y==1]     # handed out in order, four to a line, as the page does
sd=lambda v: dict(miss=round(float((v-s.y_seed).abs().mean()),2),within2=pct(((v-s.y_seed).abs()<=2).mean()),lean=round(float((v-s.y_seed).mean()),2))
O['seeds']=dict(teams=len(s),page=sd(s.line),average=sd(s.seed),rating_rank=sd(np.minimum(np.ceil(s.rk/4),12)))
L=pd.read_pickle(NEW+'past_long.pkl').dropna(subset=['win','loss']); O['stakes']=dict(games=len(L))
for k,(now,d,y) in dict(field=('now','d','y'),league=('now1','d1','y1')).items():
    q=L[L[now]>.02]; x=(q.won-q.p)*q[d]; z=pd.DataFrame(dict(a=x*(q[y]-q[now]),b=x*x)).groupby(q.season).sum(); O['stakes'][k]=[round(float(z.a.sum()/z.b.sum()),2),[round(v,2) for v in ci(z.a.values,z.b.values)]]
q=L[(L.now>=.2)&(L.now<=.8)&(np.minimum(L.p,1-L.p)>=.01)]; O['stakes']['bubble_swing']=pct(q.groupby(['season','team']).d.mean().mean())
top=F.loc[F.groupby('season').title.idxmax()]; O['top_team']=dict(said=pct(top.title.mean()),won=int(top.y_title.sum()),of=len(top)); open(os.path.join(H,'quotes.json'),'w').write(json.dumps(O,indent=1)+'\n'); print(json.dumps(O))
