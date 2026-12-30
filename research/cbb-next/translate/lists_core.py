from model import *
def pool(P,y,minm=300):
    a=P[(P.y==y)&(P.mins>=minm)].copy(); q=P[['id','y']+list(dict.fromkeys([*ALL.values(),*ALL]))].copy(); q['y']+=1; q=q.rename(columns={c:c+'_b' for c in q.columns if c not in('id','y')})
    a=a.merge(q,on=['id','y'],how='left'); return a[~a.cls.isin(['Sr','Gr'])]
