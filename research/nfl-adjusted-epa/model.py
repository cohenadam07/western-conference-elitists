import numpy as np,pandas as pd,scipy.sparse as sp,time,re
from scipy.sparse.linalg import cg,LinearOperator
pl=pd.read_csv('/tmp/w/raw/players.csv',low_memory=False,usecols=['gsis_id','pfr_id','display_name','position'])
POS=dict(zip(pl.gsis_id,pl.position)); NAME=dict(zip(pl.gsis_id,pl.display_name))
P2G=pl.dropna(subset=['pfr_id']).drop_duplicates('pfr_id').set_index('pfr_id').gsis_id.to_dict()
OL={'T','G','C','OL','OT','OG','LS'}; SK={'WR','TE','RB','FB','HB'}
def grp(p): return 'OL' if p in OL else 'SK' if p in SK else 'QB' if p=='QB' else 'D'
def load(y0,y1):
    d=pd.concat([pd.read_parquet(f'/tmp/w/fr_{y}.parquet') for y in range(y0,y1+1)],ignore_index=True)
    return d
NORM={'OAK':'LV','SD':'LAC','STL':'LA','JAC':'JAX','LAR':'LA','ARZ':'ARI','BLT':'BAL','CLV':'CLE','HST':'HOU','SL':'LA'}
def lineups(d,use_part=True,snap_seasons=()):
    """triplets (row,player,weight) for offense non-QB and defense"""
    R=[];Pn=[];W=[];S=[]
    has=d.offense_players.fillna('').str.count(';').eq(10) & d.defense_players.fillna('').str.count(';').eq(10) & ~d.season.isin(snap_seasons)
    ix=np.where(has)[0]
    for side,c in ((0,'offense_players'),(1,'defense_players')):
        for i,s in zip(ix,d[c].values[ix]):
            t=s.split(';'); R+= [i]*len(t); Pn+=t; W+=[1.0]*len(t); S+=[side]*len(t)
    ix2=np.where(~has)[0]
    sub=d.iloc[ix2][['game_id','posteam','defteam','season']].assign(row=ix2)
    for y,g in sub.groupby('season'):
        s=pd.read_csv(f'/tmp/w/raw/snaps_{y}.csv'); s['gid']=s.pfr_player_id.map(P2G); s=s.dropna(subset=['gid']); s['team']=s.team.replace(NORM)
        for side,tc,pc_ in ((0,'posteam','offense_pct'),(1,'defteam','defense_pct')):
            q=s[s[pc_]>0][['game_id','team','gid',pc_]]
            m=g.merge(q,left_on=['game_id',tc],right_on=['game_id','team'])
            R+=m.row.tolist();Pn+=m.gid.tolist();W+=m[pc_].tolist();S+=[side]*len(m)
    L=pd.DataFrame({'row':R,'p':Pn,'w':W,'side':S}); L['g']=L.p.map(lambda x:grp(POS.get(x)))
    return L
def onehot(k,min_n=1):
    k=pd.Series(k).reset_index(drop=True); k=k.astype(object).where(~k.astype(str).str.match(r'^(nan[ab]?|na|pre|None|<NA>)$')); c=pd.Categorical(k); n=len(k); ok=c.codes>=0
    return sp.csr_matrix((np.ones(ok.sum()),(np.where(ok)[0],c.codes[ok])),shape=(n,len(c.categories))),list(c.categories)
def lin(L,n,key):
    c=pd.Categorical(key); return sp.csr_matrix((L.w.values,(L.row.values,c.codes)),shape=(n,len(c.categories))),list(c.categories)
def cut(x,b): return pd.cut(pd.to_numeric(x,errors='coerce'),b,labels=False).astype(float)
def context(d,run=False):
    """dict of named context blocks -> categorical keys (each additive)"""
    d=d.reset_index(drop=True); s=d.season
    era=np.where(s<2018,0,np.where(s<2022,1,2)).astype(str)
    dome=d.roof.isin(['dome','closed']); w=d.wind.where(~dome,0); t=d.temp.where(~dome,70)
    wx=d.weather.fillna('').str.lower()
    wet=wx.str.contains(r'rain|shower|drizzle|snow|flurr|wintry|sleet')&~wx.str.contains(r'no rain|chance|0% rain')&~dome
    sd=d.score_differential.fillna(0); tm=d.game_seconds_remaining.fillna(0)
    late=np.where(tm>1800,'h1',np.where(tm>900,'q3',np.where(tm>300,'q4a','q4b')))
    B={}
    B['season']={'season':s.astype(str)}
    B['down/dist/field']={'dd':d.down.fillna(0).astype(int).astype(str)+'_'+cut(d.ydstogo,[0,1,2,3,4,6,9,10,14,99]).astype(str),
        'yl':cut(d.yardline_100,[0,2,5,10,15,20,30,40,50,60,75,85,95,100]).astype(str),
        'gtg':d.goal_to_go.astype(str)}
    B['score/clock']={'sc':pd.Series(late).astype(str)+'_'+cut(sd,[-99,-17,-9,-4,-1,0,3,8,16,99]).astype(str),
        'wp':cut(d.wp,[-.1,.02,.05,.1,.2,.35,.5,.65,.8,.9,.95,.98,1.1]).astype(str),
        'two':((d.half_seconds_remaining<=120)).astype(str)+d.posteam_timeouts_remaining.astype(str)}
    B['weather']={'wind':w.pipe(cut,[-1,0,5,10,15,20,99]).astype(str),'temp':t.pipe(cut,[-50,25,35,45,60,80,120]).astype(str),'wet':wet.astype(str),'dome':dome.astype(str),
        'surf':d.surface.fillna('').str.contains('grass').astype(str)}
    B['home field']={'home':pd.Series(np.where(d.is_home==1,'h',np.where(d.is_home==-1,'a','n')))}
    B['rest/travel']={'rest':cut(d.rest-d.opp_rest,[-99,-4,-1,1,4,99]).astype(str),'short':(d.rest<=4).astype(str),
        'alt':((d.home_team=='DEN')*d.is_home).astype(str),'wk':cut(d.week,[0,2,4,8,12,17,30]).astype(str)}
    B['stadium']={'stad':d.home_team.where(d.neutral==0,'N')}
    B['referee']={'ref':d.referee.fillna('na')}
    west={'SEA','SF','LAC','LV','LA','ARI','DEN'}; hr=pd.to_numeric(d.gametime.str[:2],errors='coerce').fillna(13)
    old=d.home_team.replace(NORM); east_host=~old.isin(west)
    B['body clock']={'bc':np.where(d.posteam.isin(west)&(hr<=13)&east_host&(d.is_home==-1),'o',np.where(d.defteam.isin(west)&(hr<=13)&east_host&(d.is_home==1),'d','n')),'prime':(hr>=19).astype(str),'day':d.weekday.fillna('Sunday').replace({'Friday':'x','Wednesday':'x','Tuesday':'x'})}
    k=d.groupby(['game_id','drive']).cumcount(); gk=d.groupby(['game_id','defteam']).cumcount()
    B['defense tired']={'dr':cut(k,[-1,0,2,5,8,40]).astype(str),'gm':cut(gk,[-1,5,12,20,28,38,99]).astype(str)}
    if 'qb_hurt' in d: B['qb playing hurt']={'h':d.qb_hurt.fillna('n')}
    B['tempo/formation']={'nh':d.no_huddle.astype(str),'sg':d.shotgun.astype(str)+(d.down>=3).astype(str)}
    f=d.ftn_ok.fillna(0)==1 if 'ftn_ok' in d else pd.Series(False,index=d.index)
    z=lambda c:pd.Series(np.where(f,d[c].fillna(False).astype(bool).astype(str),'na'),index=d.index)
    if 'ftn_ok' in d:
        B['play design']={'pa':z('is_play_action'),'scr':z('is_screen_pass'),'rpo':z('is_rpo'),'mot':z('is_motion'),'trk':z('is_trick_play')}
    per=d.offense_personnel.fillna('') if 'offense_personnel' in d else pd.Series('',index=d.index)
    rb=per.str.extract(r'(\d) RB')[0].fillna('x'); te=per.str.extract(r'(\d) TE')[0].fillna('x')
    B['personnel']={'per':(rb+te).where(per!='','na')}
    box=d.defenders_in_box.where(d.defenders_in_box>0) if 'defenders_in_box' in d else pd.Series(np.nan,index=d.index)
    if 'n_defense_box' in d: box=box.fillna(d.n_defense_box.where(d.n_defense_box>0))
    B['box count']={'box':cut(box,[0,4,5,6,7,8,9,20]).astype(str)+np.where(s>=2023,'b','a')}
    if not run:
        pr=d.number_of_pass_rushers.where(d.number_of_pass_rushers>0)
        if 'n_pass_rushers' in d: pr=pr.fillna(d.n_pass_rushers.where(d.n_pass_rushers>0))
        B['coverage/blitz']={'rush':cut(pr,[0,2,3,4,5,6,20]).astype(str)+np.where(s>=2023,'b','a'),
          'cov':d.defense_coverage_type.fillna('na').where(s>=2023,'pre').str.replace('BLOWN|PREVENT','na',regex=True)}
    # partly charted features: the most common value (and 'not charted') is the zero line, so charting itself never carries a value
    for b,ks in (('play design',None),('box count',None),('coverage/blitz',None),('personnel',None),('qb playing hurt',None)):
        if b not in B: continue
        for q,v in B[b].items():
            v=pd.Series(v).astype(str).reset_index(drop=True); v=v.where(~v.str.match(r'^(nan[ab]?|na|pre)$'))
            for e in ('a','b'):
                m=v.str.endswith(e) if v.dropna().str.fullmatch(r'[\d.]+[ab]').all() else v.notna()
                if m.fillna(False).any(): v=v.where(v!=v[m.fillna(False)].mode()[0])
                if v.dropna().empty or not v.dropna().str.fullmatch(r'[\d.]+[ab]').all(): break
            B[b][q]=v
    return B
class Gram:
    """X'X, X'y, y'y per season, so any span of seasons is an addition"""
    def __init__(g,y,blocks,season,fixed=()):
        from concurrent.futures import ThreadPoolExecutor
        g.y=np.asarray(y,float); g.names=list(blocks); g.X=sp.hstack([blocks[k] for k in g.names]).tocsr().astype(np.float32); g.off={};o=0
        for k in g.names: g.off[k]=slice(o,o+blocks[k].shape[1]); o+=blocks[k].shape[1]
        g.p=o; g.fixed=set(fixed); g.season=np.asarray(season); g.G={}
        def one(s):
            r=np.where(g.season==s)[0]; X=g.X[r]; return s,((X.T@X).tocsr(),X.T@g.y[r],g.y[r]@g.y[r],len(r))
        with ThreadPoolExecutor(4) as ex: 
            for s,v in ex.map(one,np.unique(g.season)): g.G[s]=v
class Fit:
    def __init__(s,g,seasons,sig=None,se=None,drop=(),w=None):
        s.g=g; w=w or {}; A=None;b=0;yy=0;n=0
        for y in seasons:
            a,c,e,m=g.G[y]; k=w.get(y,1.0); A=a*k if A is None else A+a*k; b=b+c*k; yy+=e*k; n+=m*k
        s.A=A.tocsr(); s.r=np.asarray(b,float); s.yy=yy; s.n=n; s.se=se or yy/n; s.sig=dict(sig or {}); s.b=None; s.drop=set(drop)
        s.act=np.asarray(s.A.diagonal())>0; s.d=np.asarray(s.A.diagonal(),float)
        for k in g.names:
            if k in g.fixed: s.sig[k]=1.0
            s.sig.setdefault(k,0.0004)
            if k in s.drop: s.sig[k]=1e-9
        s.fixdrop=[k for k in g.fixed if k in s.drop]
    def solve(s,rhs,x0=None,tol=1e-5):
        g=s.g; l=np.empty(g.p)
        for k in g.names: l[g.off[k]]=s.se/max(s.sig[k],1e-12)
        from scipy.linalg import cho_factor,cho_solve
        big=[k for k in g.names if k not in ('SKs','OLs','Dc','GAME','SKc','DEFg') and g.off[k].stop-g.off[k].start<2200]; I=np.concatenate([np.arange(g.off[k].start,g.off[k].stop) for k in big])
        if not hasattr(s,'Ab'): s.Ab=s.A[I][:,I].toarray().astype(float)
        key=(s.se,tuple(s.sig.items()))
        if getattr(s,'ckey',None)!=key: s.cf=cho_factor(s.Ab+np.diag(l[I]+2e-3*s.d[I]+1e-3),overwrite_a=True,check_finite=False); s.ckey=key
        m=1/(s.d+l)
        def M(r): z=m*r; z[I]=cho_solve(s.cf,r[I],check_finite=False); return z
        x=np.zeros(g.p) if x0 is None else x0.copy(); r=rhs-(s.A@x+l*x); z=M(r); p=z.copy(); rz=r@z; t=tol*np.linalg.norm(rhs)
        for s.it in range(2000):
            if np.linalg.norm(r)<t: break
            q=s.A@p+l*p; a=rz/(p@q); x+=a*p; r-=a*q; z=M(r); n=r@z; p=z+(n/rz)*p; rz=n
        return x
    def fit(s,iters=0,probes=4,verbose=False,relax=1.0):
        g=s.g; rn=np.random.default_rng(0); Z=rn.choice([-1.,1.],(g.p,probes))*s.act[:,None]; T=[None]*probes
        for it in range(iters):
            s.b=s.solve(s.r,s.b)
            for j in range(probes): T[j]=s.solve(Z[:,j],T[j],1e-3)
            D=np.mean([Z[:,j]*T[j] for j in range(probes)],0)*s.se; rss=s.yy-2*s.b@s.r+s.b@(s.A@s.b); edf=0
            for k in g.names:
                sl=g.off[k]; p=s.act[sl].sum()
                if p==0 or k in s.drop: continue
                gg=min(max(p-D[sl].sum()/s.sig[k],0.02*p**.5),p); edf+=gg
                if k not in g.fixed: s.sig[k]=float(np.clip(s.sig[k]*((s.b[sl]@s.b[sl])/gg/s.sig[k])**relax,1e-7,10))
            s.se=float(rss/(s.n-edf))
            if verbose: print(it,s.it,round(s.se,4),{k:round(v**.5,4) for k,v in s.sig.items() if k not in g.fixed},flush=True)
        s.b=s.solve(s.r,s.b); return s
    def part(s,k,rows=slice(None)): sl=s.g.off[k]; return s.g.X[rows][:,sl]@s.b[sl]
    def pred(s,rows=slice(None)): return s.g.X[rows]@s.b
