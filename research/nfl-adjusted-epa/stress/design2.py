# every play's columns rebuilt from the raw files by check.py's separate reader, one past season at a time
import sys,os; sys.path.insert(0,'/tmp/w/st')
from common import *
import check as C, csv
from collections import defaultdict,Counter
y=int(sys.argv[1]); info=P.players(); d=P.season_plays(y,info)
ps,games,pos=C.raw_plays(y)
part={(r.get('nflverse_game_id') or r.get('game_id'),int(float(r['play_id']))):r for r in C.rows('part','part_%d.csv'%y)}
crew='b' if y>=2023 else 'a'; line,skill={'T','G','C','OL','OT','OG','LS'},{'WR','TE','RB','FB','HB'}
tot=Counter()
for kind in('pass','run'):
    x=design.select(d,kind).reset_index(drop=True); f=P.on_field(x,y,info); bl=design.blocks(x,f,kind)
    A=[defaultdict(float) for _ in range(len(x))]
    for b,(r,kk,w) in bl.items():
        if b=='c:season' or b in('MEs','QBs','SKs','OLs'): continue
        for i,k_,v in zip(r,kk,w): A[i][b,k_]+=v
    A=dict(zip(zip(x.game_id,x.play_id.astype(int)),A))
    mine=[r for r in ps if r['kind']==kind]
    men=C.people(mine,y,games,pos)
    M={}
    for r,e in zip(mine,men):
        key=(r['game_id'],int(r['play_id'])); q=part.get(key,{}); f_=r['f']
        o=[i for i in (q.get('offense_players') or '').split(';')] ; de=[i for i in (q.get('defense_players') or '').split(';')]
        t=defaultdict(float)
        if len(o)==11 and len(de)==11:
            for b,k_,v in e:
                if b not in('OL','SK','D'): t[b,k_]+=v
            for i in o:
                if kind=='run' and i in(r['who'],r['qb']): continue
                g='OL' if pos.get(i) in line else 'SK' if pos.get(i) in skill else None
                if g: t[g,i]+=1
            for i in de: t['D',i]+=1
        else:
            for b,k_,v in e: t[b,k_]+=v
        for b,k_ in C.described(r,kind=='run'):
            if b not in('c:box','c:coverage'): t[b,k_]+=1
        box=C.fl(q.get('defenders_in_box'),0) or (C.fl(f_.get('n_defense_box'),0) if f_ else 0)
        if box>0: t['c:box','box='+C.step(box,[0,4,5,6,7,8,9,20])+crew]+=1
        if kind=='pass':
            ru=C.fl(q.get('number_of_pass_rushers'),0) or (C.fl(f_.get('n_pass_rushers'),0) if f_ else 0)
            if ru>0: t['c:coverage','rush='+C.step(ru,[0,2,3,4,5,6,20])+crew]+=1
            cv=q.get('defense_coverage_type') or ''
            if y>=2023 and cv and cv not in('BLOWN','PREVENT','NA'): t['c:coverage','cov='+cv]+=1
        per=q.get('offense_personnel') or ''
        if per and per!='NA':
            import re
            a,b=re.search(r'(\d+) RB',per),re.search(r'(\d+) TE',per); t['c:personnel','per='+(a.group(1) if a else 'x')+(b.group(1) if b else 'x')]+=1
        M[key]=t
    bad=Counter(); ex={}
    for key in set(A)|set(M):
        a,b=A.get(key),M.get(key)
        if a is None or b is None: bad['play in one only']+=1; ex.setdefault('one',(key,a is None)); continue
        for z in set(a)|set(b):
            if str(z[1]).endswith(('=nan','=nanb','=nana')) or '_nan' in str(z[1]) or (kind=='run' and z[0] in('c:weather','c:design')): continue
            if abs(a.get(z,0)-b.get(z,0))>1e-9: bad[z[0]]+=1; ex.setdefault(z[0],(key,z,a.get(z,0),b.get(z,0)))
    print(y,kind,len(A),'plays,',sum(map(len,A.values())),'entries, differing:',dict(bad) or 'none',list(ex.values())[:4],flush=True)
