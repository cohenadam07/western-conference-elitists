import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from base import *; import pickle,glob
W='/tmp/w/march/snap/'; PC=None
def load(T): return pickle.load(open(W+T+'.pkl','rb'))
def ahead(T,d,Z=None):
    """games after morning d of season T with that morning's gap"""
    Z=Z or load(T); s=Z['snaps'][d]; g=games(T); g=g[(g.date>=d)&g.home.isin(s['r'].index)&g.away.isin(s['r'].index)]
    n=s['r'].net*s['lt']/100; x=pd.DataFrame(dict(T=T,gid=g.gid,h=g.home,a=g.away,lead=(g.date-pd.Timestamp(d)).dt.days,y=g.m,D=g.home.map(n)-g.away.map(n),site=1.-g.neutral,same=(g.hc==g.ac)*1,post=g.postseason,hc=g.hc,ac=g.ac))
    P=s['parts']; dP=P.reindex(g.home).values-P.reindex(g.away).values
    for i,c in enumerate(P.columns): x['P_'+c]=dP[:,i]
    return x
if __name__=='__main__':
    S=[os.path.basename(p)[:-4] for p in sorted(glob.glob(W+'*.pkl')) if '2026' not in os.path.basename(p)[:4]]
    X=pd.concat([ahead(T,f'{T[:4]}-12-29') for T in S],ignore_index=True); X.to_pickle('/tmp/w/march/ahead.pkl')
    print(S,len(X)); X['b']=pd.cut(X.lead,[-1,7,21,42,63,80,120])
    for b,x in X.groupby('b',observed=True):
        A=np.c_[x.D,x.site]; c=np.linalg.lstsq(A,x.y,rcond=None)[0]; e=x.y-A@c; print(b,len(x),'slope %.3f home %.2f rmse %.2f'%(c[0],c[1],e.std()))
