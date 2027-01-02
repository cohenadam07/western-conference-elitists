"""2. Win chance added while on the floor: does it repeat for a player beyond the points his team outscored people by? Plus the season's biggest swing stretches."""
import base,cbb,json,numpy as np,pandas as pd
from tired2 import rows
from wp import form
Q=json.load(open('wp-fit.json'))['q']; out={}; keep={}
for s in ('2025-26','2026-27'):
    d,g=rows(s); OK=base.states(s); k=d.gid.isin(OK[OK.ok==1].gid); d=d[k].reset_index(drop=True); M=pd.Series(OK.m.values,index=pd.MultiIndex.from_arrays([OK.gid,OK.team_id,OK.period,OK.start,OK.end])).groupby(level=[0,1,2,3,4]).first(); d['mu']=d.gid.map(g.mu); d['fin']=d.gid.map(g.fin); d['m']=M.reindex(pd.MultiIndex.from_arrays([d.gid,d.team,d.period,d.start.astype(int),d.end.astype(int)])).values; d['m']=d.m.fillna(pd.Series(np.where(d.home==1,d.margin,-d.margin))); left=np.where(d.period==1,1200+d.start,d.start)
    d['left']=left; d['p']=form(Q,d.m.values.astype(float),left.astype(float),2.*d.home.values-1,d.mu.values)
    nx=d.groupby('gid').p.shift(-1); d['dp']=nx.fillna((d.fin>0).astype(float))-d.p; d['net']=np.where(d.home==1,d.pts,-d.pts)
    ok=d.five.notna()&d.opp_five.notna(); e=d[ok]; e=e[(e.five.str.len()==5)&(e.opp_five.str.len()==5)]; tot=e.dp.abs().sum()/d.dp.abs().sum()
    H=[]; 
    for sg,c1,c2 in ((1,'five','opp_five'),(-1,'opp_five','five')):   # sg: possession team / other team
        z=e[[c1,'gid','date','home','dp','net']].copy(); k=np.where(z.home==1,1,-1)*sg; z['dp']=z.dp*k; z['net']=z.net*k; z['p']=z[c1]; H.append(z[['gid','date','p','dp','net']])
    x=pd.concat(H).explode('p'); pg=x.groupby(['p','gid']).agg(date=('date','first'),dp=('dp','sum'),net=('net','sum'),n=('dp','size')).reset_index().sort_values(['p','date']); pg['h']=pg.groupby('p').cumcount()%2
    t=pg.groupby('p')[['dp','net','n']].sum(); w=t[t.n>=(800 if s=='2025-26' else 400)].index; a=pg[pg.p.isin(w)].groupby(['p','h'])[['dp','net','n']].sum().unstack('h'); A={h:pd.DataFrame({'w':a[('dp',h)]/a[('n',h)]*140,'q':a[('net',h)]/a[('n',h)]*200}) for h in (0,1)}
    res=lambda z:z.w-np.polyval(np.polyfit(z.q,z.w,1),z.q); r1,r2=res(A[0]),res(A[1]); rr=[np.corrcoef(*(lambda i:(r1.values[i],r2.values[i]))(np.random.default_rng(k).integers(0,len(r1),len(r1))))[0,1] for k in range(500)]
    print(s,'share of swing with both fives known',round(tot,3),'players',len(w),'win chance added per 70 poss half to half',A[0].w.corr(A[1].w).round(3),'on floor net',A[0].q.corr(A[1].q).round(3),'WPA left after net',r1.corr(r2).round(3),np.percentile(rr,[2.5,97.5]).round(3),'WPA v net',np.corrcoef(np.r_[A[0].w,A[1].w],np.r_[A[0].q,A[1].q])[0,1].round(3))
    t=t.loc[w]; t['w']=t.dp/t.n*140; t['q']=t.net/t.n*200; keep[s]=t
    P=cbb.players(s); nm=dict(zip(P.id.astype(str),P.name)); T=pd.concat([g[['home','home_team']].set_axis(['i','n'],axis=1),g[['away','away_team']].set_axis(['i','n'],axis=1)]).drop_duplicates('i').set_index('i').n
    print('  most win chance added, total games:',[(nm.get(i,i),round(v,1)) for i,v in t.dp.sort_values(ascending=False).head(8).items()])
    # stretches: one team's same five on the floor without a break; win chance gained
    S=[]
    for hm in (1,0):
        z=e.copy(); z['me']=np.where(z.home==hm,z.five.map(lambda v:tuple(sorted(v))),z.opp_five.map(lambda v:tuple(sorted(v)))); z['g']=z.dp*(1 if hm else -1); z['pn']=z.net*(1 if hm else -1); b=((z.gid!=z.gid.shift())|(z.me!=z.me.shift())).cumsum(); q=z.groupby(b).agg(gid=('gid','first'),me=('me','first'),per=('period','first'),st=('left','first'),en=('end','last'),pe=('period','last'),g=('g','sum'),pn=('pn','sum'),n=('g','size')); q['hm']=hm; S.append(q)
    S=pd.concat(S).sort_values('g',ascending=False); o=[]
    for r in S.head(40).itertuples():
        G=g.loc[r.gid]; o.append(dict(gid=r.gid,date=str(G.date)[:10],team=G.home if r.hm else G.away,opp=G.away if r.hm else G.home,players=[str(v) for v in r.me],gain=round(r.g,3),net=int(r.pn),poss=int(r.n),period=int(r.per),start=int(r.st)))
        if len(o)<=6: print('  stretch',o[-1]['date'],T[o[-1]['team']],'v',T[o[-1]['opp']],f"+{r.g:.2f} win chance, {int(r.pn):+d} points in {r.n} possessions, period {r.per} from {int(r.st)//60}:{int(r.st)%60:02d}",[nm.get(str(v),v) for v in r.me])
    json.dump(o,open(f'swing-stretches-{s}.json','w'),separators=(',',':'))
j=keep['2025-26'].join(keep['2026-27'],rsuffix='2',how='inner'); f=lambda a,b:a-np.polyval(np.polyfit(b,a,1),b); print('season to season',len(j),'WPA',j.w.corr(j.w2).round(3),'net',j.q.corr(j.q2).round(3),'WPA after net',f(j.w,j.q).corr(f(j.w2,j.q2)).round(3))
