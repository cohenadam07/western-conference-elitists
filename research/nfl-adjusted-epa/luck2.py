import sys; sys.path.insert(0,'/tmp/w/src'); from model import *
d=load(2022,2026); d=d[(d.isdb==1)&d.qb.notna()&d.qb_epa.notna()&(d.ftn_ok==1)].copy()
D=d.is_drop.fillna(False).astype(bool)&(d.complete_pass==0)&(d.interception==0); iw=d.is_interception_worthy.fillna(False).astype(bool); I=d.interception==1
caught=d.air_epa+d.xyac_epa.fillna(d.xyac_epa.mean())
d['y_raw']=d.qb_epa; d['y_drop']=np.where(D&caught.notna(),caught,d.qb_epa)
p=I[iw].mean(); mi=d.qb_epa[I].mean(); mn=d.qb_epa[iw&~I].mean(); print('worthy',mi,mn,'mean shift drop',(d.y_drop-d.y_raw).mean())
d['y_int']=np.where(iw,p*mi+(1-p)*mn,np.where(I&~iw,-0.5,d.qb_epa)); d['y_both']=np.where(iw|I,d.y_int,d.y_drop)
f=(d.fumble==1)&((d.sack==1)|(d.qb_scramble==1)); d['y_all']=np.where(f,d.qb_epa[f].mean(),d.y_both)
t=pd.to_numeric(d.is_throw_away.fillna(False).astype(bool)); 
ys=[k for k in d if k.startswith('y_')]
s=d.groupby(['qb','season','game_id'])[ys].sum(); s['n']=d.groupby(['qb','season','game_id']).size(); s=s.reset_index()
N=s.groupby(['qb','season']).n.transform('sum'); s=s[N>=250]; r=np.random.default_rng(1); R=[]
for _ in range(200):
    s['h']=r.integers(0,2,len(s)); g=s.groupby(['qb','season','h'])[ys+['n']].sum().unstack(); g=g[(g['n']>=80).all(axis=1)]
    R.append([ (np.corrcoef(g[(k,0)]/g[('n',0)],g[('y_raw',1)]/g[('n',1)])[0,1]+np.corrcoef(g[(k,1)]/g[('n',1)],g[('y_raw',0)]/g[('n',0)])[0,1])/2 for k in ys])
print(len(g),dict(zip(ys,np.round(np.mean(R,0),3)))); R=np.array(R); print('paired diff vs raw, share of splits better',dict(zip(ys,np.round((R>R[:,[0]]).mean(0),2))))
a=s.groupby(['qb','season'])[ys+['n']].sum(); a=a[a.n>=200]; a=a[ys].div(a.n,axis=0).reset_index(); b=a.copy(); b['season']-=1; m=a.merge(b,on=['qb','season'],suffixes=('','_n')); print('yoy',len(m),{k:round(np.corrcoef(m[k],m.y_raw_n)[0,1],3) for k in ys})
