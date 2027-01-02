"""Idea 3. Home-court edge by school, opponent-adjusted, all seasons at once.
margin (points) = rating[home, season] - rating[away, season] + H[season] + edge[home school] (non-neutral only) + noise.
Ratings are weakly pulled to the season's average (sd 10), edges to zero (sd tau, chosen by how well earlier seasons' edges predict the next season and by likelihood)."""
import sys, os; os.environ.setdefault('OPENBLAS_NUM_THREADS','1'); sys.path.insert(0,'/tmp/w/lib')
import numpy as np, pandas as pd, scipy.sparse as sp, scipy.sparse.linalg as sl, json, cbb
SIG=10.6; RSD=11.
def load():
    g=cbb.table('games',None,['season','gid','date','home','away','home_pts','away_pts','neutral','conf_game','non_d1','ot','home_team','away_team','postseason']); g=g[(g.non_d1==0)&g.home_pts.notna()].copy()
    g['m']=(g.home_pts-g.away_pts).astype(float); g['home']=g.home.astype(str); g['away']=g.away.astype(str); return g.reset_index(drop=True)
def fit(g,tau=1.5,per_season=False):
    """-> H by season, edge by school (or school-season)"""
    s=g.season.values; hk=pd.Series(s+'|'+g.home.values); ak=pd.Series(s+'|'+g.away.values); T=pd.Index(sorted(set(hk)|set(ak))); S=pd.Index(sorted(set(s)))
    ek=hk if per_season else g.home.reset_index(drop=True); E=pd.Index(sorted(set(ek))); n,t,q,e=len(g),len(T),len(S),len(E); nn=(g.neutral.values==0).astype(float); i=np.arange(n)
    X=sp.csr_matrix((np.r_[np.ones(n),-np.ones(n),nn,nn],(np.r_[i,i,i,i],np.r_[T.get_indexer(hk),T.get_indexer(ak),t+S.get_indexer(s),t+q+E.get_indexer(ek)])),shape=(n,t+q+e))
    P=sp.diags(np.r_[np.full(t,SIG**2/RSD**2),np.full(q,1e-6),np.full(e,SIG**2/tau**2)]); A=(X.T@X+P).tocsc(); lu=sl.splu(A); b=lu.solve(X.T@g.m.values); r=g.m.values-X@b
    return dict(H=pd.Series(b[t:t+q],S),edge=pd.Series(b[t+q:],E),rat=pd.Series(b[:t],T),res=r,X=X,A=A,lu=lu,t=t,q=q)
if __name__=='__main__':
    g=load(); print(len(g),'games')
    # 1 home court by season, all games and conference games only (home and away against the same schools)
    g['x']=1; a=fit(g,1e-3); H=a['H']; 
    def se(f): 
        o=[]
        for k in range(f['q']): u=np.zeros(f['A'].shape[0]); u[f['t']+k]=1; o.append(np.sqrt(f['lu'].solve(u)[f['t']+k])*np.std(f['res'])*1.05)
        return o
    c=fit(g[g.conf_game==1].reset_index(drop=True),1e-3); n=g[(g.neutral==0)].groupby('season').m.agg(['size']); w=g[(g.neutral==0)&(g.conf_game==1)].groupby('season').m.agg(lambda x:(x>0).mean())
    y=pd.DataFrame(dict(H=H,se=se(a),H_conf=c['H'],se_conf=se(c),games=n['size'],conf_home_win=w)); print(y.round(2).to_string()); y.to_parquet('/tmp/teams/home_years.parquet')
    # 2 real spread between schools: moment and out of sample
    print('sd residual',np.std(a['res']))
    # raw school-season edges, no shrink within: use a wide tau
    f=fit(g,50,True); e=f['edge'].rename('e').reset_index(); e[['season','team']]=e['index'].str.split('|',expand=True); k=g[g.neutral==0].groupby(['season','home']).size(); e['n']=k.reindex(pd.MultiIndex.from_frame(e[['season','team']])).values
    e=e[e.n>=8]; e['e']-=e.groupby('season').e.transform('mean'); W=e.pivot(index='team',columns='season',values='e'); C=W.corr(min_periods=100); iu=np.triu_indices(len(C),1); v=e.e.var(); cov=np.array([W[a_].cov(W[b_]) for a_,b_ in zip(C.index[iu[0]],C.columns[iu[1]])])
    print('one season edge: sd',round(v**.5,2),'mean corr between any two seasons',round(np.nanmean(C.values[iu]),3),'true lasting sd',round(np.sqrt(max(cov.mean(),0)),2))
    lag=[(int(b_[:4])-int(a_[:4]),W[a_].cov(W[b_]),W[a_].corr(W[b_])) for a_,b_ in zip(C.index[iu[0]],C.columns[iu[1]])]; L=pd.DataFrame(lag,columns=['lag','cov','r']); print(L.groupby(pd.cut(L.lag,[0,1,3,6,10,17]))[['cov','r']].mean().round(3))
    ss=list(C.index); o,z=W[ss[::2]].mean(axis=1),W[ss[1::2]].mean(axis=1); print('odd vs even seasons r',round(o.corr(z),3),'first half vs second',round(W[ss[:8]].mean(axis=1).corr(W[ss[8:]].mean(axis=1)),3))
    e.to_parquet('/tmp/teams/home_ss.parquet')
