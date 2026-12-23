import json,pandas as pd,numpy as np
S={}
for f in ('football-savant-data.json','football-savant-current.json'):
    j=json.load(open('/home/user/western-conference-elitists/public/'+f))
    for y,v in j['data'].items():
        for p in (v['players'] if isinstance(v,dict) else v): S[(p['id'],int(y))]=(p['m'],p.get('team') or p.get('tm') or '',p['name'])
for f,k,q in (('pass','epadb',200),('run','epacar',100)):
    t=pd.read_parquet(f'final_{f}.parquet'); t=t[t.n>=q]; a=[(n,s,r,S[(w,s)][0].get(k),tm,S[(w,s)][1]) for w,n,s,r,tm in zip(t.who,t["name"],t.season,t.raw,t.team) if (w,s) in S]; x=pd.DataFrame(a,columns=['n','s','r','site','t','st']); x['d']=(x.r-x.site.astype(float)).abs(); print(f,len(t),len(x),'median diff',round(x.d.median(),5),'max',round(x.d.max(),4),'>.01:',(x.d>.01).sum()); print(x.groupby('s').d.median().round(4).to_dict()); print(x[(x.s==2026)&(x.t.str.contains('/'))].to_string())
t=pd.read_parquet('final_pass.parquet'); print(t[(t.n>=200)].assign(m=lambda d:d.adj-d.raw).sort_values('m')[['name','season','raw','adj','rec','ol','def','m']].round(3).iloc[[0,1,2,3,4,-5,-4,-3,-2,-1]].to_string())
print(t[t.n>=200].sort_values('adj',ascending=False)[['name','season','n','raw','adj']].head(8).round(3).to_string())
