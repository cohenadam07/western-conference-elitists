"""The forecast: (1) pull last season (and the one before) to the mean by sample, (2) a line on that plus who he is, where he was, where he is going."""
import numpy as np,pandas as pd
OUT='/tmp/w/translate/'
RATE={'usg':'poss','ts':'n_ts','fg3':'n_fg3','fg3a70':'poss','fg2':'n_fg2','ft':'n_ft','pts70':'poss','ast70':'poss','tov':'n_u','reb70':'poss','orb':'poss','drb':'poss','stl':'poss','blk':'poss','pf70':'poss','prtg':'poss','gs40':'mins'}
ROLE={'mpg':'mins','ppg':'mins','rpg':'mins','apg':'mins'}
ALL={**ROLE,**RATE}
MIN1={'fg3':40,'fg2':40,'ft':30,'ts':60}
POS=['Wing','Forward','Center']; CL={'Fr':0,'So':1,'Jr':2,'Sr':3,'Gr':4}
def prep(D):
    D=D.copy()
    for p in POS: D['p_'+p]=(D.pos==p)*1.
    D['c']=D.cls.map(CL).fillna(2.); D['h']=((D.ht.fillna(D.groupby('pos').ht.transform('mean')))-77)/3.
    D['c0']=(D.c==0)*1.; D['c1']=(D.c==1)*1.
    D['C0']=D.conf_net/10; D['T0']=(D.net-D.conf_net)/10
    if 'conf_p1' in D: D['C1']=D.conf_p1/10; D['T1']=(D.net_p1-D.conf_p1)/10
    return D
MU=['p_Wing','p_Forward','p_Center','h','c0','c1','C0','T0']
def wls(X,y,w,ridge=1e-3):
    sw=w/w.mean(); A=(X*sw[:,None]).T@X; A[np.diag_indices_from(A)]+=ridge*len(y)*np.r_[0,np.ones(X.shape[1]-1)]
    return np.linalg.solve(A,(X*sw[:,None]).T@y)
def one(D,cols): return np.column_stack([np.ones(len(D))]+[D[c].values.astype(float) for c in cols])
def shrink(D,s,par):
    mu=one(D,MU)@par['mu']; n=D[ALL[s]].fillna(0).values.astype(float); y=D[s].values.astype(float); n=np.where(np.isfinite(y),n,0); y=np.nan_to_num(y)
    nb=D[ALL[s]+'_b'].fillna(0).values.astype(float)*par['w']; yb=D[s+'_b'].values.astype(float); nb=np.where(np.isfinite(yb),nb,0); yb=np.nan_to_num(yb)
    return (n*y+nb*yb+par['k']*mu)/(n+nb+par['k'])
def design(D,s,m,r,kind,c1='C1',t1='T1'):
    mv=D.move.values; X=[np.ones(len(D)),m]; nm=['1','m']
    if kind=='A': return np.column_stack(X),nm
    for c in ['p_Wing','p_Forward','p_Center','h','c0','c1','C0','T0']: X.append(D[c].values); nm.append(c)
    X+= [D.share.values/100]; nm+=['share']
    if s!='prtg': X.append(r); nm.append('rating')
    X+=[mv,mv*m,D.gap.values]; nm+=['move','move*m','gap']
    if kind=='B': return np.column_stack(X).astype(float),nm
    dC=(D[c1]-D.C0).values; dT=(D[t1]-D.T0).values
    X+=[dC,dT]; nm+=['dC','dT']
    X+=[mv*dC,mv*dT,mv*dC*m,mv*dT*m]; nm+=['move*dC','move*dT','move*dC*m','move*dT*m']
    return np.column_stack(X).astype(float),nm
def ok1(D,s): # an outcome we can grade
    y=D[s+'1'].notna()
    if s in ROLE: return y
    y&=D['mins1']>=200
    if s in MIN1: y&=D[ALL[s]+'1']>=MIN1[s]
    return y
def wt(D,s): 
    if s in ROLE: return np.ones(len(D))
    n=D[ALL[s]+'1'].values.astype(float); return n/(n+np.median(n))
GK={'poss':[100,200,400,800],'mins':[50,100,200,400],'n_ts':[50,100,200,400],'n_fg3':[60,120,240,480],'n_fg2':[40,80,160,320],'n_ft':[20,40,80,160],'n_u':[50,100,200,400]}
def fit(D,s,kinds=('A','B','C'),r=None):
    """D: training pairs. Mean by who he is, then the grid for the pull, then the lines."""
    d=D[D[s].notna()]; n=d[ALL[s]].values.astype(float); par={'mu':wls(one(d,MU),d[s].values.astype(float),n/(n+np.median(n)))}
    e=D[ok1(D,s)]; best=(9e9,)
    y=e[s+'1'].values.astype(float); w=wt(e,s)
    for k in GK[ALL[s]]:
        for ww in (0,.3,.6):
            p={**par,'k':k,'w':ww}; m=shrink(e,s,p); X=np.column_stack([np.ones(len(e)),m]); b=wls(X,y,w,0); L=(w*(y-X@b)**2).sum()
            if L<best[0]: best=(L,k,ww)
    par.update(k=best[1],w=best[2]); m=shrink(e,s,par); rr=r[e.index] if r is not None else None
    for kd in kinds:
        X,nm=design(e,s,m,rr,kd); par['b_'+kd]=wls(X,y,w); par['n_'+kd]=nm
    # raw pull to the mean: last season alone, one line (baseline 2)
    o=np.isfinite(e[s].values.astype(float)); par['b_0']=wls(np.column_stack([np.ones(o.sum()),e[s].values.astype(float)[o]]),y[o],w[o],0)
    return par
def predict(D,s,par,kind,r=None,**k):
    m=shrink(D,s,par); X,_=design(D,s,m,r,kind,**k); return X@par['b_'+kind]
def rating(D,par): return shrink(D,'prtg',par)
def load(minin=200):
    D=prep(pd.read_pickle(OUT+'D.pkl')); D=D[D.mins>=minin].reset_index(drop=True); return D
