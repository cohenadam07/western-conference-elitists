"""What should the builder open on: everyone with a year left, or everyone but the men our own NBA model expects to leave? (python3 opening.py WORK, the freeze's folder)
Each past December (or later date): the men on the team that day, their NBA chance by a model that had seen only earlier seasons, the team's call by lines from seasons over by then,
beside the team that showed up. A freshman's chance here is the college model alone: no mock draft is on file for past seasons. -> opening.json"""
import json,os,sys; import numpy as np,pandas as pd
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path[:0]=[HERE,os.path.join(HERE,'../../../pipeline/college')]; W=sys.argv[1]
import next_data as D, next_freeze as Z, next_players as P, marginal as G
CH=[.9,.8,.7,.6]; rng=np.random.default_rng(0)
def chances(cut):
    p=f'{W}/chance-{cut}.pkl'
    if os.path.exists(p): return pd.read_pickle(p)
    pro,bio,full=Z.outcomes(W),P.bios(Z.PAST),Z.lines_at('end')[1]; ht=bio.assign(z=(bio.ht-77)/3.3).groupby('pos').z.mean().round(4).to_dict()
    a=P.table(Z.lines_at(cut)[1],full,bio,ht).merge(pro,on='player_id',how='left'); a=a[~(a.t1<=a.y)].reset_index(drop=True); z=D.frozen('players')['cuts'][cut]['nba']['any']; wa=Z.age_weight(a); O=[]
    for y in range(2015,2025):
        q=a[a.y==y].copy(); i=(a.y<y).values; b=Z.hazard(a[i].reset_index(drop=True),P.NBA,'t1',y-1); j=i&(wa>0); g=Z.hazard(a[j].reset_index(drop=True),P.NBA+['age0'],'t1',y-1,wa[j])
        q['any']=P.pulled(np.where(q.age.notna(),P.chance(q,g),P.chance(q,b)),z['pull'],(q.cg==1).values*1.); O.append(q[['player_id','y','any']])
    O=pd.concat(O); O.to_pickle(p); return O
def gain(y,g):
    u=np.unique(y); a=np.array([[g[y==k].sum(),(y==k).sum()] for k in u]); b=a[rng.integers(0,len(u),(4000,len(u)))].sum(1); b=b[:,0]/b[:,1]; return f'{g.mean():+.3f} [{np.quantile(b,.025):+.3f}, {np.quantile(b,.975):+.3f}]'
if __name__=='__main__':
    out={}
    for cut in P.CUTS:
        d=pd.read_pickle(f'{W}/roster-{cut}.pkl'); kind='full' if cut=='end' else 'dec'; MM=pd.read_pickle(f'{W}/roster-{cut}-fits_{kind}.pkl'); fb=d['parts'].groupby('y').fb.first(); nb=chances(cut).set_index(['player_id','y'])['any']; G.people=lambda: d['people'].copy(); G._N.cache_clear(); n=G._N(kind)
        men=d['men'][['id','y','team']]; O=[];mm=[]
        for y in range(2016,2026):
            f=d['teams'][d['teams'].y==y].drop(columns=['S','SF','SO']).sort_values('team').reset_index(drop=True); L=G.m0(None,f,y,kind); young=n[(n.y==y-1)&~n.cls.isin(['Sr','Gr'])&(n.n0>=20)]; L=L[(L.id+L.team).isin(set(young.id+young.team))].reset_index(drop=True); pos=dict(zip(f.team,range(len(f)))); ix=L.team.map(pos).values
            r,z=G.val(L,MM[y]); L['p']=nb.reindex(pd.MultiIndex.from_arrays([L.id,L.y-1])).fillna(0).values; h=men[men.y==y]; L['back']=(L.id+L.team).isin(set(h.id+h.team)); mm.append(L[['y','id','p','back']])
            for c in [9]+CH: k=(L.p<c).values; f[f'n{c}']=G.proj(r[k],z[k],ix[k],len(f),f,MM[y],fb[y])[0]; f[f'k{c}']=np.bincount(ix[~k],minlength=len(f))
            O.append(f)
        O,mm=pd.concat(O),pd.concat(mm); e=lambda c,t=O: (t.net-t[c]).abs().values; R=dict(teams=len(O),miss_everyone=round(float(e('n9').mean()),2),highest={str(c):round(float(O[f'n{c}'].max()),1) for c in (9,.9)})
        for c in CH:
            q=mm[mm.p>=c]; l=q[q.y>=2022]; s=O[O[f'k{c}']>0]; late=(O.y>=2021).values; R[str(c)]=dict(men=len(q),back=round(100*float(q.back.mean())),men_since_2022=len(l),back_since_2022=int(l.back.sum()),miss_gain=gain(O.y.values,e('n9')-e(f'n{c}')),since_2021=gain(O.y.values[late],(e('n9')-e(f'n{c}'))[late]),their_teams=dict(n=len(s),said_with=round(float(s.n9.mean()),1),said_without=round(float(s[f'n{c}'].mean()),1),was=round(float(s.net.mean()),1)))
        for c in (9,.9): t=O[O[f'n{c}']>=20]; u=t[t.y>=2022]; R[f'opens_20_or_more_{"everyone" if c==9 else "without_pros"}']=dict(n=len(t),said=round(float(t[f'n{c}'].mean()),1),was=round(float(t.net.mean()),1),since_2022=[len(u),round(float(u[f'n{c}'].mean()),1),round(float(u.net.mean()),1)])
        out[cut]=R; print(cut,json.dumps(R),flush=True)
    json.dump(out,open(os.path.join(HERE,'opening.json'),'w'),indent=1)
