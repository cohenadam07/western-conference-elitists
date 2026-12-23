# pay, draft, rookie, targets and snaps for one season, in plain Python from the raw files
import sys;sys.path.insert(0,'/tmp/w/st')
from common import *
import csv,math,pyarrow.parquet as pq
from collections import defaultdict
y=int(sys.argv[1]); R='/tmp/w/pr/'; info=P.players(); T=B.talent(y,y+1,info) if False else None
import pandas as pd
t=B.talent(2013,y,info); t=t[t.season==y].set_index('p')
pl=[r for r in csv.DictReader(open(R+'players.csv')) if r['gsis_id']]; seen={}; 
for r in pl: seen.setdefault(r['gsis_id'],r)
pf={}
for g,r in seen.items():
    if r['pfr_id']: pf.setdefault(r['pfr_id'],g)
pay={}
for r in pq.read_table(R+'contracts.parquet',columns=['gsis_id','year_signed','apy_cap_pct']).to_pylist():
    g,s,a=r['gsis_id'],r['year_signed'],r['apy_cap_pct']
    if g and s and 2005<s<=y and a is not None and a==a: k=pay.get(g); pay[g]=(s,a) if k is None or s>k[0] else (s,max(a,k[1])) if s==k[0] else k
lag={1:1,2:.6,3:.35}; share=defaultdict(float); snap=defaultdict(float)
for j,w in lag.items():
    rs=list(csv.DictReader(open(R+'reg_%d.csv'%(y-j)))); tot=defaultdict(float)
    for r in rs: tot[r['recent_team']]+=float(r['targets'] or 0)
    for r in rs: share[r['player_id']]+=w*(float(r['targets'] or 0)/tot[r['recent_team']] if tot[r['recent_team']] else 0)/1.95
    if y-j>=2013:
        for r in csv.DictReader(open(R+'snaps_%d.csv'%(y-j))):
            g=pf.get(r['pfr_player_id'])
            if g: snap[g]+=w*max(float(r['offense_pct'] or 0),float(r['defense_pct'] or 0))/17/2
bad=0;n=0
for g,r in seen.items():
    ro=float(r['rookie_season'] or 'nan'); ex=min(20,max(0,y-(ro if ro==ro else 1990))); dp=float(r['draft_pick'] or 260)
    e={'pay':pay.get(g,(0,0))[1],'draft':math.exp(-(dp-1)/40) if ex<5 else 0,'rook':float(ro==y),'share':share[g],'snaps':snap[g]}
    for k,v in e.items():
        n+=1
        if abs(v-t.at[g,k])>1e-9: bad+=1; bad<4 and print(g,k,v,t.at[g,k])
print(y,n,'facts known before the season,',bad,'differ')
