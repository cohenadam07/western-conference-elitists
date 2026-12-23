import sys; sys.path.insert(0,'/tmp/w/src'); from model import *; import pickle,hashlib
gi,go,fr=sys.argv[1:4]; G,K,mu=pickle.load(open(gi,'rb')); d=pd.read_parquet(fr,columns=['game_id','season'])
h=d.game_id.map({g:int(hashlib.md5(g.encode()).hexdigest(),16)%2 for g in d.game_id.unique()}); key=d.season+0.5*h
b={k:G.X[:,G.off[k]] for k in G.names}; H=Gram(G.y,b,key.values,fixed=G.fixed); pickle.dump((H,K,mu),open(go,'wb'),protocol=4)
