"""The file the page loads, this season's list, the browser code check, a December check and a second calculation."""
from ranges import *; import cbb_path,cbb,json,subprocess
from levels_cut import *; import lists_core as LC
rng=np.random.default_rng(9); P=pd.read_pickle(OUT+'P.pkl'); D=load(); D=D[D.y1<=2025].reset_index(drop=True)
pr=fit(D,'prtg',('A',)); r=pd.Series(rating(D,pr),D.index); CO={}
lab={'mpg':'Minutes a game','ppg':'Points a game','rpg':'Rebounds a game','apg':'Assists a game','pts70':'Points per 70 possessions','usg':'Usage','ts':'True shooting','fg3':'3-point %','fg3a70':'3s taken per 70','fg2':'2-point %','ft':'Free throw %','ast70':'Assists per 70','tov':'Turnover %','reb70':'Rebounds per 70','orb':'Offensive rebound %','drb':'Defensive rebound %','stl':'Steal %','blk':'Block %','pf70':'Fouls per 70','prtg':'Player rating','gs40':'Game score per 40 min'}
rd=lambda v:[float(f'{x:.5g}') for x in v]; F={}
for s in ALL:
    p=fitall(D,s,r); F[s]=p; CO[s]=dict(label=lab[s],sample=ALL[s],k=p['k'],w=p['w'],mu=rd(p['mu']),b=rd(p['b_C']),rng=rd(p['rng']),floor=round(p['floor'],4),q=rd(p['q']),lim=LIM.get(s))
CO['_rating']=dict(k=pr['k'],w=pr['w'],mu=rd(pr['mu']))
nm=lambda s:F[s]['n_C']
T=P[P.y==2026].drop_duplicates('team'); cf=T.groupby('conf').agg(n=('team','size'),net=('net','mean'),ex=('tname',lambda x:sorted(x)[:3]))
CN={'23':'SEC','7':'Big Ten','8':'Big 12','2':'ACC','4':'Big East'}
doc=dict(made='2026-12-29',fit='moves and returns from 2009-10 through 2025-26',order_mu=['1']+MU,order_b=nm('ppg'),order_b_rating=nm('prtg'),
  notes=dict(C0='his league: average team rating / 10',T0='(his team rating - his league average)/10',C1='new league average / 10',T1='(new team rating - new league average)/10; 0 = a typical team there',dC='C1-C0',dT='T1-T0',h='(height in inches - 77)/3',c0='freshman',c1='sophomore',share='share of team minutes, 0 to 1',rating='player rating pulled to the mean with _rating',m='(n*this season + w*n_before*last season + k*mu)/(n + w*n_before + k)',range='line + q * max(floor, rng . [1, line, 1/sqrt(n+20), |dC|])'),
  leagues={c:dict(name=CN.get(c),net=round(float(v.net),1),teams=v.ex) for c,v in cf.sort_values('net',ascending=False).iterrows()},stats=CO)
f=cbb.table('player_seasons',['2026-27'])[['conf_id','team']]
json.dump(doc,open('translate.json','w'),separators=(',',':'))
# this season's list
a=LC.pool(P,2026,150); five=top5(2026); L=float(T[T.conf.isin(five)].net.mean()); BT=float(T[T.conf=='7'].net.mean()); a=a[~a.conf.isin(five)&(a.net<L)].copy()
a['conf_p1']=L; a['net_p1']=L; a['move']=1; a['gap']=0; a=prep(a).reset_index(drop=True); ra=rating(a,pr)
for s in ALL:
    C,lo,hi=band(a,s,F[s],predict(a,s,F[s],'C',ra)); a['t_'+s],a['lo_'+s],a['hi_'+s]=C,lo,hi
a['rk']=a.t_prtg.rank(ascending=False); a['rk_ppg']=a.ppg.rank(ascending=False); a['rk_gs']=a.t_gs40.rank(ascending=False); a=a.sort_values('rk')
print('typical top-five school',round(L,1),'pool',len(a)); pd.set_option('display.width',250)
print(a.head(20)[['name','tname','cls','mpg','ppg','ts','prtg','t_mpg','t_ppg','lo_ppg','hi_ppg','t_ts','t_prtg','lo_prtg','hi_prtg','rk_ppg','rk_gs']].round(1).to_string())
json.dump(dict(season='2026-27',through='2026-12-28',to='a typical team in the ACC, Big Ten, Big 12, Big East or SEC',level=round(L,1),pool=len(a),players=[dict(id=x.id,team=x.team,name=x.name_,cls=x.cls,g=int(x.gp),rank=int(i+1),ppg_rank=int(x.rk_ppg),now={s:round(float(getattr(x,s)),1) if np.isfinite(getattr(x,s)) else None for s in SH},there={s:[round(float(getattr(x,p+s)),1) for p in ('t_','lo_','hi_')] for s in SH}) for i,x in enumerate(a.head(100).rename(columns={'name':'name_'}).itertuples())]) if (SH:=['mpg','ppg','rpg','apg','ts','usg','prtg']) else 0,open('portal_list_2026-27.json','w'),separators=(',',':'))
# browser code gives the same numbers
smp=a.sample(150,random_state=1); inp=[]
for (_,x),q in zip(smp.iterrows(),range(150)):
    g=lambda v:None if v is None or not np.isfinite(float(v)) else float(v)
    inp.append(dict(pos=x.pos,ht=g(x.ht) if x.ht==x.ht else 77+3*x.h,cls=x.cls if isinstance(x.cls,str) else None,league=x.conf_net,team=x.net,share=x.share/100,now={s:g(x[s]) for s in ALL},n={c:g(x[c]) for c in set(ALL.values())},before={s:g(x[s+'_b']) for s in ALL},n_before={c:g(x[c+'_b']) for c in set(ALL.values())},want={s:[x['t_'+s],x['lo_'+s],x['hi_'+s]] for s in ALL}))
json.dump(dict(L=L,p=inp),open(OUT+'js.json','w')); print(subprocess.run(['node','check.mjs',OUT+'js.json'],capture_output=True,text=True))
