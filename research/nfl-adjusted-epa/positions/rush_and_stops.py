# EPA saved: pass rushers by hurry, hit, sack; run defenders by the runs they stopped. against the offense faced
import pandas as pd,numpy as np,scipy.sparse as sp,re; from evalu import *; from common import S
d=pd.read_parquet('dg.parquet'); d=d[d.st=='REG'].copy()
P3={'CB':'CB','DB':'CB','FS':'S','SAF':'S','S':'S','SS':'S','LB':'LB','ILB':'LB','MLB':'LB','OLB':'ED','DE':'ED','DT':'DI','NT':'DI','DL':'DI'}; d['grp']=d.pos.map(P3); d=d[d.grp.notna()]
# 3-4 outside men are listed LB: call an LB an edge when he pressures like one is circular, so use his listed spot only
V={'def_times_hurried':.16,'def_times_hitqb':.40,'def_sacks':1.63}; d['pv']=sum(d[k]*v for k,v in V.items())
pl=pd.read_parquet('plays.parquet'); pl=pl[pl.season_type=='REG']
cols=['play_id','game_id','sack','play_type','qb_scramble','season_type','defteam','epa','solo_tackle_1_player_id','solo_tackle_2_player_id','assist_tackle_1_player_id','assist_tackle_2_player_id','assist_tackle_3_player_id','assist_tackle_4_player_id','tackle_with_assist_1_player_id','tackle_with_assist_2_player_id','forced_fumble_player_1_player_id']
R=[]
for y in range(2018,2027):
    p=pd.read_parquet(f'/tmp/w/pr/pbp/pbp_{y}.parquet',columns=cols); p=p.merge(pl[pl.isrun&(pl.season==y)][['game_id','play_id']],on=['game_id','play_id']); p=p[p.epa<0]; m=p.melt(id_vars=['game_id','play_id','epa'],value_vars=[c for c in cols if 'tackle' in c and 'forced' not in c],value_name='p').dropna(subset=['p']).drop_duplicates(['game_id','play_id','p']); m['sh']=1/m.groupby(['game_id','play_id']).p.transform('size'); m['rv']=-m.epa*m.sh; R.append(m.groupby(['p','game_id']).agg(rv=('rv','sum'),stops=('sh','sum')).reset_index())
d=d.merge(pd.concat(R),on=['p','game_id'],how='left'); d[['rv','stops']]=d[['rv','stops']].fillna(0)
def opp(col,den,qbs):
    # how much each offense gives up, from the other half of its games, with the defense it met taken out
    g=d.groupby(['game_id','team','opp','season']).agg(v=(col,'sum')).reset_index(); n=pl[pl[den]].groupby(['game_id','defteam']).size(); g['n']=n.reindex(pd.MultiIndex.from_frame(g[['game_id','team']])).values; g=g[g.n>5].reset_index(drop=True)
    who=pl[pl.isdb].groupby(['game_id','defteam']).qb.agg(lambda s:s.value_counts().index[0] if s.notna().any() else 'x'); g['qb']=who.reindex(pd.MultiIndex.from_frame(g[['game_id','team']])).fillna('x').values
    g['y']=g.v/g.n; g['y']-=g.groupby('season').y.transform('mean'); lv=g.groupby('season').v.transform('sum')/g.groupby('season').n.transform('sum'); s2=np.var(g.y)*g.n.mean(); h=S.half(g.game_id); s=g.season.astype(str)
    M=[(g.opp+s,.25),(g['opp']+'x',.05),(g.qb,.2 if qbs else .03),(g.qb+s,.12 if qbs else .02),(g.team+s,.3)]; X=[];pen=[];lab=[]
    for j,(k,f) in enumerate(M): u,ix=np.unique(k.values.astype(str),return_inverse=True); X.append(sp.csr_matrix((np.ones(len(g)),(range(len(g)),ix)))); pen.append(np.full(len(u),s2/(f*lv.mean())**2)); lab.append(np.full(len(u),j))
    X=sp.hstack(X).tocsr(); pen=np.concatenate(pen);lab=np.concatenate(lab); out=np.zeros(len(g)); W=sp.diags(g.n.values.astype(float)).tocsr()
    for q in(0,1):
        # everything but this season's same half
        for y in g.season.unique():
            tr=~((g.season==y)&(h==q)).values; te=((g.season==y)&(h==q)).values; A=(X[tr].T@W[tr][:,tr]@X[tr]).toarray()+np.diag(pen); b=np.linalg.solve(A,X[tr].T@(g.n[tr].values*g.y[tr].values)); b[lab==4]=0; out[te]=X[te]@b
    g['f']=out/lv; c=np.polyfit(g.f,g.y/lv,1,w=np.sqrt(g.n)); print(col,'offense faced: spread %.2f of the average, slope on unseen games %.2f'%(g.f.std(),c[0])); return g.set_index(['game_id','team']).f
nmz=pd.read_csv('/tmp/w/pr/players.csv',low_memory=False).drop_duplicates('gsis_id').set_index('gsis_id').display_name
for col,den,gs,mn in(('pv','isdb',('ED','DI','LB'),250),('rv','isrun',('ED','DI','LB','S','CB'),150)):
    d[col+'f']=opp(col,den,col=='pv').reindex(pd.MultiIndex.from_frame(d[['game_id','team']])).values
    for g in gs:
        a=d[(d.grp==g)&(d[den]>=1)&d[col+'f'].notna()].copy(); a['y']=a[col]/a[den]; n=a[den]; ps=a.groupby(['p','season'])[[col,den]].transform('sum'); base=a.groupby('season')[col].transform('sum')/a.groupby('season')[den].transform('sum')
        # his own usual rate times how giving the offense is
        k0=mn; rate=(ps[col]+base*k0)/(ps[den]+k0); a['x']=rate*a[col+'f']; k=[a.p,a.season]; m=a[['x','y']]-a[['x','y']].mul(n,axis=0).groupby(k).transform('sum').div(n.groupby(k).transform('sum'),axis=0); b=(n*m.x*m.y).sum()/(n*m.x**2).sum(); r=m.y-b*m.x; se=np.sqrt((((n*m.x*r).groupby(a.game_id+a.team).sum())**2).sum())/(n*m.x**2).sum()
        a['adjv']=a[col]-n*a.x*min(b,1)
        t=a.groupby(['p','season']).agg(n=(den,'sum'),v=(col,'sum'),av=('adjv','sum'),team=('team','last')).reset_index().rename(columns={'p':'who'}); t['plain']=t.v/t.n;t['adj']=t.av/t.n; q=t[t.n>=mn]
        print('\n',g,col,'same man slope %.2f±%.2f'%(b,se),'sd %.4f sd of change %.4f largest %.4f rank r %.3f'%(q.plain.std(),(q.adj-q.plain).std(),(q.adj-q.plain).abs().max(),q.plain.corr(q.adj,method='spearman'))); nxt(t,mn,g+' '+col); a['h']=S.half(a.game_id); halves(a.rename(columns={'p':'who'}).groupby(['who','season','h']).agg(n=(den,'sum'),plain=(col,'sum'),adj=('adjv','sum')).reset_index(),mn*1.3,g+' '+col)
        r=q[q.season==2025].assign(name=lambda z:z.who.map(nmz)).sort_values('adj',ascending=False).head(6); print('  ',', '.join('%s %.3f>%.3f'%(a_,b_,c_) for a_,b_,c_ in zip(r.name,r.plain,r.adj)))
d.to_parquet('front.parquet')
