# once, before the others: every season loaded, and one full fit of each model kept on disk
from common import *
info=P.players(); d,fi=B.load(2013,2026,info); tal=B.talent(2013,2026,info,B.receiver_ratings(d,fi,2026))
for k in('pass','run'):
    b=design.blocks(d[k],fi[k],k,tal); x=d[k]; h,m=base(k,x,b); yl=m.y.copy()
    x=x[['game_id','play_id','season','week','season_type','posteam','defteam','who','qb','epa_','qb_hit','sack','was_pressure','yards_gained']]
    pickle.dump((x,h,m,yl),open('h_%s.pkl'%k,'wb'),protocol=4); p,e,l=full(h,m,x,k,x.epa_.values.astype(float),yl)
    pickle.dump((B.cards(x,p),p,e,l),open('base_%s.pkl'%k,'wb'))
