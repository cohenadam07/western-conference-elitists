"""The tests of claims.py's features. Every NCAA tournament game: did the side with more of X do better than rating and seed said?"""
import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from claims import *; from scipy.stats import norm
F=pd.read_pickle('/tmp/w/march/feats.pkl'); C=list(CLAIMS); Q=F[F.inn==1].copy()
Q['sq']=np.sqrt(Q.seed); G=[]
for s in YRS:
    g=games(s); g=g[g.postseason==1]; q=set(Q[Q.season==s].team); g=g[g.home.isin(q)&g.away.isin(q)]; G.append(g.assign(season=s))
G=pd.concat(G,ignore_index=True); print(len(G),'NCAA tournament games,',len(YRS),'tournaments', G.groupby('season').size().to_dict())
for c in C: Q[c]=(Q[c]-Q.groupby('season')[c].transform('mean')).fillna(0.); Q[c]/=Q[c].std()
def resid(Q):
    # what is left of each feature once rating and seed are held still (within the field, inside each season)
    B=np.c_[Q.R-Q.groupby('season').R.transform('mean'),Q.sq-Q.groupby('season').sq.transform('mean'),(Q.R-Q.groupby('season').R.transform('mean'))**2]; Z=Q[C].values; return Z-B@np.linalg.lstsq(B,Z,rcond=None)[0]
Z=resid(Q); key={k:i for i,k in enumerate(zip(Q.season,Q.team))}; ih=np.array([key[k] for k in zip(G.season,G.home)]); ia=np.array([key[k] for k in zip(G.season,G.away)])
base=np.c_[Q.R.values[ih]-Q.R.values[ia],Q.sq.values[ih]-Q.sq.values[ia]]; y=G.m.values.astype(float); b=np.linalg.lstsq(base,y,rcond=None)[0]; print('margin = %.2f x rating gap + %.2f x seed gap; spread left %.1f'%(b[0],b[1],(y-base@b).std())); rs=y-base@b
def tstats(Z,ih=ih,ia=ia,rs=rs):
    D=Z[ih]-Z[ia]; P=np.linalg.pinv(base); D=D-base@(P@D); s2=(D**2).sum(0); co=(D*rs[:,None]).sum(0)/s2; e=rs[:,None]-D*co; return co,co/np.sqrt((e**2).sum(0)/(len(rs)-3)/s2)
co,t=tstats(Z); rng=np.random.default_rng(1); sea=Q.season.values; blocks=[np.flatnonzero(sea==s) for s in YRS]; T=[]
for _ in range(5000):
    p=np.arange(len(Q)); 
    for bl in blocks: p[bl]=rng.permutation(bl)
    T.append(tstats(Z[p])[1])
T=np.abs(np.array(T)); mx=T.max(1); gy=G.season.values; bs=[]; gb=[np.flatnonzero(gy==s) for s in YRS]; D=Z[ih]-Z[ia]
for _ in range(3000):
    i=np.concatenate([gb[j] for j in rng.integers(0,len(YRS),len(YRS))]); bs.append((D[i]*rs[i,None]).sum(0)/(D[i]**2).sum(0))
bs=np.array(bs)
# second way: wins, not margins: logistic with the rating and seed gap, each claim on the raw feature
def logit(X,w):
    b=np.zeros(X.shape[1])
    for _ in range(30):
        p=1/(1+np.exp(-X@b)); H=(X*(p*(1-p))[:,None]).T@X; b=b+np.linalg.solve(H,X.T@(w-p))
    return b,np.sqrt(np.diag(np.linalg.inv(H)))
out=[]; w=(y>0)*1.
for j,c in enumerate(C):
    b2,se=logit(np.c_[base,Q[c].values[ih]-Q[c].values[ia]],w); hi=D[:,j]>0; more=np.where(hi,w,1-w); eb=norm.cdf((base@b)/rs.std()); ex=np.where(hi,eb,1-eb); k=np.abs(D[:,j])>np.quantile(np.abs(D[:,j]),.5)
    out.append(dict(claim=c,says=CLAIMS[c],pts_per_sd=co[j],lo=np.quantile(bs[:,j],.025),hi=np.quantile(bs[:,j],.975),t=t[j],p=(T[:,j]>=abs(t[j])).mean(),p_all=(mx>=abs(t[j])).mean(),logit_z=b2[2]/se[2],side_won=more[k].mean(),expected=ex[k].mean(),n=int(k.sum())))
o=pd.DataFrame(out).sort_values('p'); print(o.round(3).to_string()); o.to_json('/mnt/project-files/cbb-new-analytics/march/claims_table.json',orient='records',double_precision=4)
# halves
h=np.array([s<='2018-19' for s in G.season]); print('\nfirst half / second half (points per SD):'); 
for c in o.claim.head(6): j=C.index(c); print(' ',c,[round(float((D[m,j]*rs[m]).sum()/(D[m,j]**2).sum()),2) for m in (h,~h)])
raw=Q.assign(both=F.loc[Q.index].both20); 
A=F[(F.inn==1)]; b20=A[A.both20==1]; ch=A[A.res=='CH'][['season','team','rkO','rkD','rk','seed']]; ch['name']=[teams(s).name.get(t) for s,t in zip(ch.season,ch.team)]; print('\nchampions, pre-tournament ranks:\n',ch.to_string()); print('teams top 20 in both:',len(b20),'of',len(A),'; titles',(b20.res=='CH').sum(),'of',len(YRS))
