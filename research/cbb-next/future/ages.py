"""Round six: juniors' and seniors' own terms in the pull, and what an age is worth, real or a stand-in. (python3 ages.py WORK, the freeze's folder; about 25 minutes)
Springs and winters 2018 to 2024, every season by the seasons before it, the pull by the other seasons. Gains are log loss per 10,000 men, [95%] by resampling men; "seasons": how many of 7 were better.
Ages are scored on men with a birthday on file, each man who never made it standing for those like him without (next_freeze.age_weight)."""
import os,sys; import numpy as np,pandas as pd
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,os.path.join(HERE,'../../../pipeline/college')); W=sys.argv[1]
import next_freeze as Z, next_players as P
from sklearn.linear_model import LogisticRegression as LR
Y,F,rg=range(2017,Z.LAST-1),P.NBA+['age0'],np.random.default_rng(0); loss=lambda o,p:-1e4*(o*np.log(p)+(1-o)*np.log(1-p))
def old_weight(a):
    nba=a.t1.notna(); c=a.age.notna().astype(float).where(~nba).groupby([a.y,a.cg,pd.cut(a.mins,[0,300,800,9999]).cat.codes,a.rr.notna()]).transform('mean'); return np.where(a.age.isna(),0,np.where(nba,1,1/c.clip(lower=.05)))
def say(name,e,d):
    g=pd.DataFrame(dict(e=np.asarray(e),k=d.player_id.values)).groupby('k').e.agg(['sum','size']).values; b=[(lambda x:x[0]/x[1])(g[rg.integers(0,len(g),len(g))].sum(0)) for _ in range(1000)]; s=pd.Series(np.asarray(e)).groupby(d.y.values).mean(); print(f'   {name:44s} {np.mean(e):+5.1f} [{np.quantile(b,.025):+.1f}, {np.quantile(b,.975):+.1f}], better in {(s>0).sum()} of {len(s)}')
def pull(d,upper,raws):      # each season by the pull the other seasons' base chances give
    out=[np.zeros(len(d)) for _ in raws]
    for y in Y:
        i=(d.y==y).values; m=LR(C=.01).fit(P.pull_x(d.base[~i],d.cg[~i],upper),d.o[~i])
        for o,r in zip(out,raws): o[i]=m.predict_proba(P.pull_x(d[r][i],d.cg[i],upper))[:,1]
    return out
pro,bio,full=Z.outcomes(W),P.bios(Z.PAST),Z.lines_at('end')[1]; ht=bio.assign(z=(bio.ht-77)/3.3).groupby('pos').z.mean().round(4).to_dict()
b=bio[bio.age.notna()&(bio.smin>=20)]; late=(b.age-18.3-b.ci).round()>=1; s=(100*b.age).round()%100==30; r=late.groupby([s,b.ci.clip(1,4)]).mean(); keep=(r[True]/r[False]); print('a year or more behind his class: birthdays',r[False].round(2).to_dict(),'stand-ins',r[True].round(2).to_dict())
filed=bio.set_index(['player_id','y']).age
for cut in P.CUTS:
    a=P.table(Z.lines_at(cut)[1],full,bio,ht).merge(pro,on='player_id',how='left'); a=a[~(a.t1<=a.y)].reset_index(drop=True); fin=full[full.mins>=50][['player_id','y']].assign(ok=1); a=a.merge(fin,on=['player_id','y'],how='left')
    u=P.USUAL[a.cg]; was=a.assign(age=filed.reindex(pd.MultiIndex.from_frame(a[['player_id','y']])).values); was['age0']=(was.age-u).fillna(0).clip(-1.5,2.5); years=(was.age-18.3-was.ci).round(); as_=lambda q,x:q.assign(age0=np.nan_to_num(np.asarray(x,float)).clip(-1.5,2.5))
    for t,k in (('t1','plays'),('t1000','lasts')):
        O=[]
        for y in Y:
            i,j=(a.y<y).values,((a.y==y)&a.ok.notna()).values; tr,q=a[i].reset_index(drop=True),a[j]; n=Z.LAST-y; B=Z.hazard(tr,P.NBA,t,y-1); w=Z.age_weight(tr,t,y-1,B); m=Z.hazard(tr[w>0].reset_index(drop=True),F,t,y-1,w[w>0]); wo=old_weight(was[i]); mo=Z.hazard(was[i][wo>0].reset_index(drop=True),F,t,y-1,wo[wo>0]); g=q.ci-q.cg; L=years[j]
            O.append(pd.DataFrame(dict(player_id=q.player_id,y=y,cg=q.cg,o=((q[t]-y)<=n)*1,w=Z.age_weight(a[a.y==y].reset_index(drop=True),t,y-1,B)[a.ok[a.y==y].notna().values],late=L>=1,base=P.chance(q,B,n),new=P.chance(q,m,n),old=P.chance(was[j],mo,n),
                filed0=P.chance(as_(q,18.3+q.ci-u[j]),m,n),filed1=P.chance(as_(q,18.3+q.ci+L.clip(lower=0)-u[j]),m,n),on=P.chance(as_(q,g),m,n),behind=P.chance(as_(q,g+L.clip(lower=0)),m,n))))
        d=pd.concat(O,ignore_index=True); up=t=='t1000'; print(f'\n{cut}, {k}: {len(d)} player-seasons, {d.o.sum()} did')
        p0,p1=pull(d,False,['base'])[0],pull(d,True,['base'])[0]; say('juniors and seniors with their own terms',loss(d.o,p0)-loss(d.o,p1),d)
        for c,x in ((d.cg>=3,'juniors and seniors'),(d.cg<3,'freshmen and sophomores')): f=lambda p:(lambda i:f'{i.sum()} said {100*p[i].mean():.0f} did {100*d.o[i].mean():.0f}')(c.values&(p>=.5)); print(f'      {x} at 50% or more: before {f(p0)}, after {f(p1)}')
        q=d[d.w>0].reset_index(drop=True); v=dict(zip(['base','new','old','filed0','filed1','on','behind'],[x[(d.w>0).values] for x in pull(d,up,['base','new','old','filed0','filed1','on','behind'])])); z=q.w/q.w.mean(); ref=loss(q.o,v['base'])
        for x,nm in (('old','age, weights as they were'),('new','age, weights by the base chance')): say(nm+' v no age',(ref-loss(q.o,v[x]))*z,q); print(f'      said {(v[x]*q.w).sum():.0f}, no age said {(v["base"]*q.w).sum():.0f}, came {(q.o*q.w).sum():.0f}')
        kp=np.where(q.late,q.cg.map(keep),0.); mix=lambda x0,x1:(1-kp)*loss(q.o,v[x0])+kp*loss(q.o,v[x1])     # a birthday turned into a stand-in: late as often as stand-ins are
        for nm,x0,x1 in (('taken as a birthday','filed0','filed1'),('whole years behind','on','behind'),('behind counts, on schedule is not known','base','behind')): say('stand-in: '+nm+' v not known',(ref-mix(x0,x1))*z,q); print(f'      said {(((1-kp)*v[x0]+kp*v[x1])*q.w).sum():.0f}')
