"""Idea 3, the tests. Even games = the forecast said within 15 points (in mismatches everyone's bench plays, so who sat says little)."""
from without import *
Q=pd.read_parquet(W+'lines.parquet'); R=pd.read_pickle(W+'allgames.pkl').set_index('gid'); R=R[R.season.isin(SE)]
b=Q[(Q.sh>0)&(Q.gid!='now')&Q.emb.between(.05,.5)]; b=(b.r*b.emb).groupby([b.gid,b.team]).sum()/b.emb.groupby([b.gid,b.team]).sum()      # the bench that did play tonight: its average rating
a=absent(Q); a['bench']=b.reindex(pd.MultiIndex.from_frame(a[['gid','team']])).values; a['bench']=a.bench.fillna(b.mean()); a['gap']=(a.r-a.bench)*a.emb*.68
g=a.groupby(['gid','team']).agg(worth=('worth','sum'),lost=('emb','sum'),gap=('gap','sum'),n=('pid','size'),top=('gap','max'))
for c in g.columns: h,w=[g[c].reindex(pd.MultiIndex.from_arrays([R.index,R[s]])).fillna(0).values for s in ('h','a')]; R[c+'_h'],R[c+'_a'],R[c]=h,w,h-w
R['even']=R.pred.abs()<15; ln=-pd.to_numeric(R.spread,errors='coerce'); ln=ln.where(ln.abs()<60); ln=ln.where(~((ln+R.pred).abs()<(ln-R.pred).abs()-6),-ln); R['el']=ln-R.pred
def fit(x,cols,y='e',n=1000,seed=0):
    """least squares, interval by home team-season"""
    k=x.season+x.h; u,ix=np.unique(k,return_inverse=True); A=x[cols].values.astype(float); y=x[y].values.astype(float); p=len(cols); XX=np.zeros((len(u),p,p)); Xy=np.zeros((len(u),p)); np.add.at(XX,ix,A[:,:,None]*A[:,None,:]); np.add.at(Xy,ix,A*y[:,None]); b=np.linalg.solve(XX.sum(0),Xy.sum(0)); rng=np.random.default_rng(seed); B=[]
    for _ in range(n): w=np.bincount(rng.integers(0,len(u),len(u)),minlength=len(u)).astype(float); B.append(np.linalg.solve(np.tensordot(w,XX,1),w@Xy))
    return b,np.quantile(B,.025,0),np.quantile(B,.975,0)
sh=lambda f,cols: '; '.join(f'{c} {b:+.2f} [{l:+.2f}, {h:+.2f}]' for c,b,l,h in zip(cols,*f))
ci=lambda v: f'{v.mean():+.2f} +- {1.96*v.std()/np.sqrt(len(v)):.2f}'
if __name__=='__main__':
    TR,TE=R.season.isin(TRAIN),R.season.isin(TEST); M=['worth','lost']; E=R.even
    for nm,k in (('learn (to 2020-21), all games',TR),('check (2021-22 on), all games',TE),('learn, even games',TR&E),('check, even games',TE&E)): print(nm,int(k.sum()),'|',sh(fit(R[k],M),M),'| gap to the bench:',sh(fit(R[k],['gap']),['gap']),'| gap and minutes:',sh(fit(R[k],['gap','lost']),['gap','lost']))
    z=R[E&R.el.notna()]; print('closing line against our forecast, even games:',len(z),sh(fit(z,M,'el'),M),'| gap',sh(fit(z,['gap'],'el'),['gap'])); print('by season, even games:',{s:sh(fit(R[E&(R.season==s)],M,n=200),M) for s in SE})
    print('mismatches: ',sh(fit(R[~E&TR],M),M),'| check',sh(fit(R[~E&TE],M),M))
    # out of sample: learned to 2020-21, judged after
    B={c:fit(R[TR&E],list(c),n=2)[0] for c in (('worth','lost'),('gap',),('lost',),('n',))}; t=R[TE&E]; e=t.e.values; e0=e
    def gain(p,q,mask,n=3000):
        d=((e-q)**2-(e-p)**2)[mask]; k=(t.season+t.h).values[mask]; u,ix=np.unique(k,return_inverse=True); s=np.bincount(ix,d); c=np.bincount(ix); i=np.random.default_rng(1).integers(0,len(u),(n,len(u))); v=s[i].sum(1)/c[i].sum(1); return f'{d.mean():+.2f} [{np.quantile(v,.025):+.2f}, {np.quantile(v,.975):+.2f}] (games {mask.sum()}, squared miss {(e[mask]**2).mean():.0f})'
    P={c:t[list(c)].values@B[c] for c in B}; any_=((t.n_h+t.n_a)>0).values; big=(np.maximum(t.top_h,t.top_a)>=3).values
    for c in P: print('squared miss cut against no adjustment,',c,'| any regular out',gain(P[c],0*e,any_),'| a man 3+ points better than the bench out',gain(P[c],0*e,big))
    print('ratings on top of minutes only:',gain(P[('worth','lost')],P[('lost',)],any_),'| big men',gain(P[('worth','lost')],P[('lost',)],big))
    # one side short, what we said against what happened
    c=B[('worth','lost')]; L=pd.concat([R[(R['n_'+s]>0)&(R['n_'+o]==0)].assign(ef=lambda x:x.e*sg,elf=lambda x:x.el*sg,**{k:(lambda x,k=k:x[k+'_'+s]) for k in ('worth','lost','gap','n','top')},tm=lambda x:x[s]) for s,o,sg in (('h','a',1),('a','h',-1))]); L['said']=L.worth*c[0]+L.lost*c[1]; L=L[L.even]
    for nm,x in (('check seasons',L[L.season.isin(TEST)]),('one man out only, check seasons',L[L.season.isin(TEST)&(L.n==1)]),('one man out only, all seasons',L[L.n==1])):
        print(nm)
        for lo,hi in ((-.5,9),(-1,-.5),(-1.5,-1),(-2,-1.5),(-3,-2),(-4,-3),(-15,-4)):
            q=x[(x.said>=lo)&(x.said<hi)]; 
            if len(q)>15: print(f'   said {q.said.mean():+.1f}: happened {ci(q.ef)} ({len(q)} games); the closing line {ci(q.elf.dropna())}')
    # each team's best man
    q=Q[Q.season.isin(SE)&Q.r.notna()&(Q.emb>=MINSH)&(Q.bgp>=MINGP)&(Q.k>=MINGP)&(Q.gid!='now')]; best=q.loc[(q.r*q.emb).groupby([q.gid,q.team]).idxmax(),['gid','team','pid','r','emb','sh','season']]; o=best[best.sh==0].merge(L.reset_index()[['gid','tm','ef','elf','said','worth','n']],left_on=['gid','team'],right_on=['gid','tm']); print('team games',len(best),'best man out in',int((best.sh==0).sum()))
    for nm,x in (('all',o),('check seasons',o[o.season.isin(TEST)]),('worth 3+ points',o[o.r*o.emb*.68>=3]),('worth 3+, check seasons',o[(o.r*o.emb*.68>=3)&o.season.isin(TEST)])): print('  best man out,',nm,len(x),'said',round(x.said.mean(),2),'happened',ci(x.ef),'| line',ci(x.elf.dropna()))
    x=L[(L.n==1)&(L.gap>=3)]; y=x[x.season.isin(TEST)]; [print('  one man out, 3+ points better than the bench,',nm,len(z),'gap',round(z.gap.mean(),2),'happened',ci(z.ef),'| line',ci(z.elf.dropna())) for nm,z in (('all',x),('check seasons',y))]
    # with and without splits so far this season
    al=pd.concat([R[['season','h','date','e','even']].rename(columns={'h':'team'}),R[['season','a','date','e','even']].assign(e=-R.e).rename(columns={'a':'team'})]).reset_index().set_index(['gid','team']); w=Q[(Q.gid!='now')&(Q.bgp>=MINGP)&Q.pid.isin(a.pid)][['season','gid','team','pid','k','sh']].copy(); w['ef']=al.e.reindex(pd.MultiIndex.from_frame(w[['gid','team']])).values; w['ev']=al.even.reindex(pd.MultiIndex.from_frame(w[['gid','team']])).values; w=w.dropna(subset=['ef']).sort_values(['season','team','pid','k']); w['on']=(w.sh>0)*1.
    ky=[w.season,w.team,w.pid]
    for f,v in (('n1',w.on),('s1',w.on*w.ef),('n0',1-w.on),('s0',(1-w.on)*w.ef)): w[f]=v.groupby(ky).cumsum()-v
    a2=a.merge(w[['gid','team','pid','n1','s1','n0','s0','ef','ev']],on=['gid','team','pid']); a2=a2[a2.ev.astype(bool)]; a2['said']=a2.worth*c[0]+a2.emb*c[1]; a2['tot']=a2.groupby(['gid','team']).said.transform('sum'); a2['cnt']=a2.groupby(['gid','team']).pid.transform('size'); a2=a2[(a2.cnt==1)]
    for m in (2,4,6):
        x=a2[(a2.n0>=m)&(a2.n1>=m)]; sp=x.s0/x.n0-x.s1/x.n1; z=x.ef; print(f'splits: {m}+ games with and without, {len(x)} later games out: squared miss no change {(z**2).mean():.1f}, rating {((z-x.said)**2).mean():.1f}, split {((z-sp)**2).mean():.1f}; r of the split with what happened {np.corrcoef(sp,z)[0,1]:.3f}, of the rating {np.corrcoef(x.said,z)[0,1]:.3f}; best share of the split to believe {(sp*z).sum()/(sp**2).sum():.2f} +- {1.96*z.std()/np.sqrt((sp**2).sum()):.2f}')
    a2.to_pickle(W+'one_out.pkl')
