"""Who could play up a level? Men outside the top leagues at Christmas, ordered by how good we would make them on an average top-league team.
Judged on the men who then moved up: does our order beat his rating, his points a game, and his own team's level?"""
from base import *
N=people(); N['id']=N.id.astype(str); N['team']=N.team.astype(str); T=N.groupby(['y','team']).top.first()
m,F=men('dec'); MM=pd.read_pickle(W+'fits_dec.pkl')
m['top1']=T.reindex(pd.MultiIndex.from_arrays([m.y,m.team])).values; m['top0']=T.reindex(pd.MultiIndex.from_arrays([m.y-1-m.gap,m.from1.fillna('')])).values
L=N.set_index(['id','y']); ix=pd.MultiIndex.from_arrays([m.id,m.y-1]); m['ppg']=L.dppg.reindex(ix).values
O=[]
for y in range(2016,2026):
    M=MM[y]; top=F[(F.y==y)&F.team.isin(m[(m.y==y)&(m.top1==1)].team)]; d=m[(m.y==y)&(m.known==1)&(m.gap==0)&(m.move==1)&(m.top1==1)&(m.top0==0)&(m.n0>=100)].copy()
    d['real'],_=score(d,M); e=d.copy(); e['p1']=top.p1.mean(); e['cp']=top.cp.mean(); d['board'],_=score(e,M); O.append(d)
d=pd.concat(O); d['r1']=d.r1.astype(float).fillna(-3); d['reg']=(d.sh1>=.6)*1; print('men who moved up',len(d),'seasons',d.groupby('y').size().tolist(),'regulars (24+ min)',round(d.reg.mean(),3))
C=dict(board='board',his_rating='r0',points='ppg',minutes='s0',old_team='o1',knowing_the_team='real'); q=lambda x,a: x.groupby('y')[a].rank(pct=True)
for nm,c in C.items():
    x=d.dropna(subset=[c]); r=[round(x[c].corr(x[v],method='spearman'),3) for v in ('r1','sh1')]; 
    k=q(x,c); print(f'{nm:18s} order against rating next year {r[0]}, against minutes {r[1]} | top fifth: regular {x[k>.8].reg.mean():.2f}, rating {x[k>.8].r1.mean():.2f} | bottom fifth {x[k<=.2].reg.mean():.2f}, {x[k<=.2].r1.mean():.2f}')
rng=np.random.default_rng(1); ys=d.y.unique(); G={a:[] for a in ('r0','ppg')}
x=d.dropna(subset=['ppg'])
for _ in range(1000):
    b=pd.concat([x[x.y==k] for k in rng.choice(ys,len(ys))])
    for a in G: G[a].append(b.board.corr(b.r1,method='spearman')-b[a].corr(b.r1,method='spearman'))
print({a:np.quantile(v,[.025,.5,.975]).round(3).tolist() for a,v in G.items()})
print('by season, ours less rating:',[round(g.board.corr(g.r1,method='spearman')-g.r0.corr(g.r1,method='spearman'),2) for _,g in x.groupby('y')])
print('said against was, by fifth:',d.assign(f=pd.qcut(d.board,5,labels=False)).groupby('f')[['board','r1']].mean().round(2).values.tolist(),'miss',round((d.board-d.r1).abs().mean(),2),'his rating as is',round((d.r0-d.r1).abs().mean(),2))
d.to_pickle(W+'up.pkl')
