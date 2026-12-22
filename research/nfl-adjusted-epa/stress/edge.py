import sys,os,shutil,json,gzip,time,warnings
warnings.filterwarnings('ignore'); sys.dont_write_bytecode=True
A='/home/user/western-conference-elitists/pipeline/football/adjepa'; SRC='/tmp/w/pr'; name=sys.argv[1]; D='/tmp/w/st/e_'+name
import pandas as pd,numpy as np
shutil.rmtree(D,ignore_errors=True); os.makedirs(D+'/pbp'); os.makedirs(D+'/part')
for f in('players.csv','schedules.csv','ftn_2026.csv',"snaps_2026.csv","advw_def_2026.csv"): shutil.copy(SRC+'/'+f,D)
p=pd.read_parquet(SRC+'/pbp/pbp_2026.parquet'); last=int(p.week.max())
def cut(w):
    global p; p=p[p.week<=w]; s=pd.read_csv(D+'/snaps_2026.csv');s[s.week<=w].to_csv(D+'/snaps_2026.csv',index=False)
    f=pd.read_csv(D+'/ftn_2026.csv',low_memory=False);f[f.nflverse_game_id.isin(p.game_id)].to_csv(D+'/ftn_2026.csv',index=False)
def ed(f,fn): t=pd.read_csv(D+'/'+f,low_memory=False); fn(t).to_csv(D+'/'+f,index=False)
if name[:4]=='week': cut(int(name[4:]))
if name=='noftn': os.remove(D+'/ftn_2026.csv')
if name=='latesnaps': ed('snaps_2026.csv',lambda t:t[t.week<last])
if name=='nosnaps': os.remove(D+'/snaps_2026.csv')
if name=='emptysnaps': ed('snaps_2026.csv',lambda t:t[:0])
if name=='nochart': os.remove(D+'/advw_def_2026.csv')
if name=='latechart': ed('advw_def_2026.csv',lambda t:t[t.week<last])
if name=='dupes': ed('advw_def_2026.csv',lambda t:pd.concat([t,t[t.week==3]]))
if name=='dupes': ed('snaps_2026.csv',lambda t:pd.concat([t,t[t.week==3]])); ed('ftn_2026.csv',lambda t:pd.concat([t,t[:500]]))
if name=='dupsnapsonly': ed('snaps_2026.csv',lambda t:pd.concat([t,t[t.week==3]]))
if name=='nocoach': ed('schedules.csv',lambda t:t.assign(home_coach=t.home_coach.where(t.season!=2026),away_coach=t.away_coach.where(t.season!=2026)))
if name=='newman':
    q=p[p.qb_dropback==1].passer_player_id.value_counts().index[0]; ed('players.csv',lambda t:t[t.gsis_id!=q]); print('dropped',q)
if name=='shuffled': p=p.sample(frac=1,random_state=3); ed('snaps_2026.csv',lambda t:t.sample(frac=1,random_state=3)); ed('players.csv',lambda t:t.sample(frac=1,random_state=3))
p.to_parquet(D+'/pbp/pbp_2026.parquet')
os.environ['NFL_RAW']=D; sys.path[:0]=[A]; os.chdir('/tmp/w/st')
import season as S,check as C
st=S.load_state(2026)
try:
    t=time.time(); r=S.run(2026,st); a=S.as_json(r[0],2026,r[1]); t=time.time()-t
except Exception as e: print(name,'BUILD STOPPED:',type(e).__name__,e); sys.exit()
json.dump(a,open('/tmp/w/st/e_%s.json'%name,'w'))
try: b=C.again(2026,st)
except BaseException as e: print(name,'built; second calc stopped:',type(e).__name__,e); b=None
full='/tmp/w/st/e_all.json'; F=json.load(open(full)) if os.path.exists(full) else None
for k,mn in(("pass",50),("run",30)):
    tot=lambda v:v[1]+sum(v[2].values()); v=a[k]; bad=[i for i,q in v.items() if not np.isfinite(tot(q))]
    big=max((abs(z),i,pn) for i,q in v.items() if q[0]>=mn for pn,z in q[2].items()) if any(q[0]>=mn for q in v.values()) else None
    gap=max([abs(v[i][2][z]-b[k][i][2][z]) for i in v if i in b[k] and v[i][0]>=mn for z in v[i][2]] or [0]) if b else None
    s='%s %s: %d men, %.1fs, not finite %d, largest part %s, two calcs differ by %s, same men %s'%(name,k,len(v),t,len(bad),big and '%.3f (%s)'%(big[0],big[2]),gap is not None and '%.6f'%gap,b and set(v)==set(b[k]))
    if F:
        c=[i for i in v if i in F[k] and v[i][0]>=mn]; s+=', vs today corr of parts %.3f, max shift %.3f'%(np.corrcoef([tot(v[i])-v[i][1] for i in c],[tot(F[k][i])-F[k][i][1] for i in c])[0,1],max(abs((tot(v[i])-v[i][1])-(tot(F[k][i])-F[k][i][1])) for i in c)) if len(c)>2 else ''
    print(s)
for k in('route','cov','rush','stop','punt','kick'):
    v=a.get(k,{}); q=(b or {}).get(k,{}); mx=max([abs(v[i][1]-q[i][1])/max(v[i][0],1) for i in v if i in q]+[abs(z-q[i][2].get(pn,0))/(max(v[i][0],1) if k=='route' else 1) for i in v if i in q and v[i][0]>=10 for pn,z in v[i][2].items()] or [0])
    print('  ',k,len(v),len(q),'same men',set(v)==set(q),'differ by %.6f'%mx,'finite',all(np.isfinite([x[0],x[1],*x[2].values()]).all() for x in v.values()))
shutil.rmtree(D)
