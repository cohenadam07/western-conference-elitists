"""B, second calculation: the least-squares solver (forecast.ridge) with own arithmetic for the luck and the home edge, December, every season; and one team by hand."""
import sys,pickle; sys.dont_write_bytecode=True; sys.path.insert(0,'/home/user/western-conference-elitists/pipeline/college'); import forecast as F,numpy as np,pandas as pd
W='/tmp/w/shooting/b/'; e={}
for y in range(2015,2026):
    s=f'{y}-{str(y+1)[2:]}'; b=pickle.load(open(W+s+'.pkl','rb')); gm=b['gm']; x=b['box'].set_index(['gid','team']); d=f'{y}-12-24'; prior={t:(v.net/2,-v.net/2,68.) for t,v in b['rat']['dec','parts'].assign(net=0.).iterrows()}
    # start: last season's finish, three quarters of it, not the site's preseason forecast (another way in)
    t0={str(t['id']):.75*float(t['net']) for t in F.rd('cbb','teams',F.before(s))['teams']}; prior={t:(t0.get(t,-8.)/2,-t0.get(t,-8.)/2,68.) for t in prior}
    for a3,af in ((0,0),(.45,.40),(1,1)):
        c=gm[gm.date<d].copy()
        for side,p in (('home','hp'),('away','ap')):
            q=[x.loc[(g,t)] if (g,t) in x.index else None for g,t in zip(c.gid,c[side])]; c[p]=[v-(0 if r is None else a3*3*(r.fg3m-.342*r.fg3a)+af*(r.ftm-.715*r.fta)) for v,r in zip(c[p],q)]
        r,_,_=F.ridge(c,d,prior); n=r.net; g=gm[gm.date>=d]; h,a=g.home.map(n).fillna(-8),g.away.map(n).fillna(-8); m=(h-a)*.68+np.where(g.neutral,0,3.); e[s,a3]=(((m-(g.hp-g.ap))**2).sum(),len(g))
S=sorted({k[0] for k in e}); rng=np.random.default_rng(0); f=lambda v,ss:np.sqrt(sum(e[s,v][0] for s in ss)/sum(e[s,v][1] for s in ss))
for v in (0,.45,1):
    q=[f(0,b)-f(v,b) for b in (rng.choice(S,len(S)) for _ in range(2000))]; print(f'taken out {v}: miss {f(v,S):.3f}, better than raw by {f(0,S)-f(v,S):+.3f} [{np.percentile(q,2.5):+.3f},{np.percentile(q,97.5):+.3f}] {sum(f(v,[s])<f(0,[s]) for s in S)}/{len(S)}; 2023-26 only {f(0,S[-3:])-f(v,S[-3:]):+.3f}')
b=pickle.load(open(W+'2026-27.pkl','rb')); gm,x=b['gm'],b['box']; g=gm[(gm.home=='135')|(gm.away=='135')]; o=x[x.gid.isin(g.gid)]; u,v=o[o.team=='135'],o[o.team!='135']; P=g.poss.sum(); print('Minnesota: %d games, %.0f poss; own 3s %d/%d, opponents %d/%d; against the D1 rate of 33.3%%: own %+.1f, opponents %+.1f per 100'%(len(g),P,u.fg3m.sum(),u.fg3a.sum(),v.fg3m.sum(),v.fg3a.sum(),300*(u.fg3m.sum()-.333*u.fg3a.sum())/P,300*(v.fg3m.sum()-.333*v.fg3a.sum())/P))
