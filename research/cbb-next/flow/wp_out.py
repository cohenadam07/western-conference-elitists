"""Win probability products: safe leads table, wildest games, comebacks, extra tests. Run after wp.py."""
import base,json,numpy as np,pandas as pd,cbb
from wp import form,ll,fit,prep,boot
from scipy.stats import norm
F=json.load(open('wp-fit.json')); Q=F['q']; R={}
def P(d,q=Q): return form(q,d.m.to_numpy(float),d.left.to_numpy(float),2.*d.home.values-1,d.mu.values)
D={s:prep(s) for s in ('2025-26','2026-27')}
# extra tests
for s,q in (('2025-26',F['q_stints']),('2026-27',Q)):
    d=D[s]; y=d.win.values; w=d.w.values; T=d.left/2400
    p=form(q,d.m.to_numpy(float),d.left.to_numpy(float),0*w,d.mu.values) if s=='2025-26' else P(d)
    tb=norm.cdf((d.m+d.mu*T)/np.sqrt(121*T+.5)).astype(float); fl=form(F['q_noline'],d.m.to_numpy(float),d.left.to_numpy(float),0*w,0*w)
    b=np.clip((p*10).astype(int),0,9); e=sum(w[b==i].sum()*abs(np.average(p[b==i],weights=w[b==i])-np.average(y[b==i],weights=w[b==i])) for i in range(10))/w.sum()
    print(s,'games',d.gid.nunique(),'ours',np.average(ll(y,p),weights=w).round(4),'textbook random walk',np.average(ll(y,tb),weights=w).round(4),boot(d.gid.values,ll(y,tb),ll(y,p),w),'score+clock',np.average(ll(y,fl),weights=w).round(4),boot(d.gid.values,ll(y,fl),ll(y,p),w),'mean calibration miss',e.round(4))
    # long shots: a team that fell under x at any time: how often did it win
    lo=pd.DataFrame({'g':d.gid.values,'p':p,'y':y}).groupby('g').agg(mn=('p','min'),mx=('p','max'),y=('y','first'))
    for x in (.01,.02,.05,.1): n=(lo.mn<x).sum()+(lo.mx>1-x).sum(); k=((lo.mn<x)&(lo.y==1)).sum()+((lo.mx>1-x)&(lo.y==0)).sum(); print('  fell under',x,'teams',n,'won',k,round(k/n,4))
# clock-grid table
g=[]
for s,d in D.items():
    d=d[d.ot==0]
    for t in (1200,900,600,480,300,240,180,120,60,30):
        x=d[d.left>=t].groupby('gid').tail(1); g.append(pd.DataFrame({'s':s,'t':t,'m':x.m.values,'mu':x.mu.values,'y':x.win.values,'gid':x.gid.values}))
g=pd.concat(g); g=g[g.m!=0]; sg=np.sign(g.m); g['L']=g.m.abs(); g['mu']=g.mu*sg; g['y']=np.where(sg>0,g.y,1-g.y)
def cell(t,L,lo=None,hi=None):
    x=g[(g.t==t)&(g.L==L)]; 
    if lo is not None: x=x[(x.mu>=lo)&(x.mu<hi)]
    return x
T=[]
for t in (1200,600,300,240,180,120,60,30):
    for L in range(1,21):
        a=cell(t,L); r=dict(t=t,lead=L,n=len(a),won=int(a.y.sum()),even=float(form(Q,L,t,0,0.)),fav5=float(form(Q,L,t,0,5.)),dog5=float(form(Q,L,t,0,-5.))); T.append(r)
for t,L in ((300,10),(300,5),(120,5),(60,3),(1200,10),(600,10)):
    a=cell(t,L); pa=np.mean([form(Q,L,t,0,v) for v in a.mu]); print('lead',L,'left',t,'n',len(a),'won',round(a.y.mean(),3),'model same games',round(pa,3),'even',round(float(form(Q,L,t,0,0.)),3),'fav by 5',round(float(form(Q,L,t,0,5.)),3),'dog by 5',round(float(form(Q,L,t,0,-5.)),3), 'dogs actual',cell(t,L,-99,-3).y.agg(['mean','size']).round(3).tolist(),'favs actual',cell(t,L,3,99).y.agg(['mean','size']).round(3).tolist())
json.dump({'formula':{'q':[round(x,4) for x in Q],'text':'P = Phi((margin + a*ball + b*pregame*T^c)/sqrt(s0^2 + s1^2*T)), T = seconds left/2400, q = s0,s1,a,b,c,d'},'safe':[{k:(round(v,3) if isinstance(v,float) else v) for k,v in r.items()} for r in T]},open('safe-leads.json','w'),separators=(',',':'))
# games
nm={}
def summ(s):
    d=D[s].copy(); d['p']=P(d); G=base.games(s).set_index('gid'); out=[]
    for gid,x in d.groupby('gid',sort=False):
        p=np.r_[x.p.values,float(x.win.iloc[0])]; w=x.win.iloc[0]; q=p if w else 1-p; i=int(q[:-1].argmin()); r=x.iloc[i]; m=x.m.values; sgn=np.sign(m[m!=0])
        o=G.loc[gid]; dm=(m if w else -m); j=int(dm.argmin())
        out.append(dict(gid=gid,date=str(o.date)[:10],home=o.home,away=o.away,home_team=o.home_team,away_team=o.away_team,hp=int(o.home_pts),ap=int(o.away_pts),ot=int(o.ot),mu=round(float(o.mu),1),exc=round(float(np.abs(np.diff(p)).sum()),2),low=round(float(q[i]),4),low_down=int(-dm[i]),low_left=int(r.left),low_ot=int(r.ot),big_down=int(max(0,-dm[j])),lc=int((np.diff(sgn)!=0).sum()),swing=round(float(np.abs(np.diff(p)).max()),3)))
    return pd.DataFrame(out)
for s in D:
    o=summ(s); o.to_parquet(f'/tmp/flow/wpgames-{s}.parquet')
    json.dump({'season':s,'cols':['gid','exc','low','low_down','low_left','low_ot','big_down','lc','swing'],'rows':o[['gid','exc','low','low_down','low_left','low_ot','big_down','lc','swing']].values.tolist()},open(f'game-drama-{s}.json','w'),separators=(',',':'))
    f=lambda r:f"{r.date} {r.away_team} {r.ap} at {r.home_team} {r.hp}{' ot'+str(r.ot) if r.ot else ''} exc {r.exc} lead changes {r.lc} low {r.low:.4f} (down {r.low_down}, {r.low_left//60}:{r.low_left%60:02d} left{' OT' if r.low_ot else ''}) biggest hole {r.big_down}"
    print('==',s,len(o),'median exc',o.exc.median(),'WILDEST'); [print(f(r)) for r in o.sort_values('exc',ascending=False).head(8).itertuples()]
    print('COMEBACKS'); [print(f(r)) for r in o.sort_values('low').head(10).itertuples()]
    print('biggest holes'); [print(f(r)) for r in o.sort_values('big_down',ascending=False).head(6).itertuples()]
    z=pd.concat([o[['home_team','exc']].set_axis(['t','e'],axis=1),o[['away_team','exc']].set_axis(['t','e'],axis=1)]).groupby('t').e.agg(['mean','size']); print(z[z['size']>7].sort_values('mean').iloc[[0,1,2,-3,-2,-1]])
