import os; os.environ['OPENBLAS_NUM_THREADS']='2'
import sys; sys.path.insert(0,'/tmp/w/src'); from model import *; import pickle,json
DROP=['c:qb playing hurt','c:rest/travel','c:stadium','c:referee','c:body clock','c:defense tired']
def final(m):
    gf,sf,fr={'pass':('G3.pkl','sig_p.pkl','pass.parquet'),'run':('G_run.pkl','sig_run.pkl','run.parquet')}[m]
    G,K,mu=pickle.load(open(gf,'rb')); sig,se=pickle.load(open(sf,'rb')); D=pd.read_parquet(fr); D['who']=D.qb if m=='pass' else D.who
    F=Fit(G,sorted(G.G),sig=sig,se=se,drop=[k for k in DROP if k in G.names]).fit(0)
    P={'def':['DEFs','DCALL','Dc','t:D','c:coverage/blitz','c:box count'],'sit':['c:down/dist/field','c:score/clock','c:tempo/formation','c:personnel','c:home field'],'wx':['c:weather'],'play':['c:play design'],'rec':['SKc','SKs','t:SK'],'ol':['OLc','OLs','t:OL']}
    if m=='run': P['qb']=['QBc','QBs','t:QB']
    o=pd.DataFrame({'who':D.who,'season':D.season,'team':D.posteam,'game':D.game_id,'raw':G.y+mu}); reg=(D.season_type=='REG').values
    P={a:[k for k in ks if k in G.names] for a,ks in P.items()}
    for a,ks in P.items(): o[a]=-sum(F.part(k) for k in ks)
    o=o[reg].copy(); 
    for a in P: o[a]-=o.groupby('season')[a].transform('mean')
    o['adj']=o.raw+o[list(P)].sum(axis=1); g=o.groupby(['who','season']); t=g[['raw','adj']+list(P)].mean(); t['n']=g.size(); t['sd']=g.adj.std()/t.n**.5; t['team']=g.team.agg(lambda s:'/'.join(s.value_counts().index[:2])); t=t.reset_index(); t['name']=t.who.map(NAME)
    assert (t.raw+t[list(P)].sum(axis=1)-t.adj).abs().max()<1e-9
    t.to_parquet(f'final_{m}.parquet'); return t,list(P)
if __name__=='__main__':
    for m,q in (('pass',200),('run',100)):
        t,P=final(m); print(m,len(t[t.n>=q]),'raw-adj corr',round(t[t.n>=q][['raw','adj']].corr().iloc[0,1],3)); 
        a=t[(t.season==2026)&(t.n>=q)].copy(); a['rr']=a.raw.rank(ascending=False).astype(int); a['ar']=a.adj.rank(ascending=False).astype(int); print(a.sort_values('ar')[['name','team','n','raw']+P+['adj','sd','rr','ar']].round(3).to_string(index=False))
