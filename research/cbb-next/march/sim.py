"""The season simulator (idea 1). simulate() plays the rest of a season N times from what was known on one morning.
Per run: every team gets a true strength = its rating that morning x slope + an error (team and conference part), then drifts a little every week (sizes measured
on earlier seasons); every remaining game, league tournament, Selection Sunday (a results-only rating and wins above bubble are worked out inside
each run, and the committee's habits decide the field and the seeds) and the NCAA tournament is played."""
from resume import *
def seat(n,format_=None):
    """How many teams enter a league tournament at each depth (depth 1 = the final): {depth: teams}. Default: the usual byes for n teams."""
    if format_: return format_
    d=0
    while 2**d<n: d+=1
    if n==2**d: return {d:n}
    low=2*(n-2**(d-1)); out={d:low,d-1:n-low}
    if n>=13:        # the top four wait for the quarterfinals
        r=n-4; slots=4; out={3:4}; lo=2*(r-8) if r>8 else 0; out[4]=8-lo//2 if r>8 else 2*(r-4)
        if r>8: out[5]=lo
        else: out[3]+=r-out[4]
    return {k:v for k,v in out.items() if v}
def formats(s):
    """{conf: (depth plan, {depth: share of games on the better team's floor})} as played in season s"""
    out={}
    for c,v in conf_tourneys(s).items():
        g=v['games']; nxt={}; dep={}; ent={}
        for x in g[::-1].itertuples():
            w,l=(x.home,x.away) if x.m>0 else (x.away,x.home); d=1 if not nxt else nxt[w]+1; nxt[w]=nxt[l]=d; dep[x.Index]=d; ent[w]=ent[l]=d
        plan=pd.Series(list(ent.values())).value_counts().to_dict(); dd=pd.Series(dep); home=(1-g.neutral).groupby(dd.reindex(g.index)).mean().to_dict()
        ok=True; n=0
        for d in range(max(plan),0,-1):
            plan.setdefault(d,0)
            n+=plan[d]; ok&=n%2==0; ok&=(d>1 or n==2); n//=2
        out[c]=(plan if ok else None,home,v['n'])
    return out
class Out: pass
@functools.lru_cache(None)
def first():
    f={}
    for s in cbb.SEASONS:
        for t in teams(s).query('gp>=15 or season=="2026-27"').index: f.setdefault(t,s)
    return f
def ineligible(s):
    '''teams still moving up to Division I (four years; three from 2025-26)'''
    y=int(s[:4]); return {t for t,v in first().items() if v>'2013-14' and y-int(v[:4])<(3 if y>=2025 else 4)}
def simulate(asof,st,played,sched,cf,plans,P,N=4000,seed=1,nat=36,pairs=(2,2),out_teams=(),chunk=1000,force=None):
    """st: {team: strength in points on that morning, before slope}; played: D1 games so far (home, away, neutral, m, hc, ac);
    sched: games to come (home, away, neutral, date, hc==ac flag `c`); cf: {team: conf}; plans: {conf: (depth plan, home share by depth, n)};
    P: parameters. -> per team averages"""
    ids=sorted(set(st)&set(cf)); ix={t:i for i,t in enumerate(ids)}; n=len(ids); rng=np.random.default_rng(seed)
    pl=played[played.home.isin(ix)&played.away.isin(ix)]; sc=sched[sched.home.isin(ix)&sched.away.isin(ix)].sort_values('date')
    allg=pd.concat([pl[['home','away','neutral']],sc[['home','away','neutral']]],ignore_index=True); Ai,H,A,hs=design(allg,ids); np_=len(pl); Ai=Ai.astype(np.float32)
    h,a=H[np_:],A[np_:]; site=hs[np_:].astype(np.float32); wk=((pd.to_datetime(sc.date)-pd.Timestamp(asof)).dt.days.values/7.).astype(int).clip(0); W=int(max(wk.max() if len(wk) else 0,0))+1
    m0=np.clip(pl.m.values.astype(float),-CAP,CAP); b0=rhs(m0,H[:np_],A[:np_],hs[:np_],n); won0=np.zeros(n); lost0=np.zeros(n); cw0=np.zeros(n); cl0=np.zeros(n)
    hw=pl.m.values>0; np.add.at(won0,np.where(hw,H[:np_],A[:np_]),1); np.add.at(lost0,np.where(hw,A[:np_],H[:np_]),1)
    cc=(pl.hc==pl.ac).values&(pl.conf_game==1).values; np.add.at(cw0,np.where(hw,H[:np_],A[:np_])[cc],1); np.add.at(cl0,np.where(hw,A[:np_],H[:np_])[cc],1)
    c=sc.c.values.astype(bool); s0=np.array([st[t] for t in ids],np.float32)*P['slope']; confs=sorted(set(cf[t] for t in ids)); ci=np.array([confs.index(cf[t]) for t in ids]); nc=len(confs)
    members=[np.flatnonzero(ci==k) for k in range(nc)]; banned=np.array([t in out_teams for t in ids]); hca=P['home']; cols=['w','cw','cshare','cfirst','cfin','ctitle','auto','inn','al','seed1','seedsum','R32','S16','E8','F4','final','title','R64']
    acc={k:np.zeros(n) for k in cols}; wd=np.zeros((n,40)); sd=np.zeros((n,17)); ac_seed=np.zeros((n,17,7)); done=0; cutw=[]
    eff=np.concatenate([h,a]); 
    while done<N:
        k=min(chunk,N-done); done+=k; r=np.arange(k)
        cu=rng.normal(0,P['conf_sd'],(nc,k)).astype(np.float32); th=s0[:,None]+cu[ci]+rng.normal(0,P['s0'],(n,k)).astype(np.float32); thw=np.empty((W,n,k),np.float32)
        for w in range(W): thw[w]=th; th=th+rng.normal(0,np.sqrt(P['q']*7),(n,k)).astype(np.float32)
        mg=np.empty((len(sc),k),np.float32)
        for w in range(W):
            j=np.flatnonzero(wk==w)
            if len(j): mg[j]=thw[w][h[j]]-thw[w][a[j]]
        mg+=(site*hca)[:,None]+rng.normal(0,P['sd'],mg.shape).astype(np.float32); hwin=mg>0
        def add(i1,i2,x,base): z=np.repeat(base[:,None],k,1).astype(np.float32); np.add.at(z,i1,x); np.add.at(z,i2,1-x); return z
        x=hwin.astype(np.float32); wins=add(h,a,x,won0); cwin=add(h[c],a[c],x[c],cw0)
        # results-only rating inside each run
        cm=np.clip(mg,-CAP,CAP); B=np.repeat(b0[:,None],k,1).astype(np.float32); np.add.at(B,h,cm); np.add.at(B,a,-cm); B[n]+=(cm*site[:,None]).sum(0); R=Ai@B; he=R[n]; R=R[:n]
        top=-np.partition(-R,50,axis=0)[:50]; bub=-np.sort(-top,axis=0)[39:50].mean(0)
        pw=lambda opp,s_: norm.cdf((bub[None]-R[opp]+he[None]*s_[:,None])/SD).astype(np.float32)
        wab=wins.copy(); 
        for i1,i2,sg in ((H,A,1.),(A,H,-1.)):
            for z in range(0,len(H),1500): np.subtract.at(wab,i1[z:z+1500],pw(i2[z:z+1500],sg*hs[z:z+1500]))
        rank=np.empty((n,k),int); np.put_along_axis(rank,np.argsort(-R,axis=0),np.arange(1,n+1)[:,None],0); good=np.zeros((2,n,k),np.float32); hwin_=np.concatenate([np.repeat(hw[:,None],k,1),hwin])
        for z,(c1,c2,c3) in enumerate(GOOD): np.add.at(good[z],H,hwin_&(rank[A]<=np.where(hs>0,c1,c2)[:,None])); np.add.at(good[z],A,~hwin_&(rank[H]<=np.where(hs>0,c3,c2)[:,None]))
        # league tables and tournaments
        th=thw[-1]; champ=np.zeros((nc,k),int)
        for q,M in enumerate(members):
            if len(M)<4 or confs[q] not in plans: champ[q]=-1; continue
            t=cwin[M]+rng.uniform(0,.5,(len(M),k)); o=np.argsort(-t,axis=0); mx=cwin[M].max(0); tie=(cwin[M]>mx-.25); np.add.at(acc['cshare'],M,tie.sum(1)); np.add.at(acc['cfirst'],M[o[0]],1); rk=np.argsort(o,axis=0); np.add.at(acc['cfin'],M,(rk+1).sum(1))
            plan,hom,_=plans.get(confs[q],(None,{},0)); plan=plan or seat(len(M)); tot=sum(plan.values()); o=M[o]
            if tot>len(M): plan=seat(len(M)); tot=len(M)
            seedpos=0; cur=None; ptr=0; order=[]           # entrants by depth, best seeds wait longest
            for d in sorted(plan): order.append((d,ptr,ptr+plan[d])); ptr+=plan[d]
            ent={d:(lo,hi) for d,lo,hi in order}; alive=None
            for d in range(max(plan),0,-1):
                lo,hi=ent.get(d,(0,0)); new=np.repeat(np.arange(lo,hi)[:,None],k,1); alive=new if alive is None else np.concatenate([new,alive]); alive=np.sort(alive,axis=0); mm=len(alive)//2
                s1,s2=alive[:mm],alive[::-1][:mm]; t1,t2=o[s1,r],o[s2,r]; hh=1. if hom.get(d,0)>=.7 else 0.
                g=th[t1,r]-th[t2,r]+hh*hca+rng.normal(0,P['sd'],t1.shape); w1=g>0
                p1=norm.cdf((bub-R[t2,r]+he*hh)/SD); p2=norm.cdf((bub-R[t1,r]-he*hh)/SD); np.add.at(wab,(t1,np.broadcast_to(r,t1.shape)),w1-p1); np.add.at(wab,(t2,np.broadcast_to(r,t1.shape)),(~w1)-p2)
                for z,(c1,c2,c3) in enumerate(GOOD): rr=np.broadcast_to(r,t1.shape); np.add.at(good[z],(t1,rr),w1&(rank[t2,r]<=(c1 if hh else c2))); np.add.at(good[z],(t2,rr),~w1&(rank[t1,r]<=(c3 if hh else c2)))
                alive=np.where(w1,s1,s2)
            champ[q]=o[alive[0],r]; np.add.at(acc['ctitle'],champ[q],1)
        # an ineligible winner: the bid goes to the league's best eligible team
        auto=np.zeros((n,k),bool)
        for q in range(nc):
            if champ[q][0]<0: continue
            z=champ[q].copy(); bad=banned[z]
            if bad.any():
                M=members[q][~banned[members[q]]]; z[bad]=M[np.argmax(cwin[M][:,bad],axis=0)]
            auto[z,r]=True
        likes=lambda p: p['wab']*wab+p['R']*R+p['q1']*good[0]+p['q12']*good[1]; z=likes(P['sel']); al=z+rng.logistic(0,1,z.shape); al[auto]=-1e9; al[banned]=-1e9; alr=np.argsort(np.argsort(-al,axis=0),axis=0); isal=alr<nat; inn=auto|isal
        ss=-likes(P['seed'])+rng.normal(0,P['seed']['sd'],z.shape); ss[~inn]=-1e9; F=int(auto[:,0].sum()+nat); fo=np.argsort(-ss,axis=0)[:F]     # best first
        sline,adv=bracket(fo,auto,th,r,k,P,rng,pairs)
        for nm,v in (('w',wins),('cw',cwin),('auto',auto),('inn',inn),('al',isal)): acc[nm]+=v.sum(1)
        for j,nm in enumerate(['R64','R32','S16','E8','F4','final','title']): np.add.at(acc[nm],adv[j][adv[j]>=0],1)
        ff=fo.ravel(); np.add.at(sd,(ff,sline.ravel()),1); w_=np.clip(np.rint(wins).astype(int),0,39); 
        for i in range(n): wd[i]+=np.bincount(w_[i],minlength=40)
        for j in range(7):
            if j<len(adv): 
                t=adv[j]; sl=np.zeros((n,k),int); sl[fo,r]=sline; np.add.at(ac_seed,(t,sl[t,np.broadcast_to(r,t.shape)],j),1)
    o=pd.DataFrame({k_:v/N for k_,v in acc.items()},index=ids); o['now_w'],o['now_l'],o['now_cw'],o['now_cl']=won0,lost0,cw0,cl0
    gp=np.bincount(np.concatenate([H,A]),minlength=n); o['gp']=gp; o['conf']=[cf[t] for t in ids]; cg=np.bincount(np.concatenate([h[c],a[c]]),minlength=n)+cw0+cl0; o['cgp']=cg
    O=Out(); O.t=o; O.wd=wd/N; O.sd=sd/N; O.ids=ids; O.byseed=ac_seed/N; return O
POS=[(1,16),(8,9),(5,12),(4,13),(6,11),(3,14),(7,10),(2,15)]
def bracket(fo,auto,th,r,k,P,rng,pairs):
    """fo: the field, best first, (F, runs). pairs: opening round games among the lowest automatic bids and the lowest at-large teams.
    -> seed line of each, [R64 teams, R32, S16, E8, F4, CH, NC]"""
    F=len(fo); au=auto[fo,r]; pa,pl_=pairs; ra=np.cumsum(au[::-1],0)[::-1]; rl=np.cumsum(~au[::-1],0)[::-1]; opa=au&(ra<=2*pa); opl=(~au)&(rl<=2*pl_); direct=~(opa|opl)
    slot=np.full((F,k),-1); pos=np.arange(F)[:,None]+np.zeros((1,k)); teams=np.empty((64,k),int); key=np.empty((64,k)); a1=np.empty((64,k),int); a2=np.empty((64,k),int)
    play=lambda x,y: np.where(th[x,r]-th[y,r]+rng.normal(0,P['sd'],x.shape)>0,x,y)
    nd=F-2*(pa+pl_); di=np.argsort(~direct,axis=0,kind='stable')[:nd]; key[:nd]=di; teams[:nd]=fo[di,r]; a1[:nd]=a2[:nd]=di; j=nd
    for op,m in ((opa,pa),(opl,pl_)):
        if not m: continue
        i=np.argsort(~op,axis=0,kind='stable')[:2*m]; x,y=i[0::2],i[1::2]; key[j:j+m]=(x+y)/2; a1[j:j+m]=x; a2[j:j+m]=y; teams[j:j+m]=play(fo[x,r],fo[y,r]); j+=m
    o=np.argsort(key,axis=0,kind='stable'); teams=np.take_along_axis(teams,o,0); line=np.arange(64)//4+1; sl=np.zeros((F,k),int); rr=np.broadcast_to(r,(64,k))
    sl[np.take_along_axis(a1,o,0),rr]=line[:,None]; sl[np.take_along_axis(a2,o,0),rr]=line[:,None]
    G=teams.reshape(16,4,k); pr=np.argsort(rng.random((16,4,k)),axis=1); G=np.take_along_axis(G,pr,1); reg=[np.concatenate([np.stack([G[x-1,q],G[y-1,q]]) for x,y in POS]) for q in range(4)]
    cur=np.concatenate(reg); adv=[cur]
    while len(cur)>1: cur=play(cur[0::2],cur[1::2]); adv.append(cur)
    return sl,adv
def params(before,ahead_,extra=None):
    """Every number the simulator needs, from seasons before `before` only."""
    X=ahead_[ahead_['T']<before]; c=np.linalg.lstsq(np.c_[X.D,X.site],X.y,rcond=None)[0]; e=X.y-np.c_[X.D,X.site]@c; X=X.assign(e=e)
    vc=varcomp(X); f=allseasons(); return dict(slope=float(c[0]),home=float(c[1]),**vc,**habits(f[f.season<before]),seasons=sorted(ahead_[ahead_['T']<before]['T'].unique()))
GOOD=((30,50,75),(75,100,135)); LIKES=['wab','R','q1','q12']      # the committee's list; q1, q12: wins over good teams (resume.season's first tier, and its first two)
def habits(f):
    """What the committee went by in the seasons of f: its weights for the at-large bids (log odds) and for the seeds (root of the seed line)."""
    from sklearn.linear_model import LogisticRegression, LinearRegression
    f=f.assign(q1=f.q1w,q12=f.q1w+f.q2w); q=f[f.auto==0]; mu,sg=q[LIKES].mean(),q[LIKES].std(); L=LogisticRegression(alpha=.01,max_iter=5000).fit((q[LIKES]-mu)/sg,q.inn)
    w=f[f.inn==1]; tgt=np.sqrt(w.seed); S=LinearRegression().fit(w[LIKES],tgt)
    return dict(sel={k:float(v) for k,v in zip(LIKES,L.coef_[0]/sg.values)}|dict(b0=0.),seed={k:float(v) for k,v in zip(LIKES,S.coef_)}|dict(sd=float((tgt-S.predict(w[LIKES])).std())))
def varcomp(X):
    """Team error now (s0), its growth a day (q), a conference's shared error (conf_sd), one game's own spread (sd)."""
    l=pd.concat([pd.DataFrame(dict(k=X['T']+X.h,o=X['T']+X.a,lead=X.lead,e=X.e,same=X.same)),pd.DataFrame(dict(k=X['T']+X.a,o=X['T']+X.h,lead=X.lead,e=-X.e,same=X.same))]); A=[];B=[]
    for _,g in l.groupby('k'):
        i,j=np.triu_indices(len(g),1); e=g.e.values; ld=g.lead.values; oo=g.o.values; ok=oo[i]!=oo[j]; A.append(np.minimum(ld[i],ld[j])[ok]); B.append((e[i]*e[j])[ok])
    A,B=np.concatenate(A),np.concatenate(B); q,s2=np.polyfit(A,B,1); q=max(q,0); s2=max(s2,.2)
    # cross-conference games late in the year: their pair means give the conference part
    Y=X[(X.same==0)]; r=pd.concat([Y[['T','hc','ac','e']],Y.rename(columns=dict(hc='ac',ac='hc')).assign(e=-Y.e)[['T','hc','ac','e']]]).groupby(['T','hc']).e.agg(['sum','count']); 
    num=(r['sum']**2).sum(); tv=X.e.var(); r=r[r['count']>0]; cv=max((num-(r['count']).sum()*tv)/((r['count']**2-r['count']).sum()+1e-9),0)
    k=X.lead.mean(); return dict(s0=float(np.sqrt(s2)),q=float(q),conf_sd=float(np.sqrt(cv)),sd=float(np.sqrt(max(tv-2*(s2+q*k),90))),tv=float(tv))
