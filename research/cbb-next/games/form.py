"""Idea 2: does recent form say anything the season average does not? Fit to 2020-21, test on 2021-22..2025-26.
At game t of a player's season (t=10,15,20,25): all = mean of games 1..t, rec = mean of last N, next = mean of games t+1..t+5.
Model A (season average): next = a + b*all.   Model B: + c*(rec-all).   c>0 = recent games count extra.  Level terms per cutoff t."""
import numpy as np, pandas as pd, json, sys
W='/tmp/w/gw/'; HERE='/mnt/project-files/cbb-new-analytics/games/'
B=pd.read_parquet(W+'scored.parquet'); B=B[B.season<'2026-27'].sort_values(['season','player_id','date','gid'],kind='stable')
B['fg2m']=B.fgm-B.fg3m; B['fg2a']=B.fga-B.fg3a; B['tsa']=2*(B.fga+.475*B.fta); B['use']=B.fga+.44*B.fta+B.tov; B['one']=1
B['key']=B.season+'_'+B.player_id; grp,_=pd.factorize(B.key); start=np.r_[0,np.flatnonzero(np.diff(grp))+1,len(B)]
ST={'game score (per game)':('gs','one',1),'game score per 100':('gs','pp',100),'minutes':('min','one',1),'points':('pts','one',1),'points per 40 min':('pts','min',40),'share of shots taken (per 100)':('use','pp',100),'true shooting %':('pts','tsa',100),'three-point %':('fg3m','fg3a',100),'two-point %':('fg2m','fg2a',100),'free throw %':('ftm','fta',100),'rebounds per 40':('reb','min',40),'assists per 40':('ast','min',40),'turnovers per 40':('tov','min',40),'steals per 40':('stl','min',40),'blocks per 40':('blk','min',40)}
cum={c:np.r_[0,np.cumsum(B[c].values.astype(float))] for c in {x for v in ST.values() for x in v[:2]}}
n=np.diff(start); rows=[(s,t,k) for t in (10,15,20,25) for k,(s,l) in enumerate(zip(start[:-1],n)) if l>=t+5]; s0,t0,k0=map(np.array,zip(*rows)); seas=B.season.values[s0]; tr=seas<'2021-22'
mins=(cum['min'][s0+t0]-cum['min'][s0])/t0; ok0=mins>=10
def rate(num,den,a,b): 
    N=cum[num][b]-cum[num][a]; D=cum[den][b]-cum[den][a]; return N,D
def run(name,N,boot=200):
    num,den,m=ST[name]; an,ad=rate(num,den,s0,s0+t0); rn,rd=rate(num,den,s0+t0-N,s0+t0); fn,fd=rate(num,den,s0+t0,s0+t0+5)
    ok=ok0&(ad>0)&(rd>0)&(fd>0); 
    al=np.where(ad>0,an/np.where(ad>0,ad,1),0)*m; re=np.where(rd>0,rn/np.where(rd>0,rd,1),0)*m; y=np.where(fd>0,fn/np.where(fd>0,fd,1),0)*m
    w=fd if den!='one' else np.ones_like(fd); 
    if den=='one': dep=t0
    else: dep=ad
    # shrink season average toward the average man: weight dep/(dep+K), K picked on the training seasons
    mu=np.average(al[ok&tr],weights=ad[ok&tr])
    best=None
    for K in ([0,1,2,4,8] if den=='one' else np.array([0,.1,.25,.5,1,2,4,8])*np.median(ad[ok])):
        sh=mu+(al-mu)*dep/(dep+K); X=np.c_[np.ones(len(y)),sh]; q=ok&tr; c=np.linalg.lstsq(X[q]*np.sqrt(w[q])[:,None],y[q]*np.sqrt(w[q]),rcond=None)[0]; e=np.average((y[q]-X[q]@c)**2,weights=w[q])
        if best is None or e<best[0]: best=(e,K,sh)
    sh=best[2]; K=best[1]
    # recent minus season, trusted by how much of it there is (rates)
    d=(re-al)*(rd/(rd+0) if den=='one' else 1); XA=np.c_[np.ones(len(y)),sh]; XB=np.c_[XA,d]
    def ols(X,q): sw=np.sqrt(w[q]); return np.linalg.lstsq(X[q]*sw[:,None],y[q]*sw,rcond=None)[0]
    q=ok&tr; te=ok&~tr; cA,cB=ols(XA,q),ols(XB,q); eA=(y-XA@cA)**2*w; eB=(y-XB@cB)**2*w
    rng=np.random.default_rng(1); P=k0[te]; u,pi=np.unique(P,return_inverse=True); a=np.bincount(pi,eA[te]); b=np.bincount(pi,eB[te]); g=[]
    for _ in range(500): i=rng.integers(0,len(u),len(u)); g.append(1-b[i].sum()/a[i].sum())
    cte=ols(XB,te)[2]; bb=[]; idx=np.flatnonzero(te); Xt=XB[te]*np.sqrt(w[te])[:,None]; yt=y[te]*np.sqrt(w[te])
    G=np.zeros((len(u),3,3)); H=np.zeros((len(u),3)); np.add.at(G,pi,Xt[:,:,None]*Xt[:,None,:]); np.add.at(H,pi,Xt*yt[:,None])
    for _ in range(boot): i=rng.integers(0,len(u),len(u)); bb.append(np.linalg.solve(G[i].sum(0),H[i].sum(0))[2])
    sdrec=np.sqrt(np.average(d[te]**2,weights=w[te]))
    return dict(stat=name,N=N,n_test=int(te.sum()),b=round(cB[1],2),c_train=round(cB[2],3),c_test=round(cte,3),lo=round(np.percentile(bb,2.5),3),hi=round(np.percentile(bb,97.5),3),gain=round(100*(1-eB[te].sum()/eA[te].sum()),2),glo=round(100*np.percentile(g,2.5),2),ghi=round(100*np.percentile(g,97.5),2),K=round(float(K),1),sd=round(sdrec,2))
if __name__=='__main__':
    R=pd.DataFrame([run(k,5) for k in ST]); print(R.to_string(index=False))
    R2=pd.DataFrame([run(k,N) for k in ['game score (per game)','game score per 100','minutes','points','true shooting %'] for N in (3,8,10)]); print(R2[['stat','N','c_train','c_test','lo','hi','gain','glo','ghi']].to_string(index=False))
    pd.concat([R,R2]).to_csv(W+'form.csv',index=False)
