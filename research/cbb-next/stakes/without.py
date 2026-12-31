"""Idea 3: what a team loses when a regular sits. Every D1 game 2015-16 on: how the team did against the forecast rating that morning (march/snap.py,
earlier games only), and who of its regulars did not play.
as-of player rating: the site's player rating (points per 100 over an average D1 man) as best guessed that morning from his own earlier games this season and last
season's rating; the guess is fitted on earlier seasons. worth = rating x the share of the team's minutes he had so far x possessions: points a game over an average D1 man."""
import sys,os; os.environ.setdefault('OMP_NUM_THREADS','1'); sys.path.insert(0,'/tmp/w/lib'); import cbb,numpy as np,pandas as pd,pickle,json
W='/tmp/w/stakes/'; SE=['2015-16','2016-17','2017-18','2018-19','2019-20','2020-21','2021-22','2022-23','2023-24','2024-25','2025-26','2026-27']; TRAIN,TEST=SE[:6],SE[6:]
MINSH,MINGP=.30,4        # a regular: 12+ minutes a game over all the team's games so far, 4+ games played
def lines(s):
    """a row a man a team game so far (his own season to date before that game), whether he played or not; plus today's and final rows"""
    b=pd.read_parquet('/tmp/w/gw/scored.parquet',columns=['season','gid','date','team_id','player_id','min','tmin','poss','adj','pp'],filters=[('season','==',s)]); 
    for c in ('gid','team_id','player_id'): b[c]=b[c].astype(str)
    b['sh']=b['min']*5/b.tmin; out=[]
    y=int(s[:4]); prev=f'{y-1}-{str(y)[2:]}'; pv=cbb.players(prev).drop_duplicates('id').set_index('id') if prev in cbb.SEASONS else None
    for t,x in b.groupby('team_id',observed=True):
        g=x[['gid','date']].drop_duplicates().sort_values(['date','gid']); G=len(g); men=sorted(x.player_id.unique()); gi=dict(zip(g.gid,range(G))); mi={m:i for i,m in enumerate(men)}; i,j=x.gid.map(gi).values,x.player_id.map(mi).values
        sh,adj,pp=(np.zeros((G+1,len(men))) for _ in range(3)); sh[i,j],adj[i,j],pp[i,j]=x.sh.values,x.adj.values,x.pp.values; pl=(sh>0)*1.; k=np.arange(G+1)[:,None]; before=lambda z: np.r_[np.zeros((1,len(men))),z.cumsum(0)[:-1]]
        last=np.where(pl>0,k,-99); last=np.r_[np.full((1,len(men)),-99),np.maximum.accumulate(last,0)[:-1]]
        q=pd.DataFrame(dict(gid=np.repeat(np.r_[g.gid.values,['now']],len(men)),k=np.repeat(np.arange(G+1),len(men)),pid=np.tile(men,G+1),sh=sh.ravel(),bsh=before(sh).ravel(),badj=before(adj).ravel(),bpp=before(pp).ravel(),bgp=before(pl).ravel(),gone=(k-last-1).ravel())); q['team']=t; out.append(q[(q.bgp>0)])
    q=pd.concat(out,ignore_index=True); q['season']=s; q['emb']=q.bsh/q.k; q['rate']=100*q.badj/q.bpp.clip(lower=1); 
    q['prev']=q.pid.map(pv.prtg).astype(float) if pv is not None else np.nan; q['pmin']=q.pid.map(pv['min']).astype(float) if pv is not None else 0.; q['pmin']=q.pmin.where(q.prev.notna(),0).fillna(0); q['prev']=q.prev.fillna(0)
    f=cbb.players(s).drop_duplicates('id').set_index('id'); q['final']=q.pid.map(f.prtg).astype(float); q['fmin']=q.pid.map(f['min']).astype(float); return q
def rx(q): a=q.bpp/(q.bpp+300); b=q.pmin/(q.pmin+300); return np.c_[np.ones(len(q)),a,b,a*q.rate,a*a*q.rate,b*q.prev,b*q.prev*(1-a),q.emb.clip(0,1)]
def asof(Q,T):
    """the rating guess for season T, fitted on the seasons before it (weighted to men who ended with real minutes)"""
    q=Q[(Q.season<T)&(Q.bgp>=MINGP)&(Q.emb>=.2)&Q.final.notna()&(Q.k%4==1)]; X=rx(q); return np.linalg.solve(X.T@X+np.eye(X.shape[1]),X.T@q.final.values)
def build():
    Q=pd.concat([lines(s) for s in ['2014-15']+SE],ignore_index=True); Q['r']=np.nan
    for s in SE: k=Q.season==s; Q.loc[k,'r']=rx(Q[k])@asof(Q,s)
    Q.to_parquet(W+'lines.parquet'); return Q
def allgames(Q):
    """one row a game with the forecast that morning; regulars out on each side"""
    R=pd.concat([pickle.load(open(f'/tmp/w/march/snap/{s}.pkl','rb'))['replay'][['season','gid','date','h','a','m','m_early','home','home_early','early','actual','spread','gp','lineup','sat_out']] for s in SE],ignore_index=True)
    X=['m','m_early','home','home_early']; A,y=R[X].values.astype(float),R.actual.values.astype(float); R['pred']=0.
    for s in SE: k=(R.season!=s).values if s==SE[0] else (R.season<s).values; R.loc[R.season==s,'pred']=A[(R.season==s).values]@np.linalg.lstsq(A[k],y[k],rcond=None)[0]
    R['e']=R.actual-R.pred; return R
def absent(Q): 
    q=Q[(Q.sh==0)&(Q.emb>=MINSH)&(Q.bgp>=MINGP)&(Q.k>=MINGP)&(Q.gid!='now')].copy(); q['worth']=q.r*q.emb*.68; return q
if __name__=='__main__':
    Q=build(); q=Q[(Q.season.isin(SE[1:-1]))&(Q.bgp>=MINGP)&(Q.emb>=.3)&Q.final.notna()]; print('as-of rating against the final one: r',round(q.r.corr(q.final),3),'slope of final on it',round(np.polyfit(q.r,q.final,1)[0],2)); R=allgames(Q); R.to_pickle(W+'allgames.pkl'); a=absent(Q); print(len(a),'missed games by regulars,',a.groupby(['season','pid']).ngroups,'player seasons; typical miss of the forecast',round(R.e.std(),2)); print(a.groupby('season').size().to_dict())
