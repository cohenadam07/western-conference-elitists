"""December test for the portal ranking, like-for-like freshman trend at Christmas, independent January-on test for most improved, second calculations."""
from base import *; import cbb
rng=np.random.default_rng(7); out={}; N=pd.read_pickle(OUT+'N.pkl'); N2=pd.read_pickle(OUT+'N2.pkl'); P=pd.read_pickle(OUT+'P3.pkl'); Q=pd.read_pickle(OUT+'P4.pkl')
# 3. does a December portal ranking hold? rating so far x share of minutes so far against the full season
m=P[P.move==1].merge(N[['id','y','now','dshare']].rename(columns={'y':'y1','now':'dn','dshare':'ds'}),on=['id','y1'],how='left'); m['raw']=(m.dn*m.ds).fillna(0); m['ds']=m.ds.fillna(0); m['dcon']=np.nan
# where he will finish: his line so far and the spring forecast, weights from earlier classes only
XX=lambda d:np.column_stack([np.ones(len(d)),d.raw,d.ds,d.exp]).astype(float)
for y in range(2017,2027): a=m[m.y1<y]; b=m.y1==y; w=np.linalg.lstsq(XX(a),a.con1.values.astype(float),rcond=None)[0]; m.loc[b,'dcon']=XX(m[b])@w
out['pace_weights']=dict(zip(['const','so far','minutes share','spring forecast'],[round(float(v),3) for v in w])); print(out['pace_weights']); m.rename(columns={'dcon':'pc'})[['id','y1','pc']].to_pickle(OUT+'pace.pkl')
C=m.groupby(['team1','y1']).agg(n=('id','size'),dec=('dcon','sum'),add=('con1','sum'),exp=('exp','sum'),old=('con','sum'),name=('tname1','first')).reset_index(); C['g']=C['add']-C.exp; C['dg']=C.dec-C.exp; E=C[C.y1.between(2017,2025)]
hit=lambda a,b,k:round(float(np.mean([len(set(v.nlargest(k,a).team1)&set(v.nlargest(k,b).team1)) for _,v in E.groupby('y1')])),1)
out['portal_dec']=dict(classes=len(E),r_add=round(E.dec.corr(E['add']),3),r_gain=round(E.dg.corr(E.g),3),top10_add=hit('dec','add',10),top25_add=hit('dec','add',25),top10_gain=hit('dg','g',10),top25_gain=hit('dg','g',25),preseason_top10_add=hit('exp','add',10),old_school_top10=hit('old','add',10),dec_top10_gain=round(float(np.mean([v.nlargest(10,'dg').dg.mean() for _,v in E.groupby('y1')])),2),final_of_those=round(float(np.mean([v.nlargest(10,'dg').g.mean() for _,v in E.groupby('y1')])),2)); print(out['portal_dec'])
print('best classes, gain:',[(int(y),v.nlargest(3,'g')[['name','g']].round(1).values.tolist()) for y,v in E[E.y1>=2021].groupby('y1')]); print('best classes, add:',[(int(y),v.nlargest(3,'add')[['name','add']].round(1).values.tolist()) for y,v in E[E.y1>=2021].groupby('y1')])
# second calculation of the repeat: ranks, and against zero persistence by shuffling schools within a season
a=E[E.n>=2][['team1','y1','g']]; b=a.copy(); b['y1']-=1; j=a.merge(b,on=['team1','y1'],suffixes=('','2')); r=spearmanr(j.g,j.g2)[0]; sh=[]
for _ in range(500): j['z']=j.groupby('y1').g2.transform(lambda s:rng.permutation(s.values)); sh.append(spearmanr(j.g,j.z)[0])
out['gain_repeat_ranks']=dict(r=round(float(r),3),shuffle95=[round(float(x),3) for x in np.quantile(sh,[.025,.975])],pairs=len(j)); print(out['gain_repeat_ranks'])
# third: hit rate, straight from the site's tables: the simple change in rating x share, no translator
a=E[E.n>=2].assign(h=E['add']-E.old)[['team1','y1','h']]; b=a.copy(); b['y1']-=1; j=a.merge(b,on=['team1','y1'],suffixes=('','2')); out['simple_change_repeat']=round(float(j.h.corr(j.h2)),3); print('simple change repeats',out['simple_change_repeat'])
# 2. trend at the same date, so this season can be compared
h=N2[N2.fresh&(N2.rr<=100)&(N2.y>=2013)].copy(); h['ds']=h.dshare.fillna(0); Y=h.groupby('y').agg(n=('id','size'),dec_share=('ds','mean')).round(3); Y['dec_rating']=h[h.dmins>=100].groupby('y').now.mean().round(2); Y['pts']=(h.now.fillna(0)*h.ds).groupby(h.y).mean().round(2); Y['starts']=h.groupby('y').dstart.apply(lambda s:(s.fillna(0)>=.5).mean()).round(2)
g=lambda a:[round(float(v),2) for v in a]; Y['share_ci']=[g(np.quantile([rng.choice(v.ds.values,len(v)).mean() for _ in range(500)],[.025,.975])) for _,v in h.groupby('y')]; print(Y.to_string()); out['trend_dec']=json.loads(Y.reset_index().to_json(orient='records'))
# second calculation of the trend from game lines alone: minutes per team game of top-100 freshmen
gm=pd.concat([cbb.table('player_games',[s],['season','team_id','gid','player_id','min','non_d1','starter']) for s in cbb.SEASONS[2:-1]]); gm=gm[gm.non_d1==0]; gm['y']=gm.season.str[:4].astype(int); tg=gm.groupby(['y','team_id']).gid.nunique(); mi=gm[gm['min']>0].groupby(['y','player_id']).agg(m=('min','sum'),t=('team_id','last'))
mi['pg']=mi.m/tg.reindex(pd.MultiIndex.from_arrays([mi.index.get_level_values(0),mi.t])).values; k=h[h.y<=2025].set_index(['y','id']).index; z=mi.reindex(k).pg.fillna(0); z=z.groupby(level=0).mean(); out['minutes_per_team_game']=z.round(1).to_dict(); print('minutes per team game',z.round(1).to_dict()); out['mpg_before_after']=[round(z[z.index<2021].mean(),1),round(z[z.index>=2021].mean(),1)]; print(out['mpg_before_after'])
# extra-year seniors: share of top-league minutes to men in a fifth year or more
T=N2[N2.top&(N2.mins>0)]; out['grad_share']=T.groupby('y').apply(lambda v:round(v[v.cls=='Gr'].mins.sum()/v.mins.sum(),3)).to_dict(); print('grad share',out['grad_share'])
# 4. January on only (games the December list never saw)
q=Q.merge(N[['id','y','rest','rmins']].rename(columns={'y':'y1'}),on=['id','y1'],how='left'); e=q[q.y1.between(2017,2025)&(q.dshare>=.4)&(q.dmins>=150)&(q.rmins>=200)].copy(); e['rg']=e.rest-e.exp; t=pd.concat([v.nlargest(25,'dgain') for _,v in e.groupby('y1')]); t2=pd.concat([v.nlargest(25,'dppgch') for _,v in e.groupby('y1')])
bs=lambda x:[round(float(v),2) for v in (x.mean(),*np.quantile([rng.choice(x.values,len(x)).mean() for _ in range(1000)],[.025,.975]))]
out['improved_jan_on']=dict(list=bs(t.rg),above=round(float((t.rg>0).mean()),2),biggest_ppg_jumps=bs(t2.rg),everyone=bs(e.rg),n=len(t)); print(out['improved_jan_on'])
# second calculation: gain measured against his 25 nearest men (rating, minutes, class, position, move) of earlier seasons, no translator
D=Q[(Q.m1>=300)|(Q.y1==2026)]; ns=[]
for y in (2023,2024,2025,2026):
    tr=D[D.y1<y]; te=D[(D.y1==y)&(D.sh1>=.4)].copy(); F=lambda d:np.column_stack([d.prtg/2,d.sh0/.15,d.c*1.2,d.h,d.move*1.5,d.net/8,(d.conf_net1-d.conf_net)/5]).astype(float); A=F(tr); v=tr.prtg1.values.astype(float); te['nn']=[v[np.argpartition(((A-x)**2).sum(1),60)[:60]].mean() for x in F(te)]; te['g2']=te.prtg1-te.nn; ns.append((y,round(float(te.gain.corr(te.g2)),3),len(set(te.nlargest(25,'gain').id)&set(te.nlargest(25,'g2').id)))); last=te
print('nearest-men check (r, shared top 25):',ns); out['nn_check']=ns; print(last.nlargest(12,'g2')[['nm1','tn1','prtg','nn','exp','prtg1','g2','gain']].round(1).to_string())
json.dump(out,open(OUT+'chk.json','w'),default=str)
# second count of the all-league column: the published rating from the Data Room's player_stats, league and class from player_seasons
ps=cbb.table('player_seasons'); ps['y']=ps.season.str[:4].astype(int); st=pd.concat([pd.read_parquet(x,columns=['season','player_id','stat','raw']).query("stat in ('prtg','min_share')") for x in __import__('glob').glob(cbb.D+'player_stats/*')]).pivot_table(index=['season','player_id'],columns='stat',values='raw').reset_index(); ps=ps.merge(st,on=['season','player_id'],how='left')
q=ps[ps.min_share>=40].copy(); q['k']=q.groupby(['season','conf_id']).prtg.rank(ascending=False,method='first'); A=set(q[(q.k<=15)&(q.conf_id.isin(['23','7','8','2','4'])|((q.conf_id=='21')&(q.y<2024)))].player_id); fi=ps.sort_values('y').groupby('player_id').first().reset_index(); fi=fi[(fi['class']=='Fr')&fi.y.between(2013,2021)]
out['second_allleague']=[[f'{a}-{b}',round(100*float(fi[fi.recruit_rank.between(a,b)].player_id.isin(A).mean()))] for a,b in ((1,10),(11,25),(26,50),(51,100),(101,999))]; print('all-league, second count (published rating, with its recruiting part):',out['second_allleague']); json.dump(out,open(OUT+'chk.json','w'),default=str)
