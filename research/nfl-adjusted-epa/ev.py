import sys,numpy as np,pandas as pd
m=sys.argv[1]; q=int(sys.argv[2]); t=pd.read_parquet(f'/tmp/w/walk_{m}.parquet'); C=[k for k in t if k.startswith('c:') and k!='c:season']
D=['DEFs','DCALL','Dc','t:D']; SK=['SKc','SKs','t:SK']; OL=['OLc','OLs','t:OL']; Q=['QBc','QBs','t:QB'] if m!='pass' else []
me=['QBc','QBs','t:QB'] if m=='pass' else ['ME','MEs']
s=lambda ks:t[ks].sum(axis=1)
V={'raw':t.raw,'today on site (opp-adj)':t.raw-t.loo,'defense':t.raw-s(D),'defense+context':t.raw-s(D+C),'  context only':t.raw-s(C),'def+ctx+receivers':t.raw-s(D+C+SK),'def+ctx+line':t.raw-s(D+C+OL),'def+ctx+rec+line'+('+qb' if Q else ''):t.raw-s(D+C+SK+OL+Q),'  +play-caller':t.raw-s(D+C+SK+OL+Q+['CALL']),'  +team leftover':t.raw-s(D+C+SK+OL+Q+['CALL','OFFs']),'player rating (shrunk)':s(me)}
for k,v in V.items(): t[k]=v
a=t[t.n>=q]; b=a[['who','season','raw','n','team','teams','  +play-caller']].copy(); b['season']-=1; x=a.merge(b,on=['who','season'],suffixes=('','_n'))
ch=(x.team!=x.team_n)
def r(i,j,w): i=i-np.average(i,weights=w); j=j-np.average(j,weights=w); return (w*i*j).sum()/np.sqrt((w*i*i).sum()*(w*j*j).sum())
rng=np.random.default_rng(0)
print(m,'pairs',len(x),'changed team',ch.sum())
print(f"{'':28s} {'all->raw':>9s} {'stay->raw':>9s} {'move->raw':>9s} | {'all->adj':>9s} {'move->adj':>9s}  P(beats raw) all / move")
for k in V:
    o=[]
    for y,mm in (('raw_n',np.ones(len(x),bool)),('raw_n',~ch.values),('raw_n',ch.values),('  +play-caller_n',np.ones(len(x),bool)),('  +play-caller_n',ch.values)):
        z=x[mm]; w=(z.n*z.n_n/(z.n+z.n_n)).values; o.append(r(z[k].values,z[y].values,w))
    bt=[]
    for mm in (np.ones(len(x),bool),ch.values):
        z=x[mm]; w=(z.n*z.n_n/(z.n+z.n_n)).values; u=[]
        for _ in range(400): i=rng.integers(0,len(z),len(z)); u.append(r(z[k].values[i],z.raw_n.values[i],w[i])>r(z.raw.values[i],z.raw_n.values[i],w[i]))
        bt.append(np.mean(u))
    print(f'{k:28s} '+' '.join(f'{v:9.3f}' for v in o[:3])+' | '+' '.join(f'{v:9.3f}' for v in o[3:])+f'   {bt[0]:.2f} / {bt[1]:.2f}')
