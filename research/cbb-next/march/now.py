"""This season from this morning: season-odds.json (what the page would load)."""
import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from sim import *; import ahead as AH, json, time
def inputs(T='2026-27',d='2026-12-29'):
    Z=AH.load(T); s=Z['snaps'][d]; st=(s['r'].net*s['lt']/100).to_dict(); g=games(T); cf=conf(T)
    x=pd.DataFrame(json.load(open('/tmp/w/march/sched27.json'))); x=x[~x.gid.isin(set(g.gid))&x.home.isin(set(cf))&x.away.isin(set(cf))].copy(); x['date']=(pd.to_datetime(x.start)-pd.Timedelta(hours=5)).dt.tz_localize(None).dt.normalize(); x['c']=x.conf==1; x=x.drop_duplicates('gid')
    f=formats('2025-26'); n=pd.Series(cf).value_counts(); plans={}
    for c,k in n.items():
        plan,home,m=f.get(c,(None,{},0)); plans[c]=(plan if plan and m<=k and k-m<=5 and c not in('30',) else None,home,m)
    return dict(asof=d,st=st,played=g,sched=x,cf=cf,plans=plans,nat=44,pairs=(6,6),out_teams=ineligible(T))
if __name__=='__main__':
    N=int(os.environ.get('N',20000)); a=inputs(); P=params('2026-27',pd.read_pickle('/tmp/w/march/ahead.pkl')); print({k:v for k,v in P.items() if k!='seasons'}); print('played',len(a['played']),'to play',len(a['sched']),'auto bids',len(a['plans'])); O=simulate(P=P,N=N,**a); o=O.t; t=teams('2026-27'); o['name'],o['ab']=t.name.reindex(o.index),t.abbr.reindex(o.index); o['st']=pd.Series(a['st']); o['p10'],o['p90']=[[int(np.searchsorted(np.cumsum(w),q)) for w in O.wd] for q in (.1,.9)]; o['seed']=[(v@np.arange(17)/v.sum()) if v.sum()>.01 else np.nan for v in O.sd]
    o.to_pickle('/tmp/w/march/now.pkl'); np.save('/tmp/w/march/now_wd.npy',O.wd); c27=json.load(open('/tmp/w/march/conf27.json')); r1=lambda v: None if v!=v else round(float(v),1); pc=lambda v: round(100*float(v),1)
    cols=['id','now_w','now_l','proj_w','w_lo','w_hi','games','league_w','league_games','league_finish','league_first','league_title','in','at_large','seed','r64','r32','s16','e8','f4','final','title']
    rows=[[i,int(x.now_w),int(x.now_l),r1(x.w),int(x.p10),int(x.p90),int(x.gp),r1(x.cw),int(x.cgp),r1(x.cfin),pc(x.cfirst),pc(x.ctitle),pc(x.inn),pc(x.al),r1(x.seed),*[pc(x[k]) for k in ('R64','R32','S16','E8','F4','final','title')]] for i,x in o.sort_values('title',ascending=False).iterrows()]
    doc=dict(season='2026-27',through=str(games('2026-27').date.max().date()),sims=N,field=76,at_large=44,note='percentages 0 to 100; proj_w is regular season wins over D1 teams only; w_lo and w_hi hold 8 seasons in 10',params={k:(round(v,3) if isinstance(v,float) else v) for k,v in P.items() if k!='seasons'},cols=cols,rows=rows,conferences={k:v['name'] for k,v in c27.items()})
    json.dump(doc,open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'season-odds.json'),'w'),separators=(',',':'))
    pd.set_option('display.width',250); print(o.sort_values('title',ascending=False)[['name','now_w','now_l','w','p10','p90','cw','cfin','cfirst','ctitle','inn','seed','S16','F4','title']].head(20).round(3).to_string()); print(o[(o.inn-o.auto>.25)&(o.inn<.65)].sort_values('inn',ascending=False)[['name','now_w','now_l','inn','al']].round(2).head(20).to_string())
