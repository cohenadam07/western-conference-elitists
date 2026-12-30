"""The test table. Every season forecast from earlier ones; gains with intervals over whole seasons. -> numbers.json"""
from marginal import *
R={}; mj=json.load(open('/home/user/western-conference-elitists/pipeline/college/forecast_misses.json'))
rng=np.random.default_rng(5)
def cis(d,v,n=4000):
    u=d.y.unique(); a=np.array([[d[v][d.y==k].sum(),(d.y==k).sum()] for k in u]); i=rng.integers(0,len(u),(n,len(u))); b=a[i].sum(1); q=np.quantile(b[:,0]/b[:,1],[.025,.975]); return [round(float(x),2) for x in (d[v].mean(),*q)]
for cut in ('full','dec'):
    q=pd.read_pickle(W+f'teams_{cut}.pkl'); q['site']=[q0-mj.get(f'{y}-{(y+1)%100:02d}',{}).get(t,np.nan) for q0,y,t in zip(q.net,q.y,q.team)]
    B=dict(last='p1',last_to_mean='mean1',program='prog',returning_minutes='retm',site_preseason='site',ours='pred'); out={}
    for nm,ys in (('all',TEST),('dev',DEV),('check',CHECK),('2026_so_far',[2026])):
        d=q[q.y.isin(ys)]; z={'n':len(d)}
        for k,c in B.items():
            x=d.dropna(subset=[c]); z[k]=dict(n=len(x),miss=round(float((x[c]-x.net).abs().mean()),2),rmse=round(float(np.sqrt(((x[c]-x.net)**2).mean())),2),r=round(float(x[c].corr(x.net)),3))
            if len(ys)>1 and c!='pred': x=x.assign(g=(x[c]-x.net).abs()-(x.pred-x.net).abs()); z[k]['gain']=cis(x,'g'); z[k]['pct']=round(100*z[k]['gain'][0]/z[k]['miss'],1); z[k]['seasons_better']=int((x.groupby('y').g.mean()>0).sum())
        if len(ys)>1:
            z['change_r']=round(float((d.pred-d.p1).corr(d.net-d.p1)),3); big=d[(d.pred-d.p1).abs()>=5]; z['direction_right_when_said_5plus']=[round(float((np.sign(big.pred-big.p1)==np.sign(big.net-big.p1)).mean()),3),len(big)]
            z['slope']=say(boot(d,'net',['pred']),0)
            hi=d[d.net.rank(pct=True)>=0]; hi=d[d.p1>=10]; z['teams_10plus']=dict(n=len(hi),ours=round(float((hi.pred-hi.net).abs().mean()),2),last_to_mean=round(float((hi.mean1-hi.net).abs().mean()),2))
        out[nm]=z
    # the AP preseason poll: a line on the rank, learned on earlier seasons, on the ranked teams only
    a=[]; _,F=men(cut)
    for y in TEST: P=F[(F.y<y)&F.ap.notna()]; b=np.polyfit(np.log(P.ap),P.net,1); d=q[(q.y==y)&q.ap.notna()]; a.append(d.assign(apf=np.polyval(b,np.log(d.ap))))
    a=pd.concat(a); a['g']=(a.apf-a.net).abs()-(a.pred-a.net).abs(); a['both']=np.nan; out['ap']=dict(n=len(a),ap_miss=round(float((a.apf-a.net).abs().mean()),2),ap_r=round(float(a.apf.corr(a.net)),3),ours_miss=round(float((a.pred-a.net).abs().mean()),2),ours_r=round(float(a.pred.corr(a.net)),3),site_miss=round(float((a.site-a.net).abs().mean()),2),gain=cis(a,'g'),bias=round(float((a.net-a.pred).mean()),2))
    # range: quantiles of earlier test seasons' misses, checked on the later ones
    h=[]; 
    for y in [y for y in TEST if y>=2019]: e=(q.net-q.pred)[(q.y<y)&(q.y>=2016)]; lo,hi=np.quantile(e,[.1,.9]); d=q[q.y==y]; h.append(((d.net-d.pred)>=lo)&((d.net-d.pred)<=hi))
    e=(q.net-q.pred)[q.y.isin(TEST)]; out['range80']=dict(held=round(float(pd.concat(h).mean()),3),lo=round(float(e.quantile(.1)),1),hi=round(float(e.quantile(.9)),1))
    R[cut]=out; print(cut,json.dumps(out,indent=0)[:6000])
json.dump(R,open(HERE+'numbers.json','w'),indent=1)
