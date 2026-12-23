# factor tests: hold out, refit without each factor, compare squared error on unseen games
import os; os.environ['OPENBLAS_NUM_THREADS']='1'
import sys; sys.path.insert(0,'/tmp/w/src'); from model import *; import pickle
from multiprocessing import Pool
gf,sf,out,mode=sys.argv[1:5]; G,K,mu=pickle.load(open(gf,'rb')); sig,se=pickle.load(open(sf,'rb'))
T=[('all',[])]+[(k,v) for k,v in {
 'down/dist/field':['c:down/dist/field'],'score/clock':['c:score/clock'],'weather':['c:weather'],'home field':['c:home field'],'rest/travel':['c:rest/travel'],'stadium':['c:stadium'],'referee':['c:referee'],'body clock':['c:body clock'],'defense tired':['c:defense tired'],'qb playing hurt':['c:qb playing hurt'],'tempo/formation':['c:tempo/formation'],
 'play design':['c:play design'],'personnel':['c:personnel'],'box count':['c:box count'],'coverage/blitz':['c:coverage/blitz'],
 'defense faced':['DEFs','DCALL','Dc','t:D'],'  defenders on field only':['Dc','t:D'],'receivers':['SKc','SKs','t:SK'],'line':['OLc','OLs','t:OL'],'play-caller':['CALL'],'team leftover':['OFFs'],'market/draft priors':['t:SK','t:OL','t:D','t:QB'],
 'quarterback':['QBc','QBs','t:QB'],'player himself':['ME','MEs']}.items() if all(x in G.names for x in v)]
if len(sys.argv)>5: T=[t for t in T if t[0].strip() in sys.argv[5].split(',')]
def job(a):
    nm,dr,y=a; tr=[s for s in G.G if (int(s)<int(y)) or (int(s)==int(y) and s!=y)]
    F=Fit(G,tr,sig=sig,se=se,drop=[k for k in dr]); F.fit(0); r=np.where(G.season==y)[0]
    p=F.pred(r); 
    # current-season context level: remove mean
    e=G.y[r]-p; e=e-e.mean(); return nm,y,e
if __name__=='__main__':
    ys=[float(v)+h for v in mode.split(',') for h in (0,.5)]; J=[(n,dr,y) for y in ys for n,dr in T]
    with Pool(4) as P: R=P.map(job,J,chunksize=1)
    o={}
    for n,y,e in R: o.setdefault(n,{})[y]=e
    pickle.dump(o,open(out,'wb'))
