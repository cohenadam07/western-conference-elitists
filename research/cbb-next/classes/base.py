"""Shared: December rating without recruiting, re-made the same way for every season from box lines (past December ratings were never saved)."""
import sys,os,json; HERE=os.path.dirname(os.path.abspath(__file__))+'/'; sys.path.insert(0,'/tmp/w/lib'); sys.path.insert(0,HERE+'../future')
import numpy as np,pandas as pd,warnings; warnings.filterwarnings('ignore')
import model as FM                       # research/cbb-next/future/model.py: standardised box features
from sklearn.linear_model import Ridge
from scipy.stats import spearmanr
OUT='/tmp/w/classes/'
FE=['z_'+k for k in FM.BOX]+['z_str_','z_opp','z_share','z_start','z_lmin','z_ht','z_bmi','z_htpos','guard','big','c1','c2','c3','n1','n2']   # no recruiting rank anywhere
def feats(cut):
    FM.D=OUT if cut=='rest' else '/tmp/w/future/'
    if cut=='rest' and not os.path.exists(OUT+'outcomes.parquet'): os.symlink('/tmp/w/future/outcomes.parquet',OUT+'outcomes.parquet')
    a=FM.load(cut); FM.D='/tmp/w/future/'
    for c in (1,2,3): a[f'c{c}']=(a.cg==c)*1.
    a['n1']=a.z_pts_*a.z_lmin; a['n2']=a.z_ts*a.z_lmin
    return a[['player_id','y','team_id','mins','share','start','ppg','mpg','gp']+FE].rename(columns={'player_id':'id'})
class R:
    def __init__(s,fe,al=100): s.fe=fe; s.al=al
    def fit(s,d,t,w=None):
        X=d[s.fe].values.astype(float); s.mu=X.mean(0); s.sd=X.std(0)+1e-6; s.m=Ridge(s.al).fit((X-s.mu)/s.sd,d[t],sample_weight=w); return s
    def p(s,d): return s.m.predict((d[s.fe].values.astype(float)-s.mu)/s.sd)
YT=list(range(2017,2027))
def build():
    M=pd.read_pickle(OUT+'M.pkl'); k=M[['id','y','rate','prtg','value','poss']]
    F=feats('full').merge(k,on=['id','y']); D=feats('dec').merge(k,on=['id','y']); Q=feats('rest').merge(k,on=['id','y']); F=F[F.rate.notna()];D=D[D.rate.notna()];Q=Q[Q.rate.notna()]
    o=[]
    for y in sorted(D.y.unique()):
        tr=[x[(x.y<y) if y>=2015 else (x.y!=y)] for x in (D,F)]
        d=D[D.y==y].copy(); d['now']=R(FE).fit(tr[0],'rate',np.minimum(tr[0].mins*3,900)).p(d)          # what his line so far says he will rate at the end
        q=Q[Q.y==y].copy(); q['rest']=R(FE).fit(tr[1],'rate',np.minimum(tr[1].mins,900)).p(q) if len(q) else []
        q=q.rename(columns={'mins':'rmins','share':'rshare','gp':'rgp'}); o.append(d[['id','y','mins','share','start','gp','ppg','now']].rename(columns={'mins':'dmins','share':'dshare','start':'dstart','gp':'dgp','ppg':'dppg'}).merge(q[['id','y','rest','rmins','rshare','rgp']],on=['id','y'],how='outer'))
    N=pd.concat(o); N=M.merge(N,on=['id','y'],how='left'); n=M[['id','y','rate','prtg','mins','sh','value','team']].copy(); n['y']-=1; n.columns=['id','y','rate1','prtg1','mins1','sh1','value1','team1']; N=N.merge(n,on=['id','y'],how='left')
    N.to_pickle(OUT+'N.pkl'); return N
if __name__=='__main__':
    N=build(); a=N[(N.y>=2017)&(N.y<2026)&(N.dmins>=150)&(N.rmins>=200)]; print(len(a),'now vs rest',a.now.corr(a.rest),'now vs final',a.now.corr(a.rate)); c=N[(N.y==2026)&(N.dmins>=150)]; print('2026 remade vs site rate',c.now.corr(c.rate),spearmanr(c.now,c.rate)[0])
