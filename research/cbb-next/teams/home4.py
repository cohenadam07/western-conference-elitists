"""Idea 3, final: fair games only (rating gap plus home court within 15 points: buy games flatter strong schools), spread chosen by likelihood, the list, the trend, what home court is made of."""
from home import *
import home2 as h
from scipy.stats import norm
def ml(g,tau):
    f=fit(g,tau); n=len(g); # log marginal likelihood up to constants, sigma fixed
    P=np.r_[np.full(f['t'],SIG**2/RSD**2),np.full(f['q'],1e-6),np.full(len(f['edge']),SIG**2/tau**2)]; b=np.r_[f['rat'].values,f['H'].values,f['edge'].values]
    ld=np.log(np.abs(f['lu'].U.diagonal())).sum(); return -.5*((f['res']**2).sum()+(P*b*b).sum())/SIG**2-.5*ld+.5*np.log(P).sum()
if __name__=='__main__':
    g=load(); f=fit(g,1.2); pr=g.m-f['res']; fair=g[abs(pr)<=15].reset_index(drop=True); print('fair games',len(fair),'of',len(g))
    L={t:ml(fair,t) for t in (.6,.8,.9,1.,1.1,1.2,1.3,1.5,1.8)}; m=max(L.values()); print('likelihood by tau',{k:round(v-m,1) for k,v in L.items()}); tau=max(L,key=L.get)
    SS=sorted(g.season.unique()); W=[]
    for s in SS[4:]:      # slope of next season's misses on edges known before it (1 = the shrink is right)
        e=fit(fair[fair.season<s].reset_index(drop=True),tau)['edge']; d=fair[fair.season==s].reset_index(drop=True); x=(d.home.map(e).fillna(0)*(1-d.neutral)).values
        X=np.c_[x]; u=fit(d,1e-3); # partial out ratings and home court from x the same way
        dx=d.assign(m=x); ux=fit(dx,1e-3); W.append((s,(ux['res']@u['res'])/(ux['res']@ux['res']),1/np.sqrt((ux['res']**2).sum())*10.3))
    W=pd.DataFrame(W,columns=['s','b','se']); w=1/W.se**2; print('out of sample slope',round((W.b*w).sum()/w.sum(),2),'+-',round(1.96/np.sqrt(w.sum()),2),'positive',(W.b>0).sum(),'of',len(W))
    def tab(x): 
        f=fit(x,tau); se=[]
        for k in range(len(f['edge'])): v=np.zeros(f['A'].shape[0]); j=f['t']+f['q']+k; v[j]=1; se.append(np.sqrt(f['lu'].solve(v)[j])*SIG)
        return f,pd.DataFrame(dict(e=f['edge'],se=se,n=x[x.neutral==0].groupby('home').size()))
    f,A=tab(fair); f2,B=tab(fair[fair.season>='2020-21'].reset_index(drop=True)); T=pd.read_parquet('/tmp/teams/home_list.parquet')[['name','conf','net','trip','alt','pair','pair_n']]
    T=T.join(A).join(B.add_suffix('_r')); H5=f['H'].iloc[-6:-1].mean(); T['pts']=T.e+f['H'].iloc[:-1].mean(); T['pct_above']=100*norm.cdf(T.e/T.se); T=T[T.n>=40].sort_values('e',ascending=False); T.to_parquet('/tmp/teams/home_final.parquet')
    print('average home court',f['H'].iloc[:-1].mean().round(2),'teams',len(T),'r with level',round(T.e.corr(T.net),3),'r with pairs',round(T.e.corr(T.pair),3),'clearly above average',(T.pct_above>=97.5).sum(),'clearly below',(T.pct_above<=2.5).sum())
    print(T[['name','pts','e','se','e_r','pair','n','trip','alt']].head(25).round(1).to_string()); print(T[['name','pts','e','se','pair','n']].tail(8).round(1).to_string())
    cur=T[T.net>=12]; print('power list',cur[['name','pts']].head(12).round(1).values.tolist(),'softest',cur[['name','pts']].tail(8).round(1).values.tolist())
    y=pd.read_parquet('/tmp/teams/home_years.parquet').iloc[:-1]; z=y[y.index!='2020-21']; t=z.index.str[:4].astype(int).values-2009.
    for k,s_ in (('H','se'),('H_conf','se_conf')): w=1/z[s_].values**2; X=np.c_[np.ones(len(t)),t]; V=np.linalg.inv((X.T*w)@X); b=V@(X.T*w)@z[k].values; r=z[k].values-X@b; sc=max(1,(w*r*r).sum()/(len(t)-2)); print(k,'trend per decade',round(10*b[1],2),'+-',round(19.6*np.sqrt(V[1,1]*sc),2))
    # what it is made of: conference games, home minus away per game
    bx=[]
    for s in SS[:-1]:
        p=cbb.table('player_games',[s],['gid','team_id','min','pts','fgm','fga','fg3m','fg3a','ftm','fta','reb','tov','stl','blk','pf','home','neutral','non_d1']); p=p[(p.non_d1==0)&(p.neutral==0)&p.gid.isin(g[(g.season==s)&(g.conf_game==1)].gid)]; q=p.groupby(['gid','home'])[['pts','fgm','fga','fg3m','fg3a','ftm','fta','reb','tov','stl','blk','pf']].sum(); a=q.groupby('home').mean(); a.index=[int(i) for i in a.index]
        r={k:a.loc[1,k]-a.loc[0,k] for k in a}; r.update(p3=100*(a.fg3m[1]/a.fg3a[1]-a.fg3m[0]/a.fg3a[0]),p2=100*((a.fgm-a.fg3m)[1]/(a.fga-a.fg3a)[1]-(a.fgm-a.fg3m)[0]/(a.fga-a.fg3a)[0]),ft=100*(a.ftm[1]/a.fta[1]-a.ftm[0]/a.fta[0]),season=s); bx.append(r)
    b=pd.DataFrame(bx).set_index('season'); print(b[['pts','fta','ftm','p3','p2','ft','reb','tov','blk','pf']].round(2).to_string()); b.to_parquet('/tmp/teams/home_box.parquet')
