"""Idea 1: will he play in the NBA? test | why | now   (python3 nba_chance.py test|why|now)"""
import sys,json; from model import *; sys.path.insert(0,'/tmp/w/lib')
from sklearn.metrics import roc_auc_score
YS=[2017,2018,2019,2020,2021,2022,2023]; HERE='/mnt/project-files/cbb-new-analytics/future/'
BASE={'ppg':['z_ppg_','z_ppg__h0','z_ppg__h1.5'],'recruit':['z_rec','rec_known','z_rec_h0','z_rec_h1.5','z_rec_h2.5'],'rating':['z_prtg','z_prtg_h0','z_prtg_h1.5','z_prtg_h3']}
def save(k,v):
    p=HERE+'numbers.json'
    try: d=json.load(open(p))
    except Exception: d={}
    d[k]=v; json.dump(d,open(p,'w'),indent=1,default=float)
def boot(R,cols,n=400,seed=1):
    """resample players; mean over test seasons of: rank quality (AUC) and share of the season's top 100 who got there"""
    rng=np.random.default_rng(seed); ids=R.player_id.unique(); ix={k:i for i,k in enumerate(ids)}; pi=R.player_id.map(ix).values; out={c:[] for c in cols}
    G=[(np.where(R.y.values==y)[0]) for y in np.unique(R.y)]; O=R.o.values; P={c:R[c].values for c in cols}
    def one(w):
        r={}
        for c in cols:
            A=[];T=[]
            for g in G:
                o=O[g];p=P[c][g];ww=w[pi[g]]; q=np.argsort(p); oo=o[q];wq=ww[q]; neg=np.cumsum(wq*(1-oo)); A.append((wq*oo*neg).sum()/((wq*oo).sum()*neg[-1]))
                k=np.argsort(-p); cw=np.cumsum(ww[k]); m=cw<=100; T.append((ww[k]*o[k])[m].sum()/max(1,ww[k][m].sum()))
            r[c]=(np.mean(A),np.mean(T))
        return r
    base=one(np.ones(len(ids))); 
    for _ in range(n):
        r=one(np.bincount(rng.integers(0,len(ids),len(ids)),minlength=len(ids)).astype(float))
        for c in cols: out[c].append(r[c])
    out={c:np.array(v) for c,v in out.items()}
    return base,out
def test():
    f=load('full'); full=ready(f); a,df=dec()
    for t in ('t1','t1000'):
        R=[]
        for y in YS:
            F=LASTNBA-y; te=f[f.y==y].copy(); te['o']=((te[t]-te.y)<=F).astype(int); tr=f[f.y<y]
            te['model']=Hz(full).fit(tr,t,y).cum(te,F)
            for k,v in BASE.items(): te[k]=Hz(v).fit(tr,t,y).cum(te,F)
            ad=a[a.y==y].copy(); ad['december']=Hz(df).fit(a[a.y<y],t,y-1).cum(ad,F); te=te.merge(ad[['player_id','december']],on='player_id',how='left'); R.append(te)
        R=pd.concat(R,ignore_index=True); R.to_parquet(D+f'test_{t}.parquet'); R=R[R.december.notna()]
        cols=['model','december','rating','recruit','ppg']; b,o=boot(R,cols); res={}
        for c in cols:
            res[c]=dict(auc=b[c][0],auc_ci=np.percentile(o[c][:,0],[2.5,97.5]).tolist(),top100=b[c][1],top100_ci=np.percentile(o[c][:,1],[2.5,97.5]).tolist())
            if c not in('model',):
                for m in ('model','december'):
                    d=o[m]-o[c]; res[c][f'gap_{m}']=dict(auc=np.percentile(d[:,0],[2.5,97.5]).tolist(),top100=np.percentile(d[:,1],[2.5,97.5]).tolist())
        for c in ('model','december'):
            bins=[0,.01,.03,.1,.25,.5,.75,1.01]; g=R.groupby(pd.cut(R[c],bins)); cal=g.agg(n=('o','size'),said=(c,'mean'),was=('o','mean')).round(4)
            res[c]['calibration']=[[str(i)]+r.tolist() for i,r in cal.iterrows()]; res[c]['by_season']={int(y):[round(d[c].sum(),1),int(d.o.sum()),round(roc_auc_score(d.o,d[c]),4)] for y,d in R.groupby('y')}
        res['n']=len(R); res['hit']=int(R.o.sum()); save('nba_'+t,res); print(t,json.dumps(res,default=lambda x:round(float(x),4))[:4500])
def why():
    f=load('full'); ready(f); f=f[(f.y<=2025)&(f.share>=.25)&(f.w_age>0)].copy()
    I={'usage (share of plays he uses)':'z_usg','2-point %':'z_fg2','3-point %':'z_fg3','free throw %':'z_ft','3-point attempts share':'z_r3','free throw rate':'z_ftr','assists':'z_ast_','turnovers':'z_tov','steals':'z_stl_','blocks':'z_blk_','rebounds':'z_reb_','fouls':'z_pf_','minutes share':'z_share','team strength':'z_str_','height (3.3 in)':'z_ht','weight for height (18 lb)':'z_bmi','recruiting rank':'z_rec','a year older than classmates':'age0'}
    fe=list(I.values())+['rec_known','big','guard']; pl=f.player_id.unique(); pos=set(f[f.t1.notna()].player_id); rng=np.random.default_rng(3); out={}
    for t in ('t1','t1000'):
        B=[]
        for b in range(41):
            neg=np.array([p for p in pl if p not in pos]); ps=np.array(sorted(pos))
            if b==0: sm=pd.Series(1.,index=pl)
            else:
                c1=np.unique(rng.choice(ps,len(ps)),return_counts=True); k=int(len(neg)*.3); c2=np.unique(rng.choice(neg,k),return_counts=True)
                sm=pd.concat([pd.Series(c1[1].astype(float),index=c1[0]),pd.Series(c2[1]/.3,index=c2[0])])
            d=f[f.player_id.isin(sm.index)]; w=d.w_age.values*d.player_id.map(sm).values
            m=Hz(fe).fit(d,t,LASTNBA,w); e=f[f.y>=2019]; p0=m.cum(e,5); e=e[p0>=.02]; p0=p0[p0>=.02]; L0=np.log(p0/(1-p0)); r=[]
            for v in I.values():
                x=e.copy(); x[v]=x[v]+1; p=m.cum(x,5); r.append(np.average(np.log(p/(1-p))-L0,weights=p0))
            B.append(r)
        B=np.exp(np.array(B)); out[t]={k:[round(B[0,i],2)]+np.percentile(B[1:,i],[2.5,97.5]).round(2).tolist() for i,k in enumerate(I)}
        print(t); [print('  %-36s x%.2f (%.2f to %.2f)'%(k,*v)) for k,v in sorted(out[t].items(),key=lambda z:-abs(np.log(z[1][0])))]
    # plain counts: same rating, different class
    g=f[(f.y<=2019)].copy(); g=load('full'); g=g[(g.y<=2019)&(g.share>=.25)]; g['band']=pd.cut(g.prtg,[-99,0,2,4,6,8,99]); tb=g.groupby(['band','cg']).agg(n=('y','size'),any_=('t1',lambda v:v.notna().mean()),k=('t1000',lambda v:v.notna().mean())).round(3)
    print(tb.to_string()); out['rating_by_class']=[[str(i[0]),int(i[1])]+r.tolist() for i,r in tb.iterrows()]; save('nba_why',out)
lg=lambda p:np.log(np.clip(p,1e-6,1-1e-6)/(1-np.clip(p,1e-6,1-1e-6)))   # log-odds
def cx(p,fr):
    L=np.clip(lg(np.asarray(p)),-9,5); u=np.maximum(L,-.5)+.5; return np.column_stack([L,u,u*(1-fr)])
def platt(p,o,fr):
    """the raw model is too sure at the top, above all for men who came back to school; four numbers pull it in"""
    m=LogisticRegression(C=.01).fit(cx(p,np.asarray(fr)),o); return [float(m.intercept_[0])]+m.coef_[0].tolist()
def ap(p,ab,fr): return 1/(1+np.exp(-(ab[0]+cx(p,np.asarray(fr))@np.array(ab[1:]))))
def calib():
    """learned on test seasons 2017-18 to 2019-20, checked on 2020-21 to 2023-24; the final numbers use all seven"""
    out={}
    for t in ('t1','t1000'):
        R=pd.read_parquet(D+f'test_{t}.parquet'); R=R[R.december.notna()]
        for c in ('model','december'):
            tr=R[R.y<=2019]; te=R[R.y>=2020]; ab=platt(tr[c],tr.o,tr.cg==1); q=ap(te[c],ab,te.cg==1); g=te.assign(q=q).groupby(pd.cut(q,[0,.01,.03,.1,.25,.5,.75,1.01])).agg(n=('o','size'),said=('q','mean'),was=('o','mean'))
            print(t,c,'a,b',np.round(ab,3),'raw',scores(te.o,te[c],None,te.y),'| pulled in',scores(te.o,q,None,te.y)); print(g.round(3).T.to_string())
            out[t+'_'+c]=dict(final=platt(R[c],R.o,R.cg==1),exp_raw=float(te[c].sum()),check=[[str(i)]+r.tolist() for i,r in g.iterrows()],exp=float(q.sum()),act=int(te.o.sum()))
    save('nba_calibration',out)
def now():
    from cbb import teams
    cal=json.load(open(HERE+'numbers.json'))['nba_calibration']; a,df=dec(); cur=a[a.y==2026].copy(); tr=a[a.y<2026]; ta=tr[tr.w_age>0]; A=cur.age.notna().values
    G={'play':['z_'+k for k in BOX]+['z_p'],'role':['z_share','z_start','z_lmin','z_share_L','m1','p1'],'recruiting':['z_rec','z_rec_h0','z_rec_h1.5','z_rec_h2.5'],'size':['z_ht','z_bmi','z_htpos'],'level':['z_str_','z_opp','z_str__h0','z_str__h1.5']}
    for t in ('t1','t1000'):
        m0=Hz(df).fit(tr,t,LASTNBA); m1=Hz(df+['age0']).fit(ta,t,LASTNBA,ta.w_age)
        f=lambda d:ap(np.where(A,m1.cum(d,H),m0.cum(d,H)),cal[t+'_december']['final'],d.cg==1)
        raw=lambda d:np.clip(lg(np.where(A,m1.cum(d,H),m0.cum(d,H))),-9,9)
        cur['p_'+t]=f(cur); cur['alt_'+t]=m0.cum(cur,H)
        if t=='t1000':
            for k,v in G.items():
                x=cur.copy(); x[[c for c in v if c in df]]=0.0; cur['d_'+k]=raw(cur)-raw(x)
            x=cur.copy(); x['age0']=0.0; cur['d_age']=raw(cur)-raw(x)
            x=cur.copy(); x['cg']=3; cur['d_class']=raw(cur)-raw(x)
    cur['p_t1000']=np.minimum(cur.p_t1000,cur.p_t1); tn=teams('2026-27').set_index('id').name
    cur['tname']=cur.team_id.map(tn); cur.to_parquet(D+'now.parquet')
    KD=['d_play','d_role','d_recruiting','d_size','d_level','d_class','d_age']; k=cur[cur.p_t1>=.005].sort_values('p_t1000',ascending=False)
    J=dict(season='2026-27',through='2026-12-23',games_through='Dec 23',minimum='20 minutes against D1',cols=['id','team','any','reg','drivers'],drivers=[x[2:] for x in KD],
      note='any = chance in % he plays an NBA regular-season minute within 8 seasons; reg = 1,000+ NBA minutes. drivers = push on reg, in tenths of log-odds against an average rotation player (class: against a junior; age: against a typical man in his class, 0 when his age is not on file). Players not listed but with 20+ minutes are under 0.5%.',
      players=[[r.player_id,r.team_id,round(100*r.p_t1,1),round(100*r.p_t1000,1),[int(round(10*getattr(r,x))) for x in KD]] for r in k.itertuples()],
      rated=int(len(cur)),age_unknown=int((~A).sum()))
    json.dump(J,open(HERE+'nba_chance.json','w'),separators=(',',':')); print('json rows',len(k),'expected any',round(cur.p_t1.sum()),'regular',round(cur.p_t1000.sum()),'of',len(cur))
    save('nba_now',dict(rated=len(cur),exp_any=cur.p_t1.sum(),exp_reg=cur.p_t1000.sum(),top=[[r.player,r.tname,r.cls,round(r.p_t1,3),round(r.p_t1000,3)] for r in k.head(40).itertuples()]))
    c=['player','tname','cls','age','ht','ppg','rr','p_t1','p_t1000']+KD
    for q,n in (("cg==1",14),("cg==2",10),("cg==3",10),("cg==4",10)): print(cur.query(q).nlargest(n,'p_t1000')[c].round(2).to_string())
    big=cur.nlargest(25,'ppg'); print('big scorers',[(r.player,r.tname,round(r.ppg,1),round(r.p_t1,2)) for r in big.itertuples()])
def second():
    """second calculation, by other code: outcomes from the site's NBA page file (who appears in a season, minutes from games x mpg not used),
    top-100 hit rate and AUC with library calls, and a different kind of model (boosted trees) for the current list"""
    import gzip
    from collections import defaultdict
    seen=defaultdict(set); d=json.load(open('/home/user/western-conference-elitists/public/savant-data.json'))['data']
    for s,x in d.items():
        for p in x['players']: seen[str(p['id'])].add(int(s[:4]))
    R=pd.read_parquet(D+'test_t1.parquet'); R=R[R.december.notna()].copy(); R['o2']=[int(n==n and any(y<v<=LASTNBA for v in seen.get(str(int(n)),()))) for n,y in zip(R.nba_id,R.y)]
    r={'outcome_agree':float((R.o==R.o2).mean()),'outcomes_differ':int((R.o!=R.o2).sum()),'n':len(R)}
    for c in ('model','december','rating','recruit','ppg'): r[c]=dict(top100=float(R[R.groupby('y')[c].rank(ascending=False,method='first')<=100].groupby('y').o2.mean().mean()),auc=float(np.mean([roc_auc_score(x.o2,x[c]) for _,x in R.groupby('y')])))
    a,df=dec(); tr=a[a.y<2026]; cur=a[a.y==2026]; n=pd.read_parquet(D+'now.parquet').set_index('player_id')
    for t in ('t1','t1000'):
        q=np.nan_to_num(Hz(df,kind='gbm').fit(tr[(tr.t1.notna())|(np.random.default_rng(0).random(len(tr))<.4)],t,LASTNBA).cum(cur,H)); b=n.loc[cur.player_id,'p_'+t].values
        r['trees_'+t]=dict(rank_corr=float(pd.Series(q).corr(pd.Series(b),method='spearman')),top50_shared=int(len(set(np.argsort(-q)[:50])&set(np.argsort(-b)[:50]))))
    print(json.dumps(r,indent=0)); save('nba_second',r)
def ablate():
    """does each stat help on classes the model never saw? leave one out, three test seasons, log-loss change x 10,000 (above 0 = it helps)"""
    f=load('full'); ready(f); I=['z_usg','z_fg2','z_fg3','z_ft','z_r3','z_ftr','z_ast_','z_tov','z_stl_','z_blk_','z_reb_','z_pf_','z_share','z_str_','z_ht','z_bmi','z_rec']; o=['rec_known','big','guard']; from sklearn.metrics import log_loss
    f=f[(f.share>=.25)]; out={}
    P={k:[] for k in ['all']+I}; O=[]
    for y in (2017,2019,2021):
        te=f[f.y==y]; tr=f[f.y<y]; O.append(((te.t1-te.y)<=LASTNBA-y).astype(int).values)
        for k in P: P[k].append(Hz([x for x in I if x!=k]+o).fit(tr,'t1',y).cum(te,LASTNBA-y))
    O=np.concatenate(O); L={k:-(O*np.log(np.concatenate(v).clip(1e-6))+(1-O)*np.log((1-np.concatenate(v)).clip(1e-6))) for k,v in P.items()}; rng=np.random.default_rng(0); n=len(O)
    for k in I:
        d=(L[k]-L['all'])*1e4; b=[d[rng.integers(0,n,n)].mean() for _ in range(500)]; out[k]=[round(d.mean(),2)]+np.percentile(b,[2.5,97.5]).round(2).tolist()
    print(json.dumps(dict(sorted(out.items(),key=lambda z:-z[1][0])))); save('nba_ablate',out)
if __name__=='__main__':
    for k in sys.argv[1:]: globals()[k]()
