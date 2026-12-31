"""This season's files: wins-needed.json, big-games.json."""
from stakes import *; import json
HERE=os.path.dirname(os.path.abspath(__file__)); PARTS=int(os.environ.get('PARTS',5))
def load_now():
    r=Runs(); q=[pickle.load(open(f'{W}now_{i}.pkl','rb')) for i in range(PARTS)]; r.ids,r.sc,r.t=q[0]['ids'],q[0]['sc'],q[0]['t']; r.N=sum(x['N'] for x in q)
    for k in ('hw','w','cw','inn','auto','first','champ'): r.__dict__[k]=np.concatenate([x[k] for x in q],1)
    return r
if __name__=='__main__':
    T='2026-27'; r=load_now(); inn,au=bits(r.inn)[:,:r.N],bits(r.auto)[:,:r.N]; nm=teams(T).name; through=str(games(T).date.max().date()); g=S['cbb'].table('games',[T]); g=g[g.non_d1==1]; nd1=pd.concat([g.home[g.home_pts>g.away_pts],g.away[g.away_pts>g.home_pts]]).astype(str).value_counts()
    out={}; tot=[]; hist=pd.read_pickle(W+'need.pkl')
    for i,t in enumerate(r.ids):
        n,raw,m=table(r.w[i],inn[i]); show=np.flatnonzero(n>=max(SHOW,.001*r.N)); lo,hi=show[0],show[-1]; f=lambda c: next((int(k) for k in show if m[k]>=c),None); n50,n90=f(.5),f(.9); al=(inn[i]&~au[i].astype(bool)).mean(); x=r.t.loc[t]; exp=r.w[i].mean()
        out[t]=dict(w=int(x.now_w),l=int(x.now_l),nd1=int(nd1.get(t,0)),games=int(x.gp),proj=round(float(exp),1),**{'in':round(100*float(inn[i].mean()),1)},n50=n50,n90=n90,p50=None if n50 is None else round(100*float((r.w[i]>=n50).mean())),p90=None if n90 is None else round(100*float((r.w[i]>=n90).mean())),lo=int(lo),pct=[(round(100*float(v),1) if v<.1 else round(100*float(v))) for v in m[lo:hi+1]])
        tot.append((t,nm.get(t),int(x.now_w),int(x.now_l),round(exp,1),round(inn[i].mean(),3),round(al,3),n50,n90,out[t]['p50']))
    d=pd.DataFrame(tot,columns='id name w l proj in_ al n50 n90 p50'.split()); d.to_pickle(W+'needs_now.pkl')
    doc=dict(season=T,through=through,asof='2026-12-29',runs=r.N,note='wins are regular season wins over D1 teams (add nd1 for games already won against others); pct = chance to make the field if the team ends on lo, lo+1, ... wins; n50 and n90 = first total at 50 and 90 percent (null: no likely total gets there without winning the league tournament); p50, p90 = chance to reach them; totals under 1 run in 1,000 left out; where n50 equals lo, every likely total gets there',teams=out)
    json.dump(doc,open(HERE+'/wins-needed.json','w'),separators=(',',':'))
    L=long(r); L.to_pickle(W+'now_long.pkl'); L['name'],L['on']=L.team.map(nm),L.opp.map(nm); se=lambda n: 1/np.sqrt(np.maximum(n,1))
    k=L.p*r.N; L['ok']=(np.minimum(k,r.N-k)>=1000); r1=lambda v: round(100*float(v),1)
    week=L[(L.date>='2026-12-29')&(L.date<='2027-01-04')]; G=[]
    for gid,x in week.groupby('gid',sort=False):
        x=x.sort_values('site',ascending=False) if x.site.any() else x; h=x.iloc[0]; a=x.iloc[1]; G.append((gid,h.date.date().isoformat(),h.team,a.team,int(h.site==0),h.p,[(r1(z.now),r1(z.win),r1(z.loss)) for z in (h,a)],[(r1(z.now1),r1(z.win1),r1(z.loss1)) for z in (h,a)],float(np.nansum(x.move)),float(np.nansum(x.move1)),float(np.nansum(x.d)),f'{h["name"]} v {a["name"]}'))
    G=pd.DataFrame(G,columns='gid date home away neutral p field league move move1 swing label'.split())
    pack=lambda q,c: [[z.gid,z.date,z.home,z.away,z.neutral,r1(z.p),*[v for s in z[c] for v in s],r1(z.move if c=='field' else z.move1)] for _,z in q.iterrows()]
    per={}
    for t,x in L[L.ok|(L.now>.005)].groupby('team'):
        q=x.assign(m=x.move.fillna(0),m1=x.move1.fillna(0)); A=q[q.ok].sort_values('m',ascending=False).head(5) if x.now.iloc[0]>=.02 else q.iloc[:0]; B=q[q.ok&(q.c==1)].sort_values('m1',ascending=False).head(5) if x.now1.iloc[0]>=.02 else q.iloc[:0]
        row=lambda z,win,loss,mv: [z.gid,z.date.date().isoformat(),z.opp,int(z.site),r1(z.p),r1(z[win]),r1(z[loss]),r1(z[mv])]
        if len(A) or len(B): per[t]=dict(field=[row(z,'win','loss','move') for _,z in A.iterrows()],league=[row(z,'win1','loss1','move1') for _,z in B.iterrows()])
    doc=dict(season=T,through=through,asof='2026-12-29',window=['2026-12-29','2027-01-04'],runs=r.N,note='percent. After a win and after a loss come from the same runs of the season. move = how far the result is expected to move the odds, both teams together (2 x win chance x loss chance x swing). field = make the NCAA field, league = finish first in the regular season',cols=['gid','date','home','away','neutral','home_win','h_now','h_win','h_loss','a_now','a_win','a_loss','move'],field=pack(G.sort_values('move',ascending=False).head(40),'field'),league=pack(G.sort_values('move1',ascending=False).head(40),'league'),team_cols=['gid','date','opp','site','win_chance','if_win','if_loss','move'],teams=per)
    json.dump(doc,open(HERE+'/big-games.json','w'),separators=(',',':')); print('KB',[os.path.getsize(HERE+'/'+f)//1024 for f in ('wins-needed.json','big-games.json')],'games in the window',len(G),'through',through)
    pd.set_option('display.width',250); print(d[d['name'].isin(['Kentucky','Arkansas','Purdue','Indiana','Ohio State','Virginia Tech','Duke','Kansas','Gonzaga','VCU','Saint Louis','Creighton','George Mason','San Diego State','Saint Mary\'s'])].to_string()); print('teams with a 50% total',d.n50.notna().sum(),'90%',d.n90.notna().sum(),'; 50% total between leagues'); print(G.sort_values('move',ascending=False).head(12)[['date','label','p','field','move','swing']].to_string()); print(G.sort_values('move1',ascending=False).head(10)[['date','label','p','league','move1']].to_string())
    # steadiness: the five batches of 20,000 against each other
    q=[]
    for i in range(2):
        z=Runs(); half=[pickle.load(open(f'{W}now_{j}.pkl','rb')) for j in ((0,1) if i==0 else (2,3))]; z.ids,z.sc=half[0]['ids'],half[0]['sc']; z.N=sum(h['N'] for h in half)
        for b in ('hw','inn','first'): z.__dict__[b]=np.concatenate([h[b] for h in half],1)
        q.append(long(z).set_index(['gid','team'])[['d','move','d1','move1','now','p']])
    a,b=q; k=a.now.between(.05,.95)&a.p.between(.1,.9); wk=set(week.gid); top=[set(x[x.index.get_level_values(0).isin(wk)].groupby(level=0).move.sum().nlargest(20).index) for x in q]; print('two separate sets of 40,000 runs: swing differs by',round(float((a.d-b.d)[k].std()),4),'(so about',round(float((a.d-b.d)[k].std()/2**.5*(40000/r.N)**.5),4),'on one set of',r.N,'); expected move by',round(float((a.move-b.move)[k].std()),4),'; top 20 of the week in common',len(top[0]&top[1]))
