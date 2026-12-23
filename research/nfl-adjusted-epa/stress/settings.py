from common import *
k=sys.argv[1]
x,h,m,yl=pickle.load(open('h_%s.pkl'%k,'rb')); PT=[p for p,_ in spec.PARTS[k]]; base_=dict(spec.LINE)
def adj(p):
    c=B.cards(x,p); c=c[c.n>=(200 if k=='pass' else 100)].set_index(['who','season']); return c.raw+c[PT].sum(axis=1),c.raw
pen0,pm0=h.pen.copy(),m.pen.copy()
def go(mult,mm=1,ls=1):
    h.pen=pen0.copy();m.pen=pm0.copy()
    for o,f in((h,mult),(m,dict({n:v for n,v in mult.items() if k=='run' and n in('SK','SKs')},**({} if mm==1 else {n:mm for n in m.names if n[1:2]!=':'})))):
        for n,v in f.items():
            if n in o.at:o.pen[o.at[n]]/=v*v
    a,b=base_[k];spec.LINE[k]=(a,b*ls)
    r=adj(full(h,m,x,k,x.epa_.values,yl)[0]);spec.LINE[k]=(a,b);return r
b0,raw=go({}); rk=lambda s:s.groupby(level=1).rank(ascending=False)
T=[n for n in h.names if n[1:2]!=':' ]; D_=['D','DEF','DCALL']
V=[('defense half as free',dict.fromkeys(D_,.5)),('defense twice as free',dict.fromkeys(D_,2)),('teammates half',dict.fromkeys(['SK','SKs'],.5)),('teammates twice',dict.fromkeys(['SK','SKs'],2)),
 ('himself half',dict.fromkeys(['ME','MEs','QB','QBs'],.5)),('himself twice',dict.fromkeys(['ME','MEs','QB','QBs'],2)),('everyone half',dict.fromkeys(T,.5)),('everyone twice',dict.fromkeys(T,2))]
L=[(n,v,1,1) for n,v in V]+[('line price half',{},1,.5),('line price x1.5',{},1,1.5),('line ratings twice as free',{},2,1),('no pay/draft/record',dict.fromkeys(['t:SK','t:D','t:QB'],1e-3),1,1)]
print(k,'plain against adjusted: corr %.3f, typical rank move %.1f'%(raw.corr(b0),(rk(raw)-rk(b0)).abs().mean()),flush=True)
for n,v,a,l in L:
    q,_=go(v,a,l); d=(q-q.groupby(level=1).transform('mean'))-(b0-b0.groupby(level=1).transform('mean')); r=(rk(q)-rk(b0)).abs()
    print(k,n,'| corr %.4f, typical change %.4f, largest %.3f, rank moves %.1f on average, %d at most'%(q.corr(b0),d.abs().mean(),d.abs().max(),r.mean(),r.max()),flush=True)
