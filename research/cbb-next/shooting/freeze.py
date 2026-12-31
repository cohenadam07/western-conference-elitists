"""A, step 5. The numbers a nightly job would apply, fitted once on every finished season on file -> coefs.json. Run once a summer."""
from real import *; import json
D=feats(pd.read_parquet(W+'base.parquet')); D=D[(D.cut!='end')&(D.season!='2026-27')&D['class'].notna()]; TR=[s for s in sorted(D.season.unique()) if s not in ('2009-10','2013-14')]          # those two have no earlier season on file
o=dict(trained_on=[TR[0],TR[-1]],scales=SH,mpg=[3.,.45],sm=.03)
for t,X in (('3',X3),('f',XF)):
    ma,aa,_,_=side(D,t); d=D[D.season.isin(TR)&(D[aa]>=5)&(D['r_'+aa]>0)]; th=fit(d,t,X); ce=fit_phi(d,t,X,th); w=np.exp(th[:3])
    o['threes' if t=='3' else 'free_throws']=dict(last=round(w[0],4),older=round(w[1],4),usual_tries=round(w[2],2),base=round(th[3],6),line={k:round(v,6) for k,v in zip(X,th[4:])},sure=[round(ce[0],4),round(ce[1],6)],man_dates=len(d))
json.dump(o,open(os.environ.get('CBB_SHOOTING','')+'coefs.json','w'),indent=1); print(json.dumps(o))
