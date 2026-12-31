"""Idea 1, step 3. Beyond the rating on Dec 29, does what a team is made of say who gets better by March? And in the NCAA tournament, beyond the rating that day?
Game level: miss = margin - (home court + slope x predicted margin from the frozen rating). Each fact enters as home team minus away team, in sds within its season.
Chance: the facts shuffled among the teams of the same season 2,000 times, same games (so repeated games of a team do not fake certainty). Holm over every test in the family.
Walk-forward: ridge on all facts from earlier seasons only, next season's games. Baseline A = the site's own forecast ratings; B = results only (no preseason)."""
import sys, glob, pickle, os; sys.dont_write_bytecode=True; os.environ.setdefault('OPENBLAS_NUM_THREADS','1'); sys.path.insert(0,'/home/user/western-conference-elitists/pipeline/college'); sys.path.insert(0,'/tmp/w/lib')
import numpy as np, pandas as pd, cbb
from home import load
K=['ht','ht_big','ht_small','exp','ret','back','new_tr','fr','bench','star1','gap']
LAB=dict(ht='height',ht_big='height, two biggest spots',ht_small='height, two smallest spots',exp='experience (class)',ret='minutes by returners',back="last year's minutes back",new_tr="new transfers' minutes",fr="freshmen's minutes",bench='bench minutes',star1="best man's share of the good",gap='best man over next four')
A=pd.read_parquet('/tmp/teams/asof.parquet'); F=A.set_index(['season','cut','team'])
G=load(); P=cbb.table('coaching_programs'); P=P[P.ncaa_seed.notna()]; P['team']=P.team.astype(str); IN=set(zip(P.season,P.team))
SN={}
for f in glob.glob('/tmp/w/march/snap/*.pkl'):
    d=pickle.load(open(f,'rb')); SN[d['season']]=dict(sel=d['sel'],snaps={k:v['r'].net/100*v['lt'] if False else (v['r'].net*v['lt']/100) for k,v in d['snaps'].items()})
def games(part,base):
    out=[]
    for s in sorted(G.season.unique()):
        if s=='2026-27' or (base=='A' and s not in SN) or (s,'dec' if part!='ncaa' else 'sel') not in F.index.droplevel(2): continue
        y=int(s[:4]); g=G[G.season==s]; cut='dec' if part!='ncaa' else 'sel'; day=f'{y}-12-29' if cut=='dec' else F.loc[(s,'sel')].date.iloc[0]
        g=g[g.date>=pd.Timestamp(day)]
        g=g[(g.postseason==0)] if part=='late' else g[np.array([(s,h) in IN and (s,a) in IN for h,a in zip(g.home,g.away)],bool)&(g.postseason.values==1)]
        f=F.loc[(s,cut)]; r=f.srs if base=='B' else SN[s]['snaps'][day if day in SN[s]['snaps'] else SN[s]['sel']]
        g=g[g.home.isin(f.index)&g.away.isin(f.index)].copy(); g['p']=g.home.map(r).values-g.away.map(r).values; g['hc']=1.-g.neutral; Z=(f[K]-f[K].mean())/f[K].std(); g=g[g.p.notna()]
        for k in K: g['h_'+k]=g.home.map(Z[k]).values; g['a_'+k]=g.away.map(Z[k]).values; g['d_'+k]=(g['h_'+k]-g['a_'+k])
        out.append(g)
    return pd.concat(out,ignore_index=True)
def uni(g,k,n=2000,seed=0):
    d=g[g['d_'+k].notna()]; B=np.c_[d.p,d.hc]; y=d.m.values; B=B[:,B.std(0)>0]; Q,_=np.linalg.qr(B); ry=y-Q@(Q.T@y); st=d.season.values
    x=d['d_'+k].values; rx=x-Q@(Q.T@x); b=rx@ry/(rx@rx); rng=np.random.default_rng(seed)
    T=pd.concat([d[['season','home','h_'+k]].set_axis(['s','t','z'],axis=1),d[['season','away','a_'+k]].set_axis(['s','t','z'],axis=1)]).drop_duplicates(['s','t']).reset_index(drop=True); ix={t:i for i,t in enumerate(zip(T.s,T.t))}; h=np.array([ix[t] for t in zip(d.season,d.home)]); a=np.array([ix[t] for t in zip(d.season,d.away)])
    z=T.z.values; grp=[np.where(T.s==s)[0] for s in T.s.unique()]; o=[]
    for _ in range(n):
        q=z.copy()
        for i in grp: q[i]=z[rng.permutation(i)]
        x=q[h]-q[a]; rx=x-Q@(Q.T@x); o.append(rx@ry/(rx@rx))
    o=np.array(o); sg=[]
    for s in np.unique(st):
        w=st==s; rx_=x=d['d_'+k].values[w]; qq,_=np.linalg.qr(B[w]); rx_=x-qq@(qq.T@x); sg.append(rx_@(y[w]-qq@(qq.T@y[w]))>0)
    return b,o.std(),(1+(abs(o)>=abs(b)).sum())/(n+1),len(d),int(sum(sg)),len(sg)
def holm(p):
    p=np.array(p); i=np.argsort(p); o=np.empty(len(p)); m=0
    for r,j in enumerate(i): m=max(m,min(1,p[j]*(len(p)-r))); o[j]=m
    return o
def walk(g,keys,lam=2000.):
    S=sorted(g.season.unique()); D=['d_'+k for k in keys]; R=[]
    for s in S[4:]:
        tr,te=g[g.season<s],g[g.season==s]; X=lambda d,c:np.c_[d.p,d.hc,d[c].fillna(0)] if c else np.c_[d.p,d.hc]
        def go(c):
            A_=X(tr,c); L=np.diag([1e-6,1e-6]+[lam*(.2 if len(g)<5000 else 1)]*len(c)); return te.m.values-X(te,c)@np.linalg.solve(A_.T@A_+L,A_.T@tr.m.values)
        R.append((s,len(te),(go([])**2).sum(),(go(D)**2).sum()))
    R=pd.DataFrame(R,columns=['s','n','a','b']); bs=[R.sample(len(R),replace=True,random_state=i) for i in range(2000)]; q=[(b.a.sum()-b.b.sum())/b.n.sum() for b in bs]
    return round(np.sqrt(R.a.sum()/R.n.sum()),3),round(np.sqrt(R.b.sum()/R.n.sum()),3),round((R.a.sum()-R.b.sum())/R.n.sum(),3),np.percentile(q,[2.5,97.5]).round(3),int((R.a>R.b).sum()),len(R)
if __name__=='__main__':
    rows=[]
    for part in ('late','ncaa'):
        for base in 'AB':
            g=games(part,base); print(part,base,len(g),'games',g.season.nunique(),'seasons')
            for k in K: b,se,p,n,pos,ns=uni(g,k); rows.append(dict(part=part,base=base,fact=k,pts_per_sd=b,se=se,p=p,n=n,pos=pos,seasons=ns))
            print('  walk-forward all facts (rmse before, after, gain, 95%, seasons better)',walk(g,K)); print('  walk-forward experience+back+star only',walk(g,['exp','back','gap']),flush=True); pd.DataFrame(rows).to_csv('/tmp/teams/roster_tests_part.csv',index=False)
    R=pd.DataFrame(rows); R['holm']=R.groupby(['part','base']).p.transform(lambda p:holm(p.values)); R.to_csv('/tmp/teams/roster_tests.csv',index=False); print(R.round(3).to_string())
