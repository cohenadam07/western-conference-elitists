"""Second calculation for idea 1, by other code: height from who was really on the floor (stints), arrival shares from the coaching table, minutes shares from the players table."""
import sys; sys.path.insert(0,'/tmp/w/lib'); import cbb, json, numpy as np, pandas as pd
F=pd.read_parquet('/tmp/teams/facts.parquet')
for s in ('2023-24','2025-26'):
    q=cbb.table('coaching_stints',[s],['gid','team','start','end','five']); p=cbb.players(s); ht=dict(zip(p.id.astype(str),p.ht)); 
    u={f:sorted(ht.get(i,np.nan) for i in json.loads(f)) for f in q.five.dropna().unique()}
    q=q[q.five.notna()]; H=np.array([u[f] if len(u[f])==5 else [np.nan]*5 for f in q.five],float); w=(q.start-q.end).abs().values.astype(float); ok=~np.isnan(H).any(1)
    x=pd.DataFrame(dict(team=q.team.astype(str).values,w=w,a=H.mean(1),b=H[:,3:].mean(1),c=H[:,:2].mean(1)))[ok]
    for k in 'abc': x[k]*=x.w
    x=x.groupby('team').sum(); x=x[['a','b','c']].div(x.w,axis=0); f=F[F.season==s].set_index('team').join(x)
    print(s,'height vs on-floor: r',[round(f[i].corr(f[j]),3) for i,j in (('ht','a'),('ht_big','b'),('ht_small','c'))],'mean gap in',[round((f[i]-f[j]).mean(),2) for i,j in (('ht','a'),('ht_big','b'),('ht_small','c'))])
    e=p.assign(c=p.cls.map({'Fr':1,'So':2,'Jr':3,'Sr':4,'Gr':5}),team=p.team.astype(str)).dropna(subset=['c']); e['cw']=e.c*e['min']; g=e.groupby('team')[['cw','min']].sum(); print(' exp r',round(f.exp.corr(g.cw/g['min']),4), 'max diff',round((f.exp-g.cw/g['min']).abs().max(),3))
    m=cbb.table('coaching_roster_moves',[s]); m['team']=m.team.astype(str); g=m.pivot_table(index='team',columns='source',values='minutes',aggfunc='sum').fillna(0); g=100*g.div(g.sum(1),axis=0); print(' ret/transfer diff max',round((f.ret-g.returning).abs().max(),2),round((f.new_tr-g.transfer).abs().max(),2))
