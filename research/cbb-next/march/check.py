"""Second calculations by separate code. 1: the simulator rewritten as one plain run at a time. 2: rounds reached, counted from game results instead of the results column. 3: the headline scores without pandas."""
import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import random, math, pickle, numpy as np, scipy.sparse as sp, scipy.sparse.linalg as sl, pandas as pd
from now import inputs; from sim import params, seat, GOOD
from base import games, prog, cbb
Phi=lambda z: .5*(1+math.erf(z/math.sqrt(2)))
def one(a,P,rng,sch,old):
    cf=a['cf']; T=list(cf); c1={c:rng.gauss(0,P['conf_sd']) for c in set(cf.values())}; s={t:a['st'].get(t,0)*P['slope']+c1[cf[t]]+rng.gauss(0,P['s0']) for t in T}; walk={t:0. for t in T}
    G=list(old); day=0; w={t:0 for t in T}; cw=dict(w)
    for h,aw,ne,m,c in old: x=h if m>0 else aw; w[x]+=1; cw[x]+=c
    for d,h,aw,ne,c in sch:
        while day<d//7: day+=1; walk={t:v+rng.gauss(0,math.sqrt(7*P['q'])) for t,v in walk.items()}
        m=s[h]+walk[h]-s[aw]-walk[aw]+(0 if ne else P['home'])+rng.gauss(0,P['sd']); G.append((h,aw,ne,m,c)); x=h if m>0 else aw; w[x]+=1; cw[x]+=c
    str_={t:s[t]+walk[t] for t in T}; ix={t:i for i,t in enumerate(T)}; n=len(T); r=[];cc=[];v=[];y=[]
    for k,(h,aw,ne,m,c) in enumerate(G): r+=[k,k];cc+=[ix[h],ix[aw]];v+=[1,-1];y.append(max(-30,min(30,m)));  (not ne) and (r.append(k),cc.append(n),v.append(1))
    k=len(G); X=sp.vstack([sp.csr_matrix((v,(r,cc)),shape=(k,n+1)),sp.csr_matrix((np.full(n,1.5**.5),(range(n),range(n))),shape=(n,n+1))]).tocsr(); b=sl.spsolve((X.T@X).tocsc(),X.T@np.r_[y,np.zeros(n)]); R=dict(zip(T,b)); he=b[n]
    bub=float(np.mean(sorted(b[:n],reverse=True)[39:50])); wab=dict(w)
    def exp_(o,site): return Phi((bub-R[o]+he*site)/11.)
    rk={t:i+1 for i,t in enumerate(sorted(T,key=lambda t:-R[t]))}; good={t:[0,0] for t in T}
    def beat_(x,z,site):         # a good win: over a team ranked high enough for the place it was won
        for i,(home,neutral,away) in enumerate(GOOD): good[x][i]+=rk[z]<=(home if site>0 else away if site<0 else neutral)
    for h,aw,ne,m,c in G: wab[h]-=exp_(aw,0 if ne else 1); wab[aw]-=exp_(h,0 if ne else -1); beat_(h,aw,0 if ne else 1) if m>0 else beat_(aw,h,0 if ne else -1)
    auto={}
    for c in set(cf.values()):
        M=[t for t in T if cf[t]==c]; M.sort(key=lambda t:-(cw[t]+rng.random()*.5)); plan,home,_=a['plans'].get(c,(None,{},0)); plan=plan or seat(len(M))
        if sum(plan.values())>len(M): plan=seat(len(M))
        rank={t:i for i,t in enumerate(M)}; pool=M[:sum(plan.values())]; alive=[]
        for d in range(max(plan),0,-1):
            q=plan.get(d,0); 
            if q: alive+=pool[-q:]; pool=pool[:-q]
            alive.sort(key=rank.get); nx=[]
            for i in range(len(alive)//2):
                x,z=alive[i],alive[-1-i]; hh=1 if home.get(d,0)>=.7 else 0; win=str_[x]-str_[z]+hh*P['home']+rng.gauss(0,P['sd'])>0; wab[x]+=win-exp_(z,hh); wab[z]+=(not win)-exp_(x,-hh); beat_(x,z,hh) if win else beat_(z,x,-hh); nx.append(x if win else z)
            alive=nx
        ch=alive[0]
        if ch in a['out_teams']: ch=max((t for t in M if t not in a['out_teams']),key=lambda t:cw[t])
        auto[ch]=c
    likes=lambda p,t: p['wab']*wab[t]+p['R']*R[t]+p['q1']*good[t][0]+p['q12']*good[t][1]
    def logi(): u=rng.random(); return math.log(u/(1-u))
    al=sorted((t for t in T if t not in auto and t not in a['out_teams']),key=lambda t:-(likes(P['sel'],t)+logi()))[:a['nat']]
    sc={t:likes(P['seed'],t)+rng.gauss(0,P['seed']['sd']) for t in list(auto)+al}; F=sorted(sc,key=sc.get); pos={t:i for i,t in enumerate(F)}; beat=lambda x,z: x if str_[x]-str_[z]+rng.gauss(0,P['sd'])>0 else z
    A_=[t for t in F if t in auto][-12:]; L_=[t for t in F if t not in auto][-12:]; E=[(pos[t],t) for t in F if t not in A_ and t not in L_]
    for g in (A_,L_):
        for i in range(0,12,2): E.append(((pos[g[i]]+pos[g[i+1]])/2,beat(g[i],g[i+1])))
    E=[t for _,t in sorted(E)]; lines=[E[i:i+4] for i in range(0,64,4)]; [rng.shuffle(l) for l in lines]; B=[]
    for q in range(4): B+=[lines[z-1][q] for z in (1,16,8,9,5,12,4,13,6,11,3,14,7,10,2,15)]
    out=[set(F),set(B)]
    while len(B)>1: B=[beat(B[i],B[i+1]) for i in range(0,len(B),2)]; out.append(set(B))
    return w,out,auto
if __name__=='__main__':
    a=inputs(); P=params('2026-27',pd.read_pickle('/tmp/w/march/ahead.pkl')); K=set(a['cf']); sch=sorted((max(0,(d-pd.Timestamp(a['asof'])).days),h,w,ne,int(c)) for d,h,w,ne,c in a['sched'][['date','home','away','neutral','c']].itertuples(index=False)); g=a['played']; old=[(h,w,ne,m,int(c==1 and x==y)) for h,w,ne,m,c,x,y in g[['home','away','neutral','m','conf_game','hc','ac']].itertuples(index=False)]
    n=int(os.environ.get('N',600)); rng=random.Random(7); C={k:{} for k in range(8)}; W={}; AU={}
    for _ in range(n):
        w,o,au=one(a,P,rng,sch,old)
        for k,s in enumerate(o):
            for t in s: C[k][t]=C[k].get(t,0)+1/n
        for t,v in w.items(): W[t]=W.get(t,0)+v/n
        for t in au: AU[t]=AU.get(t,0)+1/n
    O=pd.read_pickle('/tmp/w/march/now.pkl'); print('wins: largest gap',round(max(abs(O.w[t]-W[t]) for t in O.index),2))
    for nm,k in (('inn',0),('R32',2),('S16',3),('F4',5),('title',7)):
        q=np.array([C[k].get(t,0) for t in O.index]); p=O[nm].values; se=np.sqrt(np.maximum(p*(1-p),1e-9)*(1/n+1/20000)); z=(q-p)/np.maximum(se,1/n); print(nm,'correlation %.4f'%np.corrcoef(p,q)[0,1],'biggest gap %.3f'%np.abs(q-p).max(),'share within 2 standard errors %.3f'%(np.abs(z[(p>.005)])<2).mean())
    q=np.array([AU.get(t,0) for t in O.index]); print('automatic bid corr',np.corrcoef(q,O.auto)[0,1].round(4),'gap',np.abs(q-O.auto).max().round(3))
    # 2
    p=prog(); lv={'FF':0,'NOGAME':0,'R64':0,'R32':1,'S16':2,'E8':3,'F4':4,'NC':5,'CH':6}; bad=0;tot=0
    for s in ['2017-18','2018-19','2020-21','2021-22','2022-23','2023-24','2024-25','2025-26']:
        f=p[(p.season==s)&p.seed.notna()].set_index('team').res; x=games(s); x=x[(x.postseason==1)&x.home.isin(f.index)&x.away.isin(f.index)]; first4=sorted(x.date.unique())[:1 if s=='2020-21' else 2]; x=x[~(x.date.isin(first4))]; win=pd.Series(np.where(x.m>0,x.home,x.away)).value_counts()
        for t,r in f.items(): tot+=1; e=lv[r]; got=int(win.get(t,0)); bad+=(e!=got); (e!=got) and print('   differs',s,t,r,got)
    print('rounds from games agree for',tot-bad,'of',tot)
    # 3
    for y in ('inn','title','ctitle'):
        t=0; b=0; k=0
        for s in ['2017-18','2018-19','2020-21','2021-22','2022-23','2023-24','2024-25','2025-26']:
            o=pickle.load(open(f'/tmp/w/march/bt/{s}_12-29.pkl','rb')); k+=1
            for v,w in zip(o[y].tolist(),o['y_'+y].tolist()): t+=(v-(w if w==w else 0))**2
        print(y,'Brier a season',round(t/k,3))
