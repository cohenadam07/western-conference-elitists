from common import *; from evalu import *
x,parts,_=pickle.load(open('rec3_cards.pkl','rb')); x=x.copy(); parts=parts-parts.groupby([x.season,x.pos]).transform('mean')
ps=list(parts); x['plain']=x.epa_; m=(x.season_type=='REG').values; parts=parts[m]; x=x[m]
print({p:[round(parts[p].groupby([x.who,x.season]).mean()[x.groupby(['who','season']).size()>=60].std(),4)] for p in ps})
for nm in('WR','TE','RB'):
  for lab,use in(('everything',ps),('without qb',[p for p in ps if p!='qb'])):
    x['adj']=x.epa_+parts[use].sum(axis=1); z=x[x.pos==nm]
    t=z.groupby(['who','season']).agg(n=('plain','size'),plain=('plain','mean'),adj=('adj','mean'),team=('posteam','last')).reset_index()
    nxt(t,50,nm+' '+lab); z=z.assign(h=S.half(z.game_id)); halves(z.groupby(['who','season','h']).agg(n=('plain','size'),plain=('plain','sum'),adj=('adj','sum')).reset_index(),70,nm+' '+lab)
