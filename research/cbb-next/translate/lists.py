"""Men outside the top five leagues whose translated line at a typical top-five school is best; did past lists hold up?"""
from ranges import *; import cbb_path,cbb,json
from levels_cut import lv,top5
rng=np.random.default_rng(5); P=pd.read_pickle(OUT+'P.pkl'); D=load(); out={}
def pool(y):
    a=P[(P.y==y)&(P.mins>=300 if y<2026 else P.mins>=150)].copy(); q=P[['id','y','mins','poss','n_fg3','n_fg2','n_ft','n_ts','n_u']+[s for s in ALL]].copy(); q['y']+=1; q=q.loc[:,~q.columns.duplicated()].rename(columns={c:c+'_b' for c in q.columns if c not in('id','y')})
    a=a.merge(q,on=['id','y'],how='left'); a=a[~a.cls.isin(['Sr','Gr'])]; return a
def top(y): # a typical top-five-league school, as known at the end of season y: mean of the five leagues this season
    t=P[P.y==y].drop_duplicates('team'); f=top5(y); return f,float(t[t.conf.isin(f)].net.mean())
def translate(y,tr=None,stats=('mpg','ppg','pts70','ts','prtg','gs40')):
    tr=D[D.y1<=y].reset_index(drop=True) if tr is None else tr; pr=fit(tr,'prtg',('A',)); r=pd.Series(rating(tr,pr),tr.index)
    a=pool(y); five,L=top(y); a=a[~a.conf.isin(five)&(a.net<L)].copy(); a['conf_p1']=L; a['net_p1']=L; a['move']=1; a['gap']=0; a=prep(a).reset_index(drop=True); ra=rating(a,pr); a['r']=ra
    for s in stats: a['t_'+s]=clip(s,predict(a,s,fit(tr,s,('C',),r=r),'C',ra))
    return a,five
rows=[]
for y in range(2016,2025):                                   # list made after season y from pairs that ended by y; graded in y+1
    if y==2012: continue
    a,five=translate(y); a['rk']=a.t_prtg.rank(ascending=False); a['rk_ppg']=a.ppg.rank(ascending=False); a['rk_last']=a.prtg.rank(ascending=False)
    n=P[(P.y==y+1)][['id','team','conf','mpg','ppg','prtg','gs40','mins','share','net','conf_net']].rename(columns=lambda c:c if c=='id' else c+'_n'); b=a.merge(n,on='id'); b['up']=b.conf_n.isin(top5(y+1))&(b.team_n!=b.team); b['yr']=y; rows.append(b)
R=pd.concat(rows); R.to_pickle(OUT+'past_lists.pkl'); U=R[R.up].copy(); U['hit']=((U.mpg_n>=20)).astype(float); U['good']=(U.prtg_n>=3).astype(float)
# how a top-five rotation man rates (20+ minutes a game)
t5=P[(P.y>=2017)&(P.y<=2025)&P.conf.isin(list(top5(2020)))&(P.mpg>=20)]; med=float(t5.prtg.median()); print('median rating, 20+ mpg in the top leagues',med); U['abv']=((U.prtg_n>=med)&(U.mpg_n>=20)).astype(float)
U['mg']=U.prtg_n*1.
def show(g): return dict(n=len(g),mpg=round(g.mpg_n.mean(),1),ppg=round(g.ppg_n.mean(),1),rating=round(np.average(g.prtg_n.fillna(-3)),2),min20=round(100*g.hit.mean()),above_median=round(100*g.abv.mean()))
out['past']={'median':med,'movers_up':len(U)}
for nm,q in {'top50':U.rk<=50,'51-150':(U.rk>50)&(U.rk<=150),'151+':U.rk>150,'ppg_top50':U.rk_ppg<=50,'lastrating_top50':U.rk_last<=50,'list_not_scorers(top100, not top100 ppg)':(U.rk<=100)&(U.rk_ppg>100),'scorers_not_list(top100 ppg, not top100)':(U.rk>100)&(U.rk_ppg<=100)}.items(): out['past'][nm]=show(U[q]); print(nm,out['past'][nm])
x=(U.rk<=100)&(U.rk_ppg>100); z=(U.rk>100)&(U.rk_ppg<=100)
for k in ('abv','hit','prtg_n','mpg_n','gs40_n'):
    A,Bb=U[x][k].fillna(-3).values,U[z][k].fillna(-3).values; d=[rng.choice(A,len(A)).mean()-rng.choice(Bb,len(Bb)).mean() for _ in range(2000)]; out['past']['list_minus_scorers_'+k]=[round(float(v),2) for v in (A.mean()-Bb.mean(),*np.quantile(d,[.025,.975]))]; print(k,out['past']['list_minus_scorers_'+k])
c=lambda a,b:round(float(U[[a,b]].corr(method='spearman').iloc[0,1]),3)
out['past']['rank_corr']={'translated rating vs next rating':c('t_prtg','prtg_n'),'last rating':c('prtg','prtg_n'),'last ppg':c('ppg','prtg_n'),'translated ppg vs next ppg':c('t_ppg','ppg_n'),'last ppg vs next ppg':c('ppg','ppg_n'),'translated rating vs game score':c('t_prtg','gs40_n'),'translated game score vs game score':c('t_gs40','gs40_n'),'last game score vs game score':c('gs40','gs40_n'),'last ppg vs game score':c('ppg','gs40_n')}; print(out['past']['rank_corr'])
print('by list year, share above median, top 50 / rest:',[(y,round(g[g.rk<=50].abv.mean(),2),int((g.rk<=50).sum()),round(g[g.rk>50].abv.mean(),2)) for y,g in U.groupby('yr')])
s=U[(U.rk<=50)].sort_values(['yr','rk']); pd.set_option('display.width',200)
print(U[(U.rk<=100)&(U.rk_ppg>100)].sort_values('prtg_n',ascending=False)[['yr','name','tname','team_n','ppg','t_ppg','t_prtg','prtg_n','ppg_n','mpg_n','rk','rk_ppg']].head(14).round(1).to_string())
print(U[(U.rk<=25)].sort_values('prtg_n')[['yr','name','tname','ppg','t_ppg','t_prtg','prtg_n','ppg_n','mpg_n','rk']].head(8).round(1).to_string())
json.dump(out,open(OUT+'lists.json','w'))
