"""One row a D1 player-season, twice: 'full' (whole season) and 'dec' (games through Dec 23 only, so past seasons look like this one does today).
Everything is computed from box lines (player_games), so both cuts use the same code. Writes /tmp/w/future/feat_{cut}.parquet and outcomes.parquet."""
import sys,glob,os; sys.path.insert(0,'/tmp/w/lib'); import cbb, numpy as np, pandas as pd
OUT='/tmp/w/classes/'; os.makedirs(OUT,exist_ok=True)
CI={'Fr':1,'So':2,'Jr':3,'Sr':4,'Gr':5}
# links the site's matcher missed (no college age on file, or a clash); checked by hand: same name, school and years
HAND={'46245':'Greg Smith','51842':'Jamaal Franklin','37517':'Mychel Thompson','4278502':'Tyler Bey','46953':'David Stockton','4898237':'Bez Mbeng','3149059':'Tariq Owens'}

def srs(g, prior, lam=6.0, hfa=3.2):
    """team strength from margins so far, pulled toward last season's (prior) as if it were `lam` games"""
    t=sorted(set(g.team_id)|set(g.opponent_id)); ix={k:i for i,k in enumerate(t)}; n=len(t)
    A=np.eye(n)*lam; p=np.array([prior.get(k,-3.0) for k in t]); b=lam*p
    i=g.team_id.map(ix).values; j=g.opponent_id.map(ix).values
    m=(g.team_pts-g.opp_pts).clip(-30,30).values-np.where(g.neutral==1,0,np.where(g.home==1,hfa,-hfa))
    np.add.at(A,(i,i),1); np.add.at(A,(i,j),-1); np.add.at(b,i,m)
    return dict(zip(t,np.linalg.solve(A,b)))

def build(cut):
    rows=[]; prev={}
    for s in cbb.SEASONS:
        y=int(s[:4]); pg=cbb.table('player_games',[s]); pg=pg[pg.non_d1==0]
        if cut=='dec': pg=pg[pg.date<=pd.Timestamp(y,12,23)]
        if cut=='rest': pg=pg[pg.date>pd.Timestamp(y,12,23)]
        if not len(pg): continue
        pg=pg[pg['min']>0]
        tg=pg.groupby(['gid','team_id']).agg(opponent_id=('opponent_id','first'),home=('home','first'),neutral=('neutral','first'),team_pts=('team_pts','first'),opp_pts=('opp_pts','first'),
            tm=('min','sum'),fga=('fga','sum'),fta=('fta','sum'),tov=('tov','sum'),fgm=('fgm','sum'),reb=('reb','sum'),fg3a=('fg3a','sum')).reset_index()
        tg['poss']=tg.fga+.44*tg.fta+tg.tov-.29*(tg.fga-tg.fgm); tg['plays']=tg.fga+.44*tg.fta+tg.tov
        if not (y-1 in (2010,2012)) or not prev: pass
        S=srs(tg,prev); prev={k:.75*v for k,v in S.items()} if s!='2010-11' else {k:.5*v for k,v in S.items()}
        tg['str']=tg.team_id.map(S); tg['opp']=tg.opponent_id.map(S)
        d=pg.merge(tg[['gid','team_id','tm','poss','plays','reb','fgm','str','opp']].rename(columns={'reb':'treb','fgm':'tfgm'}),on=['gid','team_id'])
        o=tg[['gid','team_id','reb','fga','fg3a','poss']].rename(columns={'team_id':'opponent_id','reb':'oreb_t','fga':'ofga','fg3a':'ofg3a','poss':'oposs'}); d=d.merge(o,on=['gid','opponent_id'],how='left')
        f=d['min']/(d.tm/5)                                    # share of the game he was on the floor
        d['p_on']=f*d.poss; d['pl_on']=f*d.plays; d['tr_on']=f*(d.treb+d.oreb_t.fillna(d.treb)); d['o2_on']=f*(d.ofga-d.ofg3a).fillna(d.fga.mean()*3); d['op_on']=f*d.oposs.fillna(d.poss); d['tf_on']=f*d.tfgm-d.fgm
        d['gsh']=f; d['oppw']=d.opp*d['min']; d['use']=d.fga+.44*d.fta+d.tov
        a=d.groupby('player_id').agg(player=('player','last'),team_id=('team_id','last'),gp=('gid','size'),st=('starter','sum'),mins=('min','sum'),gsh=('gsh','sum'),str_=('str','last'),
           **{k:(k,'sum') for k in ['pts','fgm','fga','fg3m','fg3a','ftm','fta','reb','ast','tov','stl','blk','pf','p_on','pl_on','tr_on','o2_on','op_on','tf_on','oppw','use']}).reset_index()
        tgp=tg.groupby('team_id').size(); a['tgp']=a.team_id.map(tgp)
        def sh(x,n,k,m=None):
            m=x.sum()/n.sum() if m is None else m
            return (x+k*m)/(n+k)
        a['opp']=a.oppw/a.mins; a['share']=a.gsh/a.tgp; a['mpg']=a.mins/a.gp; a['start']=a.st/a.tgp
        a['usg']=sh(a.use,a.pl_on,60); a['tov']=sh(a.tov,a.use,40); a['ast_']=sh(a.ast,a.tf_on.clip(lower=0),40); a['stl_']=sh(a.stl,a.op_on,300)*100; a['blk_']=sh(a.blk,a.o2_on,120)*100
        a['reb_']=sh(a.reb,a.tr_on,80); a['pf_']=sh(a.pf,a.op_on,200)*100
        tsa=a.fga+.44*a.fta; a['ts']=sh(a.pts/2,tsa,60); a['ft']=sh(a.ftm,a.fta,25); a['fg3']=sh(a.fg3m,a.fg3a,100); a['fg2']=sh(a.fgm-a.fg3m,a.fga-a.fg3a,60)
        a['r3']=sh(a.fg3a,a.fga,30); a['ftr']=sh(a.fta,a.fga,30); a['pts_']=sh(a.pts,a.p_on,60)*100; a['ppg']=a.pts/a.gp
        a['season']=s; a['y']=y; rows.append(a)
    a=pd.concat(rows,ignore_index=True)
    p=pd.concat([cbb.players(s)[['id','season','pos','cls','age','ht','wt','qual','conf','stars','recruit_rank','prtg','prtg_o','prtg_d','value','min']] for s in cbb.SEASONS],ignore_index=True).rename(columns={'id':'player_id','min':'smin'})
    a=a.merge(p,on=['player_id','season'],how='inner')
    a['ci']=a.cls.map(CI)
    # class year where none is on file: one more than the season before, else junior
    a=a.sort_values(['player_id','y']); a['ci']=a.ci.fillna(a.groupby('player_id').ci.shift(1)+1).fillna(3).clip(1,5)
    # recruiting rank belongs to the man, not the season; classes before 2010 were not tracked
    a['rr']=a.player_id.map(a.groupby('player_id').recruit_rank.min()); a['st5']=a.player_id.map(a.groupby('player_id').stars.max())
    a['entry']=a.y-a.ci+1; a['rec_known']=((a.entry>=2010)|a.rr.notna()).astype(int)
    a['rec']=np.where(a.rr.notna(),-np.log(a.rr.fillna(1)),-np.log(700.0)); a.loc[a.rec_known==0,'rec']=np.nan
    # last season on file (site's final rating and minutes), for the December cut
    L=p.assign(y=p.season.str[:4].astype(int)+1)[['player_id','y','prtg','smin']].rename(columns={'prtg':'prtg1','smin':'min1'})
    a=a.merge(L,on=['player_id','y'],how='left')
    a.to_parquet(OUT+f'feat_{cut}.parquet'); print(cut,a.shape); return a

def outcomes():
    nb=pd.concat([pd.read_parquet(f,columns=['player_id','min']).assign(y=int(f[-15:-11])) for f in sorted(glob.glob('/tmp/w/nba/*'))])
    ys=nb.groupby(['player_id','y'])['min'].sum().unstack(fill_value=0)
    l=cbb.table('pro_links')[['cbb_player_id','nba_player_id']]; nm=pd.concat([pd.read_parquet(f,columns=['player_id','player']) for f in glob.glob('/tmp/w/nba/*')]).drop_duplicates()
    have=set(l.nba_player_id); extra=[]
    for c,n in HAND.items():
        k=[i for i in nm[nm.player==n].player_id.unique() if i not in have]; 
        if n=='Greg Smith': k=[202962] if 202962 in set(nm.player_id) else k
        if len(k)==1: extra.append((c,k[0]))
        else: print('hand link not settled',n,k)
    l=pd.concat([l,pd.DataFrame(extra,columns=l.columns)]); l=l[l.nba_player_id.isin(ys.index)]
    M=ys.loc[l.nba_player_id]; M.index=l.cbb_player_id.values; cum=M.cumsum(axis=1)
    o=pd.DataFrame({'player_id':cum.index,'nba_id':l.nba_player_id.values,'nba_min':cum.iloc[:,-1].values})
    for k,t in (('t1',0.01),('t1000',1000),('t5000',5000)):
        hit=(cum.values>=t); o[k]=np.where(hit.any(1),np.array(cum.columns)[hit.argmax(1)],np.nan)
    o['min_thru25']=cum[2025].values
    o.to_parquet(OUT+'outcomes.parquet'); print('nba outcomes',len(o),o[['t1','t1000','t5000']].notna().sum().to_dict()); return o
if __name__=='__main__':
    [build(k) for k in sys.argv[1:]]
