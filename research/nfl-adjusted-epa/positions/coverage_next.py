import pandas as pd,numpy as np; from evalu import *; from common import S
d=pd.read_parquet('cov.parquet'); q=['off','f_wx']
for g,mn,mt in(('CB',250,35),('S',250,20),('LB',200,25)):
    z=d[d.grp==g].copy(); 
    for nm,den,mm in(('per coverage snap','isdb',mn),('per target','tg',mt)):
        a=z[z[den]>0].copy(); a['y']=a.v/a[den]; n=a[den]; k=[a.p,a.season]; Q=q+['y']; m=a[Q]-a[Q].mul(n,axis=0).groupby(k).transform('sum').div(n.groupby(k).transform('sum'),axis=0); w_=np.sqrt(n.values)
        b=np.linalg.lstsq(m[q].values*w_[:,None],m.y.values*w_,rcond=None)[0]; c=a[q]-a[q].mul(n,axis=0).groupby(a.season).transform('sum').div(n.groupby(a.season).transform('sum'),axis=0); a['adjv']=a.v-(c.values@b)*n
        t=a.groupby(['p','season']).agg(n=(den,'sum'),v=('v','sum'),av=('adjv','sum'),team=('team','last')).reset_index().rename(columns={'p':'who'}); t['plain']=t.v/t.n; t['adj']=t.av/t.n
        print(g,nm,'coef',b.round(3),'sd plain %.4f, largest change %.4f, sd change %.4f'%(t[t.n>=mm].plain.std(),(t.plain-t.adj)[t.n>=mm].abs().max(),(t.plain-t.adj)[t.n>=mm].std()))
        nxt(t,mm,g+' '+nm); a['h']=S.half(a.game_id); halves(a.rename(columns={'p':'who'}).groupby(['who','season','h']).agg(n=(den,'sum'),plain=('v','sum'),adj=('adjv','sum')).reset_index(),mm*1.4,g+' '+nm)
        if g=='CB' and den=='isdb': r=t[(t.season==2025)&(t.n>=400)]; nm_=pd.read_csv('/tmp/w/pr/players.csv',low_memory=False).drop_duplicates('gsis_id').set_index('gsis_id').display_name; r=r.assign(name=r.who.map(nm_)).sort_values('adj'); print(r[['name','team','n','plain','adj']].head(10).round(3).to_string(index=False)); print(r[['name','team','n','plain','adj']].tail(4).round(3).to_string(index=False))
