"""B, this season: points per 100 possessions each team has gained or lost by hot and cold shooting, through Dec 28, against what the shooters really make."""
from real import *; from teams_luck import table; import json,cbb,pickle
import sys; D=feats(pd.read_parquet(W+'base.parquet')); cf=json.load(open('coefs.json'))
def th(c,X): return np.r_[np.log([c['last'],c['older'],c['usual_tries']]),c['base'],[c['line'][k] for k in X]]
t=table('2026-27','dec',D,(th(cf['threes'],X3),),(th(cf['free_throws'],XF),),upto='2026-12-28'); n=cbb.teams('2026-27').set_index('id'); n.index=n.index.astype(str)
t['name']=n.name; t['rec']=n.w.astype(str)+'-'+n.l.astype(str); t['net']=n.net.astype(float); t['sluck']=n.luck; t['hot']=t.r_h3+t.r_hf-t.r_o_h3-t.r_o_hf; t['op3']=100*t.o_fg3m/t.o_fg3a; t['own3']=100*t.fg3m/t.fg3a
R=pickle.load(open('/tmp/w/shooting/b/2026-27.pkl','rb'))['rat']; a,b=R['dec','none'].net,R['dec','site'].net; t['raw']=a; t['fore']=b; t['off']=t.raw-t.fore
c=['name','rec','n','net','sluck','hot','r_h3','r_o_h3','r_hf','r_o_hf','own3','op3','raw','fore','off']; s=t.sort_values('hot',ascending=False)[c].round(1); s=s[s.n>=6]; print(len(s)); print(s.head(8).to_string()); print(s.tail(8).to_string()); big=s[s.net>=18]; print(big.head(6).to_string()); print(big.tail(6).to_string())
print('hot v the site luck stat: r %.2f'%t.hot.corr(t.sluck.astype(float)))
b=pd.read_parquet(W+'teamluck.parquet'); 
r=[[i,*[round(float(x),1) for x in (v.hot,v.r_h3,-v.r_o_h3,v.r_hf-v.r_o_hf,v.off,v.own3,v.op3)]] for i,v in t[t.n>=6].sort_values('hot',ascending=False).iterrows()]
json.dump(dict(season='2026-27',through='2026-12-28',unit='points per 100 possessions beyond what the shooters really make; games against D1 only; 6+ games',cols=['id','hot_total','own_threes','opponents_threes','free_throws_both','forecast_rating_drop','own_three_pct','opponents_three_pct'],teams=r),open('hot_shooting_teams-2026-27.json','w'),separators=(',',':'))
