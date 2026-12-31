"""Second calculation, from game logs only: each man who moved up against the most similar man who stayed. Then plain counts, and a list made on Dec 28."""
from ranges import *; import cbb_path,cbb,json
from levels_cut import *; from scipy.spatial import cKDTree
rng=np.random.default_rng(2); out={}; G=[]
for s in cbb.SEASONS[:-1]:
    g=cbb.table('player_games',[s]); g=g[(g.non_d1==0)&(g['min']>0)]; q=g.groupby(['player_id','team_id'])[['min','pts','fgm','fga','fg3m','fg3a','fta','ftm','reb','ast','tov','stl','blk','pf']].sum(); q['g']=g.groupby(['player_id','team_id']).size(); q=q.reset_index(); q['y']=int(s[:4])
    q=q.sort_values('min').drop_duplicates('player_id',keep='last'); t=cbb.teams(s); q=q.merge(t[['id','net','conf']].rename(columns={'id':'team_id'}),on='team_id'); q['cn']=q.conf.map(t.groupby('conf').net.mean()); pl=cbb.players(s,'r')[['id','pos','cls','ht']]; G.append(q.merge(pl,left_on='player_id',right_on='id'))
G=pd.concat(G); m=G['min']; Vv={'mpg':m/G.g,'ppg':G.pts/G.g,'pts40':40*G.pts/m,'fga40':40*(G.fga+.44*G.fta+G.tov)/m,'ts':50*G.pts/(G.fga+.44*G.fta).replace(0,np.nan),'fg3':100*G.fg3m/G.fg3a.where(G.fg3a>=30),'ast40':40*G.ast/m,'reb40':40*G.reb/m,'stl40':40*G.stl/m,'blk40':40*G.blk/m,'pf40':40*G.pf/m}
for k,v in Vv.items(): G[k]=v
G['l']=lv(G.cn,G.conf,G.y); G=G.reset_index(drop=True); n=G.copy(); n['y']-=1; d=G.merge(n,on=['player_id','y'],suffixes=('','1')); d=d[(d['min']>=300)&d.ts.notna()].reset_index(drop=True); d['mv']=d.team_id!=d.team_id1
gp=d.pos.isin(['Forward','Center']).astype(float)*3; Z=np.column_stack([d.mpg/8,d.pts40/3,d.ts/5,d.ast40/1.2,d.reb40/2,d.cn/6,(d.net-d.cn)/7,gp,d.cls.map({'Fr':0,'So':1.5,'Jr':3,'Sr':4,'Gr':4}).fillna(2)])
for nm,q in {'up2':d.mv&(d.l-d.l1>=2),'up1':d.mv&(d.l-d.l1==1),'side':d.mv&(d.l==d.l1),'down2':d.mv&(d.l1-d.l>=2)}.items():
    s_=np.where(~d.mv)[0]; u=np.where(q)[0]; ix=s_[cKDTree(Z[s_]).query(Z[u],k=5)[1]]; o={}
    for k in Vv:
        play=(d['min1'].values>=200) if k not in('mpg','ppg') else np.ones(len(d),bool); c=(d[k+'1']-d[k]).where(play).values; x=c[u]-np.nanmean(c[ix],axis=1); x=x[np.isfinite(x)]; b=[rng.choice(x,len(x)).mean() for _ in range(500)]; o[k]=[round(float(v),2) for v in (x.mean(),*np.quantile(b,[.025,.975]))]
    out[nm]=o; print(nm,len(u),{k:o[k] for k in ('mpg','ppg','pts40','fga40','ts','fg3','ast40','reb40','stl40','blk40','pf40')})
u=d[d.mv&(d.l>=2)&(d.l1==1)]; st=d[~d.mv&(d.l>=2)]
for t in (15,18): out[f'scorers{t}']=[int((u.ppg>=t).sum()),int(((u.ppg>=t)&(u.ppg1>=t)).sum()),round(float(u[u.ppg>=t].ppg.mean()),1),round(float(u[u.ppg>=t].ppg1.mean()),1),round(float((st[st.ppg>=t].ppg1>=t).mean()),2)]; print(t,'+ scorers who moved to a top-five league: n, still, before, after, share of returners who still did',out[f'scorers{t}'])
r=u[u.ppg>=15]; print('kept it lately:',r[r.ppg1>=18].sort_values('ppg1').merge(cbb.players('2025-26')[['id','name']],left_on='player_id',right_on='id')[['name','y','ppg','ppg1']].tail(6).round(1).values.tolist())
print('since 2021, 15+:',(r[r.y>=2021].ppg1>=15).mean().round(3),len(r[r.y>=2021]))
json.dump(out,open(OUT+'second.json','w'))
# a list made in December: last seasons cut at Dec 28, box lines only
D=load(); tr=D[D.y1<=2023].reset_index(drop=True); z=pd.Series(0.,tr.index); res={}
for y in (2023,2024):
    s=f'{y}-{str(y+1)[2:]}'; g=cbb.table('player_games',[s]); g=g[(g.non_d1==0)&(g['min']>0)&(g.date<=f'{y}-12-28')]; tg=g.groupby('team_id').gid.nunique(); a=g.groupby(['player_id','team_id'])[['min','pts','fgm','fga','ftm','fta','reb','ast','stl','blk','pf','tov']].sum(); a['g']=g.groupby(['player_id','team_id']).size(); a=a.reset_index(); a=a[a['min']>=150].set_index('player_id')
    gs=40*(a.pts+.4*a.fgm-.7*a.fga-.4*(a.fta-a.ftm)+.4*a.reb+.7*a.ast+a.stl+.7*a.blk-.4*a.pf-a.tov)/a['min']; new=pd.DataFrame({'mins':a['min'],'mpg':a['min']/a.g,'ppg':a.pts/a.g,'gs40':gs,'share':100*a['min']/(40*a.team_id.map(tg))})
    e=D[(D.y1==y+1)&(D.move==1)&D.id.isin(new.index)].copy(); f=e.copy()
    for c in new: f[c]=e.id.map(new[c])
    for st in ('mpg','ppg','gs40'):
        p=fit(tr,st,r=z); k=ok1(e,st).values; act=e[st+'1'].values.astype(float)[k]; zz=np.zeros(k.sum())
        for nm,h in (('end',e),('dec',f)): res.setdefault((st,nm),[]).append(np.abs(clip(st,predict(h[k],st,p,'C',zz))-act))
        res.setdefault((st,'last'),[]).append(np.abs(e[st].values.astype(float)[k]-act)); res.setdefault((st,'declast'),[]).append(np.abs(f[st].values.astype(float)[k]-act))
dec={f'{a} {b}':round(float(np.concatenate(v).mean()),3) for (a,b),v in res.items()}; print('miss, inputs at season end vs at Dec 28:',dec); out['december']=dec; json.dump(out,open(OUT+'second.json','w'))
