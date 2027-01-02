"""Idea 3, step 4: the second calculation and the trap. Conference games only (same schools home and away), plain subtraction, no ratings:
for each school and season, average margin at home minus average margin away against the SAME conference opponents, halved."""
from home import *
g=load(); A=pd.read_parquet('/tmp/teams/home_teams.parquet'); c=g[(g.conf_game==1)&(g.neutral==0)]
x=pd.concat([c.assign(t=c.home,o=c.away,v=c.m,w=1),c.assign(t=c.away,o=c.home,v=-c.m,w=0)]); p=x.groupby(['season','t','o','w']).v.mean().unstack().dropna(); p['d']=(p[1]-p[0])/2; yr=p.d.groupby('season').mean()
print('home court by season, home-and-home pairs only:',yr.round(2).to_dict(),'pairs',len(p)//2)
p['e']=p.d-p.index.get_level_values(0).map(yr); q=p.e.groupby('t').agg(['mean','size']); A['pair']=2*q['mean']; A['pair_n']=q['size']
z=A[A.name.notna()&(A.n>=100)]; print('r with the list',round(z.edge.corr(z.pair),3))
cf=fit(g[g.conf_game==1].reset_index(drop=True),1.2)['edge']; z=z.assign(cf=cf); print('conference-only fit vs all-games fit r',round(z.edge.corr(z.cf),3),'sd',round(z.cf.std(),2))
for k,l in (('edge','all games'),('cf','conf only'),('pair','pairs')): print(l,'r with team level',round(z[k].corr(z.net),3),'altitude schools avg',round(z[z.alt==1][k].mean(),2),'others',round(z[z.alt==0][k].mean(),2))
print(z.sort_values('cf',ascending=False)[['name','cf','edge','pair','pair_n']].head(20).round(1).to_string())
# travel and altitude for the visitor, game level, within conference games: miles in 100s
rat=fit(g,1.2); f=rat; g['res']=f['res']+g.home.map(f['edge'])*(1-g.neutral)
import home2 as h; pl=json.load(open(cbb.REPO+'pipeline/college/team_places.json')); d=g[(g.neutral==0)].copy(); d=d[d.home.isin(pl)&d.away.isin(pl)]; d['mi']=[h.km(pl[a][:2],pl[b][:2]) for a,b in zip(d.home,d.away)]; d['al']=[pl[a][2]*(1-pl[b][2]) for a,b in zip(d.home,d.away)]
for lab,w in (('all',d.index==d.index),('conf',d.conf_game==1)): 
    u=d[w]; print(lab,'home margin beyond ratings by trip',u.groupby(pd.cut(u.mi,[-1,50,150,300,600,1000,6000])).res.agg(['mean','size']).round(2).to_dict('index'),'altitude visit',round(u[u.al==1].res.mean(),2),(u.al==1).sum())
z.to_parquet('/tmp/teams/home_list.parquet')
