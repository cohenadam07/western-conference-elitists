import sys; sys.path.insert(0,'/tmp/w/src'); from model import *
d=load(2006,2026); d=d[(d.isdb==1)&d.qb.notna()&d.qb_epa.notna()].copy()
c=d.complete_pass==1; inc=(d.play_type=='pass')&(d.sack==0)&~c&(d.interception==0)
print('xyac on inc',d.xyac_epa[inc].notna().mean(),'air_epa inc',d.air_epa[inc].notna().mean(),'comp',d.air_epa[c].notna().mean())
print('identity qb_epa-(air+yac) on comps', (d.qb_epa-d.air_epa-d.yac_epa)[c].abs().describe()[['mean','max']].to_dict())
ok=c&d.xyac_epa.notna()&d.air_epa.notna(); d['y_raw']=d.qb_epa
d['y_yac']=np.where(ok,d.air_epa+d.xyac_epa,d.qb_epa)
print('comp yac_epa mean',d.yac_epa[ok].mean(),'xyac',d.xyac_epa[ok].mean())
# interceptions: replace by average value of an INT; fumbles by sacks/scrambles: average of lost/kept
i=d.interception==1; m=d.qb_epa[i].mean(); print('INT mean epa',m, i.mean())
d['y_yac_int']=np.where(i,m,d.y_yac)
f=(d.fumble==1)&((d.sack==1)|(d.qb_scramble==1)); fl=f&(d.fumble_lost==1); fk=f&(d.fumble_lost==0); pr=fl.sum()/f.sum(); print('qb fumbles',f.sum(),'lost',pr,'epa',d.qb_epa[fl].mean(),d.qb_epa[fk].mean())
mf=d.qb_epa[f].mean(); d['y_all']=np.where(f,mf,d.y_yac_int)
d['y_fum']=np.where(f,mf,d.qb_epa)
# half credit INT
nonint=d.qb_epa[(d.play_type=='pass')&(d.sack==0)&~i].mean()
for w in (.25,.5,.75): d[f'y_int{w}']=np.where(i,w*m+(1-w)*nonint+0*m,d.y_yac)
d['y_cap']=d.qb_epa.clip(-4.5,4.5)
ys=[k for k in d if k.startswith('y_')]
g=d[d.season_type=='REG'].groupby(['qb','season'])[ys].mean(); g['n']=d[d.season_type=='REG'].groupby(['qb','season']).size(); g=g.reset_index()
a=g[g.n>=200]; b=a.copy(); b['season']-=1; m=a.merge(b,on=['qb','season'],suffixes=('','_n')); print('pairs',len(m)); w=np.sqrt(m.n*m.n_n/(m.n+m.n_n))
def r(x,y): x=x-np.average(x,weights=w); y=y-np.average(y,weights=w); return (w*x*y).sum()/np.sqrt((w*x*x).sum()*(w*y*y).sum())
print({k:round(r(m[k],m.y_raw_n),3) for k in ys})
# split halves within season: odd games predict even games raw
d['h']=d.week%2; h=d[d.season_type=='REG'].groupby(['qb','season','h'])[ys].mean().unstack(); hn=d[d.season_type=='REG'].groupby(['qb','season','h']).size().unstack(); q=(hn>=120).all(axis=1); h=h[q]; w=np.ones(len(h)); print('halves',len(h),{k:round((r(h[(k,0)],h[('y_raw',1)])+r(h[(k,1)],h[('y_raw',0)]))/2,3) for k in ys})
# FTN luck 2022+
e=d[(d.season>=2022)&(d.ftn_ok==1)].copy(); D=e.is_drop.fillna(False).astype(bool); iw=e.is_interception_worthy.fillna(False).astype(bool); I=e.interception==1
print('drops',D.sum(),'int-worthy',iw.sum(),'INT',I.sum(),'INT & worthy',(I&iw).sum(),'INT not worthy',(I&~iw).sum(), 'worthy not INT',(iw&~I).sum(),'drop epa',e.qb_epa[D].mean(),'P(int|worthy)',I[iw].mean())
