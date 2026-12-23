from common import *; from evalu import *
x,parts,_=pickle.load(open('rec3_cards.pkl','rb')); parts=parts-parts.groupby([x.season,x.pos]).transform('mean'); m=((x.season_type=='REG')&(x.season>=2018)).values; x=x[m].copy();parts=parts[m]
pl=pd.read_parquet('plays.parquet'); pl=pl[pl.isdb&(pl.season_type=='REG')]; R=[]
for y in range(2018,2027):
    f=pd.read_parquet(f'onf_{y}.parquet'); f=f[f.g=='SK'].merge(pl[pl.season==y][['game_id','play_id','posteam','sack']],on=['game_id','play_id']); R.append(f.groupby(['p','season','game_id','posteam']).w.sum().reset_index())
R=pd.concat(R).rename(columns={'p':'who','w':'rt'}); 
for lab,use in(('all',list(parts)),('no qb',[p for p in parts if p!='qb'])):
    x['plain']=x.epa_; x['adj']=x.epa_+parts[use].sum(axis=1); g=x.groupby(['who','season','game_id'])[['plain','adj']].sum(); z=R.merge(g,left_on=['who','season','game_id'],right_index=True,how='left').fillna(0); z['pos']=z.who.map(x.groupby('who').pos.first()); z['h']=S.half(z.game_id)
    for nm,mn in(('WR',200),('TE',200),('RB',120)):
        q=z[z.pos==nm]; t=q.groupby(['who','season']).agg(n=('rt','sum'),plain=('plain','sum'),adj=('adj','sum'),team=('posteam','last')).reset_index(); t['plain']/=t.n;t['adj']/=t.n; nxt(t,mn,nm+' per route '+lab); halves(q.groupby(['who','season','h']).agg(n=('rt','sum'),plain=('plain','sum'),adj=('adj','sum')).reset_index(),mn*1.3,nm+' '+lab)
        k=t[t.n>=mn]; print('   sd %.4f change sd %.4f max %.4f rank r %.3f'%(k.plain.std(),(k.adj-k.plain).std(),(k.adj-k.plain).abs().max(),k.plain.corr(k.adj,method='spearman')))
        if lab=='all': k=k[k.season==2025].assign(name=lambda d:d.who.map(P.players().set_index('gsis_id').display_name)).sort_values('adj',ascending=False).head(7); print('  ',', '.join('%s %.3f>%.3f'%v for v in zip(k.name,k.plain,k.adj)))
