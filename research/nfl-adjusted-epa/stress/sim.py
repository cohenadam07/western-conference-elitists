from common import *
k=sys.argv[1]; reps=int(sys.argv[2]); worlds=sys.argv[3].split(',')
x,h,m,yl0=pickle.load(open('h_%s.pkl'%k,'rb')); c0,p0,e0,l0=pickle.load(open('base_%s.pkl'%k,'rb'))
slope=spec.LINE[k][1]; y0=x.epa_.values.astype(float)
l0=sum(l0.values()) if isinstance(l0,dict) else l0; resid=(y0-l0)-(y0-l0).mean()-h.X@e0
rhs(m,yl0); em=m.fit(sorted(m.gram)); residm=yl0-m.X@em
seas=x.season.values; idx={s:np.where(seas==s)[0] for s in np.unique(seas)}
own=['QB','QBs','t:QB'] if k=='pass' else ['ME','MEs']
parts=spec.PARTS[k]
def draw(o,scale,rng):
    b=np.zeros(o.X.shape[1]); e=e0 if o is h else em; sp_=spec.SPREAD[o.model]
    for n in o.names:
        s=o.at[n]
        b[s]=e[s]*(1 if n[:2]=='c:' or n in('t:QB',) else scale) if n[1:2]==':' else rng.normal(0,sp_[n]*(1 if n in own+['GAME'] else scale),s.stop-s.start)
    return b
def avg_with(o,blk,v):   # what each man's plays had for v
    X=o.X[:,o.at[blk]]; w=np.asarray(X.sum(0)).ravel(); return (X.T@v)/np.maximum(w,1)
def center(t): 
    q=pd.DataFrame(t); reg=(x.season_type=='REG').values; q=q[reg]; g=q.groupby(seas[reg]); q=q-g.transform('mean')
    return q.groupby([x.who.values[reg],seas[reg]]).mean()
for w in worlds:
    R=[]
    for r in range(reps):
        rng=np.random.default_rng(1000*r+sum(map(ord,w)))
        scale={'none':0.,'half':.5,'as built':1.,'double':2.,'friends':1.}[w]
        b,bm=draw(h,scale,rng),draw(m,scale,rng)
        if w=='friends':  # good men get good company: each teammate family leans toward the man's own quality
            v=sum(h.part(b,o) for o in own)
            for o,blk in(((h,'SK'),(m,'OL')) if k=='pass' else ((m,'SK'),(m,'OL'))):
                a=avg_with(o,blk,v); s=o.at[blk]; a=a/a.std()*b[s].std(); sign=-1 if (o is m and k=='pass') else 1
                b_=b if o is h else bm; b_[s]=.8*b_[s]+.6*sign*a
        perm=np.concatenate([rng.permutation(i) for i in idx.values()]); q=np.empty(len(x),int); q[np.concatenate(list(idx.values()))]=perm
        bt={p:slope*sum(m.part(bm,o) for o in ns) for p,ns in spec.BLOCKERS[k].items()}; line=sum(bt.values())
        y=h.X@b+line+resid[q]; yl=m.X@bm+residm[q]
        est,_,_=full(h,m,x,k,y,yl)
        true=B.all_parts(h,b,bt,k)
        t=center({**{'e_'+p:est[p] for p in est},**{'t_'+p:true[p] for p in true},'raw':y,'own':sum(h.part(b,o) for o in own)})
        n=x[x.season_type=='REG'].groupby(['who','season']).size().reindex(t.index)
        t=t[n>=(200 if k=='pass' else 100)]; t=t-t.groupby(level=1).transform('mean')
        ep=[c for c in t if c[:2]=='e_']; tp=[c for c in t if c[:2]=='t_']
        t['adj']=t.raw+t[ep].sum(axis=1); t['orc']=t.raw+t[tp].sum(axis=1)
        z={'plain':t.raw.corr(t.own),'adjusted':t.adj.corr(t.own),'perfect':t.orc.corr(t.own),
           'miss_plain':(t.raw-t.own).std(),'miss_adj':(t.adj-t.own).std(),'miss_perf':(t.orc-t.own).std()}
        for p in est:
            if t['t_'+p].std()>1e-9: z['r_'+p]=t['t_'+p].corr(t['e_'+p]); z['s_'+p]=np.polyfit(t['e_'+p],t['t_'+p],1)[0]
        R.append(z)
    R=pd.DataFrame(R); print(k,'|',w,'|',len(t),'player-seasons |',' '.join('%s %.3f'%(a,v) for a,v in R.mean().items()),'| adj>plain in %d/%d'%((R.adjusted>R.plain).sum(),len(R)),flush=True)
