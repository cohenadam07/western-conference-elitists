"""The re-rank test in the form the page shows (Savant value), node check of that value, second count of the recruit table, and the page files."""
from base import *; import cbb,subprocess
rng=np.random.default_rng(8); out={}; f=pd.read_pickle(OUT+'fresh.pkl'); f['value']=f.value.fillna(0); N2=pd.read_pickle(OUT+'N2.pkl'); THR='2026-12-23'
sp=lambda a,b:float(spearmanr(a,b)[0])
def bc(d,x,t): return float(np.average([sp(v[x],v[t]) for _,v in d.groupby('y')],weights=[len(v) for _,v in d.groupby('y')]))
f['dv']=(f.now*f.dshare).fillna(0); f['rv']=(f.rest*f.rshare).fillna(0)          # what he has added so far / after Dec 23, in points per 100 of team rating
A=f[f.y.between(2013,2025)].copy(); X=lambda d,c:np.column_stack([np.ones(len(d))]+[d[k] for k in c]).astype(float)
def wf(A,t,lag,y1,cs):
    R_=[]
    for y in range(2017,y1+1):
        a=A[(A.y<y-lag)&A[t].notna()]; b=A[(A.y==y)&A[t].notna()].copy()
        for m,c in cs.items(): b[m]=X(b,c)@np.linalg.lstsq(X(a,c),a[t].values.astype(float),rcond=None)[0]
        R_.append(b)
    return pd.concat(R_)
def boot(d,fn,n=400):
    g=[v for _,v in d.groupby('y')]; r=[fn(pd.concat([v.iloc[rng.integers(0,len(v),len(v))] for v in g])) for _ in range(n)]; return [round(float(q),3) for q in np.quantile(r,[.025,.975])]
CS={'rec':['lr'],'dec':['dv'],'both':['dv','lr']}
hits=lambda d,m,t,k=25:float(np.mean([len(set(v.nlargest(k,m).id)&set(v.nlargest(k,t).id)) for _,v in d.groupby('y')]))
f['v1']=f.rate1*f.sh1; A['v1']=A.rate1*A.sh1
for t,lag,y1,nm in (('value',0,2025,'end of season value'),('rv',0,2025,'after Dec 23'),('v1',1,2024,'next season, men who stayed')):
    r=wf(A[(A.dmins>=20)|(A.rr<=100)],t,lag,y1,CS); q=r[r.rr<=100]; out[nm]=dict(n=len(r),n100=len(q),r_all={m:round(bc(r,m,t),3) for m in CS},r_top100={m:round(bc(q,m,t),3) for m in CS},top25={m:round(hits(r,m,t),1) for m in CS},ci_both_dec_all=boot(r,lambda d:bc(d,'both',t)-bc(d,'dec',t)),ci_both_dec_100=boot(q,lambda d:bc(d,'both',t)-bc(d,'dec',t)),ci_dec_rec_100=boot(q,lambda d:bc(d,'dec',t)-bc(d,'rec',t)))
    b=np.linalg.lstsq(X(r,['dv','lr']),r[t].values.astype(float),rcond=None)[0]; out[nm]['weights']=[round(float(v),3) for v in b]; print(nm,json.dumps(out[nm]))
B=f[f.y.between(2013,2025)].copy(); B['dr']=B.groupby('y').dv.rank(ascending=False); B['er']=B.groupby('y').value.rank(ascending=False)
s=B[(B.rr<=25)&(B.dr>75)]; k=B[(B.rr>100)|B.rr.isna()]; k=k[k.dr<=25]
out['slow']=dict(n=len(s),of=int((B.rr<=25).sum()),finished_top25=round(float((s.er<=25).mean()),3),finished_top50=round(float((s.er<=50).mean()),3),nba=round(float(s[s.y<=2021].id.isin(N2[N2.t1.notna()].id).mean()),2)); out['steals']=dict(n=len(k),finished_top25=round(float((k.er<=25).mean()),3),finished_top50=round(float((k.er<=50).mean()),3)); out['dec_top25_kept']=round(float((B[B.dr<=25].er<=25).mean()),3); print(out['slow'],out['steals'],out['dec_top25_kept'])
# node: the site's own function gives the same Savant value
js="""const fs=require('fs'),z=require('zlib');require(process.argv[4]);const S=globalThis.SavantCBB;const o={};for(const s of ['2026-27','2024-25','2018-19']){const d=JSON.parse(z.gunzipSync(fs.readFileSync(process.argv[2]+'public/cbb/s/'+s+'.json.gz')));const v=S.seasonValue(d);d.players.forEach((p,i)=>{if(v[i])o[s+'|'+p[0]]=v[i].total})}fs.writeFileSync(process.argv[3],JSON.stringify(o))"""
open(OUT+'v.cjs','w').write(js); import shutil; shutil.copy(cbb.REPO+'public/savant-cbb.js',OUT+'savant-cbb.cjs'); r=subprocess.run(['node',OUT+'v.cjs',cbb.REPO,OUT+'v.json',OUT+'savant-cbb.cjs'],capture_output=True,text=True); 
if r.returncode: print(r.stderr[-900:])
else:
    v=json.load(open(OUT+'v.json')); M=pd.read_pickle(OUT+'M.pkl'); M=M[M.season.isin(['2026-27','2024-25','2018-19'])&M.value.notna()]; d=np.array([v.get(a+'|'+str(b),np.nan) for a,b in zip(M.season,M.id)])-M.value.values; out['node_value_check']=dict(n=len(d),off=int((np.abs(d)>.11).sum())); print(out['node_value_check'])
# second count of the recruit table: the Data Room's player_seasons and pro_links, no shared code
ps=cbb.table('player_seasons'); ps['y']=ps.season.str[:4].astype(int); ps=ps.sort_values('y'); fi=ps.groupby('player_id').first().reset_index(); fi=fi[(fi['class']=='Fr')]; L=set(cbb.table('pro_links').cbb_player_id)|set(pd.read_parquet('/tmp/w/future/outcomes.parquet').query('t1==t1').player_id); 
o=pd.read_parquet('/tmp/w/future/outcomes.parquet'); L=set(o[o.t1.notna()].player_id); q=[]
for a,b in ((1,10),(11,25),(26,50),(51,100)):
    c=fi[(fi.recruit_rank>=a)&(fi.recruit_rank<=b)&fi.y.between(2013,2021)]; e=fi[(fi.recruit_rank>=a)&(fi.recruit_rank<=b)&fi.y.between(2021,2025)]; q.append((f'{a}-{b}',len(c),round(100*c.player_id.isin(L).mean()),len(e),round(100*float((e.gs/e.gp>=.5).mean()))))
tgm=cbb.table('games'); tgm=tgm[tgm.non_d1==0]; tgm['y']=tgm.season.str[:4].astype(int); nt=pd.concat([tgm[['y','home']].rename(columns={'home':'t'}),tgm[['y','away']].rename(columns={'away':'t'})]).groupby(['y','t']).size(); fi['tg']=[nt.get((a,b),np.nan) for a,b in zip(fi.y,fi.team_id)]; out['second_starts']=[[f'{a}-{b}',round(100*float((lambda e:(e.gs/e.tg>=.5).mean())(fi[(fi.recruit_rank>=a)&(fi.recruit_rank<=b)&fi.y.between(2021,2025)])))] for a,b in ((1,10),(11,25),(26,50),(51,100))]; print('starts, second count',out['second_starts'])
print('second count (band, n, NBA %, n, started half of the games he played %):',q); out['second_recruits']=[list(x) for x in q]
json.dump(out,open(OUT+'i1c.json','w'),default=str)
# ---------- page files
rd=lambda x,n=1:None if x is None or not np.isfinite(float(x)) else round(float(x),n); it=lambda x:None if x is None or not np.isfinite(float(x)) else int(x)
bv=N2.assign(value=N2.value.fillna(0)).sort_values('value').groupby('id').last()[['season','value']]; O=set(N2[N2.t1.notna()].id); cl={}
for y,v in f.groupby('y'):
    v=v.copy(); v['k']=v.value.rank(ascending=False,method='first').astype(int); v['b']=v.id.map(bv.value); v['bk']=v.b.rank(ascending=False,method='first').astype(int); v['s']=v.id.map(bv.season); keep=v[(v.k<=100)|(v.rr<=100)|((v.bk<=50))].sort_values('k')
    cl[v.season.iloc[0]]=dict(of=len(v),players=[[r.id,r.team,it(r.rr),int(r.k),rd(r.value),rd(r.prtg),rd(100*r.sh,0),rd(r.now) if y==2026 else None,int(r.bk),rd(r.b),r.s,int(r.id in O)] for r in keep.itertuples()])
json.dump(dict(through=THR,cols=['id','team','recruit_rank','class_rank','savant_value','player_rating','minutes_pct','rating_pace','best_season_rank','best_season_value','best_season','nba'],
 note='Freshmen by season (first season on file, listed as a freshman). class_rank: by Savant value this season (that season for past classes). recruit_rank null = not ranked or not linked, never zero. best_season: among seasons on file; 2011-12 and 2012-13 are not. nba: played a regular-season minute by Dec 2026. rating_pace: what his line so far says he will rate at the end.',classes=cl),open(HERE+'freshmen.json','w'),separators=(',',':'))
i2=json.load(open(OUT+'i2.json')); c=json.load(open(OUT+'chk.json')); json.dump(dict(through=THR,freshman_year_classes='2021-22 to 2025-26',career_classes='2013-14 to 2021-22',bands=i2['bands'],years=i2['years'],before_after=i2['before_after'],after_year_one=i2['after_year_one'],trend_dec=c['trend_dec']),open(HERE+'recruit_worth.json','w'),separators=(',',':'))
P=pd.read_pickle(OUT+'P3.pkl'); P=P[(P.move==1)&(P.y1>=2017)]; P=P.merge(pd.read_pickle(OUT+'pace.pkl'),on=['id','y1'],how='left'); S={}
def block(v):
    b=dict(n=len(v),old=rd(v.con.sum()),exp=rd(v.exp.sum()),add=rd(v.con1.sum())); live=v.y1.iloc[0]==2026
    if live: b['pace']=rd(v.pc.sum())
    b['gain']=rd((v.pc if live else v.con1).sum()-v.exp.sum()); return b
for y,v in P[P.y1>=2021].groupby('y1'):
    s=v.season1.iloc[0]; T={}
    for t,w in v.groupby('team1'): T.setdefault(t,{})['in']=block(w)
    for t,w in v.groupby('team'): T.setdefault(t,{})['out']=block(w)
    if y>=2026:
        for t,w in v.groupby('team1'): T[t]['men']=[[r.id,r.team,rd(100*r.shr0,0),rd(r.pr0),rd(r.con,1),rd(r.exp,1),rd(100*r.shr1,0),rd(r.pr1),rd(r.con1,1)] for r in w.sort_values('con1',ascending=False).itertuples()]
    S[s]=T
json.dump(dict(through=THR,unit='points per 100 possessions of team rating: player rating x share of the minutes',men_cols=['id','from_team','old_minutes_pct','old_rating','old_points','expected_points','minutes_pct','rating','points'],gain_note='gain = add less exp; in the season in progress pace less exp, where pace is where the line so far (counts .86) and the spring forecast (.26) say he will finish',note='Men who came from another D1 school (last season there, at most two years ago) and have played for the new one. Junior college men, freshmen and men who have not played are not counted.',seasons=S),open(HERE+'portal_classes.json','w'),separators=(',',':'))
Q=pd.read_pickle(OUT+'P4.pkl'); im={}
for y,v in Q[(Q.sh1>=.4)&(Q.y1>=2017)].groupby('y1'):
    key='dgain' if y==2026 else 'gain'; v=v[v[key].notna()]; w=v.nlargest(100 if y==2026 else 25,key); im[v.season1.iloc[0]]=dict(of=len(v),players=[[r.id,r.team,r.team1,rd(r.prtg+0),rd(100*r.sh0,0),rd(r.exp),rd(r.prtg1),rd(100*r.sh1,0),rd(r.now) if y==2026 else None,rd(getattr(r,key)),rd(r.ppg),rd(r.ppg1)] for r in w.itertuples()])
json.dump(dict(through=THR,cols=['id','old_team','team','rating_last','minutes_pct_last','rating_expected','rating_now','minutes_pct','rating_pace','gain_over_expected','ppg_last','ppg'],note='300+ minutes last season and 40% of the minutes this season. Ratings here leave out the recruiting part. In the season in progress the gain is rating_pace less rating_expected.',seasons=im),open(HERE+'most_improved.json','w'),separators=(',',':'))
for n in ('freshmen','recruit_worth','portal_classes','most_improved'): print(n,os.path.getsize(HERE+n+'.json')//1024,'KB')
# lists for the write-up
pd.set_option('display.width',220); v=f[f.y==2026].copy(); v['k']=v.value.rank(ascending=False,method='first'); c=['k','name','tname','rr','prtg','value','sh','now']
print(v[((v.rr>100)|v.rr.isna())].nsmallest(8,'k')[c].round(1).to_string()); print(v[v.rr<=25].nlargest(9,'k')[c].round(1).to_string()); print(v.nsmallest(10,'k')[c].round(1).to_string())
x=P[P.y1==2026].copy(); g=x.groupby('tname1').agg(add=('con1','sum'),pace=('pc','sum'),exp=('exp','sum')).round(1); g['g']=g['add']-g.exp; g['gp']=g.pace-g.exp; print(g.nlargest(8,'gp').to_string()); print('rank agreement so far vs pace',sp(g['add'],g.pace),sp(g.g,g.gp))
for t in ('Indiana','Memphis'): print(x[x.tname1==t][['nm','tname','shr0','pr0','exp','shr1','pr1','con1']].round(2).to_string())
print(Q[(Q.y1==2026)&Q.nm1.isin(['Max Weisbrod','Jayden Reid','Mohammad Habhab','Andrej Stojakovic','Dior Johnson'])][['nm1','tname','tn1','ppg','ppg1','mpg','mpg1','exp','now','dgain']].round(1).to_string())

z=Q[(Q.y1==2026)&(Q.sh1>=.4)]; print('men on the improved pool',len(z)); print(z.nlargest(16,'dgain')[['nm1','tn1','cl1','prtg','exp','prtg1','now','dgain','ppg','ppg1']].round(1).to_string()); L5=['23','7','8','2','4']; print(z[z.conf1.astype(str).isin(L5)].nlargest(12,'dgain')[['nm1','tn1','cl1','prtg','exp','prtg1','now','dgain','ppg','ppg1']].round(1).to_string())
y=P[P.y1==2026]; w=y.groupby('tname').agg(n=('id','size'),add=('con1','sum'),pace=('pc','sum'),exp=('exp','sum')).round(1); w['g']=w.pace-w.exp; print(w.nlargest(6,'add').to_string()); print(w.nlargest(6,'g').to_string()); print(g.nsmallest(5,'gp').to_string()); print(g.nlargest(6,'add').to_string())
