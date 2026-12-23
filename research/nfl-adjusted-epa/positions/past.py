# every finished season's new rows again, with the gate's own code
import sys,json,gzip; sys.path.insert(0,'/home/user/western-conference-elitists/pipeline/football/adjepa'); import check as C, others as O
from multiprocessing import Pool
F=json.load(gzip.open(C.HERE+'/past.json.gz','rt')); S=json.load(gzip.open(C.HERE+'/state.json.gz','rt'))
def one(y):
    a=F[str(y)]; bad=0; n=0; ps,games,pos=C.raw_plays(y); r=C.run_stops(y,ps,pos); r.update(C.kicks(y,S)); t={}
    for q in ps:
        if q['kind']=='catch' and q['season_type']=='REG': v=t.setdefault(q['who'],[0,0.]); v[0]+=1; v[1]+=q['y']
    r['route']={i:(*v,{}) for i,v in t.items()}
    g={p['pfr_id']:p['gsis_id'] for p in reversed(C.rows('players.csv')) if p['pfr_id'] and p['gsis_id']}; reg={q['game_id'] for q in ps if q['season_type']=='REG'}; cov={};ru={};seen=set()
    for l in C.rows('advw_def_%d.csv'%y):
        i=g.get(l['pfr_player_id'])
        if i and l['game_id'] in reg and (i,l['game_id']) not in seen:
            seen.add((i,l['game_id'])); f=lambda c:C.fl(l[c],0.); cov[i]=cov.get(i,0)-.731*f('def_targets')+.503*f('def_completions_allowed')+.073*f('def_yards_allowed')+1.515*f('def_receiving_td_allowed')-2.933*f('def_ints'); ru[i]=ru.get(i,0)+.16*f('def_times_hurried')+.4*f('def_times_hitqb')+1.63*f('def_sacks')
    o=[]
    for k in('stop','punt','kick','route'):
        d=0; 
        if set(a[k])!=set(r[k]): o.append((k,'men differ',len(set(a[k])^set(r[k]))))
        for i in set(a[k])&set(r[k]):
            n+=1; x,z=a[k][i],r[k][i]; d=max(d,abs(x[0]-z[0]),abs(x[1]-z[1]),*(abs(x[2][p]-z[2][p]) for p in z[2]))
        o.append((k,round(d,5)))
    for k,b in(('cov',cov),('rush',ru)):
        if k in a: n+=len(a[k]); o.append((k,round(max(abs(v[1]-b.get(i,0)) for i,v in a[k].items()),5),'missed',sum(abs(v)>1e-9 for i,v in b.items() if i not in a[k])))
    return y,n,o
if __name__=='__main__':
    with Pool(3) as p:
        for r in p.imap(one,range(2013,2026)): print(*r,flush=True)
