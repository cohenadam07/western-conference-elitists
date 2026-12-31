"""Frozen on moves up to 2023-24. Graded on the classes of 2024-25, 2025-26 and 2026-27 so far."""
from ranges import *; import json
rng=np.random.default_rng(11); D=load(); tr=D[D.y1<=2023].reset_index(drop=True); pr=fit(tr,'prtg',('A',)); r=pd.Series(rating(tr,pr),tr.index); out={}
for s in ALL:
    p=fitall(tr,s,r); out[s]={'k':p['k'],'w':p['w']}
    for nm,ys in (('new',(2024,2025)),('now',(2026,))):
        q=D[D.y1.isin(ys)&(D.move==1)&ok1(D,s)&D[s].notna()]; rq=rating(q,pr); y=q[s+'1'].values.astype(float); b=q[s].values.astype(float)
        C,lo,hi=band(q,s,p,predict(q,s,p,'C',rq)); E={'same':np.abs(b-y),'mean':np.abs(p['b_0'][0]+p['b_0'][1]*b-y),'nodest':np.abs(clip(s,predict(q,s,p,'B',rq))-y),'C':np.abs(C-y)}
        ids,inv=np.unique(q.id.values,return_inverse=True); W=[np.bincount(rng.integers(0,len(ids),len(ids)),minlength=len(ids))[inv] for _ in range(500)]
        o={'n':len(q),**{k:round(float(v.mean()),3) for k,v in E.items()}}
        for k in ('same','mean','nodest'): 
            z=[100*(1-(w@E['C'])/(w@E[k])) for w in W]; o['better_than_'+k]=[round(100*(1-E['C'].mean()/E[k].mean()),1),*[round(float(v),1) for v in np.quantile(z,[.025,.975])]]
        inn=(y>=lo)&(y<=hi); d=(q.C1-q.C0).values; o['cover80']=round(100*inn.mean(),1); o['cover_up']=round(100*inn[d>.5].mean(),1); o['cover_side']=round(100*inn[abs(d)<=.5].mean(),1); o['cover_down']=round(100*inn[d<-.5].mean(),1); o['width']=round(float((hi-lo).mean()),2)
        o['bias']=round(float((y-C).mean()),2); o['bias_up']=round(float((y-C)[d>.5].mean()),2); o['corr']=round(float(np.corrcoef(C,y)[0,1]),2); o['corr_same']=round(float(np.corrcoef(b,y)[0,1]),2); o['n_up']=int((d>.5).sum()); o['up_vs_mean']=round(100*(1-E['C'][d>.5].mean()/E['mean'][d>.5].mean()),1)
        out[s][nm]=o
    o=out[s]['new']; u=out[s]['now']; print(f"{s:7} n{o['n']} same {o['same']} mean {o['mean']} C {o['C']} | vs same {o['better_than_same']} vs mean {o['better_than_mean']} vs nodest {o['better_than_nodest']} | cov {o['cover80']} up {o['cover_up']} side {o['cover_side']} dn {o['cover_down']} w {o['width']} bias {o['bias']}/{o['bias_up']} r {o['corr']}/{o['corr_same']} || now vs mean {u['better_than_mean']} same {u['better_than_same']} cov {u['cover80']} bias {u['bias']}",flush=True)
json.dump(out,open(OUT+'test.json','w'))
