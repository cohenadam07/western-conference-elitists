# receivers again: season average, play design and defense read by position; other receivers and the line left out
from common import *
from levels import run
spec.TALENTS['target']=('D','QB')
for k in('SK','SKs','OL','OLs'): spec.SPREAD['target'].pop(k)
spec.SPREAD['target'].update({'DEFp':.015,'c:box':.0322})
PT=[('def',('D','t:D','DEF','DEFp','DCALL','c:coverage','c:box')),('qb',('QB','QBs','t:QB')),('sit',('c:down','c:score','c:tempo','c:personnel')),('play',('c:design',)),('wx',('c:weather',))]
info=P.players(); pos=info.set_index('gsis_id').position.replace({'HB':'RB','FB':'RB'}); D,F=[],[]; at=0
for y in range(2013,2027):
    x=design.select(P.season_plays(y,info),'target'); x['pos']=x.who.map(pos); x=x[x.pos.isin(['WR','TE','RB'])].reset_index(drop=True)
    f=P.on_field(x,y,info); f=f[f.side=='D'].copy(); f['row']+=at; at+=len(x); D.append(x); F.append(f)
x=pd.concat(D,ignore_index=True); f=pd.concat(F,ignore_index=True); tal=B.talent(2013,2026,info)
b=design.blocks(x,f,'target',tal); ps_=x.pos.values.astype(str)
for k in('c:season','c:design'):
    r,key,w=b[k]; b[k]=(r,np.char.add(np.char.add(ps_[r],'~'),key.astype(str)) if k=='c:season' else np.array([a.split('=')[0]+'~'+p+'='+a.split('=')[1] for a,p in zip(key,ps_[r])]),w)
r,key,w=b['DEF']; b['DEFp']=(r,np.char.add(key.astype(str),ps_[r]),w)
for k in('SK','SKs','OL','OLs'): b.pop(k)
H=x.season.values+.5*S.half(x.game_id); h=History(b,B.centre(x.epa_),H,'target'); del b,f
x=x[['game_id','play_id','season','week','season_type','posteam','defteam','who','pos','qb','epa_','air_yards'] if 'air_yards' in x else ['game_id','play_id','season','week','season_type','posteam','defteam','who','pos','qb','epa_']]
B.WORKERS=2; ks=sorted(h.gram); e=h.fit(ks); parts=pd.DataFrame({p:-sum(h.part(e,o) for o in ns) for p,ns in PT})
pickle.dump((x,parts,pd.Series(e[h.at['QB']],index=h.levels['QB'])),open('rec3_cards.pkl','wb'))
test=[q for q in ks if q>=2018]; eff=B.fits(h,[[s for s in ks if int(s)<int(q) or(int(s)==int(q) and s!=q)] for q in test]); I,C=[],[]
for q,e in zip(test,eff):
    i=np.where(H==q)[0]; c={p:sum(h.part(e,o,i) for o in ns) for p,ns in PT}; c['own']=sum(h.part(e,o,i) for o in('ME','MEs','CALL','OFF','c:season')); I.append(i);C.append(pd.DataFrame(c))
i=np.concatenate(I);c=pd.concat(C,ignore_index=True); pickle.dump((i,c),open('rec3_hold.pkl','wb')); X=x.iloc[i]; ps=[p for p,_ in PT]
for nm in('all','WR','TE','RB'):
    m=np.ones(len(X),bool) if nm=='all' else X.pos.values==nm
    run(c[m],X.epa_.values[m],X.who.values[m],X.season.values[m],S.half(X.game_id)[m],X.game_id.values[m],X.posteam.values[m],ps,nm)
