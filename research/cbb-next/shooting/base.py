"""A, step 1. One row a man a cut: his threes and free throws up to that morning (D1 games), the ones still to come, his earlier seasons, who he is. -> /tmp/w/shooting/base.parquet"""
import os,sys; sys.path.insert(0,'/tmp/w/lib'); import cbb, numpy as np, pandas as pd
W=os.environ.get('CBB_SHOOTING','/tmp/w/shooting/'); NOW=None if 'CBB_SHOOTING' in os.environ else '2026-27'          # next_freeze.py: its own folder, finished seasons only
GAP={'2013-14':None}                     # 2011-12 and 2012-13 are not on file
C=['fg3m','fg3a','ftm','fta','fga','min','pts']
def cuts(s): y=int(s[:4]); return dict(dec=f'{y}-12-23',jan=f'{y+1}-01-20',feb=f'{y+1}-02-20',end=f'{y+1}-06-01')
if __name__=='__main__':
    p=cbb.table('player_games',None,['season','team_id','player_id','date','non_d1']+C); p=p[(p.non_d1==0)&(p['min']>0)].copy()                    # a line with no minutes is not a game he played (the site's own rule)
    b=cbb.table('player_seasons',None,['season','player_id','player','team_id','pos','class','height_in','recruit_rank']); b=b.drop_duplicates(['season','player_id'])
    tot=p.groupby(['season','player_id'])[C].sum(); lgT=p.groupby('season')[C].sum(); out=[]
    S=cbb.SEASONS; yr=lambda s:int(s[:4]); Y={yr(s):s for s in S}
    for s in S:
        q=p[p.season==s]
        for c,d in cuts(s).items():
            if s==NOW:
                if c!='dec': continue
                d='2026-12-31'
            k=q.date<=pd.Timestamp(d); a=q[k].groupby('player_id')[C].sum(); a['gp']=q[k].groupby('player_id').size(); r=q[~k].groupby('player_id')[['fg3m','fg3a','ftm','fta']].sum().add_prefix('r_')
            x=a.join(r).fillna(0).reset_index(); x['season'],x['cut']=s,c; L=q[k][C].sum(); x['lg3'],x['lgf']=L.fg3m/L.fg3a,L.ftm/L.fta
            for j in (1,2,3,4):                                # earlier seasons, moved by how the league's percentage has moved since
                u=Y.get(yr(s)-j)
                for t,m,n,l in (('fg3a','fg3m','p3','lg3'),('fta','ftm','pf','lgf')):
                    if u is None: x[f'{n}a{j}']=x[f'{n}m{j}']=0.; continue
                    z=tot.loc[u].reindex(x.player_id); A=z[t].fillna(0).values; base=lgT.loc[u,m]/lgT.loc[u,t]
                    x[f'{n}a{j}']=A; x[f'{n}m{j}']=z[m].fillna(0).values+A*(x[l]-base)
                x[f'fga{j}']=0. if u is None else tot.loc[u].fga.reindex(x.player_id).fillna(0).values; x[f'min{j}']=0. if u is None else tot.loc[u]['min'].reindex(x.player_id).fillna(0).values
            out.append(x)
    d=pd.concat(out,ignore_index=True).merge(b,on=['season','player_id'],how='left'); d['y']=d.season.map(yr); d.to_parquet(W+'base.parquet')
    print(d.shape,d.isna().sum()[lambda v:v>0].to_dict()); print(d.groupby('season')['class'].value_counts(dropna=False).unstack().tail(4)); print(d.pos.value_counts(dropna=False))
    e=d[(d.cut=='dec')&(d.fg3a>=20)]; print(e.groupby('season').agg(n=('fg3a','size'),att=('fg3a','median'),rest=('r_fg3a','median'),lg=('lg3','first')))
