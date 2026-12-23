import os; os.environ['OPENBLAS_NUM_THREADS']='1'
import sys; sys.path.insert(0,'/tmp/w/src'); from model import onehot; import numpy as np,pandas as pd,scipy.sparse as sp
from scipy.sparse.linalg import splu
g=pd.read_parquet('/tmp/w/route_games.parquet')
def design(d):
    s=d.season.astype(str); K={'season':s,'who':d.p,'whoS':d.p+s,'QB':d.qb,'QBs':d.qb+s,'DEF':d.defteam+s,'DC':d.dc,'TM':d.posteam+s}
    B={k:onehot(v)[0] for k,v in K.items()}; return B
def fit(d,sig=None,se=None,it=0):
    B=design(d); X=sp.hstack(list(B.values())).tocsc(); w=d.n.values; y=d.y.values-np.average(d.y,weights=d.n); off={};o=0
    for k,v in B.items(): off[k]=slice(o,o+v.shape[1]); o+=v.shape[1]
    A=(X.T@X.multiply(w[:,None])).tocsc(); r=X.T@(w*y); sig=dict(sig or {k:.0004 for k in B}); sig['season']=1.; se=se or np.average(y**2,weights=w)*np.mean(w)*1
    se=se; rn=np.random.default_rng(0)
    for i in range(it+1):
        l=np.concatenate([np.full(off[k].stop-off[k].start,se/sig[k]) for k in B]); lu=splu(A+sp.diags(l),permc_spec='MMD_AT_PLUS_A',options=dict(SymmetricMode=True)); b=lu.solve(r)
        if i==it: break
        Z=rn.choice([-1.,1.],(o,12)); D=(Z*lu.solve(Z)).mean(1)*se; edf=0
        for k in B:
            p=off[k].stop-off[k].start; e=min(max(p-D[off[k]].sum()/sig[k],.02*p**.5),p); edf+=e
            if k!='season': sig[k]=float(np.clip(b[off[k]]@b[off[k]]/e,1e-7,1))
        se=float((w*(y-X@b)**2).sum()/(len(y)-edf))
    P={k:B[k]@b[off[k]] for k in B}; return sig,se,P,y
if __name__=='__main__':
    for pos in ('WR','TE','RB'):
        d=g[g.pos==pos].reset_index(drop=True); sig,se,P,y=fit(d,it=15); print('\n',pos,'residual sd per route',round(se**.5,3),{k:round(v**.5,4) for k,v in sig.items() if k!='season'},flush=True)
        out=[]
        for s in range(2015,2026):
            t=d[d.season<=s].reset_index(drop=True); _,_,P,y=fit(t,sig,se); m=(t.season==s)&(t.season_type=='REG')
            q=pd.DataFrame({'p':t.p,'n':t.n,'tm':t.posteam,'raw':t.e,'def':-(P['DEF']+P['DC'])*t.n,'qb':-(P['QB']+P['QBs'])*t.n,'tmx':-P['TM']*t.n,'est':(P['who']+P['whoS'])*t.n,'tpr':t.t})[m.values]
            a=q.groupby('p')[['n','raw','def','qb','tmx','est','tpr']].sum(); a['tm']=q.groupby('p').tm.agg(lambda v:v.value_counts().index[0]); a['season']=s; out.append(a.reset_index())
        a=pd.concat(out)
        for c in ('raw','def','qb','tmx','est','tpr'): a[c]/=a.n
        nx=d[d.season_type=='REG'].groupby(['p','season']).agg(n2=('n','sum'),e2=('e','sum')).reset_index(); nx['y2']=nx.e2/nx.n2; nx['tm2']=[ (v) for v in d[d.season_type=='REG'].groupby(['p','season']).posteam.agg(lambda v:v.value_counts().index[0])]; nx['season']-=1
        j=a.merge(nx,on=['p','season']); lim=200 if pos!='RB' else 120; j=j[(j.n>=lim)&(j.n2>=lim)]
        for nm,k in (('all',j),('movers',j[j.tm!=j.tm2])):
            c=lambda v:round(np.corrcoef(v,k.y2)[0,1],3); print(pos,nm,len(k),'raw',c(k.raw),'+def',c(k.raw+k['def']),'+def+qb',c(k.raw+k['def']+k.qb),'+tm',c(k.raw+k['def']+k.qb+k.tmx),'shrunk',c(k.est),'targets/route',c(k.tpr))
        a.to_parquet(f'route_{pos}.parquet')
