"""Second calculation: round one's separate simulator (march/check.py, one run at a time in plain Python) asked the same two questions for this season."""
from stakes import *; import random, now as NOW; from publish import load_now
c=open(MARCH+'/check.py').read(); assert c.count('return w,out,auto')==1; C={'__name__':'chk','__file__':MARCH+'/check.py'}; exec(compile(c.replace('return w,out,auto','return w,out,auto,G'),'check','exec'),C)
def part(j):
    a=NOW.inputs(); P=S['params']('2026-27',pd.read_pickle('/tmp/w/march/ahead.pkl')); sch=sorted((max(0,(d-pd.Timestamp(a['asof'])).days),h,w,ne,int(k)) for d,h,w,ne,k in a['sched'][['date','home','away','neutral','c']].itertuples(index=False)); g=a['played']; old=[(h,w,ne,m,int(k==1 and x==y)) for h,w,ne,m,k,x,y in g[['home','away','neutral','m','conf_game','hc','ac']].itertuples(index=False)]
    rng=random.Random(500+j); out=[]
    for _ in range(int(os.environ.get('N',400))):
        w,o,au,G=C['one'](a,P,rng,sch,old); out.append((w,o[0],[G[len(old)+i][3]>0 for i in range(len(sch))]))
    pickle.dump((sch,out),open(f'{W}second_{j}.pkl','wb')); print('part',j,len(out),flush=True)
if __name__=='__main__':
    if len(sys.argv)>1: part(int(sys.argv[1])); sys.exit()
    r=[pickle.load(open(f'{W}second_{j}.pkl','rb')) for j in (0,1)]; sch=r[0][0]; out=[x for _,o in r for x in o]; n=len(out); M=load_now(); ix={t:i for i,t in enumerate(M.ids)}; inn=bits(M.inn)[:,:M.N]
    Wm=np.array([[w[t] for t in M.ids] for w,_,_ in out]); In=np.array([[t in f for t in M.ids] for _,f,_ in out]); Hw=np.array([h for _,_,h in out])
    a=b=0; rows=[]
    for i,t in enumerate(M.ids):                     # chance given the total: the plain simulator's runs against our table, pooled by what the table says
        m=table(M.w[i],inn[i])[2]; rows.append(np.c_[m[Wm[:,i]],In[:,i]])
    z=np.concatenate(rows); print(n,'plain runs. Chance given the final total:'); [print(f'   table says {z[k,0].mean():.1%}, plain simulator {z[k,1].mean():.1%} ({k.sum()})') for lo,hi in ((.02,.1),(.1,.3),(.3,.5),(.5,.7),(.7,.9),(.9,.98)) for k in [(z[:,0]>=lo)&(z[:,0]<hi)]]
    L=pd.read_pickle(W+'now_long.pkl').set_index(['gid','team']); key={(d.normalize(),h,a_):g for d,h,a_,g in M.sc[['date','home','away','gid']].itertuples(index=False)}; asof=pd.Timestamp('2026-12-29'); q=[]
    fe=pd.Series([g for g in M.sc.gid],index=pd.MultiIndex.from_arrays([M.sc.home,M.sc.away,((M.sc.date-asof).dt.days.clip(lower=0))])); fe=fe[~fe.index.duplicated()]
    for j,(d,h,w_,ne,c) in enumerate(sch):
        if (h,w_,d) not in fe.index: continue
        g=fe[(h,w_,d)]
        for t,won in ((h,Hw[:,j]),(w_,~Hw[:,j])):
            y=In[:,ix[t]]; k=won.sum()
            if min(k,n-k)>=200: q.append((L.d[(g,t)],y[won].mean()-y[~won].mean(),L.p[(g,t)],won.mean(),1/k+1/(n-k),y.mean()))
    q=np.array(q); s=np.sqrt(q[:,5]*(1-q[:,5])*q[:,4]); ok=s>.001; print('swing of a game, plain simulator on ours: slope',round((q[:,0]*q[:,1]).sum()/(q[:,0]**2).sum(),3),'r',round(np.corrcoef(q[:,0],q[:,1])[0,1],3),'share within 2 standard errors',round((np.abs(q[ok,0]-q[ok,1])/s[ok]<2).mean(),3),len(q),'team games; win chances r',round(np.corrcoef(q[:,2],q[:,3])[0,1],4),'largest gap',round(np.abs(q[:,2]-q[:,3]).max(),3))
