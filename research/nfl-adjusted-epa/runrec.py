import sys; sys.path.insert(0,'/tmp/w/src'); from model import *; from talent import cols; import pickle
which=sys.argv[1]; d=load(2013,2026)
if which=='run':
    d=d[(d.isrun==1)&d.rusher_player_id.notna()&d.qbf.notna()].reset_index(drop=True); d['who']=d.rusher_player_id; d['y']=d.epa
    d=d[d.who.map(POS).isin(['RB','HB','FB'])].reset_index(drop=True)
else:
    d=d[(d.isdb==1)&(d.play_type=='pass')&(d.sack==0)&d.receiver_player_id.notna()&d.qb.notna()&d.epa.notna()].reset_index(drop=True); d['who']=d.receiver_player_id; d['y']=d.epa; d['qbf']=d.qb
n=len(d); L=lineups(d); L=L[~((L.side==0)&((L.p==d.who.values[L.row])|(L.p==d.qbf.values[L.row])))]; T=pd.read_parquet('talent2.parquet'); S=d.season.astype(str).values
B={};K={}
for k,v in context(d,which=='run').items():
    ms=[onehot(x) for x in v.values()]; B['c:'+k]=sp.hstack([m[0] for m in ms]).tocsr(); K['c:'+k]=sum([[f'{a}={c}' for c in m[1]] for a,m in zip(v,ms)],[])
P=d.who.map(POS).fillna('x').replace({'HB':'RB','FB':'RB'}); P=P.where(P.isin(['WR','TE','RB']),'x')
if which=='rec': B['c:season']=onehot(d.season.astype(str)+P)[0]; K['c:season']=onehot(d.season.astype(str)+P)[1]
b,k=cols(d,L,T,'qbf'); B.update(b);K.update(k)
def add(k,m): B[k],K[k]=m
add('ME',onehot(d.who)); add('MEs',onehot(d.who+'|'+S)); add('QBc',onehot(d.qbf)); add('QBs',onehot(d.qbf+'|'+S))
o=L[L.side==0]; e=L[L.side==1]
for g in('SK','OL'): x=o[o.g==g]; add(g+'c',lin(x,n,x.p)); add(g+'s',lin(x,n,x.p+'|'+S[x.row]))
add('CALL',onehot(d.ocall)); add('OFFs',onehot(d.posteam+S)); add('DEFs',onehot(d.defteam+S)); add('DCALL',onehot(d.dcall)); add('Dc',lin(e,n,e.p)); add('GAME',onehot(d.game_id+d.posteam))
G=Gram(d.y-d.y.mean(),B,d.season,fixed=[k for k in B if k[:2]=='t:' or k in('c:season','c:home field')]); pickle.dump((G,K,d.y.mean()),open(f'G_{which}.pkl','wb'),protocol=4)
keep=['game_id','play_id','season','season_type','week','posteam','defteam','who','qbf','qb','y','air_yards','complete_pass','yards_gained','down']; d[keep].to_parquet(f'{which}.parquet'); print(which,n,{k:v.shape[1] for k,v in B.items()})
