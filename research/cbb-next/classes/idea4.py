"""Idea 4: most improved, for real. Gain = his rating this season minus what men like him (rating, minutes, class, size, team, move) come back with."""
from base import *
import importlib.util as iu
sp_=iu.spec_from_file_location('tm',HERE+'../translate/model.py'); tm=iu.module_from_spec(sp_); sp_.loader.exec_module(tm)
rng=np.random.default_rng(4); out={}; N=pd.read_pickle(OUT+'N.pkl'); D=pd.read_pickle(tm.OUT+'D.pkl'); D=D[D.gap==0]
r=N[['id','y','rate','sh','mins','name','cls','tname','net','now','dshare','dppg','dmins']]
D=D.drop(columns=['prtg','prtg1','prtg_b']).merge(r[['id','y','rate','sh','mins','name','cls']].rename(columns={'rate':'prtg','sh':'sh0','mins':'m0','name':'nm','cls':'cl0'}),on=['id','y']).merge(r[['id','y','rate']].assign(y=r.y+1).rename(columns={'rate':'prtg_b'}),on=['id','y'],how='left')
D=D.merge(r.rename(columns={'y':'y1','rate':'prtg1','sh':'sh1','mins':'m1','name':'nm1','cls':'cl1','tname':'tn1','net':'nt1'}),on=['id','y1'],how='left').merge(N[['id','y','rate','sh']].assign(y=N.y-1).rename(columns={'y':'y1','rate':'prtg2','sh':'sh2'}),on=['id','y1'],how='left')
D=tm.prep(D[(D.m0>=300)&D.prtg.notna()&D.prtg1.notna()]).reset_index(drop=True); print('men with 300+ minutes last season who came back',len(D))
P=[]
for y in range(2015,2027):
    tr=D[D.y1<y].reset_index(drop=True); te=D[D.y1==y].reset_index(drop=True)
    if len(tr)<1500 or not len(te): continue
    p=tm.fit(tr,'prtg',('C',)); te['exp']=tm.predict(te,'prtg',p,'C')
    # the same line, told how far his team came in above or below what was expected of it
    p0=tm.predict(tr,'prtg',p,'C'); ts=(tr.net1-tr.net_p1).astype(float).fillna(0); ok=tr.mins1>=300; b=np.polyfit(ts[ok],(tr.prtg1-p0)[ok].astype(float),1); te['expT']=te.exp+np.polyval(b,(te.net1-te.net_p1).astype(float).fillna(0)); te['tb']=b[0]
    # and what his team's credit hands him: December scale line for the remade rating
    P.append(te)
P=pd.concat(P,ignore_index=True); P['raw']=P.prtg1-P.prtg; P['gain']=P.prtg1-P.exp; P['gainT']=P.prtg1-P.expT; P['dgain']=P.now-P.exp; P['dgainT']=P.now-P.expT; P['draw']=P.now-P.prtg
P['dppgch']=P.dppg-P.ppg; P['ppgch']=P.ppg1-P.ppg; P.to_pickle(OUT+'P4.pkl')
print('team surprise weight',P.groupby('y1').tb.first().round(3).to_dict())
Q=P[P.y1.between(2017,2025)&(P.sh1>=.4)]; print('regulars both ways',len(Q))
top=lambda d,k,n=25:pd.concat([v.nlargest(n,k) for _,v in d.groupby('y1')])
def ci(x): x=np.asarray(x,float); x=x[np.isfinite(x)]; return [round(float(x.mean()),2)]+[round(float(q),2) for q in np.quantile([rng.choice(x,len(x)).mean() for _ in range(1000)],[.025,.975])]
# does it last? the next season: his rating against what was expected of him two seasons before (the growth a normal man would have added is taken out by comparing with everyone else who came back)
Z=Q[Q.prtg2.notna()&(Q.sh2>=.3)&(Q.y1<=2024)].copy(); Z['left']=Z.prtg2-Z.exp; Z['left']-=Z.groupby('y1').left.transform('mean')
def keep(d,k):
    t=top(d,k); g=t[k]-t.y1.map(d.groupby('y1')[k].mean()); fr=lambda i:t.left.values[i].mean()/g.values[i].mean(); n=len(t); b=[fr(rng.integers(0,n,n)) for _ in range(1000)]; return dict(n=n,gain=round(float(g.mean()),2),still=round(float(t.left.mean()),2),kept=round(fr(np.arange(n)),2),ci=[round(float(q),2) for q in np.quantile(b,[.025,.975])],mean_last_minutes=round(float(t.sh0.mean()),2),bench=round(float((t.sh0<.4).mean()),2))
for k in ('gain','gainT'): out['kept_'+k]=keep(Z,k); print(k,out['kept_'+k])
# who tops each list
for k in ('gain','gainT','raw','ppgch'):
    t=top(Q,k); out['list_'+k]=dict(bench=round(float((t.sh0<.4).mean()),2),last_rating=round(float(t.prtg.mean()),2),now=round(float(t.prtg1.mean()),2),usual_bench=round(float((Q.sh0<.4).mean()),2)); print(k,out['list_'+k])
# December list against the season's end
E=P[P.y1.between(2017,2025)&(P.dshare>=.4)&(P.dmins>=150)&P.now.notna()].copy(); E['fin']=np.where(E.m1>=300,E.gain,np.nan)
for dk,fk in (('dgain','gain'),('dgainT','gainT'),('draw','gain'),('dppgch','gain')):
    h=[];h50=[];h100=[]
    for y,v in E.groupby('y1'):
        e=P[(P.y1==y)&(P.sh1>=.4)]; a=set(v.nlargest(25,dk).id); h.append(len(a&set(e.nlargest(25,fk).id))); h50.append(len(a&set(e.nlargest(50,fk).id))); h100.append(len(a&set(e.nlargest(100,fk).id)))
    t=top(E,dk); out['dec_'+dk]=dict(top25_in_final_top25=round(np.mean(h),1),by_year=h,in_final_top50=round(np.mean(h50),1),in_top100=round(np.mean(h100),1),dec_gain=ci(t[dk]),final_gain=ci(t[fk]),still_above_expected=round(float((t[fk]>0).mean()),3),corr=round(float(E[dk].corr(E[fk])),3)); print(dk,out['dec_'+dk])
json.dump(out,open(OUT+'i4.json','w'))
pd.set_option('display.width',220)
c=['nm1','tn1','cl1','move','sh0','prtg','exp','prtg1','now','sh1','ppg','ppg1','gain','gainT']
n=P[(P.y1==2026)&(P.sh1>=.4)]; print('scale now vs rate',np.polyfit(n.now,n.prtg1.astype(float),1))
for k in ('gain','gainT','dgain'): print(n.nlargest(14,k)[c].round(2).to_string())
for y in (2024,2025): print(Q[Q.y1==y].nlargest(8,'gain')[c].round(2).to_string())
