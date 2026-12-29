"""What the roster builder said from December about every finished season, beside what happened. -> public/cbb/next/roster-past.json.gz
python3 past.py WORK [OUT]. WORK is the folder given to next_freeze.py: its roster-12-23.pkl has each season forecast from the seasons over by that December, with the men who went on to play."""
import gzip,json,os,sys; import numpy as np,pandas as pd
R=os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)),'../../..')); OUT=sys.argv[2] if len(sys.argv)>2 else R+'/public/cbb/next/roster-past.json.gz'
q=pd.read_pickle(sys.argv[1]+'/roster-12-23.pkl')['teams']; q=q[(q.y>=2016)&(q.y<=2025)].copy()
for c in ('pred','mean1','net'): q[c]=q[c].astype(float).round(1)
q['miss']=(q.net-q.pred).abs(); q['alone']=(q.net-q.mean1).abs(); s=lambda y:f'{y}-{(y+1)%100:02d}'
teams={str(t):[[s(int(r.y)),r.pred,r.net,r.mean1] for r in g.sort_values('y',ascending=False).itertuples()] for t,g in q.groupby('team')}
d=dict(cols=['season','said','was','rating_alone_said'],from_='December of the season before',seasons=[s(2016),s(2025)],n=len(q),miss=round(float(q.miss.mean()),2),alone=round(float(q.alone.mean()),2),
  within={str(k):round(100*float((q.miss<=k).mean()),1) for k in (3,5,10)},closer=round(100*float((q.miss<q.alone).mean()),1),teams=dict(sorted(teams.items())))
d['from']=d.pop('from_'); open(OUT,'wb').write(gzip.compress(json.dumps(d,separators=(',',':')).encode(),9,mtime=0))
print({k:v for k,v in d.items() if k!='teams'},len(teams),os.path.getsize(OUT)); big=q[(q.net-q.mean1).abs()>=10]
print('moved 10+ from the rating alone:',len(big),'closer',round((big.miss<big.alone).mean(),3)); print(q.assign(e=q.net-q.pred).sort_values('miss')[['y','team','pred','net','mean1']].tail(6).to_string())
t=q.groupby('team').agg(n=('y','size'),m=('miss','mean')); print(t[t.n==10].m.describe().round(2).to_dict())
