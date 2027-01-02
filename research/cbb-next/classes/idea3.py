"""Idea 3: who won the portal. Delivered = player rating x his share of the minutes (these add up to the team's rating: r .99, slope 1.00).
Expected = what the translator's own lines (translate/model.py) said before the season, fitted here to that same product, moves of earlier summers only."""
from base import *
sys.path.insert(0,HERE+'../translate'); 
import importlib.util as iu
sp_=iu.spec_from_file_location('tm',HERE+'../translate/model.py'); tm=iu.module_from_spec(sp_); sp_.loader.exec_module(tm)
rng=np.random.default_rng(3); out={}
tm.ALL['con']='mins'; tm.ROLE['con']='mins'
D=pd.read_pickle(tm.OUT+'D.pkl'); N=pd.read_pickle(OUT+'N.pkl')
k=N[['id','y','prtg','sh','mins','name','cls']].copy(); k['con']=k.prtg.fillna(0)*k.sh
D=D.merge(k[['id','y','con']],on=['id','y'],how='left').merge(k.assign(y=k.y+1).rename(columns={'con':'con_b'})[['id','y','con_b']],on=['id','y'],how='left').merge(k.rename(columns={'y':'y1','con':'con1','sh':'shr1','prtg':'pr1','mins':'mm1'})[['id','y1','con1','shr1','pr1','mm1']],on=['id','y1'],how='left')
k2=k.rename(columns={'sh':'shr0','prtg':'pr0','name':'nm'})[['id','y','shr0','pr0','nm']]; D=D.merge(k2,on=['id','y'],how='left')
D=D[D.mins>=1].copy(); D['prtg']=D.prtg.fillna(-3); D=tm.prep(D).reset_index(drop=True); D['con']=D.con.fillna(0); D['con1']=D.con1.fillna(0)
# walk forward: each season's movers judged by lines fitted on earlier seasons
P=[]
for y in range(2015,2027):
    if y not in D.y1.unique(): continue
    tr=D[D.y1<y].reset_index(drop=True); te=D[(D.y1==y)].reset_index(drop=True)
    if len(tr)<1500: continue
    pr=tm.fit(tr,'prtg',('A',)); r=pd.Series(tm.rating(tr,pr),tr.index); rt=tm.rating(te,pr)
    p=tm.fit(tr,'con',('C',),r=r); te['exp']=tm.predict(te,'con',p,'C',rt); P.append(te)
P=pd.concat(P,ignore_index=True); P['gain']=P.con1-P.exp; P.to_pickle(OUT+'P3.pkl')
m=P[P.move==1]; print('movers',len(m)); g=m[m.y1.between(2017,2025)]
mae=lambda a,b:float((a-b).abs().mean()); fr=lambda d:d.con1.values
base=np.polyfit(g.con,g.con1,1); out['player_test']=dict(n=len(g),miss_translator=round(mae(g.exp,g.con1),3),miss_same_as_old_school=round(mae(g.con,g.con1),3),miss_old_school_line=round(mae(np.polyval(base,g.con),g.con1),3),r_translator=round(g.exp.corr(g.con1),3),r_old=round(g.con.corr(g.con1),3),bias=round(float((g.con1-g.exp).mean()),3)); print(out['player_test'])
C=m.groupby(['team1','y1']).agg(n=('id','size'),add=('con1','sum'),old=('con','sum'),exp=('exp','sum'),gain=('gain','sum'),net=('net1','first'),tname=('tname1','first'),sh=('shr1','sum')).reset_index()
Lx=m.groupby(['team','y1']).agg(n=('id','size'),add=('con1','sum'),old=('con','sum'),exp=('exp','sum'),gain=('gain','sum'),tname=('tname','first')).reset_index().rename(columns={'team':'team1'})
C.to_pickle(OUT+'C3.pkl'); Lx.to_pickle(OUT+'L3.pkl')
def rep(X,v,n=1000,mn=1,demean=True):
    a=X[(X.y1<=2025)&(X.n>=mn)].copy(); a['v']=a[v]-(a.groupby('y1')[v].transform('mean') if demean else 0); b=a[['team1','y1','v']].copy(); b['y1']-=1; j=a.merge(b,on=['team1','y1'],suffixes=('','2')); t=j.team1.unique(); ix=j.groupby('team1').indices; r=[]
    for _ in range(n): q=np.concatenate([ix[z] for z in rng.choice(t,len(t))]); r.append(np.corrcoef(j.v.values[q],j.v2.values[q])[0,1])
    return dict(r=round(float(np.corrcoef(j.v,j.v2)[0,1]),3),ci=[round(float(x),3) for x in np.quantile(r,[.025,.975])],pairs=len(j))
C['gpm']=C.gain/C.n; C['agree']=C.net
out['class_test']=dict(n=int(((C.y1>=2017)&(C.y1<=2025)).sum()),r_exp_add=round(C[C.y1.between(2017,2025)].exp.corr(C[C.y1.between(2017,2025)]['add']),3),r_old_add=round(C[C.y1.between(2017,2025)].old.corr(C[C.y1.between(2017,2025)]['add']),3))
for nm,X,v,mn in [('class total repeats',C,'add',2),('gain over expectation repeats',C,'gain',2),('gain repeats, 3+ men',C,'gain',3),('gain per man repeats, 3+ men',C.assign(gp=C.gain/C.n),'gp',3),('men lost: gain over expectation elsewhere repeats',Lx,'gain',2),('men lost: per man',Lx.assign(gp=Lx.gain/Lx.n),'gp',3)]: out.setdefault('repeat',{})[nm]=rep(X,v,mn=mn); print(nm,out['repeat'][nm])
C22=C[C.y1>=2021]; out['repeat']['gain repeats, classes since 2021-22, 3+ men']=rep(C22,'gain',mn=3); print(out['repeat']['gain repeats, classes since 2021-22, 3+ men'])
# is a school's gain just its team credit? take each team's own surprise out
b=C[C.y1<=2025]; j=b.merge(Lx[['team1','y1','gain','n']].rename(columns={'gain':'lg','n':'ln'}),on=['team1','y1'],how='left'); print('gain in vs gain of men lost',j.gain.corr(j.lg))
json.dump(out,open(OUT+'i3.json','w'))
now=C[C.y1==2026]; nl=Lx[Lx.y1==2026]
pd.set_option('display.width',200); c=['tname','n','sh','old','exp','add','gain','net']
print(now.nlargest(15,'add')[c].round(2).to_string()); print(now.nlargest(12,'gain')[c].round(2).to_string()); print(now.nsmallest(10,'gain')[c].round(2).to_string()); print(nl.nlargest(12,'add')[['tname','n','old','exp','add','gain']].round(2).to_string())
last=C[C.y1==2025]; print(last.nlargest(8,'add')[c].round(2).to_string()); print(last.nlargest(6,'gain')[c].round(2).to_string())
