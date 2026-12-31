from model import *
Q=(.1,.9); LIM={'mpg':(0,38),'ppg':(0,30),'rpg':(0,15),'apg':(0,10),'fg3a70':(0,20),'fg3':(0,60),'blk':(0,20),'stl':(0,8),'orb':(0,25),'ast70':(0,14)}
def sfeat(D,s,yh): 
    n=D[ALL[s]].fillna(0).values.astype(float); return np.column_stack([np.ones(len(D)),yh,1/np.sqrt(n+20),np.abs((D.C1-D.C0).values)]).astype(float)
def fitall(tr,s,r,first=2017):
    """the line on all of tr; the range from misses on seasons it had not seen"""
    p=fit(tr,s,r=r); H=[]
    for t in sorted(tr.y1.unique()):
        if t<first: continue
        a=tr[tr.y1<t]; q=tr[(tr.y1==t)&(tr.move==1)&ok1(tr,s)&tr[s].notna()]
        pp=fit(a,s,('C',),r=r[a.index]); yh=predict(q,s,pp,'C',r[q.index].values); H.append((sfeat(q,s,yh),q[s+'1'].values-yh))
    X=np.vstack([h[0] for h in H]); e=np.concatenate([h[1] for h in H]).astype(float); b=wls(X,np.abs(e),np.ones(len(e)),1e-3); sd=np.clip(X@b,np.quantile(np.abs(e),.2),None)
    p['rng']=b; p['floor']=float(np.quantile(np.abs(e),.2)); z=e/sd; p['q']=[float(np.quantile(z,a)) for a in Q]; return p
def band(D,s,p,yh):
    sd=np.clip(sfeat(D,s,yh)@p['rng'],p['floor'],None); lo,hi=yh+p['q'][0]*sd,yh+p['q'][1]*sd; a,b=LIM.get(s,(-99,199)); return np.clip(yh,a,b),np.clip(lo,a,b),np.clip(hi,a,b)
def clip(s,v): a,b=LIM.get(s,(-99,199)); return np.clip(v,a,b)
