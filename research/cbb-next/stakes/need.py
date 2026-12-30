"""Idea 1, the test: when a team finished on a win total, how often did the chance we gave that total on Dec 29 come true?
Said: share of a team's runs that ended on that total and made the field, made monotone (more wins never lowers it).
Against: the same question answered from earlier seasons' records (by league, and a fitted line on league strength and record)."""
from simx import *; import pickle, backtest as BT; from sklearn.isotonic import IsotonicRegression; from sklearn.linear_model import LogisticRegression
from scipy.special import expit
games,teams,conf,conf_tourneys=S['games'],S['teams'],S['conf'],S['conf_tourneys']; SHOW=100       # a total is shown only if this many runs ended there
def table(w,inn,lo=0,hi=40):
    """wins by run, in or not by run -> (runs, raw share, monotone share) for every total 0..39"""
    n=np.bincount(w,minlength=40).astype(float); y=np.bincount(w,weights=inn,minlength=40); raw=np.divide(y,n,out=np.full(40,np.nan),where=n>0); k=n>0
    m=IsotonicRegression(y_min=0,y_max=1,out_of_bounds='clip').fit(np.arange(40)[k],raw[k],sample_weight=n[k]).predict(np.arange(40)); return n,raw,m
def two(w,cw,inn):
    """chance by total and league wins together: a line in log odds fitted to a team's own runs"""
    k=pd.DataFrame(dict(w=w,cw=cw,y=inn)).groupby(['w','cw']).y.agg(['size','sum']).reset_index(); X=np.r_[k[['w','cw']].values,k[['w','cw']].values].astype(float); y=np.r_[np.ones(len(k)),np.zeros(len(k))]; q=np.r_[k['sum'],k['size']-k['sum']]
    if q[:len(k)].sum()<30 or q[len(k):].sum()<30: return lambda a,b: float(inn.mean())
    mu,sd=X.mean(0),X.std(0)+1e-9; L=LogisticRegression(C=100,max_iter=500).fit((X-mu)/sd,y,sample_weight=q); return lambda a,b: float(L.predict_proba((np.array([[a,b]],float)-mu)/sd)[0,1])
def regular(T):
    """every team's regular season as it ended: D1 wins and losses, league wins and losses"""
    g=games(T); ct=conf_tourneys(T); skip=set().union(*[set(v['games'].gid) for v in ct.values()]) if ct else set(); g=g[(g.postseason==0)&~g.gid.isin(skip)]; c=(g.hc==g.ac)&(g.conf_game==1); hw=g.m>0
    W=pd.concat([g.home[hw],g.away[~hw]]).value_counts(); L=pd.concat([g.away[hw],g.home[~hw]]).value_counts(); g=g[c]; hw=g.m>0; CW=pd.concat([g.home[hw],g.away[~hw]]).value_counts(); CL=pd.concat([g.away[hw],g.home[~hw]]).value_counts()
    return pd.DataFrame(dict(w=W,l=L,cw=CW,cl=CL)).fillna(0)
def past():
    """for the baselines: every season's regular season records, each league's strength that year, in or not"""
    out=[]
    for T in S['YRS']:
        r=regular(T); r['conf']=pd.Series(conf(T)); f=S['allseasons'](); f=f[f.season==T].set_index('team'); r['inn']=f.inn.reindex(r.index).fillna(0); r['R']=f.R.reindex(r.index); r['cR']=r.groupby('conf').R.transform('mean'); r['season']=T; out.append(r.reset_index(names='team'))
    return pd.concat(out,ignore_index=True).dropna(subset=['R','conf'])
def feats(d): cp=(d.cw+1)/(d.cw+d.cl+2); p=d.w/(d.w+d.l); return np.c_[d.w,d.l,cp,d.cR,p*d.cR,cp*d.cR,d.cR**2]
def base(H,T):
    """from seasons before T: (a) same league, same total within one, share in; (b) a line on wins, losses, league record and league strength"""
    b,q=H[H.season<T],H[H.season==T].copy(); a=[]
    for r in q.itertuples():
        x=b[(b.conf==r.conf)&((b.w-r.w).abs()<=1)]; a.append((x.inn.sum()+.17)/(len(x)+1))
    q['b_league']=a; X=feats(b); mu,sd=X.mean(0),X.std(0); L=LogisticRegression(C=1,max_iter=3000).fit((X-mu)/sd,b.inn); q['b_line']=L.predict_proba((feats(q)-mu)/sd)[:,1]; return q.set_index('team')
def collect():
    H=past(); rows=[]
    for T in BT.TEST:
        r=Runs(); r.__dict__=pickle.load(open(f'{W}bt_{T}.pkl','rb')); q=base(H,T); inn=bits(r.inn)[:,:r.N]; y=BT.truth(T).inn
        for i,t in enumerate(r.ids):
            if t not in q.index: continue
            n,raw,m=table(r.w[i],inn[i]); a=q.loc[t]; w=int(a.w); ok=n>=SHOW; f=lambda c: next((int(k) for k in range(40) if m[k]>=c and n[k]>=SHOW),None)
            rows.append(dict(season=T,team=t,conf=a.conf,w=w,l=int(a.l),cw=int(a.cw),cl=int(a.cl),y=int(y.get(t,0)),now=inn[i].mean(),p=m[w],runs=n[w],raw=raw[w],p2=two(r.w[i],r.cw[i],inn[i])(w,int(a.cw)),n50=f(.5),n90=f(.9),low=int(np.flatnonzero(ok)[0]),high=int(np.flatnonzero(ok)[-1]),b_league=a.b_league,b_line=a.b_line,name=teams(T).name.get(t)))
        print(T,len(r.ids),flush=True)
    d=pd.DataFrame(rows); d.to_pickle(W+'need.pkl'); return d
def boot(d,f,n=4000,seed=0):
    s=d.season.unique(); g={k:x for k,x in d.groupby('season')}; rng=np.random.default_rng(seed); parts=np.array([f(g[k]) for k in s],float); i=rng.integers(0,len(s),(n,len(s))); return parts,i
def rate(d,name):
    """share in, with an interval by whole seasons"""
    p,i=boot(d,lambda x:(x.y.sum(),len(x))); v=p[i,0].sum(1)/np.maximum(p[i,1].sum(1),1); return f'{name}: {int(d.y.sum())} of {len(d)} = {d.y.mean():.0%} [{np.quantile(v,.025):.0%}, {np.quantile(v,.975):.0%}]'
if __name__=='__main__':
    d=collect(); cols=dict(p='win total (monotone)',raw='win total (raw share)',p2='total and league wins',now='Dec 29 odds, record ignored',b_league='same league and total, earlier seasons',b_line='line on record and league strength')
    d['raw']=d.raw.fillna(d.p); live=d[(d.now>.02)|(d.p>.02)|(d.b_line>.02)|(d.y==1)]; print(len(d),'team seasons,',len(live),'with any chance; actual total had under 100 runs:',int((d.runs<SHOW).sum()))
    for nm,x in (('all',d),('live',live),('leagues with an at-large hope (line baseline, 3+ teams over 20% on Dec 29)',d[d.groupby(['season','conf']).now.transform(lambda v:(v>.2).sum())>=3])):
        P=lambda c:((x[c]-x.y)**2).mean(); print(nm,len(x),{v:round(P(k),4) for k,v in cols.items()})
        for c in ('b_league','b_line','p2','now'):
            q,i=boot(x,lambda z:(((z[c]-z.y)**2).sum(),((z.p-z.y)**2).sum())); r=q[i,0].sum(1)/q[i,1].sum(1)-1; print(f'   {cols[c]}: {q[:,0].sum()/q[:,1].sum()-1:+.1%} worse than ours [{np.quantile(r,.025):+.1%}, {np.quantile(r,.975):+.1%}], ours better in {(q[:,0]>q[:,1]).sum()} of {len(q)}')
    print('calibration (chance given to the total they finished on):')
    for a,b in ((0,.02),(.02,.1),(.1,.3),(.3,.5),(.5,.7),(.7,.9),(.9,.98),(.98,1.01)):
        x=d[(d.p>=a)&(d.p<b)]; print(f'  said {x.p.mean():.0%}',rate(x,''),'| two-way said',f'{d[(d.p2>=a)&(d.p2<b)].p2.mean():.0%}',rate(d[(d.p2>=a)&(d.p2<b)],''))
    for c,k in (('n50','50%'),('n90','90%')):
        h=d[d[c].notna()]; print(k,'line given to',len(h),'teams')
        for lo,hi,nm in ((-9,-3,'3 or more short'),(-2,-2,'2 short'),(-1,-1,'1 short'),(0,0,'exactly on it'),(1,1,'1 over'),(2,2,'2 over'),(3,9,'3 or more over')): x=h[(h.w-h[c]).between(lo,hi)]; print('  ',rate(x,nm),'said',f'{x.p.mean():.0%}')
