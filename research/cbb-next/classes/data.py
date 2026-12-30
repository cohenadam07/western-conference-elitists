"""One row a D1 player-season from the site's own tables. rate = player rating without its recruiting part (so a recruit gets no credit for his ranking);
value = the site's Savant value (rate x possessions / 100, as savant-cbb.js seasonValue does it). Writes /tmp/w/classes/M.pkl"""
import sys,os; sys.path.insert(0,'/tmp/w/lib')
import cbb,numpy as np,pandas as pd
OUT='/tmp/w/classes/'; os.makedirs(OUT,exist_ok=True)
CI={'Fr':1,'So':2,'Jr':3,'Sr':4,'Gr':5}; TOP5=['23','7','8','2','4']
def main():
    R=[]
    for s in cbb.SEASONS:
        d=cbb.J('s/'+s); p=pd.DataFrame(d['players'],columns=d['cols']); n=len(p); v=d['values']; S=d['samples']; rp=d['rparts']
        num=lambda x:pd.to_numeric(pd.Series(x if x is not None else [None]*n),errors='coerce').values
        p['prtg']=num(v['prtg']['r']); p['rec']=np.nan_to_num(num(rp['recruiting']))
        for k in rp: p['rp_'+k]=num(rp[k])
        p['rate']=(p.prtg-p.rec).round(2); poss=num(S.get('poss_g') or S['poss']); p['poss']=num(S['poss'])
        sh=lambda a,b:np.where((a>0)&np.isfinite(b),a/(a+b),np.nan)
        live=sh(num(S.get('on_poss')),num(S.get('off_poss'))); al=sh(num(S.get('on_poss_g')),num(S.get('off_poss_g')))
        full=np.where(np.isfinite(live)&np.isfinite(al),poss*live/al,poss); p['full']=np.round(full); p['value']=np.round(p.rate*p.full/10)/10
        p['share']=num(v['min_share']['r'])/100
        p['season']=s; p['y']=int(s[:4]); R.append(p)
    M=pd.concat(R,ignore_index=True); M['ci']=M.cls.map(CI)
    T=pd.concat([cbb.teams(s)[['id','name','conf','net','season','gp']] for s in cbb.SEASONS]).rename(columns={'id':'team','name':'tname','conf':'tconf','gp':'tgp'}); M=M.merge(T,on=['season','team'],how='left')
    M['conf']=M.tconf.astype(str); M['cnet']=M.groupby(['season','conf']).net.transform('mean')
    # box starts and minutes against D1 only
    g=pd.concat([cbb.table('player_games',[s],['season','player_id','team_id','gid','min','starter','non_d1']) for s in cbb.SEASONS]); g=g[(g.non_d1==0)&(g['min']>0)]
    tg=g.groupby(['season','team_id']).gid.nunique().rename('tg'); a=g.groupby(['season','player_id']).agg(g=('gid','nunique'),st=('starter','sum'),mins=('min','sum')).reset_index()
    M=M.merge(a.rename(columns={'player_id':'id'}),on=['season','id'],how='left').merge(tg.reset_index().rename(columns={'team_id':'team'}),on=['season','team'],how='left')
    M['mins']=M.mins.fillna(0); M['sh']=M.mins/(40*M.tg); M['start']=M.st/M.tg
    M['rr']=M.recruit_rank; m=cbb.table('coaching_roster_moves')[['season','team','player','source','from_team','from_season','next','next_team']].rename(columns={'player':'id'}); m['from_team']=m.from_team.astype('string'); M=M.merge(m.drop_duplicates(['season','team','id']),on=['season','team','id'],how='left')
    M=M.sort_values(['id','y','mins']); M['first_y']=M.groupby('id').y.transform('min')
    # ages ending in exactly .30 are stand-ins (B584)
    M['age']=M.age.where(~((M.age*100).round().mod(100)==30))
    M=M.reset_index(drop=True); M.to_pickle(OUT+'M.pkl'); return M
if __name__=='__main__':
    M=main(); print(len(M),M[['id','y']].duplicated().sum()); print(M[M.season=='2026-27'].nlargest(8,'value')[['name','tname','prtg','rate','value','sh','start']])
    c=M[M.mins>0]; k=c.assign(x=c.prtg*c.sh,z=c.sh).groupby(['season','team']).agg(x=('x','sum'),z=('z','sum'),net=('net','first')).dropna(); print('sum of rating x share vs team net: r',k.x.corr(k.net),'slope',np.polyfit(k.x,k.net,1),'share',k.z.mean())
