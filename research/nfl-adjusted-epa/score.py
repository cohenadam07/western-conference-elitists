import sys,glob,pickle,numpy as np,pandas as pd
gf,pat=sys.argv[1:3]; G,K,mu=pickle.load(open(gf,'rb')); g=G.X[:,G.off['GAME']]; gid=np.asarray(g.argmax(1)).ravel()
D={}
for f in glob.glob(pat): 
    for n,v in pickle.load(open(f,'rb')).items(): D.setdefault(n,{}).update(v)
ys=sorted(D['all']); idx=np.concatenate([np.where(G.season==y)[0] for y in ys]); base=np.concatenate([D['all'][y] for y in ys]); y=G.y[idx]; tot=np.mean((y-y.mean())**2)
print('folds',ys,'n',len(y),'R2 full % ',round(100*(1-np.mean(base**2)/tot),3)); rows=[]
for n in D:
    if n=='all': continue
    e=np.concatenate([D[n][q] for q in ys]); dl=e**2-base**2; c=pd.Series(dl).groupby(gid[idx]).sum(); rows.append((n,100*dl.mean()/tot,c.sum()/np.sqrt((c**2).sum())))
for n,a,t in sorted(rows,key=lambda r:-r[1]): print(f'{n:28s} R2 lost without it {a:7.3f}%  t={t:5.1f}')
