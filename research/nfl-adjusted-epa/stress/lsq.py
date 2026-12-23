# the same equations solved by a different method (LSQR on the stacked system, never forming the cross-products)
from common import *
from scipy.sparse.linalg import lsqr
k=sys.argv[1]
x,h,m,yl=pickle.load(open('h_%s.pkl'%k,'rb')); c0,p0,e0,l0=pickle.load(open('base_%s.pkl'%k,'rb')); slope=spec.LINE[k][1]
def fit(o,y,rows):
    X=o.X[rows]; D=1/np.sqrt(np.asarray(X.multiply(X).sum(0)).ravel()+o.pen)
    A=sp.vstack([X@sp.diags(D),sp.diags(np.sqrt(o.pen)*D)]).tocsr()
    r=lsqr(A,np.concatenate([y[rows],np.zeros(X.shape[1])]),atol=1e-11,btol=1e-11,iter_lim=6000); return r[0]*D,r[2]
hf=S.half(x.game_id); z=np.zeros(len(x))
for a in(0,1):
    b,it=fit(m,yl,np.where(hf!=a)[0]); i=np.where(hf==a)[0]; z[i]=sum(m.part(b,o,i) for o in('OL','OLs','t:OL')); print(k,'line half',a,'iters',it,flush=True)
line=slope*z; y=x.epa_.values-line; b,it=fit(h,y-y.mean(),np.arange(len(x)))
c=B.cards(x,B.all_parts(h,b,line,k)); q=[p for p,_ in spec.PARTS[k]]
g=(c[q]-c0[q]).abs(); big=c0.n>=50
print(k,'iters',it,'| second solver, 2013-2026: men-seasons',len(c),'largest gap in any part, 50+ plays %.6f, everyone %.6f'%(g[big].max().max(),g.max().max()))
