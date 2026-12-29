"""The page files. roster-<season>.json, twins.json, home.json, conferences.json (+ the names quoted in RESULTS.md)."""
from facts import *
import json, os
from twins import base, near, STY, LAB
HERE=os.path.dirname(os.path.abspath(__file__))+'/'
def dump(n,o):
    s=json.dumps(o,separators=(',',':'),default=lambda x:None if x!=x else float(x)).replace('NaN','null'); open(HERE+n,'w').write(s); print(n,round(len(s)/1000),'KB')
R=lambda v,k=1:None if v is None or v!=v else round(float(v),k)
if __name__=='__main__':
    F=pd.read_parquet('/tmp/teams/facts.parquet'); os.makedirs(HERE+'roster',exist_ok=True); C=['ht','ht_big','ht_small','exp','ret','back','new_tr','fr','bench','star1','star2']
    for s in cbb.SEASONS:
        M=men(s); M['p']=M.prtg*M.share*5; f=F[F.season==s].set_index('team'); o={}
        for t,m in M[M.team_id.isin(f.index)].groupby('team_id'):
            r=f.loc[t]; star=r.sum_pts>=5; m=m.dropna(subset=['p']); m=m[m.share*5>=.1].sort_values('p',ascending=False)
            o[t]=[R(r[c],2 if c=='exp' else 1) if c not in('star1','star2') or star else None for c in C]+[[[i,R(p,1)] for i,p in zip(m.player_id,m.p)]]
        json.dump(None,open(os.devnull,'w')); dump(f'roster/{s}.json',dict(season=s,cols=C+['parts'],note='parts: each man\'s player rating x his share of the minutes, points per 100; they add up to about the team rating. star1/star2 only where the team is 5 or more above average. null = not tracked.',teams=o))
    T=base(); old=np.array(T.index[(T.season<='2025-26')]); tw={}
    for q in T.index[T.season=='2026-27']:
        pool=old[(T.id[old].values!=T.at[q,'id'])]; L=[]
        for i,d in near(T,q,pool,3):
            zd=(T.loc[q,['z_'+k for k in STY]]-T.loc[i,['z_'+k for k in STY]]).abs().astype(float); both=[k for k in STY if abs(T.at[q,'z_'+k])>=.8 and T.at[q,'z_'+k]*T.at[i,'z_'+k]>0 and zd['z_'+k]<.8]; both.sort(key=lambda k:-min(abs(T.at[q,'z_'+k]),abs(T.at[i,'z_'+k])))
            df=zd.idxmax()[2:]; L.append([T.at[i,'season'],T.at[i,'id'],T.at[i,'name'],T.at[i,'ncaa_result'] if isinstance(T.at[i,'ncaa_result'],str) else None,round(float(d),1),[[k,'+' if T.at[q,'z_'+k]>0 else '-'] for k in both[:3]],[df,'+' if T.at[q,'z_'+df]>T.at[i,'z_'+df] else '-']])
        tw[T.at[q,'id']]=L
    dump('twins.json',dict(season='2026-27',labels=LAB,cols=['season','team','name','ncaa','distance','alike','biggest_difference'],teams=tw))
    H=pd.read_parquet('/tmp/teams/home_final.parquet'); y=pd.read_parquet('/tmp/teams/home_years.parquet'); b=pd.read_parquet('/tmp/teams/home_box.parquet')
    dump('home.json',dict(cols=['points','plus_minus','games','sure'],teams={i:[R(r.pts),R(1.96*r.se),int(r.n),'above' if r.pct_above>=97.5 else 'below' if r.pct_above<=2.5 else 'about average'] for i,r in H.iterrows()},by_season={s:[R(r.H,2),R(1.96*r.se,2),R(100*r.conf_home_win)] for s,r in y.iterrows() if s!='2026-27'},made_of={s:[R(r[k],2) for k in ('fta','p3','p2','tov','pf')] for s,r in b.iterrows()}))
    c=pd.read_parquet('/tmp/teams/confs.parquet'); g=pd.read_parquet('/tmp/teams/conf_gap.parquet')
    dump('conferences.json',dict(cols=['season','conf','name','teams','avg','mid','top','bottom','top25','top50','pow_w','pow_l'],rows=[[r.season,r.conf,r['name'],int(r.teams),R(r.avg),R(r.mid),R(r.top),R(r.bottom),int(r.top25),int(r.top50),int(r.pow_w),int(r.pow_l)] for _,r in c.iterrows()],gap={s:[R(r.power),R(r.rest),R(r.gap),int(r.rest25),int(r.rest50)] for s,r in g.iterrows()}))
    # names
    N=F[F.season=='2026-27'].copy(); N['nm']=N.name; P=N[N.sum_pts>=5]
    for k in ('ht','ht_big','exp','ret','new_tr','fr','bench'): 
        z=N[N.net>=10]; print(k,'most',z.nlargest(5,k)[['name',k]].round(1).values.tolist(),'least',z.nsmallest(3,k)[['name',k]].round(1).values.tolist())
    z=P[P.net>=10]; print('star most',z.nlargest(8,'star1')[['name','n1','top1_pts','net','star1']].round(1).values.tolist()); print('star least',z.nsmallest(5,'star1')[['name','n1','top1_pts','net','star1']].round(1).values.tolist())
    a=F[(F.net>=15)&(F.season<'2026-27')]; print('all time one-man',a.nlargest(12,'star1')[['season','name','n1','top1_pts','net','star1']].round(1).values.tolist()); print('all time best part',F.nlargest(8,'top1_pts')[['season','name','n1','top1_pts','net']].round(1).values.tolist())
    pr=cbb.table('coaching_programs'); pr['team']=pr.team.astype(str); ch=F.merge(pr[pr.ncaa_result=='CH'][['season','team']],on=['season','team']); fd=F.merge(pr[pr.ncaa_seed.notna()&(pr.ncaa_seed<=4)][['season','team']].drop_duplicates(),on=['season','team']); K=['ht','ht_big','exp','ret','new_tr','fr','bench','star1']
    print(ch[['season','name','n1']+K].round(1).to_string()); print('champions',ch[K].mean().round(1).to_dict()); print('top-4 seeds',fd[K].mean().round(1).to_dict()); print('spread of facts',F[F.season=='2025-26'][K].std().round(1).to_dict())
    nm=dict(zip(T.id,T.name)); print({nm[k]:[(x[0],x[2],x[3],x[5],x[6]) for x in v] for k,v in tw.items() if nm[k] in ('Illinois','Duke','Houston','Michigan','Florida','Arizona','Gonzaga','UConn','Kansas',"St. John's")})
    q=F[(F.season.isin(['2009-10','2023-24','2026-27']))]; print(q.groupby('season')[['ret','new_tr','fr']].mean().round(1))
