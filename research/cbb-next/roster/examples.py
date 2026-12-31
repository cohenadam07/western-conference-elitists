"""Named cases. Past: what each roster was said to be, in the spring before, and what it was. -> examples.json"""
from marginal import *
from marginal import _N
q=pd.read_pickle(W+'parts_full.pkl'); t=pd.read_pickle(W+'teams_full.pkl'); nm=pd.read_pickle('/tmp/w/classes/N2.pkl'); nm['team']=nm.team.astype(str); tn=nm.groupby(['y','team']).tname.first(); t['name']=[tn[(a,b)] for a,b in zip(t.y,t.team)]; q['name']=[tn[(a,b)] for a,b in zip(q.y,q.team)]
x=t[(t.y==2025)&(t.net>=20)|((t.y==2025)&(t.p1>=22))].sort_values('net',ascending=False); print(x[['name','p1','pred','net','ap']].round(1).to_string())
t['ch']=t.pred-t.p1; t['ach']=t.net-t.p1; z=t[(t.y.between(2022,2025))&(t[['net','p1']].max(axis=1)>=12)]; print('biggest rises said'); print(z.nlargest(10,'ch')[['y','name','p1','pred','net']].round(1).to_string()); print('biggest falls said'); print(z.nsmallest(10,'ch')[['y','name','p1','pred','net']].round(1).to_string()); z=z.assign(e=z.net-z.pred); print('worst misses'); print(pd.concat([z.nlargest(5,'e'),z.nsmallest(5,'e')])[['y','name','p1','pred','net']].round(1).to_string())
q['d']=q.full-q.with_inj; print('men hurt all season, the biggest'); 
L=[]; m,F=men('full'); N=_N('full')
for y in range(2016,2026):
    g=m[(m.y==y+1)&(m.gap==1)&(m.move==0)]; a=N[(N.y==y-1)&N.id.isin(g.id)&~N.id.isin(m.id[m.y==y])]; a=a.assign(yy=y,pt=a.r0*a.s0); L.append(a)
L=pd.concat(L)[['yy','team','name','tname','r0','s0','pt']]; L=L.nlargest(12,'pt').merge(q[['y','team','d','with_inj','full','net']].rename(columns=dict(y='yy')),on=['yy','team']); print(L.round(2).to_string())
