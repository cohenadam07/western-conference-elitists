"""Idea 1: re-rank the freshman class. Recruiting rank, a December re-rank, and the two together, graded on later seasons."""
from base import *
N=pd.read_pickle(OUT+'N.pkl'); rng=np.random.default_rng(1); out={}
N['fresh']=(N.cls=='Fr')&(N.first_y==N.y); f=N[N.fresh&~N.y.isin([2009])].copy()
f['lr']=-np.log(f.rr.fillna(700).clip(1)); f['ranked']=f.rr.notna()*1.; f['n']=f.poss.fillna(0); f['value']=f.value.fillna(0)
# how well does the ranking order a class (men who played), at the end of year one and at their best college season
C=N[N.y>=2010]; best=C[C.mins>=300].groupby('id').rate.max(); bv=C.groupby('id').value.max(); f['best']=f.id.map(best); f['bestv']=f.id.map(bv)
sp=lambda a,b:float(spearmanr(a,b)[0])
def byclass(d,x,t): return float(np.average([sp(v[x],v[t]) for _,v in d.groupby('y')],weights=[len(v) for _,v in d.groupby('y')]))
def boot(d,fn,n=1000):
    g=[v for _,v in d.groupby('y')]; r=[]
    for _ in range(n):
        s=[v.iloc[rng.integers(0,len(v),len(v))].assign(y=i) for i,v in enumerate(g)]; r.append(fn(pd.concat(s)))
    return [round(float(q),3) for q in np.quantile(r,[.025,.975])]
P=f[(f.y>=2013)&(f.y<=2025)]; t100=P[P.rr<=100]
for nm,d,t in [('top100_vs_freshman_rating',t100[t100.mins>=200],'rate'),('top100_vs_freshman_value',t100,'value'),('ranked_vs_freshman_rating',P[(P.rr.notna())&(P.mins>=200)],'rate'),
   ('top100_vs_best_college_rating_classes_to_2022',t100[(t100.y<=2022)&t100.best.notna()],'best'),('top100_vs_rating_so_far_dec',t100[t100.dmins>=100],'now')]:
    out[nm]=dict(r=round(byclass(d,'lr',t),3),ci=boot(d,lambda x:byclass(x,'lr',t),400),n=len(d))
for t,k in (('value','value'),('rate','rate')):
    q=P[(P.mins>=(300 if t=='rate' else 0))]; out['of_top25_freshmen_by_'+k]={b:round(100*float(np.mean([m(v.nlargest(25,t).rr).mean() for _,v in q.groupby('y')]))) for b,m in {'top10 recruits':lambda r:r<=10,'11-25':lambda r:(r>10)&(r<=25),'26-50':lambda r:(r>25)&(r<=50),'51-100':lambda r:(r>50)&(r<=100),'101+':lambda r:r>100,'unranked':lambda r:r.isna()}.items()}
print(json.dumps(out,indent=0))
# the blend: fit on earlier classes, graded on each later one
f['i']=f.lr*(1/np.sqrt(f.dmins.fillna(0)+50))*10
A=f[(f.dmins>=100)].copy(); BL=['now','lr']; Bi=['now','lr','ranked','dshare','i']
class LS:
    def __init__(s,c): s.c=c
    def fit(s,d,t): X=np.column_stack([np.ones(len(d))]+[d[k] for k in s.c]); s.b=np.linalg.lstsq(X,d[t].values.astype(float),rcond=None)[0]; return s
    def p(s,d): return np.column_stack([np.ones(len(d))]+[d[k] for k in s.c])@s.b
T={'rest':lambda d:d[d.rest.notna()&(d.rmins>=150)],'rate':lambda d:d[d.rate.notna()&(d.mins>=300)],'rate1':lambda d:d[d.rate1.notna()&(d.mins1>=300)],'best':lambda d:d[d.best.notna()]}
MD={'recruiting':['lr','ranked'],'december':['now'],'both':BL,'both+':Bi}
G={}
for t,ok in T.items():
    a=ok(A); a=a[a.y<=(2025 if t in('rest','rate') else 2024 if t=='rate1' else 2022)]; R_=[]
    for y in range(2017,int(a.y.max())+1):
        lag=y if t in('rest','rate') else y-1 if t=='rate1' else y-3
        tr=a[a.y<lag] if (a.y<lag).any() else None
        if tr is None or len(tr)<300: continue
        te=a[a.y==y].copy()
        for m,c in MD.items(): te['p_'+m]=LS(c).fit(tr,t).p(te)
        R_.append(te)
    G[t]=pd.concat(R_)
    for pool,m0 in {'all freshmen':lambda d:d,'top 100 recruits':lambda d:d[d.rr<=100]}.items():
        g=m0(G[t]); r={'n':len(g),'classes':g.y.nunique()}
        for m in MD:
            r[m]=dict(rank_r=round(byclass(g,'p_'+m,t),3),miss=round(float((g['p_'+m]-g[t]).abs().mean()),2),top25=round(float(np.mean([len(set(v.nlargest(25,'p_'+m).id)&set(v.nlargest(25,t).id)) for _,v in g.groupby('y')])),1))
        top=lambda d,m:float(np.mean([v[t].values[np.argsort(-v['p_'+m].values)[:25]].mean() for _,v in d.groupby('y')]))
        r['top25_avg']={m:round(top(g,m),2) for m in MD}
        r['both_minus_dec']=boot(g,lambda d:byclass(d,'p_both',t)-byclass(d,'p_december',t),300); r['both_minus_rec']=boot(g,lambda d:byclass(d,'p_both',t)-byclass(d,'p_recruiting',t),300); r['dec_minus_rec']=boot(g,lambda d:byclass(d,'p_december',t)-byclass(d,'p_recruiting',t),300)
        out.setdefault('test_'+t,{})[pool]=r; print(t,pool,json.dumps(r))
# the blend's weights, all finished classes; by minutes so far
W={}
for t in T:
    a=T[t](A); a=a[a.y<=2025]; b=LS(BL).fit(a,t).b; W[t]=[round(float(x),3) for x in b]
    bs=[LS(BL).fit(a.iloc[rng.integers(0,len(a),len(a))],t).b[1:] for _ in range(300)]; W[t+'_ci']=np.quantile(bs,[.025,.975],axis=0).round(3).T.tolist()
    W[t+'_top100']=[round(float(x),3) for x in LS(BL).fit(a[a.rr<=100],t).b]
out['weights_const_now_log(1/rank)']=W; print(W)
json.dump(out,open(OUT+'i1.json','w')); f.to_pickle(OUT+'fresh.pkl')
