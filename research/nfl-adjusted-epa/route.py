# receiver value per route: every dropback he was on the field for, 0 when the ball went elsewhere
import os; os.environ['OPENBLAS_NUM_THREADS']='1'
import sys; sys.path.insert(0,'/tmp/w/src'); from model import *
from scipy.sparse.linalg import spsolve
d=pd.read_parquet('pass.parquet',columns=['game_id','play_id','season','season_type','week','posteam','defteam','qb','dcall','qb_epa','receiver_player_id','sack','qb_scramble','ydstogo','down','xpass'])
L=pd.read_parquet('passL.parquet'); L=L[(L.side==0)]; L['pos']=L.p.map(POS); L=L[L.pos.isin(['WR','TE','RB','FB'])]
d['r']=np.arange(len(d)); L=L.merge(d[['r','game_id','season','season_type','posteam','defteam','qb','dcall','qb_epa','receiver_player_id']],left_on='row',right_on='r')
hit=(L.p==L.receiver_player_id); L['e']=np.where(hit,L.qb_epa.fillna(0),0.0); L['t']=hit*1.0
# QB of the game: the one with most dropbacks
q=d.groupby(['game_id','posteam','qb']).size().rename('k').reset_index().sort_values('k').drop_duplicates(['game_id','posteam'],keep='last').set_index(['game_id','posteam']).qb
g=L.groupby(['game_id','season','season_type','posteam','defteam','p','pos']).agg(n=('w','sum'),e=('e','sum'),t=('t','sum'),dc=('dcall','first')).reset_index()
g['qb']=[q.get((a,b)) for a,b in zip(g.game_id,g.posteam)]; g['pos']=g.pos.replace('FB','RB'); g=g[g.n>0]; g['y']=g.e/g.n
g.to_parquet('route_games.parquet'); print(g.groupby('pos')[['n','e','t']].sum().assign(epr=lambda x:x.e/x.n,tpr=lambda x:x.t/x.n))
