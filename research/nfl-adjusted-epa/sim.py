import sys; sys.path.insert(0,'/tmp/w/src'); from model import *; import pickle,copy
m,q=sys.argv[1],int(sys.argv[2]); gf,sf,fr={'pass':('G3.pkl','sig_p.pkl','pass.parquet'),'run':('G_run.pkl','sig_run.pkl','run.parquet'),'rec':('G_rec.pkl','sig_rec.pkl','rec.parquet')}[m]
G,K,mu=pickle.load(open(gf,'rb')); sig,se=pickle.load(open(sf,'rb')); D=pd.read_parquet(fr); D['who']=D.qb if m=='pass' else D.who
F=Fit(G,sorted(G.G),sig=sig,se=se).fit(0); me=('QBc','QBs','t:QB') if m=='pass' else ('ME','MEs')
rg=np.random.default_rng(5)
for rep in range(2):
    b=F.b.copy()
    for k in G.names:
        if k not in G.fixed and k[:2]!='c:': b[G.off[k]]=rg.normal(0,sig[k]**.5,G.off[k].stop-G.off[k].start)
    y=G.X@b+rg.normal(0,se**.5,len(G.y)); H=copy.copy(G); H.y=y; H.G={}
    for s,v in G.G.items(): r=np.where(G.season==s)[0]; H.G[s]=(v[0],G.X[r].T@y[r],y[r]@y[r],v[3])
    f=Fit(H,sorted(H.G),sig=sig,se=se).fit(0); old=F.b; o=pd.DataFrame({'who':D.who,'s':D.season,'raw':y,'true':0.,'adj':y.copy(),'def':y.copy(),'est':0.})
    for k in G.names:
        sl=G.off[k]
        if k in me: o['true']+=G.X[:,sl]@b[sl]; o['est']+=f.part(k)
        elif k not in('GAME','OFFs'):
            o['adj']-=f.part(k); 
            if k in('DEFs','DCALL','Dc','t:D'): o['def']-=f.part(k)
    g=o.groupby(['who','s']).agg('mean'); n=o.groupby(['who','s']).size(); g=g[n>=q]; g=g-g.groupby('s').transform('mean'); c=g.corr()['true'].round(3).to_dict(); print(m,rep,len(g),c,'rmse',{k:round(((g[k]-g.true)**2).mean()**.5,4) for k in('raw','def','adj','est')})
