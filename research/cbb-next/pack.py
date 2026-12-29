"""The files CBB Savant's new pages load (public/cbb/next/), packed from the studies' output in /mnt/project-files/cbb-new-analytics.
Numbers are copied and never changed here, except rounding and leaving out what no page shows. This made the first set (Dec 29, 2026). In season,
pipeline/college/next_refresh.py remakes all but home each morning, and past seasons' made- files with --made."""
import gzip,json,os,sys
import numpy as np,pandas as pd
sys.path.insert(0,'/tmp/w/lib'); import cbb
SRC='/mnt/project-files/cbb-new-analytics/'; OUT=cbb.REPO+'public/cbb/next/'; os.makedirs(OUT,exist_ok=True)
J=lambda f:json.load(open(SRC+f))
def put(name,o):
    b=json.dumps(o,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode(); open(OUT+name+'.json.gz','wb').write(gzip.compress(b,9,mtime=0)); print(name,len(b)//1024,'KB',os.path.getsize(OUT+name+'.json.gz')//1024,'KB gz')
NOW='2026-27'
# March: odds and wins above bubble, one row a team
o,w=J('march/season-odds.json'),J('march/wab.json'); W={r[0]:dict(zip(w['cols'],r)) for r in w['rows']}
R=o.get('teams') or o['rows']; keep=['id','now_w','now_l','proj_w','w_lo','w_hi','league_finish','league_first','league_title','in','seed','r32','s16','e8','f4','final','title']
put('march',dict(season=NOW,through=o['through'],sims=o['sims'],field=o['field'],cols=keep+['wab','wab_rank'],rows=[[r[o['cols'].index(c)] for c in keep]+[W.get(r[0],{}).get('wab'),W.get(r[0],{}).get('wab_rank')] for r in R]))
# single games
g,a=J('games/best-games-2026-27.json'),J('games/best-games-alltime.json'); C=['season','gid','date','player_id','player','team_id','opponent_id','site','min','pts','reb','ast','stl','blk','tov','team_pts','opp_pts','postseason','score']
cut=lambda rows,cols:[[(round(r[cols.index(c)],1) if c=='score' else r[cols.index(c)]) for c in C] for r in rows]
put('best-games',dict(through=g['through'],cols=C,season=cut(g['season_top'],g['cols']),week=cut(g['week_top'],g['cols']),all=cut(a['rows'],a['cols'])[:100],march=cut(a['march'],a['cols']),scored=a['games_scored']))
# where a player is headed: NBA chances, next season, best start for his class, recent form
n,x,b,f=J('future/nba_chance.json'),J('future/next_season.json'),J('future/best_for_age.json'),J('games/form-2026-27.json'); P={}
for i,t,any_,reg,_ in n['players']: P.setdefault(i,{})['nba']=[any_,reg]
for i,t,now,fc,lo,hi,br in x['players']: P.setdefault(i,{})['next']=[fc,lo,hi]
for i,t,c,est,cr,ar,ap,cl in b['players']: P.setdefault(i,{})['start']=[c,cr]
fc={c:k for k,c in enumerate(f['cols'])}
for r in f['rows']: P.setdefault(r[0],{})['form']=[r[fc[k]] for k in ('min_before','min_last5','min_real','pts_before','pts_last5','pts_real')]
put('players',dict(season=NOW,through=n['through'],rated=n['rated'],class_pool=b['class_pool'],players=P))
# translator: the coefficients, the leagues, and what each man brings to them
t=J('translate/translate.json'); show=['mpg','ppg','rpg','apg','usg','ts','fg3','prtg']; Q=pd.read_pickle('/tmp/w/translate/P.pkl'); smp={s:t['stats'][s]['sample'] for s in show}
cur=Q[(Q.y==2026)&(Q.mins>=100)&~Q.cls.isin(['Sr','Gr'])]; old=Q[Q.y==2025].set_index('id'); num=lambda v:None if v is None or not np.isfinite(float(v)) else float(f'{float(v):.4g}')
S=sorted(set(smp.values())|{'poss'}); men={}
for r in cur.itertuples():
    p=old.loc[r.id] if r.id in old.index else None
    T=lambda v:v if isinstance(v,str) else None
    men[r.id]=[T(r.pos),num(r.ht),T(r.cls),num(r.conf_net),num(r.net),num(r.share/100),[num(getattr(r,s)) for s in show],[num(getattr(r,s)) for s in S],None if p is None else [num(p[s]) for s in show],None if p is None else [num(p[s]) for s in S]]
put('translate',dict(through='2026-12-28',show=show,samples=S,stats={s:t['stats'][s] for s in show+['_rating']},leagues={k:v['net'] for k,v in t['leagues'].items()},men=men))
# teams: what each is made of (every season), its twins, its floor
tw,h=J('teams/twins.json'),J('teams/home.json')
# made-<season> files: pipeline/college/next_refresh.py --made <season>, which also counts newcomers with no earlier D1 season
put('twins',dict(season=NOW,labels=tw['labels'],teams={k:[q[:4]+[q[5],q[6]] for q in v] for k,v in tw['teams'].items()}))
put('home',dict(average=3.1,teams={k:v for k,v in h['teams'].items()}))
