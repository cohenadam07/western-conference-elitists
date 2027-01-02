from model import *; import sys
D=load(); res=[]
def run(tr,te):
    pr=fit(tr,'prtg',('A',)); rtr=pd.Series(rating(tr,pr),tr.index); rte=rating(te,pr); o=[]
    for s in ALL:
        p=fit(tr,s,r=rtr); q=te[(te.move==1)&ok1(te,s)&te[s].notna()]; rq=pd.Series(rte,te.index)[q.index].values
        y=q[s+'1'].values.astype(float); e={'same':q[s].values.astype(float)-y,'line':p['b_0'][0]+p['b_0'][1]*q[s].values.astype(float)-y}
        for k in 'ABC': e[k]=predict(q,s,p,k,rq)-y
        o.append(dict(stat=s,n=len(q),k=p['k'],w=p['w'],**{a:np.abs(v).mean() for a,v in e.items()},up_line=np.nan))
    return pd.DataFrame(o)
R=pd.concat([run(D[D.y1<t],D[D.y1==t]) for t in (2021,2022,2023)])
g=R.groupby('stat',sort=False).mean(); g['C vs same%']=100*(g.C/g.same-1); g['C vs line%']=100*(g.C/g.line-1); g['C vs B%']=100*(g.C/g.B-1); print(g.drop(columns='up_line').round(2).to_string())
