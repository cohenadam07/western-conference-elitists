"""Is the cost of a step up hidden by who gets to take it? Three checks that do not lean on the men who moved."""
from model import *; import cbb_path,cbb,json
P=pd.read_pickle(OUT+'P.pkl'); D=load(); out={}
rng=np.random.default_rng(3)
# 1. the same man, the same season: his games against better teams and worse ones (no selection: the schedule picked them)
net=P.drop_duplicates(['season','team']).set_index(['season','team']).net
W={'min':('min',None),'pts40':('pts','min'),'ast40':('ast','min'),'reb40':('reb','min'),'tov40':('tov','min'),'stl40':('stl','min'),'blk40':('blk','min'),'pf40':('pf','min'),'fga40':('fga','min'),'fg3a40':('fg3a','min'),'ts':('ts','tsa'),'fg3':('fg3m','fg3a'),'fg2':('f2m','f2a'),'ft':('ftm','fta')}
acc={}
for s in cbb.SEASONS[:-1]:
    g=cbb.table('player_games',[s]); g=g[(g.non_d1==0)&(g['min']>0)].copy(); g['x']=pd.MultiIndex.from_arrays([g.season,g.opponent_id]).map(net); g=g[g.x.notna()]
    g['x']=g.x.astype(float)/10; g=g[g.groupby('player_id')['min'].transform('sum')>=300]
    g['f2m']=g.fgm-g.fg3m; g['f2a']=g.fga-g.fg3a; g['tsa']=2*(g.fga+.44*g.fta); g['ts']=g.pts
    pid=g.player_id.values
    for k,(a,b) in W.items():
        w=np.ones(len(g)) if b is None else g[b].values.astype(float); mul=1 if b is None else (40 if b=='min' else 100)
        o=w>0; y=mul*g[a].values[o]/w[o]; x=g.x.values[o]; ww=w[o]; f=pd.DataFrame({'i':pid[o],'w':ww,'wx':ww*x,'wy':ww*y})
        t=f.groupby('i')[['w','wx','wy']].transform('sum'); X=x-(t.wx/t.w).values; Y=y-(t.wy/t.w).values
        f['xy']=ww*X*Y; f['xx']=ww*X*X; q=f.groupby('i')[['xy','xx']].sum(); acc.setdefault(k,[]).append(q)
for k,q in acc.items():
    q=pd.concat(q).values; b=q[:,0].sum()/q[:,1].sum(); se=np.sqrt(((q[:,0]-b*q[:,1])**2).sum())/q[:,1].sum(); out.setdefault('same_man_per10_opponent',{})[k]=[round(b,3),round(b-1.96*se,3),round(b+1.96*se,3)]
print('same man, opponent 10 points better:',out['same_man_per10_opponent'])
# how much does a man's schedule change with his league?
g=pd.concat([cbb.table('player_games',[s],['season','player_id','opponent_id','non_d1']) for s in cbb.SEASONS[:-1]]); g=g[g.non_d1==0]; g['x']=pd.MultiIndex.from_arrays([g.season,g.opponent_id]).map(net); sos=g.groupby(['season','player_id']).x.mean()
D['sos0']=pd.MultiIndex.from_arrays([D.season,D.id]).map(sos); D['sos1']=pd.MultiIndex.from_arrays([D.season1,D.id]).map(sos)
# 2. teams that changed leagues with the man still on them
D=D[D.y1<=2025]; pr=fit(D,'prtg',('A',)); D['r']=rating(D,pr); D['dC']=(D.conf_net1-D.conf_net)/10; m=(D.move==1)&D.sos1.notna()
out['schedule_per10_league']=round(float(np.polyfit(D.dC[m]*10,(D.sos1-D.sos0)[m].astype(float),1)[0]),3); print('schedule change per point of league change',out['schedule_per10_league'])
out['realigned']={}; out['ipw']={}
ch=(D.move==0)&(D.conf!=D.conf1)&(D.dC.abs()>=.4); print('men whose team changed leagues by 4+ points:',ch.sum(),'teams',D[ch].groupby(['team','y1']).ngroups)
def Xs(d,m,s): return np.column_stack([np.ones(len(d)),m]+[d[x].values for x in ['p_Wing','p_Forward','p_Center','h','c0','c1','C0','T0']]+[d.share.values/100]+([d.r.values] if s!='prtg' else [])).astype(float)
# 3. chance of moving up from what the box score shows; weight the men who did to look like the men who did not
from scipy.optimize import minimize
low=D[D.conf_net<10].copy(); low['up']=((low.move==1)&(low.dC>=.5)).astype(float)
Z=np.column_stack([low[c].values.astype(float) for c in ['r','share','p_Wing','p_Forward','p_Center','h','c0','c1','C0','T0','usg','ppg','ts']]); Z=np.nan_to_num((Z-np.nanmean(Z,0))/np.nanstd(Z,0)); Z=np.column_stack([np.ones(len(Z)),Z,Z[:,0]**2,(low.y1.values-2018)/5.])
f=lambda b:(np.logaddexp(0,Z@b)-low.up.values*(Z@b)).mean()+1e-3*(b@b); G=lambda b:Z.T@(1/(1+np.exp(-Z@b))-low.up.values)/len(Z)+2e-3*b
b=minimize(f,np.zeros(Z.shape[1]),jac=G).x; ph=1/(1+np.exp(-Z@b)); low['ph']=ph; low['odds']=np.clip((1-ph)/ph,None,np.quantile(((1-ph)/ph)[low.up==1],.97))
from scipy.stats import rankdata
rk=rankdata(ph); n1=low.up.sum(); out['who_moves_up_auc']=round((rk[low.up==1].sum()-n1*(n1+1)/2)/(n1*(len(low)-n1)),3); print('AUC of who moves up',out['who_moves_up_auc'],'n up',int(n1))
print('rating last season: moved up',low[low.up==1].r.mean().round(2),'did not',low[low.up==0].r.mean().round(2),'| ppg',low[low.up==1].ppg.mean().round(1),low[low.up==0].ppg.mean().round(1))
for s in ['mpg','ppg','usg','pts70','ts','fg2','fg3','ast70','tov','reb70','stl','blk','pf70','prtg','gs40']:
    p=fit(D[D.move==0],s,('A',)); e=D[ok1(D,s)&D[s].notna()]; X=Xs(e,shrink(e,s,p),s); y=e[s+'1'].values.astype(float); w=wt(e,s); st=((e.move==0)&(e.conf==e.conf1)).values
    bb=wls(X[st],y[st],w[st]); z=pd.Series(y-X@bb,e.index); ws=pd.Series(w,e.index)
    q=e.index[ch[e.index]]; x=D.dC[q].values; yy=(z[q]).values; sl=[]; tm=(D.team[q]+'_'+D.y1[q].astype(str)).values; u=np.unique(tm)
    sc=lambda i:np.sum(ws[q].values[i]*x[i]*yy[i])/np.sum(ws[q].values[i]*x[i]**2)
    idx={t:np.where(tm==t)[0] for t in u}
    for _ in range(400): sl.append(sc(np.concatenate([idx[t] for t in rng.choice(u,len(u))])))
    out['realigned'][s]=[round(float(v),3) for v in (sc(np.arange(len(q))),*np.quantile(sl,[.025,.975]))]
    i=low.index[(low.up==1)].intersection(e.index); a=np.average(z[i],weights=ws[i]); od=low.odds[i]; c=np.average(z[i],weights=ws[i]*od); bt=[]
    for _ in range(300): j=rng.choice(i,len(i)); bt.append(np.average(z[j],weights=ws[j]*low.odds[j])-np.average(z[j],weights=ws[j]))
    out['ipw'][s]=dict(as_moved=round(float(a),3),reweighted=round(float(c),3),diff_ci=[round(float(v),3) for v in np.quantile(bt,[.025,.975])]); print(s,'realigned per10',out['realigned'][s],'ipw',out['ipw'][s])
out['realigned_n']=[int(ch.sum()),int(D[ch].groupby(['team','y1']).ngroups)]
# men who moved up and hardly played: not graded on rates
u=D[(D.move==1)]; out['under200']={k:round(float((u[g].mins1<200).mean()),3) for k,g in {'up':u.dC>.5,'side':u.dC.abs()<=.5,'down':u.dC<-.5}.items()}; out['under200']['stayed']=round(float((D[D.move==0].mins1<200).mean()),3); print(out['under200'])
json.dump(out,open(OUT+'selection.json','w'))
