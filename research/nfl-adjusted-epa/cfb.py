import os; os.environ['OPENBLAS_NUM_THREADS']='2'
import sys; sys.path.insert(0,'/tmp/w/src'); from model import *; import pickle
m=sys.argv[1]; d=pd.read_parquet('/tmp/w/cfb/all.parquet'); P=d['pass'].astype(str).isin(['True','1','1.0'])
if m=='pass': d=d[P&d.passer_player_id.notna()]; d['who']=d.passer_player_id; d['y']=d.EPA
elif m=='run': d=d[~P&d.rusher_player_id.notna()]; d['who']=d.rusher_player_id; d['y']=d.EPA
else: d=d[P&d.receiver_player_id.notna()]; d['who']=d.receiver_player_id; d['y']=d.EPA
d=d.reset_index(drop=True); d['who']=d.who.astype(float).astype('int64').astype(str)
if d.passer_player_id.dtype!=object: d['passer_player_id']=d.passer_player_id.fillna(-1).astype(float).astype('int64').astype(str)
S=d.season.astype(str); off=d['start.pos_team.id'].astype(str); de=d['start.def_pos_team.id'].astype(str)
dn=d['start.down'].astype(int).astype(str); sd=d['start.pos_score_diff'].astype(float); tm=d['start.adj_TimeSecsRem'].astype(float)
late=pd.Series(np.where(tm>1800,'h1',np.where(tm>900,'q3',np.where(tm>300,'q4a','q4b'))))
def st(*x): return sp.hstack([onehot(k)[0] for k in x]).tocsr()
B={'c:season':st(S),'c:home':sp.csr_matrix(np.where(d['start.is_home'].astype(str).isin(['True','1','1.0']),1.,-1.)[:,None]),
 'c:down/dist/field':st(dn+'_'+cut(d['start.distance'],[0,1,2,3,4,6,9,10,14,99]).astype(str),cut(d['start.yardsToEndzone'],[0,2,5,10,15,20,30,40,50,60,75,85,95,100]).astype(str)),
 'c:score/clock':st(late+'_'+cut(sd,[-99,-24,-14,-7,-3,0,3,7,14,24,99]).astype(str)),
 'ME':onehot(d.who)[0],'MEs':onehot(d.who+S)[0],'PROG':onehot(off)[0],'OFFs':onehot(off+S)[0],'DPROG':onehot(de)[0],'DEFs':onehot(de+S)[0],'GAME':onehot(d.game_id.astype(str)+off)[0]}
if m!='pass': 
    q=d.sort_index(); qb=d.passer_player_id if m=='rec' else None
    if m=='rec': B['QBc']=onehot(qb)[0]; B['QBs']=onehot(qb+S)[0]
G=Gram(d.y-d.y.mean(),B,d.season,fixed=['c:season','c:home']); mu=d.y.mean(); F=Fit(G,sorted(G.G)); t=time.time()
for i in range(12): 
    F.fit(1,probes=5,relax=1.4 if i<9 else 1)
    if time.time()-t>45: break
print(m,len(d),i,round(F.se,3),{k:round(v**.5,4) for k,v in F.sig.items()}); sig,se=F.sig,F.se; cm=F.b[G.off['c:home']]; print('home',cm)
R=[]; reg=(d.wk<20).values; D=['DPROG','DEFs']; C=['c:home','c:down/dist/field','c:score/clock']; Q=['QBc','QBs'] if m=='rec' else []; T=['PROG','OFFs']
for Y in range(2018,2027):
    f=Fit(G,[s for s in G.G if s<=Y],sig=sig,se=se).fit(0); r=np.where((G.season==Y)&reg)[0]; o=pd.DataFrame({'who':d.who.values[r],'team':off.values[r],'raw':G.y[r]+mu}); 
    for nm,ks in (('def',D),('ctx',C),('cast',T+Q),('rating',['ME','MEs'])): o[nm]=sum(f.part(k,r) for k in ks); o[nm]-=o[nm].mean()
    g=o.groupby('who'); a=g[['raw','def','ctx','cast','rating']].mean(); a['n']=g.size(); a['team']=g.team.agg(lambda s:s.value_counts().index[0]); a['season']=Y; R.append(a.reset_index())
t=pd.concat(R); t['adjD']=t.raw-t['def']; t['adjDC']=t.adjD-t.ctx; t['adjAll']=t.adjDC-t.cast; t.to_parquet(f'/tmp/w/cfb/walk_{m}.parquet')
q={'pass':150,'run':80,'rec':40}[m]; a=t[t.n>=q]; b=a[['who','season','raw','n','team','adjDC']].copy(); b.season-=1; x=a.merge(b,on=['who','season'],suffixes=('','_n')); ch=(x.team!=x.team_n).values
def r_(z,i,j): w=(z.n*z.n_n/(z.n+z.n_n)).values; i=z[i]-np.average(z[i],weights=w); j=z[j]-np.average(z[j],weights=w); return (w*i*j).sum()/np.sqrt((w*i*i).sum()*(w*j*j).sum())
print('pairs',len(x),'moved',ch.sum()); 
for k in('raw','adjD','adjDC','adjAll','rating'): print(f"{k:8s}",[round(r_(z,k,j),3) for z,j in ((x,'raw_n'),(x[~ch],'raw_n'),(x[ch],'raw_n'),(x,'adjDC_n'),(x[ch],'adjDC_n'))])
