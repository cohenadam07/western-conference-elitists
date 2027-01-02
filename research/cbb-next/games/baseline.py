import pandas as pd,numpy as np,json
B=pd.read_parquet('/tmp/w/gw/scored.parquet'); M=pd.read_parquet('/tmp/w/gw/M.parquet'); pl=pd.read_parquet('/tmp/w/gw/pl.parquet')
w=json.load(open('/mnt/project-files/cbb-new-analytics/games/weights.json')); B=B[B.season>='2021-22'].copy()
h=dict(pts=1,fgm=.4,fga=-.7,fta=-.4,reb=.4,stl=1,ast=.7,blk=.7,pf=-.4,tov=-1); R=pd.DataFrame(w['rates']).T
B['h']=sum(v*(B[k]-B.pp*B.season.map(R[k])) for k,v in h.items())+B.adj; B['pt']=B.pts-B.pp*B.season.map(R.pts)+B.adj
t=B.groupby(['gid','team_id'])[['gs','h','pt']].sum().reset_index().merge(M,on=['gid','team_id'])
q=B.groupby(['season','player_id'])[['gs','h','pt','pp','min']].sum().reset_index().merge(pl[['season','id','prtg']].rename(columns={'id':'player_id'}),on=['season','player_id']); q=q[(q['min']>=400)&q.prtg.notna()]
rng=np.random.default_rng(0)
for k in ['gs','h','pt']:
    q[k+'r']=q[k]/q.pp*100; print(k,'team r',round(t[k].corr(t.M),3),'rating r',round(q[k+'r'].corr(q.prtg),3),'n',len(t),len(q),'slope',round(np.polyfit(t[k],t.M,1)[0],3))
g=t.gid.unique(); bs=[]; T=t.set_index('gid'); ts=t.groupby('gid').apply(lambda d:pd.Series([ (d.gs*d.M).sum(),(d.gs**2).sum(),(d.M**2).sum(),(d.h*d.M).sum(),(d.h**2).sum()]),include_groups=False).values
qv=q[['gsr','hr','prtg']].values; b2=[]
for _ in range(500):
    s=ts[rng.integers(0,len(ts),len(ts))].sum(0); bs.append((s[0]/np.sqrt(s[1]*s[2]),s[3]/np.sqrt(s[4]*s[2])))
    z=qv[rng.integers(0,len(qv),len(qv))]; c=np.corrcoef(z.T); b2.append((c[0,2],c[1,2]))
print('CI team',np.percentile(bs,[2.5,97.5],axis=0).round(3).tolist(),'rating',np.percentile(b2,[2.5,97.5],axis=0).round(3).tolist())
for s,d in q[q.season>='2025-26'].groupby('season'): print(s,round(d.gsr.corr(d.prtg),3),len(d))
