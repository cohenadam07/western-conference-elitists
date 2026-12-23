# the quarterback judged only on throws to everyone else
from common import *; from evalu import *
x,parts,_=pickle.load(open('rec3_cards.pkl','rb')); cen=parts-parts.groupby([x.season,x.pos]).transform('mean')
x=x.reset_index(drop=True); 
# what is left after defense, situation, design, weather; receivers' own worth found by alternating with the quarterback's
r=(x.epa_+cen.drop(columns='qb').sum(axis=1)); r=r-r.groupby([x.season,x.pos]).transform('mean'); r=r.values
S2=1.718
def two(key,seas,v,a,b,ex=None):
    # career plus season effect of key, from v; ex: leave out rows sharing key and ex
    g=pd.DataFrame({'k':key,'s':seas,'v':v}); T=g.groupby(['k','s']).v.agg(['sum','size']).reset_index()
    if ex is None: J=T[['k','s']].copy(); J['e']=0
    else: J=pd.DataFrame({'k':key,'s':seas,'e':ex}).drop_duplicates(); 
    X=J.merge(T.rename(columns={'s':'t'}),on='k')
    if ex is not None:
        U=pd.DataFrame({'k':key,'t':seas,'e':ex,'v':v}).groupby(['k','t','e']).v.agg(['sum','size']).reset_index().rename(columns={'sum':'us','size':'un'}); X=X.merge(U,on=['k','t','e'],how='left').fillna({'us':0,'un':0}); X['sum']-=X.us; X['size']-=X.un; X=X[X['size']>0]
    X['m']=X['sum']/X['size']; X['iv']=1/(b*b+S2/X['size']); o=X[X.t!=X.s]; c=o.assign(q=o.iv*o.m).groupby(['k','s','e'])[['iv','q']].sum(); 
    c=J.set_index(['k','s','e']).join(c).fillna(0); pm=c.q/(c.iv+1/a**2); pv=1/(c.iv+1/a**2)+b*b
    own=X[X.t==X.s].set_index(['k','s','e'])[['m','size']]; c=c.join(own); p=c['size'].fillna(0)/S2; return ((pm/pv+p*c.m.fillna(0))/(1/pv+p)).rename('est')
q=np.zeros(len(x)); me=np.zeros(len(x)); idx=lambda e,k,ex: e.reindex(pd.MultiIndex.from_arrays([k,x.season.values,ex])).fillna(0).values
z0=np.zeros(len(x),int)
for it in range(8):
    me=idx(two(x.who.values,x.season.values,r-q,.0593,.0202),x.who.values,z0); q=idx(two(x.qb.values,x.season.values,r-me,.0484,.0233),x.qb.values,z0)
loo=idx(two(x.qb.values,x.season.values,r-me,.0484,.0233,ex=x.who.values),x.qb.values,x.who.values)
print('joint qb vs mine %.3f, leave-him-out %.3f'%(np.corrcoef(-parts.qb,q)[0,1],np.corrcoef(-parts.qb,loo)[0,1]))
x['loo']=-(loo-pd.Series(loo).groupby([x.season,x.pos]).transform('mean')); x.assign(**cen.add_prefix('p_')).to_pickle('rec5.pkl')
m=((x.season_type=='REG')&(x.season>=2018)).values
pl=pd.read_parquet('plays.parquet'); pl=pl[pl.isdb&(pl.season_type=='REG')]; R=[]
for y in range(2018,2027):
    f=pd.read_parquet(f'onf_{y}.parquet'); f=f[f.g=='SK'].merge(pl[pl.season==y][['game_id','play_id','posteam']],on=['game_id','play_id']); R.append(f.groupby(['p','season','game_id','posteam']).w.sum().reset_index())
R=pd.concat(R).rename(columns={'p':'who','w':'rt'}); R.to_parquet('routes.parquet')
x['plain']=x.epa_; o=['def','sit','play','wx']
for lab,v in(('joint',cen.qb),('leave out',x.loo)):
    x['adj']=x.epa_+cen[o].sum(axis=1)+v; X=x[m]; z=R.merge(X.groupby(['who','season','game_id'])[['plain','adj']].sum(),left_on=['who','season','game_id'],right_index=True,how='left').fillna(0); z['pos']=z.who.map(x.groupby('who').pos.first()); z['h']=S.half(z.game_id)
    for nm,mn in(('WR',200),('TE',200),('RB',120)):
        q_=z[z.pos==nm]; t=q_.groupby(['who','season']).agg(n=('rt','sum'),plain=('plain','sum'),adj=('adj','sum'),team=('posteam','last')).reset_index(); t['plain']/=t.n;t['adj']/=t.n; nxt(t,mn,nm+' route '+lab); halves(q_.groupby(['who','season','h']).agg(n=('rt','sum'),plain=('plain','sum'),adj=('adj','sum')).reset_index(),mn*1.3,nm+' '+lab)
# changes of quarterback in one season: same man, throws from two passers
X=x[x.season>=2018]; k=[X.who,X.season]
for c in('joint','loo'):
    a=pd.DataFrame({'v':-(cen.qb if c=='joint' else x.loo)[X.index],'y':(x.epa_+cen[o].sum(axis=1))[X.index]}); a=a-a.groupby(k).transform('mean'); b=(a.v*a.y).sum()/(a.v**2).sum(); e=a.y-b*a.v; print(c,'same man same season slope %.2f±%.2f'%(b,np.sqrt((((a.v*e).groupby(X.game_id).sum())**2).sum())/(a.v**2).sum()))
