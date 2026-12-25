# split-half steadiness, next season, movers: from the base fit (cards) and from honest half fits
from common import *
k=sys.argv[1]
x,h,m,yl=pickle.load(open('h_%s.pkl'%k,'rb')); c0,p0,e0,l0=pickle.load(open('base_%s.pkl'%k,'rb')); slope=spec.LINE[k][1]
P_=[p for p,_ in spec.PARTS[k]]
hf=S.half(x.game_id); reg=(x.season_type=='REG').values
# each half-season's parts, from a fit that never saw the other half of that season
H=x.season.values+.5*hf; model=spec.LINE[k][0]
def regram(o,ch):
    o.chunk=ch;o.gram={}
    for s in np.unique(ch):
        i=np.where(ch==s)[0];X=o.X[i];o.gram[s]=((X.T@X).tocsr(),X.T@o.y[i])
# blockers rated on other seasons only: production rates them on the other half of the games, which would carry a man's
# luck in one half into the other half's number
rhs(m,yl); ms=sorted(m.gram); ys=sorted(set(int(q) for q in ms)); B.WORKERS=2; l0={p:np.zeros(len(x)) for p in l0}
for y_,e in zip(ys,B.fits(m,[[q for q in ms if int(q)!=y_] for y_ in ys])):
    i=np.where(x.season.values==y_)[0]
    for p,ns in spec.BLOCKERS[k].items(): l0[p][i]=slope*sum(m.part(e,o,i) for o in ns)
line=sum(l0.values())
h.y=(x.epa_.values-line)-(x.epa_.values-line).mean(); regram(h,H)
ks=sorted(h.gram); yrs=[y for y in range(2014,2027)]
jobs=[(y+a,[q for q in ks if q!=y+(.5-a)]) for y in yrs for a in(0,.5)]
B.WORKERS=2; eff=B.fits(h,[j for _,j in jobs])
parts=np.zeros((len(x),len(P_)))
for (key,_),e in zip(jobs,eff):
    i=np.where(H==key)[0]
    for j,(p,ns) in enumerate(spec.PARTS[k]): parts[i,j]=-(l0[p][i] if p in l0 else sum(h.part(e,o,i) for o in ns))
q=pd.DataFrame(parts,columns=P_)[reg]; q=q-q.groupby(x.season.values[reg]).transform('mean')
q['raw']=x.epa_.values[reg]; q['who']=x.who.values[reg]; q['season']=x.season.values[reg]; q['h']=hf[reg]; q['n']=1.
g=q[q.season>=2014].groupby(['who','season','h']); t=g.mean(); t['n']=g.n.sum(); t['adj']=t.raw+t[P_].sum(axis=1)
w=t.unstack('h'); mn=100 if k=='pass' else 50
w=w[(w['n'][0]>=mn)&(w['n'][1]>=mn)]; w=w-w.groupby(level='season').transform('mean')
rng=np.random.default_rng(1)
def boot(f,df,n=2000):
    v=[f(df.iloc[rng.integers(0,len(df),len(df))]) for _ in range(n)]; return np.percentile(v,[2.5,97.5])
A=pd.DataFrame({'r1':w.raw[0],'r2':w.raw[1],'a1':w.adj[0],'a2':w.adj[1]})
r=A.r1.corr(A.r2);a=A.a1.corr(A.a2)
print(k,'halves',len(A),'plain %.3f adjusted %.3f'%(r,a),'gain CI',boot(lambda d:d.a1.corr(d.a2)-d.r1.corr(d.r2),A).round(3))
for p in P_: print('   part',p,'half vs half',round(w[p][0].corr(w[p][1]),2),'sd',round(w[p].stack().std(),4))
