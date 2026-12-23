import sys; sys.path.insert(0,'/tmp/w/src'); from model import *; import pickle
g,o,n,relax=sys.argv[1],sys.argv[2],int(sys.argv[3]),float(sys.argv[4]); G,K,mu=pickle.load(open(g,'rb'))
try: sig,se=pickle.load(open(o,'rb'))
except Exception: sig,se=None,None
ys=sorted(G.G); drop=sys.argv[5].split(',') if len(sys.argv)>5 else []
F=Fit(G,ys,sig=sig,se=se,drop=drop)
for i in range(n): F.fit(1,probes=5,verbose=True,relax=relax if i<n-3 else 1.0); pickle.dump((F.sig,F.se),open(o,'wb'))
