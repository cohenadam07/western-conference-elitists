"""Every season forecast from the ones before it only. -> /tmp/w/roster/{men,teams}_<cut>.pkl"""
from base import *
def before(have,y,cut):
    """the seasons whose endings were known when season y was called: at the end of the one before it, or in that one's December"""
    return [x for x in have if x<y-(cut!='full')]
def walk(cut):
    m,F=men(cut); seasons=sorted(m.y.unique()); have=[y for y in seasons if (y-1) in seasons]; O=[];Q=[];MM={}
    for y in [y for y in have if y>=FIRST]:
        tr=m[m.y.isin(before(have,y,cut))].reset_index(drop=True); te=m[m.y==y].reset_index(drop=True).copy(); M=fit(tr,F); MM[y]=M
        te['r'],te['z']=score(te,M); te['v']=val(te,M)[0]; u,ix=tix(te); te['sh']=solve(te.z.values,ix,len(u)); f=F[F.y==y].merge(project(te,M),on=['y','team']); f['pred']=team(f,M); f['b']=M['bt'][1]
        P=F[F.y.isin(before(have,y,cut))]; A=np.column_stack([np.ones(len(P)),P.p1]); f['mean1']=np.column_stack([np.ones(len(f)),f.p1])@np.linalg.lstsq(A,P.net,rcond=None)[0]
        A=np.column_stack([np.ones(len(P))]+[P[c] for c in PROG]); f['prog']=np.column_stack([np.ones(len(f))]+[f[c] for c in PROG])@np.linalg.lstsq(A.astype(float),P.net,rcond=None)[0]
        # returning minutes added to last season's rating
        rm=m[(m.known==1)&(m.move==0)&(m.gap==0)].groupby(['y','team']).s0.sum(); g=lambda f: f.merge(rm.rename('ret').reset_index(),on=['y','team'],how='left').ret.fillna(0).values/5
        D=lambda f: np.column_stack([np.ones(len(f)),f.p1,g(f),g(f)*f.p1]); f['retm']=D(f)@np.linalg.lstsq(D(P),P.net,rcond=None)[0]
        O.append(te); Q.append(f)
    O,Q=pd.concat(O,ignore_index=True),pd.concat(Q,ignore_index=True); O.to_pickle(W+f'men_{cut}.pkl'); Q.to_pickle(W+f'teams_{cut}.pkl'); pd.to_pickle(MM,W+f'fits_{cut}.pkl'); return O,Q
if __name__=='__main__':
    for cut in sys.argv[1:] or ['full','dec']:
        O,Q=walk(cut); 
        for nm,ys in (('dev',DEV),('check',CHECK),('2026 part',[2026])):
            q=Q[Q.y.isin(ys)]; o=O[O.y.isin(ys)]; w=o.mins1
            print(cut,nm,len(q),{c:(round(float((q[c]-q.net).abs().mean()),2),round(float(np.sqrt(((q[c]-q.net)**2).mean())),2),round(q[c].corr(q.net),3)) for c in ('p1','mean1','prog','retm','pred')},'b',q.b.round(2).unique()[-3:])
            print('   minutes miss',round(40*(o.sh-o.sh1).abs().mean(),2),'r',round(o.sh.corr(o.sh1),3),'| rating r (weighted)',round(np.cov(o.r,o.r1.astype(float).fillna(-3),aweights=w)[0,1]/np.sqrt(np.cov(o.r,aweights=w)*np.cov(o.r1.astype(float).fillna(-3),aweights=w)),3))
        print({k:v.round(2).tolist() for k,v in pd.read_pickle(W+f'fits_{cut}.pkl')[2025].items()})
