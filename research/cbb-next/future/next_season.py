"""Idea 2: what will he be next season? test | now"""
import sys,json; from model import *; from nba_chance import save,HERE
from sklearn.linear_model import Ridge
def pairs(cut):
    f=load('full'); full=ready(f); n=f[['player_id','y','prtg','mins','share','team_id']].rename(columns={'prtg':'next','mins':'nmin','share':'nshare','team_id':'nteam'}); n['y']-=1
    if cut=='full': a,fe=f,full+['has1','p1','m1','prtg','prtg_o']; 
    else: a,fe=dec(); fe=list(fe)
    if cut=='full': a['prtg']=a.prtg.fillna(-3); a['prtg_o']=a.prtg_o.fillna(-1.5)
    a=a.merge(n,on=['player_id','y'],how='left')
    for c in (1,2,3): a[f'c{c}']=(a.cg==c).astype(float)
    a['fr_rec']=a.c1*a.z_rec; a['low_min']=(a.share<.35).astype(float); a['lowxrec']=a.low_min*a.z_rec; a['lowxpts']=a.low_min*a.z_pts_
    a['has1p']=a.has1*a.p1; a['age1']=a.age_c.fillna(0).clip(-1.5,2.5)
    return a,fe+['c1','c2','c3','fr_rec','low_min','lowxrec','lowxpts','age1']
class R2:
    def __init__(s,fe,al=300): s.fe=fe; s.al=al
    def fit(s,d,w=None):
        X=d[s.fe].values.astype(float); s.mu=X.mean(0); s.sd=X.std(0)+1e-6; s.m=Ridge(s.al).fit((X-s.mu)/s.sd,d.next,sample_weight=np.minimum(d.nmin,900)); return s
    def p(s,d): return s.m.predict((d[s.fe].values.astype(float)-s.mu)/s.sd)
YS=[2017,2018,2019,2020,2021,2022,2023,2024,2025]; OK=lambda a:a[a.next.notna()&(a.nmin>=300)]
LINE,FROM=5.0,3.0                       # 5+ is about the top 8% of rotation players; a breakout is under 3 this season, 5 or better next
def bk_fit(tr,g):
    sd=tr[g].std()+1e-6; m=LogisticRegression(C=.02,max_iter=500).fit(tr[g]/sd,tr.bo); return lambda x:m.predict_proba(x[g]/sd)[:,1]
def bci(R,fn,n=500):
    ids=R.player_id.unique(); rng=np.random.default_rng(5); by=dict(tuple((k,v) for k,v in R.groupby('player_id').indices.items())); V=[]
    for _ in range(n): V.append(fn(R.iloc[np.concatenate([by[i] for i in rng.choice(ids,len(ids))])]))
    return np.percentile(V,[2.5,97.5]).round(3).tolist()
def prep():
    f,fe=pairs('full'); d,de=pairs('dec'); P=f[['player_id','y','prtg']].rename(columns={'prtg':'final'}); d=d.merge(P,on=['player_id','y'],how='left')
    for a in (f,d): a['back']=a.nmin>=100; a['bo']=((a.next>=LINE)&(a.nmin>=300)).astype(int)
    return f,fe,d,de
def dec_now(d,de,tr,te):
    """his rating so far, on the site's scale, from box lines through Dec 23 (past December ratings were never saved, so it is re-estimated the same way for every season)"""
    t=tr[tr.final.notna()].copy(); n=t.next.copy(); t['next']=t.final; t['nmin']=t.mins*3; return R2(de).fit(t).p(te)
def test():
    f,fe,d,de=prep(); R=[];B=[];BD=[]
    for y in YS:
        tr=OK(f[f.y<y]); te=OK(f[f.y==y]).copy(); te['base']=R2(['prtg'],1).fit(tr).p(te); te['model']=R2(fe).fit(tr).p(te)
        dy=d[d.y==y].copy(); dt=d[d.y<y]; dy['now']=dec_now(d,de,dt,dy); dt=dt.copy(); dt['now']=dec_now(d,de,dt,dt); dy['dec']=R2(de).fit(OK(dt)).p(dy); dy['decbase']=R2(['now'],1).fit(OK(dt)).p(dy)
        te=te.merge(dy[['player_id','now','dec','decbase']],on='player_id',how='left'); R.append(te)
        g=[k for k in fe if k!='prtg_o']; e=f[f.back&(f.prtg<FROM)&(f.mins>=100)]; x=e[e.y==y].copy(); x['bk']=bk_fit(e[e.y<y],g)(x); B.append(x)
        el=lambda a:a[a.back&(a.now<FROM)&~((a.has1==1)&(a.p1>=FROM))]; x=el(dy).copy(); x['bk']=bk_fit(el(dt),de+['now'])(x); BD.append(x)
    R=pd.concat(R,ignore_index=True); R.to_parquet(D+'next_test.parquet'); B=pd.concat(B,ignore_index=True); BD=pd.concat(BD,ignore_index=True); BD.to_parquet(D+'bk_dec.parquet'); B.to_parquet(D+'bk_full.parquet'); G=R[R.dec.notna()]; r={'n':len(G)}
    mae=lambda k:(lambda x:float((x[k]-x.next).abs().mean()))
    for k in ('base','model','decbase','dec'): r[k]=dict(mae=mae(k)(G),mae_ci=bci(G,mae(k),200),r=float(np.corrcoef(G[k],G.next)[0,1]))
    r['gain_full']=[mae('base')(G)-mae('model')(G),bci(G,lambda x:mae('base')(x)-mae('model')(x),300)]; r['gain_dec']=[mae('decbase')(G)-mae('dec')(G),bci(G,lambda x:mae('decbase')(x)-mae('dec')(x),300)]
    # 80% range: width learned on earlier test seasons, by games so far, checked on 2022-23 on
    for k in ('model','dec'):
        a=G[G.y<2021]; b=G[G.y>=2021]; t=lambda x:np.digitize(x.share,[.35,.6]); lo,hi={},{}
        for j in range(3): e=(a.next-a[k])[t(a)==j]; lo[j],hi[j]=np.quantile(e,[.1,.9])
        L=np.array([lo[j] for j in t(b)]);U=np.array([hi[j] for j in t(b)]); r['range_'+k]=dict(cover=float(((b.next>=b[k]+L)&(b.next<=b[k]+U)).mean()),width=float((U-L).mean()))
        e=G.next-G[k]; r['q_'+k]=[np.quantile(e[t(G)==j],[.1,.9]).round(2).tolist() for j in range(3)]
    top=lambda k,n=50:(lambda x:float(np.mean([v.nlargest(n,k).bo.mean() for _,v in x.groupby('y')])))
    r['breakout_full']=dict(base_rate=float(B.bo.mean()),n=len(B),hits=int(B.bo.sum()),model=top('bk')(B),model_ci=bci(B,top('bk'),300),rating=top('prtg')(B),rating_ci=bci(B,top('prtg'),300),gap_ci=bci(B,lambda x:top('bk')(x)-top('prtg')(x),300))
    r['breakout_dec']=dict(base_rate=float(BD.bo.mean()),n=len(BD),hits=int(BD.bo.sum()),model=top('bk')(BD),model_ci=bci(BD,top('bk'),300),rating=top('now')(BD),gap_ci=bci(BD,lambda x:top('bk')(x)-top('now')(x),300),cal=[[str(i)]+v.tolist() for i,v in BD.groupby(pd.cut(BD.bk,[0,.02,.05,.1,.2,1])).agg(n=('bo','size'),said=('bk','mean'),was=('bo','mean')).round(3).iterrows()])
    print(json.dumps(r,indent=0)); save('next_test',r)
    print(BD[BD.bo==1].nlargest(15,'bk')[['season','player','cls','now','next','bk']].round(2).to_string())
def facts():
    f,fe,d,de=prep(); Q=f[(f.share>=.4)&(f.nshare>=.4)&f.next.notna()].assign(c=lambda x:x.next-x.prtg); out={}
    out['change_by_class']={int(k):[len(v),round(v.c.mean(),2),round(v.c.quantile(.1),1),round(v.c.quantile(.9),1),round((v.c>=4).mean(),3)] for k,v in Q.groupby('cg')}
    E=f[f.back&(f.prtg.between(0,FROM))&(f.mins>=100)]; 
    def comp(m1,m2,nm):
        # same rating: compare within rating bands of half a point and class
        k=[pd.cut(E.prtg,np.arange(0,3.5,.5)),E.cg]; a=E[m1].groupby([k[0][m1],k[1][m1]]).bo.agg(['sum','size']); b=E[m2].groupby([k[0][m2],k[1][m2]]).bo.agg(['sum','size']); w=np.minimum(a['size'],b['size'])
        rng=np.random.default_rng(2); z=[]; pa=(a['sum']/a['size']).fillna(0); pb=(b['sum']/b['size']).fillna(0); f0=lambda x,y:float((x*w).sum()/w.sum()/((y*w).sum()/w.sum()))
        for _ in range(500): z.append(f0(rng.binomial(a['size'],pa)/a['size'].clip(lower=1),rng.binomial(b['size'],pb)/b['size'].clip(lower=1)))
        out[nm]=dict(a=float((pa*w).sum()/w.sum()),b=float((pb*w).sum()/w.sum()),ratio=round(f0(pa,pb),2),ci=np.percentile(z,[2.5,97.5]).round(2).tolist(),n=[int(m1.sum()),int(m2.sum())])
    comp(E.share<.35,E.share>=.6,'bench_vs_starter_same_rating'); comp(E.rr<=100,E.rr.isna(),'top100_recruit_vs_unranked_same_rating'); comp(E.z_str_>=1,E.z_str_<0,'strong_vs_weak_team_same_rating'); comp(E.z_fg3>=.75,E.z_fg3<=-.75,'hot_vs_cold_3pt_same_rating'); comp(E.z_ft>=.75,E.z_ft<=-.75,'good_vs_bad_ft_same_rating'); comp(E.team_id!=E.nteam,E.team_id==E.nteam,'transferred_vs_stayed_same_rating')
    A=E.y>=2022; comp(A&(E.age_c<0),A&(E.age_c>=.45),'young_vs_old_for_class_same_rating')
    Q=Q[Q.share>=.4]
    print(json.dumps(out,indent=0)); save('next_facts',out)
def now():
    import cbb
    f,fe,d,de=prep(); tr=d[d.y<2026].copy(); cur=d[(d.y==2026)].copy(); cur['now']=dec_now(d,de,tr,cur); tr['now']=dec_now(d,de,tr,tr)
    cur['next_']=R2(de).fit(OK(tr)).p(cur); q=json.load(open(HERE+'numbers.json'))['next_test']['q_dec']; j=np.digitize(cur.share,[.35,.6]); cur['lo']=cur.next_+np.array([q[k][0] for k in j]); cur['hi']=cur.next_+np.array([q[k][1] for k in j])
    el=lambda a:a[a.back&(a.now<FROM)&~((a.has1==1)&(a.p1>=FROM))]; b=bk_fit(el(tr),de+['now'])(cur); cur['bk']=np.where((cur.now<FROM)&~((cur.has1==1)&(cur.p1>=FROM)),b,np.nan)
    s=cbb.players('2026-27')[['id','prtg']].rename(columns={'id':'player_id','prtg':'site'}); cur=cur.merge(s,on='player_id',how='left'); tn=cbb.teams('2026-27').set_index('id').name; cur['tname']=cur.team_id.map(tn)
    n=pd.read_parquet(D+'now.parquet')[['player_id','p_t1','p_t1000']]; cur=cur.merge(n,on='player_id',how='left'); cur.to_parquet(D+'next_now.parquet')
    c=['player','tname','cls','mpg','ppg','rr','p1','site','now','next_','lo','hi','bk','p_t1']; K=cur[cur.cg<=3]
    print(K.nlargest(15,'next_')[c].round(2).to_string()); print(K.nlargest(22,'bk')[c].round(3).to_string()); print('sum bk',K.bk.sum())
    k=K[K.mins>=50].sort_values('next_',ascending=False)
    J=dict(season='2027-28',made_from='games through Dec 23 2026 plus last season',cols=['id','team','site_rating_now','forecast','low80','high80','breakout_pct'],note='Freshmen to juniors with 50+ minutes against D1. Forecast = player rating next season if he stays in college and plays 300+ minutes. breakout_pct = chance of 5 or better next season for a man under 3 now and last season; null when he is already past that line.',
      players=[[r.player_id,r.team_id,None if r.site!=r.site else r.site,round(r.next_,1),round(r.lo,1),round(r.hi,1),None if r.bk!=r.bk else round(100*r.bk,1)] for r in k.itertuples()])
    json.dump(J,open(HERE+'next_season.json','w'),separators=(',',':')); print(len(k))
    save('next_now',dict(top=[[r.player,r.tname,r.cls,round(r.next_,1)] for r in K.nlargest(15,'next_').itertuples()],breakout=[[r.player,r.tname,r.cls,round(r.mpg,1),r.site,round(r.bk,3)] for r in K.nlargest(20,'bk').itertuples()]))
if __name__=='__main__':
    for k in sys.argv[1:]: globals()[k]()
