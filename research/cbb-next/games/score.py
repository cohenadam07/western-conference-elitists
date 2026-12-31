"""Step 2: the game score. Fits the event values (2009-10..2020-21), tests on 2021-22..2026-27, writes weights.json and scored.parquet.
score = sum(value_e * (his e - what an average D1 man has in the possessions he was on the floor)) + opponent and site terms. Points."""
import sys, json; sys.path.insert(0,'/tmp/w/lib'); import cbb, numpy as np, pandas as pd
from scipy.optimize import minimize
W='/tmp/w/gw/'; HERE='/mnt/project-files/cbb-new-analytics/games/'
EV=['pts','fgm','fga','fta','reb','ast','tov','stl','blk','pf']; SPLIT='2021-22'
PPP,ORB=1.03,.25                      # a possession, and how often a miss is rebounded by the offense (D1 averages)
FIX={'pts':1.0,'fgm':-PPP*ORB,'fga':-PPP*(1-ORB),'fta':-.44*PPP,'tov':-PPP}  # one point is one point; a possession used costs PPP; a miss leaves ORB of it alive
def load():
    B=pd.read_parquet(W+'base.parquet'); T=pd.read_parquet(W+'teamgames.parquet')
    for c in ['season','team_id','opponent_id','player_id']: B[c]=B[c].astype(str)
    return B,T
def rates(B): 
    R=B.groupby('season')[EV+['pp']].sum(); return R[EV].div(R.pp,axis=0)
def events(B,R):
    X=B[EV].values.astype('float32')-B.pp.values[:,None]*R.loc[B.season].values.astype('float32'); return pd.DataFrame(X,columns=EV,index=B.index)
def players():
    q=[]
    for s in cbb.SEASONS:
        x=cbb.players(s)[['id','name','team','pos','season','min','prtg','rapm','value']].copy(); q.append(x)
    q=pd.concat(q); q['id']=q.id.astype(str)
    for c in ['min','prtg','rapm','value']: q[c]=pd.to_numeric(q[c],errors='coerce')
    return q.drop_duplicates(['season','id'])
FREE=['used','fgm','ast','reb','stl','blk','pf','oO','site']
def main():
    B,T=load(); R=rates(B); X=events(B,R)
    used=(X.fga+.44*X.fta+X.tov)
    fx=sum(FIX[k]*X[k] for k in FIX)
    raw=B.fga+.44*B.fta+B.tov; tu=raw.groupby([B.gid,B.team_id]).transform('sum')
    # good defenses cost points: shared by who used the possessions; good offenses and home court: by minutes
    oD=B.o_adjd/100*B.poss*(raw/tu); oDm=B.o_adjd/100*B.pp/5; oO=B.o_adjo/100*B.pp/5; site=B.site*B.pp/B.poss/5
    D=pd.DataFrame({'used':used,'fgm':X.fgm,'ast':X.ast,'reb':X.reb,'stl':X.stl,'blk':X.blk,'pf':X.pf,'oO':oO,'site':site,'base':fx-oD,'basem':fx-oDm}).astype('float32')
    D[['season','gid','team_id','player_id','pp','min']]=B[['season','gid','team_id','player_id','pp','min']]
    # team side: the men's sum against the margin over what an average D1 team would have had
    TG=D.groupby(['gid','team_id'])[FREE+['base','basem']].sum().reset_index().merge(T[['gid','team_id','season','margin','poss','o_adjo','o_adjd','t_adjo','t_adjd','site','date']].rename(columns={'site':'st'}),on=['gid','team_id'])
    hca=np.polyfit(TG.st,TG.margin+(TG.o_adjo-TG.o_adjd-TG.t_adjo+TG.t_adjd)*TG.poss/100,1)[0]
    TG['M']=TG.margin+(TG.o_adjo-TG.o_adjd)*TG.poss/100-hca*TG.st
    # player side: his season per 100 against the site's player rating
    PS=D.groupby(['season','player_id'])[FREE+['base','basem','pp','min']].sum()
    for c in FREE+['base','basem']: PS[c]=PS[c]/PS.pp*100
    pl=players(); pl.to_parquet(W+'pl.parquet'); PS=PS.reset_index().merge(pl.drop(columns='min').rename(columns={'id':'player_id'}),on=['season','player_id'])
    Q=PS[(PS['min']>=400)&PS.prtg.notna()]
    a=(TG.season<SPLIT).values; q=(Q.season<SPLIT).values
    def ev(w,m,qm,b='base'):
        y=TG.M.values[m]; s=TG[b].values[m]+TG[FREE].values[m]@w; v=Q[b].values[qm]+Q[FREE].values[qm]@w; z=Q.prtg.values[qm]
        return dict(teamR2=1-((y-s)**2).mean()/(y**2).mean(),slope_margin=np.polyfit(s,y,1)[0],corr_margin=np.corrcoef(s,y)[0,1],rmse=((y-s)**2).mean()**.5,r_rating=np.corrcoef(v,z)[0,1])
    def fit(lam,b='base'):
        Xt=TG[FREE].values[a].astype(float); r0=(TG.M-TG[b]).values[a].astype(float); n=a.sum(); XX=Xt.T@Xt/n; Xy=Xt.T@r0/n; yy=(r0**2).mean(); vy=(TG.M.values[a]**2).mean()
        G=np.c_[Q[b].values[q],Q[FREE].values[q]].astype(float); G-=G.mean(0); z=Q.prtg.values[q]; z=z-z.mean(); ZZ=G.T@G/len(z); Zy=G.T@z/len(z); zz=z.var()
        f=lambda w:(w@XX@w-2*w@Xy+yy)/vy+lam*(1-(np.r_[1,w]@Zy)**2/(np.r_[1,w]@ZZ@np.r_[1,w])/zz)
        return minimize(f,np.linalg.solve(XX,Xy),method='BFGS').x
    fm=lambda d:{k:round(float(v),3) for k,v in d.items()}
    for lam in [0,.5,1,2]:
        w=fit(lam); print('lam',lam,fm(dict(zip(FREE,w))),fm(ev(w,~a,~q)))
    w=fit(1,'basem'); print('opponent D by minutes instead',fm(ev(w,~a,~q,'basem')))
    w=np.round(fit(1),2)
    # baseline: Hollinger-style game score, centred the same way, best scale (offensive boards not in the table: all boards .5)
    gs=dict(pts=1,fgm=.4,fga=-.7,fta=-.4,reb=.4,stl=1,ast=.7,blk=.7,pf=-.4,tov=-1); ftm=B.pts*0
    g=sum(gs[k]*X[k] for k in gs); t=g.groupby([B.gid,B.team_id]).sum().rename('g').reset_index().merge(TG[['gid','team_id','M','season']],on=['gid','team_id']); m=(t.season>=SPLIT)
    pg=(g.groupby([B.season,B.player_id]).sum()/B.groupby(['season','player_id']).pp.sum()*100).rename('g').reset_index().merge(Q[['season','player_id','prtg']],on=['season','player_id']); pg=pg[pg.season>=SPLIT]
    print('game-score baseline: corr margin %.3f  corr rating %.3f'%(np.corrcoef(t.g[m],t.M[m])[0,1],np.corrcoef(pg.g,pg.prtg)[0,1]))
    ww=dict(zip(FREE,map(float,w)))
    val={k:FIX.get(k,0)+(ww[k] if k in ww else 0)+(ww['used']*{'fga':1,'fta':.44,'tov':1}.get(k,0)) for k in EV}
    plain={'made two':2*val['pts']+val['fgm']+val['fga'],'made three':3*val['pts']+val['fgm']+val['fga'],'missed shot':val['fga'],'made free throw':1+val['fta'],'missed free throw':val['fta'],'assist':val['ast'],'rebound':val['reb'],'steal':val['stl'],'block':val['blk'],'turnover':val['tov'],'foul':val['pf']}
    test=ev(w,~a,~q); print('final',ww,fm(test)); print('plain',fm(plain))
    json.dump(dict(value={k:round(v,4) for k,v in val.items()},oD=-1,oO=ww['oO'],site=ww['site'],plain={k:round(v,2) for k,v in plain.items()},rates={s:{k:round(float(v),5) for k,v in r.items()} for s,r in R.iterrows()},hca=round(float(hca),2),test={k:round(float(v),3) for k,v in test.items()},fit='2009-10 to 2020-21',tested='2021-22 to 2026-27'),open(HERE+'weights.json','w'),indent=0)
    B['gs']=(D.base+D[FREE].values@w).astype('float32'); B['adj']=(-oD+ww['oO']*oO+ww['site']*site).astype('float32')
    B.drop(columns=['o_adjo','o_adjd']).assign(o_net=(B.o_adjo-B.o_adjd).astype('float32')).to_parquet(W+'scored.parquet')
    print('mean score per season',B.groupby('season').gs.mean().round(3).to_dict()); TG[['gid','team_id','season','M']].to_parquet(W+'M.parquet')
if __name__=='__main__': main()
