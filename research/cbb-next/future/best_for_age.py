"""Idea 3: best for his age. `now` = estimated rating from box lines through Dec 23, made the same way for every season (next_season.dec_now)."""
import sys,json; from model import *; from nba_chance import save,HERE,D; import next_season as N, cbb
from sklearn.metrics import roc_auc_score
W=dict(now=1.0,z_ht=1.0,z_rec=.6,z_str_=.6,agey=1.5)
def data():
    f,fe,d,de=N.prep(); d['now']=N.dec_now(d,de,d[d.y<2026],d); d['agey']=d.age.fillna(d.cg.map({1:19.0,2:20.05,3:21.05,4:22.3})); d['nw']=d.now/2.5; return f,d
V=['nw','z_ht','z_rec','z_str_','agey']; WT=np.array([1.3,1.0,.7,.5,1.2])
def near(pool,q,k=10):
    A=pool[V].values*WT; B=q[V].values*WT; cl=pool.cg.values; out=np.empty((len(q),k),int)
    for i,(b,c) in enumerate(zip(B,q.cg.values)):
        dist=((A-b)**2).sum(1)+4*(cl!=c); out[i]=np.argpartition(dist,k)[:k]; out[i]=out[i][np.argsort(dist[out[i]])]
    return out
def run():
    f,d=data(); r={}
    # finished seasons, site's final rating: how complete is age among the best, and the best by age
    g=f[(f.y<2026)&(f.share>=.4)]; r['age_on_file_rating5']=g[g.prtg>=5].groupby('y').age.apply(lambda v:round(v.notna().mean(),2)).to_dict(); print(r['age_on_file_rating5'])
    for lo,hi in ((18,18.75),(18.75,19.25),(19.25,20),(20,21),(21,22),(22,23),(23,27)):
        x=g[(g.age>=lo)&(g.age<hi)].nlargest(8,'prtg'); r[f'best_{lo}_{hi}']=[[a.player,a.season,a.prtg] for a in x.itertuples()]; print(lo,hi,len(g[(g.age>=lo)&(g.age<hi)]),[(a.player,a.season[2:],round(a.prtg,1),int(a.nba_min) if a.nba_min==a.nba_min else 0) for a in x.itertuples()])
    for c in (1,2,3,4): print('class',c,[(a.player,a.season[2:],round(a.prtg,1)) for a in g[g.cg==c].nlargest(8,'prtg').itertuples()])
    # what became of the top 25 freshmen each way (seasons to 2021-22)
    h=g[(g.y<=2021)&(g.cg==1)]; h=h.assign(rk=h.groupby('y').prtg.rank(ascending=False)); z=h[h.rk<=10]; r['top10_fr']=dict(n=len(z),any=float(z.t1.notna().mean()),reg=float(z.t1000.notna().mean()),five=float(z.t5000.notna().mean())); print(r['top10_fr'])
    for c in (2,3,4):
        h=g[(g.y<=2021)&(g.cg==c)]; h=h.assign(rk=h.groupby('y').prtg.rank(ascending=False)); z=h[h.rk<=10]; r[f'top10_{c}']=dict(n=len(z),any=float(z.t1.notna().mean()),reg=float(z.t1000.notna().mean())); print(c,r[f'top10_{c}'])
    # test: does what became of the ten closest say more than the rating alone? earlier seasons only
    T=[]
    for y in range(2017,2024):
        te=d[(d.y==y)&(d.share>=.25)].copy(); 
        for t in ('t1','t1000'):
            pool=d[(d.y<y-3)&(d.share>=.2)]; o=((pool[t]<=y)).values.astype(float); te['k_'+t]=o[near(pool,te,25)].mean(1); te['o_'+t]=((te[t]-te.y)<=LASTNBA-y).astype(int)
        T.append(te)
    T=pd.concat(T); M=pd.read_parquet(D+'test_t1.parquet')[['player_id','y','december']]; T=T.merge(M,on=['player_id','y'],how='left').dropna(subset=['december'])
    for t in ('t1','t1000'):
        r['closest_'+t]=dict(closest=float(np.mean([roc_auc_score(x['o_'+t],x['k_'+t]) for _,x in T.groupby('y')])),rating=float(np.mean([roc_auc_score(x['o_'+t],x.now) for _,x in T.groupby('y')]))); print(t,r['closest_'+t])
    r['model_same_pool_t1']=float(np.mean([roc_auc_score(x.o_t1,x.december) for _,x in T.groupby('y')])); print('model',r['model_same_pool_t1'])
    # this season
    s=cbb.players('2026-27')[['id','prtg']].rename(columns={'id':'player_id','prtg':'site'}); cur=d[(d.y==2026)&(d.share>=.4)].merge(s,on='player_id',how='left'); tn=cbb.teams('2026-27').set_index('id').name; cur['tname']=cur.team_id.map(tn)
    past=d[(d.y<2026)&(d.share>=.4)]
    cur['crank']=[int((past[past.cg==c].now>v).sum()+1) for c,v in zip(cur.cg,cur.now)]; nc=past.groupby('cg').size().to_dict()
    ar=[];an=[]
    for a,v in zip(cur.age,cur.now):
        if a!=a: ar.append(None); an.append(None); continue
        p=past[(past.age-a).abs()<=.25]; w=p.w_age.clip(upper=5); ar.append(int(round(w[p.now>v].sum()))+1); an.append(int(round(w.sum())))
    cur['arank']=ar; cur['an']=an
    pool=d[(d.y<=2021)&(d.share>=.4)].reset_index(drop=True); ix=near(pool,cur,10); cur['any10']=pool.t1.notna().values[ix].sum(1); cur['reg10']=pool.t1000.notna().values[ix].sum(1); sn=lambda i:[pool.player_id[i],pool.season[i],int(pool.nba_min.fillna(0)[i])]
    for c in (1,2,3,4):
        x=cur[cur.cg==c].nsmallest(8,'crank'); print('class',c,'of',nc[c])
        for a in x.itertuples(): 
            i=ix[cur.index.get_loc(a.Index)]; print('  ',a.player,a.tname,a.age,'site',a.site,'now',round(a.now,1),'rank',a.crank,'| age rank',a.arank,'of',a.an,'| closest',[(pool.player[k],pool.season[k][2:],int(pool.nba_min.fillna(0)[k])) for k in i[:5]],a.any10,a.reg10)
    J=dict(season='2026-27',through='2026-12-23',cols=['id','team','class','rating_so_far_est','class_rank','age_rank','age_pool','closest'],class_pool={str(k):int(v) for k,v in nc.items()},note='closest = three nearest player-seasons through Dec 23 of 2009-10 to 2021-22 (rating so far, age, height, recruiting rank, team strength, class first): [college player id, season, NBA minutes through Dec 27 2026]. Age rank only where his age is on file (almost no current freshman has one); past players without an age are stood in for by those with one.',
       players=[[a.player_id,a.team_id,a.cg,round(a.now,1),a.crank,a.arank if a.arank==a.arank and a.arank is not None else None,a.an if a.an==a.an and a.an is not None else None,[sn(k) for k in ix[j][:3]]] for j,a in enumerate(cur.itertuples())])
    json.dump(J,open(HERE+'best_for_age.json','w'),separators=(',',':'),default=int); save('best_for_age',r); print(len(cur))
if __name__=='__main__': run()
