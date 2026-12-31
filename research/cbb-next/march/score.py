"""How good the odds were: Brier scores against simple baselines fitted on earlier seasons, calibration, intervals by whole seasons."""
import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from sim import *; import json, warnings; warnings.filterwarnings('ignore')
from sklearn.linear_model import LogisticRegression
from backtest import TEST, truth, setup
OUT='/tmp/w/march/bt/'
def ap(T,w=8):
    p=f'/tmp/w/march/ap{int(T[:4])+1}_{w}.json'
    if not os.path.exists(p): return {}
    r=json.load(open(p)); import re
    return {re.search(r'/teams/(\d+)',x['team']['$ref']).group(1):x['current'] for x in r['ranks'] if x['current']} | {re.search(r'/teams/(\d+)',x['team']['$ref']).group(1):25+i+1 for i,x in enumerate(r.get('others') or [])}
def base(T):
    """what a simple forecaster has on December 29: rating rank, AP rank, record"""
    Z=pd.read_pickle(f'/tmp/w/march/snap/{T}.pkl'); r=Z['snaps'][f'{T[:4]}-12-29']['r'].net; o=pd.DataFrame(dict(net=r)); o['lrk']=np.log(r.rank(ascending=False)); a=ap(T); o['ap']=[1/ (a.get(t,60)+2) for t in o.index]; o['lap']=[np.log(a.get(t,60)) for t in o.index]; o['ranked']=[float(a.get(t,99)<=25) for t in o.index]
    c=conf(T); o['conf']=[c.get(t) for t in o.index]; o['gap']=o.net-o.groupby('conf').net.transform('max'); o['crk']=np.log(o.groupby('conf').net.rank(ascending=False)); cm=o.groupby('conf').net.transform('mean'); o['cm']=cm
    o['net2']=o.net**2/20; e=np.exp(o.net/6); o['share']=np.log(e/e.groupby(o.conf).transform('sum')); o['all']=np.log(e/e.sum())
    y=truth(T).reindex(o.index).fillna(0); g=games(T); d=g[(g.date<f'{T[:4]}-12-29')]; w=pd.concat([d.home[d.m>0],d.away[d.m<0]]).value_counts(); n=pd.concat([d.home,d.away]).value_counts(); o['wp']=(w.reindex(o.index).fillna(0)/n.reindex(o.index)).fillna(.5); o['wab0']=season(T,d).set_index('team').wab.reindex(o.index).fillna(0); o=o.join(y); o['season']=T; return o[o.index.isin(n.index)]
if __name__=='__main__':
    ALL=[s for s in cbb.SEASONS if '2015-16'<=s<='2025-26' and s!='2019-20']; B={s:base(s) for s in ALL}; B=pd.concat(B.values()).reset_index(names='team')
    F=pd.concat([pd.read_pickle(f'{OUT}{T}_12-29.pkl').reset_index(names='team') for T in TEST],ignore_index=True)
    print(len(F),'team seasons'); rng=np.random.default_rng(0)
    MODELS={'rating rank':['lrk'],'rating rank + league':['lrk','cm','crk','gap'],'AP poll':['lap','ranked'],'AP + record + league':['lap','ranked','wp','cm'],
        'rating, results so far, league':['net','net2','wab0','cm','share','lrk'],'one line: share of the league':['share'],'one line: share of the country':['all']}      # the strong ones (Dec 29 audit)
    for y in ['inn','S16','F4','title','ctitle']:
        d=F[['season','team',y,'y_'+y]].rename(columns={y:'sim','y_'+y:'y'}).fillna({'y':0}); d=d.merge(B[['season','team']+sorted({c for m in MODELS.values() for c in m})],on=['season','team'],how='left')
        for n,c in MODELS.items():
            d[n]=np.nan
            for T in TEST:
                tr=B[B.season<T]; mu,sg=tr[c].mean(),tr[c].std(); L=LogisticRegression(alpha=.1,max_iter=1000).fit((tr[c]-mu)/sg,tr[y]); q=d.season==T; d.loc[q,n]=L.predict_proba((d.loc[q,c].fillna(tr[c].mean())-mu)/sg)[:,1]
        d['blend']=(d.sim+d['rating rank + league'])/2; bs=lambda c:((d[c]-d.y)**2); ll=lambda c: -(d.y*np.log(d[c].clip(1e-4,1-1e-4))+(1-d.y)*np.log(1-d[c].clip(1e-4,1-1e-4)))
        k=len(TEST); print(f'\n{y}: events {int(d.y.sum())}, sim says {d.sim.sum():.1f}')
        for c in ['sim',*MODELS]:
            z=(bs(c)-bs('sim')).groupby(d.season).sum(); zl=(ll(c)-ll('sim')).groupby(d.season).sum(); i=rng.integers(0,k,(5000,k)); b=z.values[i].sum(1); bl=zl.values[i].sum(1); t=bs('sim').sum(); tl=ll('sim').sum()
            print(f'  {c:22s} Brier/season {bs(c).sum()/k:6.3f} ({100*z.sum()/t:+.1f}% [{100*np.quantile(b,.025)/t:+.1f},{100*np.quantile(b,.975)/t:+.1f}])  log loss {ll(c).sum()/k:6.2f} ({100*zl.sum()/tl:+.1f}% [{100*np.quantile(bl,.025)/tl:+.1f},{100*np.quantile(bl,.975)/tl:+.1f}]) better in {int((zl>0).sum())}/{k}')
        cut=[0,.01,.05,.15,.3,.5,.7,.85,.95,1.001] if y in('inn','ctitle') else [0,.01,.03,.08,.15,.3,1.001]; b=pd.cut(d.sim,cut,right=False); g=d.groupby(b,observed=True).agg(n=('y','size'),said=('sim','mean'),was=('y','mean')); print('   ', '; '.join(f'{i.left:.0%}-{min(i.right,1):.0%}: n {r.n:.0f} said {r.said:.1%} was {r.was:.1%}' for i,r in g.iterrows()))
        if y=='inn': print('   correct picks of the field (top N by odds):', {c:int(sum(q.sort_values(c,ascending=False).head(int(q.y.sum())).y.sum() for _,q in d.groupby('season'))) for c in ['sim',*MODELS]},'of',int(d.y.sum()))
        d.to_pickle(f'{OUT}score_{y}.pkl')
    e=F.w-F.fin_w; print('\nwins (regular season): typical miss %.2f, bias %+.2f, corr %.3f'%(np.sqrt((e**2).mean()),e.mean(),np.corrcoef(F.w,F.fin_w)[0,1]))
