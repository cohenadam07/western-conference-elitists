# plays the model has not seen: each part's size (slope) for the same man in the same season, real and scrambled
from common import *
from validate import cluster_t
k,mode=sys.argv[1:3]
x,h,m,yl=pickle.load(open('h_%s.pkl'%k,'rb')); slope=spec.LINE[k][1]; PT=spec.PARTS[k]
hf=S.half(x.game_id); H=x.season.values+.5*hf; tg=(x.game_id+x.posteam).values
def scramble(o,names,seed=5):
    rng=np.random.default_rng(seed); perm=np.arange(len(x)); rows=pd.Series(np.arange(len(x))).groupby([x.season.values,tg]).apply(lambda v:v.values)
    for s in rows.index.levels[0]:
        g=rows.loc[s]; to=rng.permutation(len(g))
        for a,b in zip(g.values,to): perm[a]=rng.choice(g.iloc[b],len(a))
    cols=[]
    for n in o.names: X=o.X[:,o.at[n]]; cols.append(X[perm] if n in names else X)
    o.X=sp.hstack(cols).tocsr()
def regram(o,ch):
    o.chunk=ch;o.gram={}
    for s in np.unique(ch):
        i=np.where(ch==s)[0];X=o.X[i];o.gram[s]=((X.T@X).tocsr(),X.T@o.y[i])
if mode=='scr':
    scramble(m,('OL','OLs','t:OL')+(('SK','SKs','t:SK') if k=='run' else ())); m.y=yl; regram(m,x.season.values+.5*hf)
    scramble(h,tuple(n for n in('D','DEF','DCALL','t:D','SK','SKs','t:SK','QB','QBs','t:QB') if n in h.at and not(k=='pass' and n in('QB','QBs','t:QB'))))
B.WORKERS=2
SKN=('SK','SKs','t:SK')
if mode in('norec','lyrec'):
    for n in SKN: h.pen[h.at[n]]=1e9
ks=sorted(m.gram); rhs(m,yl); e=B.fits(m,[[q for q in ks if q%1==0],[q for q in ks if q%1]]); bk={p:np.zeros(len(x)) for p in spec.BLOCKERS[k]}
for a in(0,1):
    i=np.where(hf==a)[0]
    for p,ns in spec.BLOCKERS[k].items(): bk[p][i]=slope*sum(m.part(e[1-a],o,i) for o in ns)
t=sum(bk.values()); y=x.epa_.values.astype(float); h.y=(y-t)-(y-t).mean(); regram(h,H)
ks=sorted(h.gram); test=[q for q in ks if q>=2018]
eff=B.fits(h,[[s for s in ks if int(s)<int(q) or(int(s)==int(q) and s!=q)] for q in test])
own=('ME','MEs','QB','QBs','t:QB','CALL','OFF'); own=[o for o in own if not(k=='run' and o in('QB','QBs','t:QB'))]
I,C=[],[]
for q,e in zip(test,eff):
    i=np.where(H==q)[0]; c={p:(bk[p][i] if p in bk else sum(h.part(e,o,i) for o in ns)) for p,ns in PT}; c['def_people']=sum(h.part(e,o,i) for o in('D','DEF','DCALL','t:D')); c['own']=sum(h.part(e,o,i) for o in own); I.append(i);C.append(pd.DataFrame(c))
i=np.concatenate(I);c=pd.concat(C,ignore_index=True);yy=pd.Series(y[i]); g=tg[i]
pickle.dump((i,c),open('hold_%s_%s.pkl'%(k,mode),'wb'))
ps=[p for p,_ in PT]
def reg(cc,yv,g):
    X=cc.values;b=np.linalg.lstsq(X,yv,rcond=None)[0];r=yv-X@b;G=pd.DataFrame(X*r[:,None]).groupby(g).sum().values;V=np.linalg.inv(X.T@X);return b,np.sqrt(np.diag(V@(G.T@G)@V))
s=x.season.values[i];w=x.who.values[i]
for nm,key in(('everyone',[s]),('same man, same season',[w,s])):
    X=c[ps+(['own'] if nm=='everyone' else [])]; X=X-X.groupby(key).transform('mean'); X=X.loc[:,X.std()>1e-9]; Y=(yy-yy.groupby(key).transform('mean')).values
    b,se=reg(X,Y,g); print(k,mode,nm,'|',' '.join('%s %.2f±%.2f'%(p,a,q) for p,a,q in zip(X,b,se)))
cc=c[ps+['own']]-c[ps+['own']].groupby(s).transform('mean'); Y=(yy-yy.groupby(s).transform('mean')).values; res=Y-cc.sum(axis=1).values
for p in ps: l=(res+cc[p].values)**2-res**2; print('   ',p,'sd over a man-season %.4f'%cc[p].groupby([w,s]).mean()[pd.Series(1,index=cc.index).groupby([w,s]).sum()>100].std(),'lost %.4f%% t %.1f'%(100*l.mean()/Y.var(),cluster_t(l,g)))

print(k,mode,'unseen plays, all of the model: %.4f%% explained'%(100*(1-(res**2).mean()/Y.var())))
