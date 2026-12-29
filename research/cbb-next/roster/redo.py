"""The builder's record, scored from the freeze's own tables (python3 redo.py WORK, the folder given to next_freeze.py): every season by the seasons over by then.
Miss, the change against what happened, how often the ranges held when learned on earlier seasons, and the Next tab's number by kind of man. -> redo.json"""
import json,os,sys; import numpy as np,pandas as pd
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__))); from marginal import boot,say,spread
W=sys.argv[1]; out={}; CUTS=('12-23','01-20','02-20','end'); BIN=[0,3,5,7,10]
q80=lambda e: e.quantile([.1,.9]).values
for c in CUTS:
    d=pd.read_pickle(f'{W}/roster-{c}.pkl'); Q,f,one,R,T=(d[k] for k in ('teams','parts','one','changes','next')); Q=Q[Q.y.between(2016,2025)]; D={}
    D['miss']={k:round(float((Q[v]-Q.net).abs().mean()),2) for k,v in dict(builder='pred',rating_pulled='mean1',returning_minutes='retm',program='prog').items()}; D['teams']=len(Q); D['highest']=[round(float(x),1) for x in Q.pred.nlargest(3)]
    t=Q.nlargest(12,'pred'); D['twelve_highest']=dict(said=round(float(t.pred.mean()),1),was=round(float(t.net.mean()),1))
    D['returners_only']=dict(miss=round(float((f.only_ret-f.net).abs().mean()),2),six_open=round(float((f.only_ret-f.net).abs()[f.open>=6].mean()),2),six_open_low_since_2022=round(float((f.net-f.only_ret)[(f.open>=6)&(f.y>=2022)].mean()),2))
    S={}
    for g in ('trans','fresh','ret'): f['d']=f.full-f['no_'+g]; S['all '+g]=say(boot(f,'net',['no_'+g,'d']),1)
    f['d']=f.full-f.with_left; S['all who left']=say(boot(f,'net',['with_left','d']),1)
    for g in ('trans','fresh','ret','left'): S['best '+g]=say(boot(one[one.g==g],'net',['o','d']),1)
    D['change_against_the_team']=S; D['change_rebuilt']={k:say(boot(x,'did',['said']),0) for k,x in R.groupby('k')}
    x=R[(R.k=='transfers')&(R.n>=8)]; D['eight_or_more']=dict(n=len(x),said=round(float(x.said.mean()),1),did=round(float(x.did.mean()),1))
    a,b,lo,hi=spread(R[R.y<=2020]); z=R[R.y>=2021]; s=np.sqrt(a*z.n+b*z.said**2); ok=(z.did>=z.said+lo*s)&(z.did<=z.said+hi*s); D['change_range_held']={k:round(100*float(ok[z.n>1].mean() if k=='several' else ok[z.n==1].mean())) for k in ('one man','several')}; D['change_range_held']['3 points or more']=round(100*float(ok[z.said.abs()>=3].mean()))
    e=f.net-f.only_ret; b=pd.cut(f.open,BIN,include_lowest=True).cat.codes; H={}
    for k in range(4):
        h=[((v>=l)&(v<=u)) for y in range(2019,2026) for l,u in [q80(e[(b==k)&(f.y<y-(c!='end'))])] for v in [e[(b==k)&(f.y==y)]]]; H[f'{BIN[k]+(k>0)} to {BIN[k+1]} open']=round(100*float(pd.concat(h).mean()))
    D['team_range_held']=H; e=Q.net-Q.pred; h=[((v>=l)&(v<=u)) for y in range(2019,2026) for l,u in [q80(e[Q.y<y-(c!='end')])] for v in [e[Q.y==y]]]; D['team_range_held']['full roster']=round(100*float(pd.concat(h).mean()))
    T['e']=T.r1.astype(float).fillna(-3)-T.stay; T['sb']=np.digitize(T.s0,[.35,.6]); T['ok']=False
    for y in range(2019,2026):
        for k in range(3): l,u=q80(T.e[(T.sb==k)&(T.y<y-(c!='end'))]); i=(T.sb==k)&(T.y==y); T.loc[i,'ok']=T.e[i].between(l,u)
    n=T[T.y>=2019]; D['next_season']=dict(men=len(T),miss=round(float(T.e.abs().mean()),2),miss_300=round(float(T.e.abs()[T.mins1>=300].mean()),2),held={k:(round(100*float(v.ok.mean())),len(v)) for k,v in dict(all=n,stayed=n[n.move==0],moved=n[n.move==1],freshmen=n[n.c==1],top100_freshmen=n[(n.c==1)&(n.rk<=100)],plus5=n[n.stay>=5]).items()},ran_high={k:round(float(-v.e.mean()),2) for k,v in dict(all=n,stayed=n[n.move==0],moved=n[n.move==1],played_300=n[n.mins1>=300]).items()})
    out[c]=D; print(c,json.dumps(D,indent=0).replace('\n',' '),flush=True)
json.dump(out,open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'redo.json'),'w'),indent=1)
