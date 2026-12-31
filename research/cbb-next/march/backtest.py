"""Every past season simulated from the morning of December 29, with every setting learned from earlier seasons only."""
import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from sim import *; import ahead as AH, time
OUT='/tmp/w/march/bt/'; os.makedirs(OUT,exist_ok=True)
TEST=['2017-18','2018-19','2020-21','2021-22','2022-23','2023-24','2024-25','2025-26']
def setup(T,d,Z=None):
    Z=Z or AH.load(T); s=Z['snaps'][d]; st=(s['r'].net*s['lt']/100).to_dict(); g=games(T); ct=conf_tourneys(T); skip=set().union(*[set(v['games'].gid) for v in ct.values()]) if ct else set()
    reg=g[(g.postseason==0)&~g.gid.isin(skip)]; 
    played,sched=reg[reg.date<d],reg[reg.date>=d].assign(c=lambda x:(x.hc==x.ac)&(x.conf_game==1)); act=set(reg.home)|set(reg.away); cf={t:c for t,c in conf(T).items() if t in act and c==c and c!='None'}
    f=allseasons(); f=f[f.season==T]; fm=formats(T); nat=int((f.inn-f.auto*f.inn).sum()); return dict(asof=d,st=st,played=played,sched=sched,cf=cf,plans=fm,nat=nat,out_teams=ineligible(T))
def truth(T):
    p=prog(); p=p[p.season==T].set_index('team'); lv={'FF':0,'NOGAME':1,'R64':1,'R32':2,'S16':3,'E8':4,'F4':5,'NC':6,'CH':7}; r=p.res.map(lv); o=pd.DataFrame(index=p.index)
    o['inn']=p.seed.notna()*1; o['seed']=p.seed
    for i,k in enumerate(['R64','R32','S16','E8','F4','final','title'],1): o[k]=(r>=i)*1
    ct=conf_tourneys(T); o['ctitle']=[int(any(v['champ']==t for v in ct.values())) for t in o.index]; return o
if __name__=='__main__':
    X=pd.read_pickle('/tmp/w/march/ahead.pkl'); N=int(os.environ.get('N',4000)); day=os.environ.get('DAY','12-29')
    for T in sys.argv[1:] or TEST:
        t=time.time(); P=params(T,X); d=f'{T[:4]}-12-29' if day=='12-29' else f'{int(T[:4])+1}-{day}'; a=setup(T,d); O=simulate(P=P,N=N,**a); o=O.t.join(truth(T).add_prefix('y_')); o['season']=T; o['name']=teams(T).name.reindex(o.index); o['st']=pd.Series(a['st']); 
        g=a['sched']; fw=pd.concat([g.home[g.m>0],g.away[g.m<0]]).value_counts(); o['fin_w']=o.now_w+fw.reindex(o.index).fillna(0); o.to_pickle(f'{OUT}{T}_{day}.pkl')
        print(T,{k:round(v,3) if isinstance(v,float) else v for k,v in P.items() if k not in('seasons','sel','seed')},a['nat'],round(time.time()-t),'s | inn',round(o.inn.sum(),1),'| title:',o.sort_values('title',ascending=False)[['name','title','y_title']].head(5).round(3).values.tolist(),flush=True)
