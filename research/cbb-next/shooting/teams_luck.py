"""B, step 3. Each team's hot and cold shooting to a morning, in points per 100 possessions: threes and free throws made beyond what its shooters
(and its opponents' shooters) really make (A's percentages). Then: how much of it lasts, and does taking it out improve the forecast?"""
import pickle,sys; from real import *; sys.path.insert(0,'/tmp/w/lib'); import cbb
B='/tmp/w/shooting/b/'; CUT=dict(dec='12-23',jan='01-20',feb='02-20')
def shooters(s,cut,D,C3,CF):
    d=D[(D.season==s)&(D.cut==cut)]; return pd.DataFrame(dict(p3=mean(C3[0],d,'3',X3)[0],pf=mean(CF[0],d,'f',XF)[0]),index=d.player_id.astype(str)),d.lg3.iloc[0],d.lgf.iloc[0]
def table(s,cut,D,C3,CF,upto=None):
    R,l3,lf=shooters(s,cut,D,C3,CF); p=cbb.table('player_games',[s],['gid','team_id','opponent_id','player_id','date','non_d1','fg3m','fg3a','ftm','fta']); p=p[p.non_d1==0]
    y=int(s[:4]); d=upto or f"{y if cut=='dec' else y+1}-{CUT[cut]}"; p=p[p.date<=pd.Timestamp(d)]
    b=pickle.load(open(B+s+'.pkl','rb')); poss=b['gm'].set_index('gid').poss; p=p[p.gid.astype(str).isin(poss.index)].copy(); p['q3']=p.player_id.astype(str).map(R.p3).astype(float); p['qf']=p.player_id.astype(str).map(R.pf).astype(float)
    p['h3']=3*(p.fg3m-p.fg3a*p.q3); p['hf']=p.ftm-p.fta*p.qf; p['b3']=3*p.fg3a*(p.q3-l3); p['bf']=p.fta*(p.qf-lf); p['g3']=3*(p.fg3m-p.fg3a*l3); p['gf']=p.ftm-p.fta*lf
    C=['h3','hf','b3','bf','g3','gf','fg3m','fg3a','ftm','fta']; g=p.groupby(['gid','team_id'])[C].sum().reset_index(); o=g.rename(columns={'team_id':'opp',**{c:'o_'+c for c in C}}); g=g.merge(p[['gid','team_id','opponent_id']].drop_duplicates(),on=['gid','team_id']).merge(o,left_on=['gid','opponent_id'],right_on=['gid','opp'])
    g['poss']=g.gid.astype(str).map(poss); g['n']=1; t=g.groupby('team_id')[C+['o_'+c for c in C]+['poss','n']].sum(); 
    for c in ['h3','hf','b3','bf','g3','gf']:
        for q in (c,'o_'+c): t['r_'+q]=100*t[q]/t.poss
    t.index=t.index.astype(str); return t
if __name__=='__main__':
    D=feats(pd.read_parquet(W+'base.parquet')); C3,CF=(pickle.load(open(W+f'coefs_{t}.pkl','rb')) for t in '3f'); out=[]
    for s in C3:
        for c in CUT: out.append(table(s,c,D,C3[s],CF[s]).assign(season=s,cut=c).reset_index(names='team'))
    T=pd.concat(out); T.to_parquet(W+'teamluck.parquet'); print(T.groupby('cut')[['r_h3','r_hf','r_b3','r_bf','r_o_h3','r_o_hf','r_o_b3','r_g3','r_o_g3']].std().round(2)); print(T.groupby('cut').n.median())
