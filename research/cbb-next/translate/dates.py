"""The translator on each date the page can show: learned on whole seasons (as first shipped) against learned on lines as they stood that day, both fed the lines of that day.
Eight transfer classes, each from classes finished by then; ranges on the two newest. python3 dates.py WORK (the folder given to next_freeze.py, after classes). -> dates.json"""
import json,os,sys; import numpy as np,pandas as pd
HERE=os.path.dirname(os.path.abspath(__file__)); W=sys.argv[1]; sys.path.insert(0,os.path.join(HERE,'../../../pipeline/college')); sys.argv=sys.argv[:1]
import next_freeze as Z, next_players as P
data,model,R=Z.study('translate','data','model','ranges'); rng=np.random.default_rng(0); SH=Z.N.SHOW
ev,lv=data.pairs(data.seasons()),data.team_levels(); ev=ev.assign(id=ev.id.astype(str),team=ev.team.astype(str),team1=ev.team1.astype(str)); lv['id']=lv.id.astype(str); F=model.prep(ev); F=F[F.mins>=200].reset_index(drop=True)
def gain(y,g):
    u=np.unique(y); a=np.array([[g[y==k].sum(),(y==k).sum()] for k in u]); b=a[rng.integers(0,len(u),(4000,len(u)))].sum(1); b=b[:,0]/b[:,1]; return f'{g.mean():+.3f} [{np.quantile(b,.025):+.3f}, {np.quantile(b,.975):+.3f}] {(a[:,0]>0).sum()} of {len(u)}'
def rate(tr): pr=model.fit(tr,'prtg',('A',)); return pr,pd.Series(model.rating(tr,pr),tr.index)
out={}
for cut in P.CUTS:
    E=F if cut=='end' else model.prep(Z.as_of(ev,cut,W,lv)); late=cut!='end'; O={s:[] for s in SH}; D=dict(moves=int(((E.move==1)&(E.y1<=2025)).sum()),stats={})
    for y in range(2018,2026):
        te=E[(E.y1==y)&(E.move==1)]; S={}
        for nm,X in (('seasons',F),('that day',E)):
            tr=X[X.y1<y-late].reset_index(drop=True); pr,r=rate(tr)
            for s in SH: p=model.fit(tr,s,('C',),r=r); S[nm,s]=R.clip(s,model.predict(te,s,p,'C',model.rating(te,pr))); S['line',s]=p['b_0'][0]+p['b_0'][1]*te[s].values.astype(float)
        for s in SH: ok=(model.ok1(te,s)&te[s].notna()).values; O[s].append(pd.DataFrame(dict(y=y,was=te[s+'1'].values.astype(float),same=te[s].values.astype(float),pulled=S['line',s],old=S['seasons',s],new=S['that day',s],up=(te.C1-te.C0).values>=.5))[ok])
    tr=E[E.y1<=2023-late].reset_index(drop=True); pr,r=rate(tr); te=E[E.y1.isin([2024,2025])&(E.move==1)]
    for s in SH:
        q=pd.concat(O[s]); m=lambda c: round(float((q[c]-q.was).abs().mean()),3); p=R.fitall(tr,s,r); t=te[model.ok1(te,s)&te[s].notna()]; _,lo,hi=R.band(t,s,p,model.predict(t,s,p,'C',model.rating(t,pr))); w=t[s+'1'].values.astype(float); top=(q.same>=q.same.quantile(.9)).values
        D['stats'][s]=dict(men=len(q),same=m('same'),pulled=m('pulled'),whole_seasons=m('old'),that_day=m('new'),gain=gain(q.y.values,((q.old-q.was).abs()-(q.new-q.was).abs()).values),moving_up_ran=[round(float((q.was-q[c])[q.up].mean()),2) for c in ('old','new')],top_tenth_ran=[round(float((q.was-q[c])[top].mean()),2) for c in ('old','new')],range_held=round(100*float(((w>=lo)&(w<=hi)).mean())),range_men=len(t))
    out[cut]=D; print(cut,D['moves']); [print('  ',s,v) for s,v in D['stats'].items()]
json.dump(out,open(os.path.join(HERE,'dates.json'),'w'),indent=1)
