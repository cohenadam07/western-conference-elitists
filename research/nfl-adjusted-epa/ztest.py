import sys; sys.path.insert(0,'/tmp/w/src'); import model,pickle,numpy as np,pandas as pd,glob
S={}
for f in glob.glob('dropS_*.pkl'):
    for n,v in pickle.load(open(f,'rb')).items(): S.setdefault(n,{}).update(v)
G=pickle.load(open('G3h.pkl','rb'))[0]; z=np.load('zline.npz'); T=z['T']; raw=z['raw']
ys=sorted(S['all']); ix=np.concatenate([np.where(G.season==y)[0] for y in ys]); c=lambda n:np.concatenate([S[n][y] for y in ys]); g=np.asarray(G.X[:,G.off['GAME']].argmax(1)).ravel()[ix]; seas=np.floor(G.season[ix])
y=G.y[ix]; p=raw[ix]; tot=np.var(y)
for lo in (2018,2023):
    m=(seas>=lo)&(seas<=2025); print('pressure EPA cost from',lo,round(y[m&(p==1)].mean()-y[m&(p==0)].mean(),3))
eL=c('line'); eA=c('all'); L=T[ix,0]
def ols(x,e): 
    x=x-x.mean(); b=(x@e)/(x@x); s=pd.Series(x*(e-b*x)).groupby(g).sum(); return b,b/(np.sqrt((s**2).sum())/(x@x))
b,t=ols(L,eL); print('line pressure rating on EPA left over with NO line in the model: slope',round(b,3),'t',round(t,2),' expected from pressure cost ~',round(-.46*.75,2))
b2,t2=ols(L,eA); print('same, after the current line block',round(b2,3),round(t2,2)); o=eL-eA; b3,t3=ols(o,eL); print('current line block itself: slope',round(b3,3),'t',round(t3,2),'sd',o.std().round(4),'corr with pressure rating',np.corrcoef(o,L)[0,1].round(3))
for k in (0,-.15,-.25,-.35,-.45,-.6):
    d=eL**2-(eL-k*(L-L.mean()))**2; q=pd.Series(d).groupby(g).sum(); print('structural slope',k,'R2 gain vs no line',round(100*d.mean()/tot,4),'t',round(q.sum()/np.sqrt((q**2).sum()),2))
