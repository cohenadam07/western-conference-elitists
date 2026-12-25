import json,gzip,numpy as np,pandas as pd
A='/home/user/western-conference-elitists/pipeline/football/adjepa'; past=json.load(gzip.open(A+'/past.json.gz')); past['2026']=json.load(open('/tmp/w/liveagg/adjepa_2026.json'))
fr=pd.concat([pd.read_csv('/tmp/w/pr/reg_%d.csv'%y,low_memory=False,usecols=['player_id','recent_team']).assign(s=y) for y in range(2013,2027)]).drop_duplicates(['player_id','s']); T=fr.set_index(['player_id','s']).recent_team
rng=np.random.default_rng(7)
for k,mn in(('pass',200),('run',100)):
    r=pd.DataFrame([(i,int(y),v[0],v[1],v[1]+sum(v[2].values())) for y in past for i,v in past[y][k].items()],columns=['i','s','n','raw','adj'])
    for lo,nm in((mn,'all'),(mn//2,'changed teams')):
        q=r[r.n>=lo].copy(); q[['raw','adj']]-=q.groupby('s')[['raw','adj']].transform('mean')
        z=q.merge(q.assign(s=q.s-1),on=['i','s'],suffixes=('','2')); t1=T.reindex(pd.MultiIndex.from_arrays([z.i,z.s])).values; t2=T.reindex(pd.MultiIndex.from_arrays([z.i,z.s+1])).values
        z=z[(t1!=t2)&pd.notna(t1)&pd.notna(t2)] if nm!='all' else z
        for tgt in('raw2','adj2'):
            f=lambda d:(d.raw.corr(d[tgt]),d.adj.corr(d[tgt])); a,b=f(z); bs=[np.subtract(*f(z.iloc[rng.integers(0,len(z),len(z))])[::-1]) for _ in range(1500)]
            print(k,nm,len(z),'pairs, next season %s: from plain %.3f, from adjusted %.3f, gain 95%% range %.3f to %.3f'%('plain' if tgt=='raw2' else 'adjusted',a,b,*np.percentile(bs,[2.5,97.5])))
