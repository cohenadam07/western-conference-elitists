"""Idea 2: what one game is worth. For each game to come and each of its two teams: the chance to make the field in the runs where the team won it, less the
chance where it lost it; the same for finishing first in the league. Then the tests on eight past seasons."""
from need import *
def split(r,flag):
    """-> games x 2 (home, away): chance of the flag after a win, after a loss; and the home side's chance to win"""
    hw=bits(r.hw)[:,:r.N].astype(np.float32); y=bits(flag)[:,:r.N].astype(np.float32); ix={t:i for i,t in enumerate(r.ids)}; h,a=r.sc.home.map(ix).values,r.sc.away.map(ix).values; n=hw.sum(1); W=np.empty((len(h),2)); L=np.empty((len(h),2))
    for b in range(0,len(h),400):
        s=slice(b,b+400); x=hw[s]; yh,ya=y[h[s]],y[a[s]]; nn=n[s]; m=r.N-nn; sh,sa=(x*yh).sum(1),(x*ya).sum(1)
        with np.errstate(all='ignore'): W[s,0],L[s,0]=sh/nn,(yh.sum(1)-sh)/m; L[s,1],W[s,1]=sa/nn,(ya.sum(1)-sa)/m
    return W,L,n/r.N
def long(r,T=None):
    """one row a team a game"""
    (W,L,p),(W1,L1,_)=split(r,r.inn),split(r,r.first); ix={t:i for i,t in enumerate(r.ids)}; inn,fst=bits(r.inn)[:,:r.N].mean(1),bits(r.first)[:,:r.N].mean(1); out=[]
    for k,(t,o) in enumerate((('home','away'),('away','home'))):
        i=r.sc[t].map(ix).values; out.append(pd.DataFrame(dict(gid=r.sc.gid,date=r.sc.date,team=r.sc[t],opp=r.sc[o],site=np.where(r.sc.neutral==1,0,1-2*k),c=r.sc.c.astype(int),p=p if k==0 else 1-p,win=W[:,k],loss=L[:,k],win1=W1[:,k],loss1=L1[:,k],now=inn[i],now1=fst[i],**({} if T is None else dict(won=((r.sc.m>0)==(k==0))*1)))))
    x=pd.concat(out,ignore_index=True); x['d'],x['d1']=x.win-x.loss,x.win1-x.loss1; x['move'],x['move1']=2*x.p*(1-x.p)*x.d,2*x.p*(1-x.p)*x.d1; return x
def load(T): r=Runs(); r.__dict__=pickle.load(open(f'{W}bt_{T}.pkl','rb')); return r
def firsts(T): 
    """who finished first in the league (ties shared)"""
    q=regular(T); q['conf']=pd.Series(conf(T)); q=q[q.cw+q.cl>0]; w=q.cw/(q.cw+q.cl); return (w>=w.groupby(q.conf).transform('max')-1e-9)*1.
def past_long():
    out=[]
    for T in BT.TEST:
        x=long(load(T),T); y=BT.truth(T).inn; f=firsts(T); x['y']=x.team.map(y).fillna(0); x['y1']=x.team.map(f/f.groupby(pd.Series(conf(T)).reindex(f.index)).transform('sum')).fillna(0); x['season']=T; out.append(x); print(T,len(x),flush=True)
    x=pd.concat(out,ignore_index=True); x.to_pickle(W+'past_long.pkl'); return x
def slope(x,X,y,n=4000):
    """least squares through zero, interval by whole seasons"""
    ss=x.season.unique(); A=[X[(x.season==s).values] for s in ss]; b=[y[(x.season==s).values] for s in ss]; XX=np.array([a.T@a for a in A]); Xy=np.array([a.T@c for a,c in zip(A,b)]); i=np.random.default_rng(0).integers(0,len(ss),(n,len(ss))); B=np.array([np.linalg.solve(XX[j].sum(0),Xy[j].sum(0)) for j in i]); e=np.linalg.solve(XX.sum(0),Xy.sum(0)); return [f'{e[k]:.2f} [{np.quantile(B[:,k],.025):.2f}, {np.quantile(B[:,k],.975):.2f}]' for k in range(len(e))]
if __name__=='__main__':
    x=past_long(); x=x.dropna(subset=['win','loss']); print(len(x),'team games')
    for nm,now,win,loss,d,y in (('make the field','now','win','loss','d','y'),('finish first in the league','now1','win1','loss1','d1','y1')):
        print('==',nm); print(' winners and losers of the same games, by the swing we gave the game')
        for a,b in ((-.05,.01),(.01,.03),(.03,.06),(.06,.1),(.1,.15),(.15,.2),(.2,.3),(.3,1)):
            q=x[(x[d]>=a)&(x[d]<b)]; 
            if len(q)<50: continue
            w,l=q[q.won==1],q[q.won==0]; pr,i=boot(q,lambda z:(z[z.won==1][y].sum(),(z.won==1).sum(),z[z.won==0][y].sum(),(z.won==0).sum())); v=pr[i,0].sum(1)/pr[i,1].sum(1)-pr[i,2].sum(1)/pr[i,3].sum(1)
            print(f'  swing {q[d].mean():.1%}: {len(q)} team games; after a win {w[y].mean():.1%} (said {w[win].mean():.1%}), after a loss {l[y].mean():.1%} (said {l[loss].mean():.1%}); gap {w[y].mean()-l[y].mean():.1%} [{np.quantile(v,.025):.1%}, {np.quantile(v,.975):.1%}] said {w[win].mean()-l[loss].mean():.1%}')
        s=(x.won-x.p).values; D=x[d].values; m=x.groupby(['season','team'])[d].transform('mean').values; r=(x[y]-x[now]).values; q=(x[now]>.02).values
        print(' does the result move the truth as much as we said? (1 = exactly)',slope(x[q],np.c_[s*D][q],r[q])); print(' split: the team average swing, and this game against his own average',slope(x[q],np.c_[s*m,s*(D-m)][q],r[q]))
        print(' spread of the swing: between teams',round(x[q].groupby(['season','team'])[d].mean().std(),3),'within a team',round(float((x[d]-m)[q].std()),3),'; of the expected move within a team',round(float((x[q].assign(z=2*x.p*(1-x.p)*x[d]).pipe(lambda z:z.z-z.groupby(['season','team']).z.transform('mean'))).std()),3))
