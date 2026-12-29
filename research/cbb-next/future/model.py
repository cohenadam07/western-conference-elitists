"""Shared model code: chance of reaching an NBA milestone in each year after a college season (a yearly-hazard model, so players
whose future is not known yet still count for the years that ARE known)."""
import numpy as np, pandas as pd, warnings; warnings.filterwarnings('ignore')
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import HistGradientBoostingClassifier
D='/tmp/w/future/'; H=8; LASTNBA=2025          # last finished NBA season (2025-26)
SEAS=[2009,2010,2013,2014,2015,2016,2017,2018,2019,2020,2021,2022,2023,2024,2025,2026]
BOX=['usg','pts_','ts','fg2','fg3','ft','r3','ftr','ast_','tov','stl_','blk_','reb_','pf_']
BODY=['ht','wt']; LEVEL=['str_','opp']; ROLE=['share','start']
def load(cut='full'):
    a=pd.read_parquet(D+f'feat_{cut}.parquet'); o=pd.read_parquet(D+'outcomes.parquet')
    a=a[a.mins>=(50 if cut=='full' else 20)].merge(o,on='player_id',how='left')
    a=a[~((a.t1<=a.y))].copy()                            # already in the NBA before that college season: a wrong or odd link
    a['prtg1']=a.prtg1.fillna(np.nan); a['wt']=a.wt.fillna(a.ht*3.7-90); a['ht']=a.ht.fillna(a.groupby('pos').ht.transform('mean')).fillna(77)
    a['wt']=a.wt.fillna(a.ht*3.7-90); a['bmi']=a.wt-(a.ht*6.2-280)
    a['has1']=(a.min1.fillna(0)>=100).astype(int); a['p1']=np.where(a.has1==1,a.prtg1,0.0); a['m1']=np.where(a.has1==1,a.min1,0)/1000
    a['ppg_']=a.ppg; a['lmin']=np.log(a.mins)
    a['rec0']=a.rec.fillna(-np.log(700.0)); a['five']=(a.rr<=30).astype(int)
    big=a.pos.isin(['Center','Forward']).astype(int); a['big']=big; a['guard']=(a.pos=='Guard').astype(int)
    Z=BOX+['ppg_','prtg','prtg_o','prtg_d','str_','opp','share','start','lmin']
    q=a[a.share>=.25]; mu=q.groupby('y')[Z].mean(); sd=q.groupby('y')[Z].std()
    for k in Z: a['z_'+k]=((a[k]-a.y.map(mu[k]))/a.y.map(sd[k])).clip(-4,6).fillna(0)
    a['z_ht']=(a.ht-77)/3.3; a['z_bmi']=a.bmi/18; a['z_rec']=(a.rec0+5)/1.5
    a['z_htpos']=(a.z_ht-a.groupby('pos').z_ht.transform('mean')).fillna(0)
    a['cg']=a.ci.clip(1,4).astype(int)
    m=a.groupby('cg').age.transform('median'); a['age_c']=a.age-np.array([0,19.0,20.05,21.05,22.3])[a.cg]
    return a.reset_index(drop=True)
def expand(a,t,upto):
    """person-year rows: one a year after the season until the milestone comes or the known years run out"""
    n=np.minimum(H,upto-a.y.values).clip(0); ev=(a[t]-a.y).values
    n=np.where(~np.isnan(ev)&(ev<=n),ev,n).astype(int)
    i=np.repeat(np.arange(len(a)),n); h=np.concatenate([np.arange(1,k+1) for k in n]) if n.sum() else np.array([],int)
    return i,h,(h==ev[i]).astype(int)
def design(a,feats,i,h):
    X=[]; cg=a.cg.values[i]; hh=np.minimum(h,6)
    for c in range(1,5):
        for k in range(1,7): X.append(((cg==c)&(hh==k)).astype(np.float32))
    X.append((a.y.values[i]+h>=2017).astype(np.float32))   # two-way contracts began in 2017-18: 60, now 90, more jobs a season
    F=[a[f].values.astype(np.float32) for f in feats if not f.startswith('+')]
    late=((cg+h)>=5).astype(np.float32)                    # college is over for sure or nearly: the milestone needs less waiting
    for f in F: X+= [f[i], f[i]*(h>=3)]
    return np.column_stack(X)
def hinge(a,k,ks):
    out=[]
    for c in ks: a[f'{k}_h{c}']=(a[k]-c).clip(lower=0); out.append(f'{k}_h{c}')
    return out
class Hz:
    def __init__(s,feats,C=.05,kind='logit',**kw): s.f=feats; s.C=C; s.kind=kind; s.kw=kw
    def _X(s,a,i,h):
        if s.kind=='logit': return design(a,s.f,i,h)
        return np.column_stack([a[f].values[i] for f in s.f]+[a.cg.values[i],h]).astype(np.float32)
    def fit(s,a,t,upto,w=None):
        i,h,y=expand(a,t,upto); X=s._X(a,i,h); w=None if w is None else np.asarray(w)[i]
        if s.kind=='logit':
            s.sd=X.std(0)+1e-6; s.sd[:25]=.3; s.m=LogisticRegression(C=s.C,max_iter=60,solver='newton-cholesky').fit(X/s.sd,y,sample_weight=w)
        else: s.m=HistGradientBoostingClassifier(**{**dict(max_iter=250,learning_rate=.04,max_leaf_nodes=8,min_samples_leaf=150,l2_regularization=20),**s.kw}).fit(X,y,sample_weight=w)
        return s
    def cum(s,a,n):
        """chance of the milestone within n years (n may differ by player)"""
        n=np.broadcast_to(np.asarray(n),(len(a),)).astype(int); i=np.repeat(np.arange(len(a)),n); h=np.concatenate([np.arange(1,k+1) for k in n])
        X=s._X(a,i,h); X=X/s.sd if s.kind=='logit' else X
        p=s.m.predict_proba(X)[:,1]; return 1-np.exp(np.bincount(i,np.log1p(-p.clip(0,.999)),len(a)))
def ready(a):
    """model columns; returns the full feature list"""
    hs=hinge(a,'z_prtg',[0,1.5,3])+hinge(a,'z_rec',[0,1.5,2.5])+hinge(a,'z_str_',[0,1.5])+hinge(a,'z_ppg_',[0,1.5])
    a['age0']=a.age_c.fillna(0).clip(-1.5,2.5)
    # ages are on file for every NBA player but only 25 to 60% of the others in 2014-2021, so an age on file is itself a giveaway.
    # Age is learned only from players with an age, each non-NBA one standing for the others like him whose age is missing.
    nb=a.t1.notna(); cell=[a.y,a.cg,pd.cut(a.mins,[0,300,800,9999]).cat.codes,a.rr.notna()]
    cov=a.age.notna().astype(float).where(~nb).groupby(cell).transform('mean')
    a['w_age']=np.where(a.age.isna(),0,np.where(nb,1,1/cov.clip(lower=.05)))
    return ['z_'+k for k in BOX]+['z_prtg','z_str_','z_opp','z_share','z_start','z_lmin','z_ht','z_bmi','z_htpos','guard','big','z_rec','rec_known']+[h for h in hs if 'ppg' not in h]
def scores(o,p,w=None,y=None):
    from sklearn.metrics import roc_auc_score,average_precision_score,log_loss
    w=np.ones(len(o)) if w is None else np.asarray(w); o=np.asarray(o); p=np.asarray(p).clip(1e-6,1-1e-6); y=np.zeros(len(o)) if y is None else np.asarray(y)
    f=lambda s:np.mean([s(o[y==k],p[y==k],sample_weight=w[y==k]) for k in np.unique(y)])
    return f"auc {f(roc_auc_score):.4f} ap {f(average_precision_score):.3f} ll {log_loss(o,p,sample_weight=w):.5f} exp {(p*w).sum():.0f} act {(o*w).sum():.0f}"

def dec():
    """December cut: this season through Dec 23 mixed with last season's full line (a last-season minute counts half). No final ratings of the season in progress."""
    a=load('dec'); f=load('full'); ready(f); a=a.drop(columns=['prtg','prtg_o','prtg_d','z_prtg','z_prtg_o','z_prtg_d','value','smin','qual'])
    B=['z_'+k for k in BOX]+['z_str_','z_opp','z_share','z_ppg_']
    L=f[['player_id','y','mins']+B].copy(); L['y']+=1; a=a.merge(L,on=['player_id','y'],how='left',suffixes=('','_L'))
    w=a.mins/(a.mins+.5*a.mins_L.fillna(0)); a['w_now']=w
    for k in B:
        a[k+'_now']=a[k]
        if k in ('z_str_','z_opp','z_share'): continue
        a[k]=np.where(a.mins_L.notna(),w*a[k]+(1-w)*a[k+'_L'].fillna(0),a[k])
    a['z_share_L']=a.z_share_L.fillna(0); a['z_prtg']=0.0
    full=[k for k in ready(a) if 'prtg' not in k]+['has1','p1','m1','z_share_L']
    return a,full
