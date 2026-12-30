"""Ideas 3 and 4 the plain way: take the steadiest/streakiest and the best/worst big-game tenth of one season and look at the same men next season."""
import sys, io, contextlib; sys.path.insert(0,'/tmp/w/lib'); import cbb, pandas as pd, numpy as np
buf=io.StringIO()
with contextlib.redirect_stdout(buf): exec(open('/mnt/project-files/cbb-new-analytics/games/steady.py').read())
nm=pd.concat([cbb.table('player_games',[s],['season','player_id','player']).drop_duplicates(['season','player_id']) for s in cbb.SEASONS]).set_index(['season','player_id']).player
r,_=resid(A,'sd'); d=A[['sd','gs','pts','m']].copy(); d['exp']=d.sd-r; d['r']=r; d=d.reset_index(); d['y']=d.season.str[:4].astype(int); e=d[['player_id','y','sd','exp','r']].copy(); e['y']-=1
m=d.merge(e,on=['player_id','y'],suffixes=('','2')); q=m.r.quantile([.1,.9]).values
for n,z in [('steadiest tenth',m[m.r<=q[0]]),('streakiest tenth',m[m.r>=q[1]])]: print(n,len(z),'swing v men like him: this year %.2f, next year %.3f'%(z.r.mean(),z.r2.mean()),'se %.3f'%(z.r2.std()/len(z)**.5))
z=m[(m.season=='2024-25')&(m.pts>=13)]; z['name']=[nm[(a,b)] for a,b in zip(z.season,z.player_id)]
print(z.nsmallest(5,'r')[['name','pts','gs','sd','exp','sd2','exp2']].round(1).to_string(index=False)); print(z.nlargest(5,'r')[['name','pts','gs','sd','exp','sd2','exp2']].round(1).to_string(index=False))
b=pd.read_parquet('/tmp/w/gw/big50.parquet'); b['y']=b.season.str[:4].astype(int); e=b[['player_id','y','gap','o','b']].copy(); e['y']-=1; m=b.merge(e,on=['player_id','y'],suffixes=('','2')); q=m.gap.quantile([.1,.9]).values
for n,z in [('worst big-game tenth',m[m.gap<=q[0]]),('best big-game tenth',m[m.gap>=q[1]])]: print(n,len(z),'gap this year %.2f, next year %.2f se %.2f'%(z.gap.mean(),z.gap2.mean(),z.gap2.std()/len(z)**.5))
print('all',round(m.gap2.mean(),2)); z=m[(m.season=='2024-25')&(m.o>=2)]; z['name']=[nm[(a,c)] for a,c in zip(z.season,z.player_id)]
print(z.nlargest(5,'gap')[['name','nb','b','o','gap','gap2']].round(1).to_string(index=False)); print(z.nsmallest(5,'gap')[['name','nb','b','o','gap','gap2']].round(1).to_string(index=False))
print('correlation of big-game average with the rest-of-season average',round(b.b.corr(b.o),2))
