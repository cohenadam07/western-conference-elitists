"""The eight past seasons again, each from the morning of Dec 29, run on the forecast's own margins (next_march.simulate, as the site runs it).
Every setting from seasons before the one tested. Run by run, in the layout stakes/need.py and stakes/stakes.py read.
python3 runs2.py SEASON RUNS (OUT: the folder the runs go to)"""
import os,sys,time,pickle; os.environ.update(OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',CBB_REPLAYS='/tmp/nightly/b1/rep'); sys.dont_write_bytecode=True
R='/home/user/western-conference-elitists/'; sys.path[:0]=[R+'research/cbb-next/march',R+'pipeline/college','/tmp/w/lib']
import numpy as np, pandas as pd, sim, backtest as BT, next_march as M, forecast as F
OUT=os.environ.get('OUT','/tmp/nightly/redo/'); os.makedirs(OUT,exist_ok=True); T=sys.argv[1]; N=int(sys.argv[2])
src=open(R+'pipeline/college/next_march.py').read(); a='        ss = -likes(P["seed"])'; assert src.count(a)==1
ns={'__name__':'nm','__file__':M.__file__,'KEEP':None}; exec(compile(src.replace(a,'        KEEP(ids, sc, x, wins, cwin, inn, auto, first)\n'+a),M.__file__,'exec'),ns)
B={k:[] for k in ('hw','w','cw','inn','auto','first')}; top,share={},[]
def keep(ids,sc,x,wins,cwin,inn,auto,first):
    top.update(ids=list(ids),sc=sc.reset_index(drop=True))
    for k,v in (('hw',x>0),('inn',inn),('auto',auto),('first',first)): B[k].append(np.packbits(v,axis=1))
    lg=pd.Series([CF[t] for t in ids]); best=pd.DataFrame(cwin).groupby(lg).transform('max').values; share.append((cwin>best-.25).sum(1))        # first, alone or shared
    B['w'].append(np.rint(wins).astype(np.uint8)); B['cw'].append(np.rint(cwin).astype(np.uint8))
ns['KEEP']=keep
SS=[s for s in F.seasons('2025-26') if s<=T]; reps={s:pd.read_pickle(f'/tmp/nightly/b1/rep/{s}.pkl') for s in SS}; X0=pd.read_pickle('/tmp/w/march/ahead.pkl')
def floors(s,x): return x.assign(building=x.home*x.h.map(F.buildings(pd.concat([reps[q] for q in SS if q<s] or [reps[s].iloc[:0]]),s)).fillna(0.))
L=F.layer(pd.concat([floors(s,reps[s]) for s in SS if s<T])); w=L['w']; X=[]
for s in SS:
    x=floors(s,pd.read_pickle(f'/tmp/nightly/b1/ahead-{s}-12-29.pkl').reset_index(drop=True)); c=sim.conf(s); mu=F.apply(x,L)[0]-(1-M.still_out(x.lead))*w['sat_out']*x.sat_out; x=x.assign(mu=mu,T=s,y=x.actual,site=1.-x.neutral,hc=x.h.map(c),ac=x.a.map(c)); X.append(x.assign(same=(x.hc==x.ac)*1,e=x.y-x.mu))
q=X.pop(); assert (q['T']==T).all(); past=pd.concat(X,ignore_index=True); P=sim.params(T,X0)|sim.varcomp(past)|dict(slope=1.)
d0=f'{T[:4]}-12-29'; G,Lg=F.games(T),F.logs(T); PT=F.Season(T,gm=G[G.date<d0].reset_index(drop=True),lg=Lg[Lg.date<d0].reset_index(drop=True)).parts; r=pd.read_pickle(f'/tmp/nightly/b1/r-{T}-12-29.pkl')
own=np.concatenate(PT.on(d0),axis=1)@np.array([w[c] for c in F.PART_COLS]); mine=(r.net*r['lt']/100*(w['m']+w['m_early']*np.exp(-r.gp/8))+pd.Series({t:own[i] for t,i in PT.teams.items()}).reindex(r.index).fillna(0.)).to_dict()        # as next_march.known
s=BT.setup(T,f'{T[:4]}-12-29'); st=mine; sc=s['sched'].assign(mu=s['sched'].gid.map(q.set_index('gid').mu)); gone=int(sc.mu.isna().sum()); lost=sc[sc.mu.isna()]
assert gone==0 or not (lost.home.isin(s['cf'])&lost.away.isin(s['cf'])).any(),lost
sc=sc.dropna(subset='mu'); CF=s['cf']; t=time.time(); o,_,sd,_=ns['simulate'](s['asof'],st,s['played'],sc,s['cf'],s['plans'],P,N,nat=s['nat'],pairs=(2,2),out_teams=s['out_teams'])
d=dict(top,N=N,t=o,**{k:np.concatenate(v,1) for k,v in B.items()}); d['champ']=d['auto']; pickle.dump(d,open(f'{OUT}bt_{T}.pkl','wb'))
o['cshare']=sum(share)/N; o['pts']=pd.Series(mine).reindex(o.index); o['seed']=(sd@np.arange(17))/np.maximum(sd.sum(1),1e-9); o=o.join(BT.truth(T).add_prefix('y_')); o['season'],o['name']=T,sim.teams(T).name.reindex(o.index); g=s['sched']; fw=pd.concat([g.home[g.m>0],g.away[g.m<0]]).value_counts(); o['fin_w']=o.now_w+fw.reindex(o.index).fillna(0); o.to_pickle(f'{OUT}{T}_12-29.pkl')
print(T,'layer from',SS[0],'to',SS[-2],'| no margin',gone,'of',len(g),'| teams',len(st),'of',len(s['st']),{k:round(P[k],3) for k in ('home','s0','q','conf_sd','sd')},'field Brier %.3f'%((o.inn-o.y_inn.fillna(0))**2).sum(),round(time.time()-t),'s',flush=True)
