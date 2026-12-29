"""Idea 3: what wins in March beyond how good a team already was. Every number from games before the NCAA tournament."""
import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from resume import *
CL={'Fr':1,'So':2,'Jr':3,'Sr':4,'Gr':5}
def possessions(s,g):
    """a game's possessions: the site's count from 2013-14; before that from both box scores (shots + .44 free throws + turnovers), scaled to the same average"""
    if s>='2013-14': c=cbb.table('coaching_games',[s],['gid','poss']); return g.gid.map(c.assign(gid=c.gid.astype(str)).groupby('gid').poss.mean()).fillna(68.)
    p=cbb.table('player_games',[s],['gid','fga','fta','tov']); t=p.assign(gid=p.gid.astype(str)).groupby('gid')[['fga','fta','tov']].sum(); v=g.gid.map((t.fga+.44*t.fta+t.tov)/2); return (v*68/v.mean()).fillna(68.)
def od(g,ids):
    """points per 100 possessions scored and allowed against average, opponents and site held still (ridge)"""
    n=len(ids); ix={t:i for i,t in enumerate(ids)}; h,a=g.home.map(ix).values,g.away.map(ix).values; s=np.where(g.neutral==1,0,.5); m=len(g)
    A=np.zeros((2*n+2,2*n+2)); b=np.zeros(2*n+2)
    for off,de,y,ss in ((h,a,100*g.home_pts.values/g.pos_.values,s),(a,h,100*g.away_pts.values/g.pos_.values,-s)):
        X=np.zeros((m,2*n+2),np.float32); X[range(m),off]=1; X[range(m),n+de]=1; X[:,2*n]=1; X[:,2*n+1]=ss; A+=X.T@X; b+=X.T@y
    A[range(2*n),range(2*n)]+=2; x=np.linalg.solve(A,b); return pd.Series(x[:n],index=ids),pd.Series(-x[n:2*n],index=ids)
def feats(s):
    g=PRE(s).copy(); ids=sorted(set(g.home)|set(g.away)); f=allseasons(); f=f[f.season==s].set_index('team'); g['pos_']=possessions(s,g); o,d=od(g,ids); f['o'],f['d']=o,d
    f['tilt_offense']=(o-o.mean())/o.std()-(d-d.mean())/d.std(); ro,rd=o.rank(ascending=False),d.rank(ascending=False); f['rkO'],f['rkD']=ro,rd; f['both20']=((ro<=20)&(rd<=20))*1.
    p=cbb.table('player_games',[s]); p=p[(p.non_d1==0)&(p.postseason==0)&(p['min']>0)].copy(); p['team_id']=p.team_id.astype(str); p['player_id']=p.player_id.astype(str)
    p['gs']=p.pts+.4*p.fgm-.7*p.fga-.4*(p.fta-p.ftm)+.5*p.reb+p.stl+.7*p.ast+.7*p.blk-.4*p.pf-p.tov
    b=cbb.players(s); b['id']=b['id'].astype(str); b=b.drop_duplicates('id').set_index('id')
    q=p.groupby(['team_id','player_id']).agg(mn=('min','sum'),gs=('gs','sum'),gp=('gid','size'),pa=('pts','sum'),as_=('ast','sum')).reset_index(); q['cls']=q.player_id.map(b.cls).map(CL); q['ht']=pd.to_numeric(q.player_id.map(b.ht),errors='coerce'); q['pos']=q.player_id.map(b.pos).astype(str)
    q['sh']=q.mn/q.groupby('team_id').mn.transform('sum'); wm=lambda c: (q[c]*q.sh).groupby(q.team_id).sum()/(q.sh*q[c].notna()).groupby(q.team_id).sum()
    cov=lambda c:(q.sh*q[c].notna()).groupby(q.team_id).sum()
    f['experience']=wm('cls').where(cov('cls')>.6); f['height']=wm('ht').where(cov('ht')>.6)
    G=q.pos.str.contains('G'); f['guard_play']=q[G].groupby('team_id').gs.sum()/q.groupby('team_id').gs.sum()
    f['star']=(q.gs/q.gp)[q.gp>=8].groupby(q.team_id).max()
    t=p.groupby('team_id')[['fgm','fga','fg3a','ftm','fta','tov','min','reb']].sum(); f['free_throw_pct']=t.ftm/t.fta; f['free_throw_trips']=t.fta/t.fga; f['three_reliance']=t.fg3a/t.fga; f['turnovers']=-t.tov/(t.fga+.44*t.fta+t.tov)
    q['r']=q.groupby('team_id').mn.rank(ascending=False,method='first'); f['bench']=q[q.r>5].groupby('team_id').mn.sum()/t['min']; f['pace']=(t.fga+.44*t.fta+t.tov)/(t['min']/200)
    # form: last ten games against what the season's rating expected; steadiness; close games
    x=long(g).sort_values(['team','date']); he=f.he.iloc[0]; x['e']=np.clip(x.m,-CAP,CAP)-(x.team.map(f.R)-x.opp.map(f.R)+he*x.site); k=x.groupby('team').cumcount(ascending=False); f['momentum']=x[k<10].groupby('team').e.mean()-x[k>=10].groupby('team').e.mean(); f['steady']=-x.groupby('team').e.std()
    c=x[x.m.abs()<=5]; f['close_games']=((c.m>0).groupby(c.team).sum()+3)/(c.groupby('team').size()+6); f['close_games']=f.close_games.fillna(.5)
    ct=conf_tourneys(s); f['won_league_tournament']=[float(any(v['champ']==t for v in ct.values())) for t in f.index]
    f['tough_league']=f.R.groupby(f.conf).transform('mean')
    # the coach's own past: NCAA tournament wins in earlier seasons
    P=cbb.table('coaching_programs'); lv={'FF':0,'NOGAME':0,'R64':0,'R32':1,'S16':2,'E8':3,'F4':4,'NC':5,'CH':6}; P['tw']=P.ncaa_result.map(lv); past=P[P.season<s].groupby('coach').tw.sum(); now=prog(); now=now[now.season==s].set_index('team'); f['coach_past']=np.log1p(now.coach.reindex(f.index).map(past).fillna(0)); f['preseason_top25']=now.ap_pre.reindex(f.index).notna()*1. if now.ap_pre.notna().sum()>20 else np.nan
    f['cov_cls']=cov('cls'); return f.reset_index(names='team')
CLAIMS=dict(experience='Older teams win',guard_play='Guards win in March',height='Tall teams win',tilt_offense='Offense beats defense (minus: defense wins championships)',both20='Top 20 in both offense and defense',free_throw_pct='Good free-throw shooters win',free_throw_trips='Teams that get to the line win',three_reliance='Living by the three',bench='Deep benches win',coach_past='Coaches who have won there before',momentum='The hot team wins',won_league_tournament='Winning your league tournament',star='You need a star',turnovers='Taking care of the ball',pace='Fast teams',steady='Steady teams',close_games='Teams that win close games',tough_league='Tested by a tough league',preseason_top25='Ranked before the season')
if __name__=='__main__':
    F=pd.concat([feats(s) for s in YRS],ignore_index=True); F.to_pickle('/tmp/w/march/feats.pkl'); q=F[F.inn==1]; print(q.groupby('season')[['cov_cls','experience','height','guard_play','star','bench','both20','coach_past','preseason_top25']].mean().round(2).to_string())
