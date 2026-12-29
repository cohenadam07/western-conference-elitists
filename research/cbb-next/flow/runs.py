"""4. 10-0 runs: how common, how many would pure chance give, do they repeat once you know how good the team is."""
import base,numpy as np,pandas as pd,json
from control import runs,ridge
def loop_count(d):
    """second path: walk the score margin instead of the points"""
    n=[0,0]
    for _,x in d.groupby('gid',sort=False):
        who=0;tot=0;m=list(x.m)+[x.fin.iloc[0]]
        for a,b in zip(m,m[1:]):
            s=b-a
            if s==0: continue
            if np.sign(s)!=who: 
                if tot>=10: n[int(who<0)]+=1
                who=np.sign(s);tot=0
            tot+=abs(s)
        if tot>=10: n[int(who<0)]+=1
    return n
def cnt(gid,sp,K):
    z=sp!=0; g=gid[z]; s=sp[z]; brk=np.r_[True,(np.sign(s[1:])!=np.sign(s[:-1]))|(g[1:]!=g[:-1])]; i=np.cumsum(brk)-1; return (np.abs(np.bincount(i,weights=s))>=K).sum()
S={}
for s in ('2025-26','2026-27'):
    d=base.states(s); d=d[d.ok==1].copy(); r=runs(s); G=d.gid.nunique(); print('==',s,G,'games; runs home/away',r.rh.sum(),r.ra.sum(),'second path',loop_count(d),'per team-game',round((r.rh.sum()+r.ra.sum())/2/G,3))
    g=base.games(s).set_index('gid').join(r).dropna(subset=['rh']); 
    a=pd.concat([g[['date','home','away','home_team','rh','ra','fin','win']].set_axis(['date','t','o','name','f','a','mar','win'],axis=1),g.assign(fin=-g.fin,win=1-g.win)[['date','away','home','away_team','ra','rh','fin','win']].set_axis(['date','t','o','name','f','a','mar','win'],axis=1)]).sort_values('date')
    hd=a[(a.f>0)&(a.a==0)]; print('team-games with a run',(a.f>0).mean().round(3),'win% with one and none against',hd.win.mean().round(3),len(hd),'win% if both',a[(a.f>0)&(a.a>0)].win.mean().round(3),'neither',((a.f==0)&(a.a==0)).mean().round(3))
    # win odds among teams with the SAME final-margin-free expectation is not the point: a run is 10 of your own points
    # chance: shuffle the order of each team's possessions inside each half, keep who scored what
    d['sp']=np.where(d.home==1,d.pts,-d.pts); rng=np.random.default_rng(0); sim=[]; d['slot']=d.groupby(['gid','period','home']).cumcount()
    d=d.reset_index(drop=True); key=d.groupby(['gid','period','home']).ngroup().values; base_o=np.lexsort((np.arange(len(d)),key)); gid=pd.factorize(d.gid)[0]
    for _ in range(40):
        o=np.lexsort((rng.random(len(d)),key)); y=np.empty(len(d)); y[base_o]=d.sp.values[o]; sim.append([cnt(gid,y,K) for K in (8,10,12,15)])
    sim=np.array(sim); real=[cnt(gid,d.sp.values,K) for K in (8,10,12,15)]
    for j,K in enumerate((8,10,12,15)): print(f'  {K}-0 runs real {real[j]} shuffled {sim[:,j].mean():.0f} ({sim[:,j].min()}-{sim[:,j].max()}) ratio {real[j]/sim[:,j].mean():.3f}')
    ix,b=ridge(g.reset_index(),'fin',.5); net=pd.Series({t:b[i] for t,i in ix.items()}); a['net']=a.t.map(net)
    a['d']=a.f-a.a; T=a.groupby('t').agg(name=('name','first'),n=('f','size'),f=('f','mean'),a=('a','mean'),d=('d','mean'),mar=('mar','mean'),net=('net','first')); T=T[T.n>=8]
    print('team level: run gap v average margin r',T.d.corr(T.mar).round(3),'made v margin',T.f.corr(T.mar).round(3)); S[s]=T
    # odd/even games: raw, then what is left after that half's own average margin
    a['h']=a.groupby('t').cumcount()%2; H={h:a[a.h==h].groupby('t')[['f','a','d','mar']].mean().loc[T.index] for h in (0,1)}
    for c in ('f','a','d'):
        res=lambda x:x[c]-np.polyval(np.polyfit(x.mar,x[c],1),x.mar); r1=res(H[0]).corr(res(H[1])); q=[ (lambda i:np.corrcoef(res(H[0]).values[i],res(H[1]).values[i])[0,1])(np.random.default_rng(k).integers(0,len(T),len(T))) for k in range(500)]
        print('  half to half',{'f':'made','a':'allowed','d':'gap'}[c],'raw',H[0][c].corr(H[1][c]).round(3),'after margin',round(r1,3),np.percentile(q,[2.5,97.5]).round(3))
    print(T.sort_values('d').iloc[[-1,-2,-3,-4,-5]][['name','n','f','a','mar']].round(2).to_string())
x=S['2025-26'].join(S['2026-27'],rsuffix='_2',how='inner'); print('season to season gap',x.d.corr(x.d_2).round(3)); f=lambda c:x[c]-np.polyval(np.polyfit(x['mar'+c[1:]],x[c],1),x['mar'+c[1:]]); print('season to season after margin',f('d').corr(f('d_2')).round(3),len(x))
