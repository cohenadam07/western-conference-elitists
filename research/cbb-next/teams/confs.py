"""Idea 4. Which conference is best, four honest ways, every season; and the gap between the big conferences and the rest."""
from home import *
NM={'1':'America East','2':'ACC','3':'Atlantic 10','4':'Big East','5':'Big Sky','6':'Big South','7':'Big Ten','8':'Big 12','9':'Big West','10':'CAA','11':'Conference USA','12':'Ivy League','13':'MAAC','14':'MAC','16':'MEAC','18':'Missouri Valley','19':'NEC','20':'Ohio Valley','21':'Pac-12','22':'Patriot League','23':'SEC','24':'SoCon','25':'Southland','26':'SWAC','27':'Sun Belt','29':'West Coast','30':'WAC','43':'Independents','44':'Mountain West','45':'Horizon','46':'ASUN','49':'Summit','62':'American'}
def power(s): return ['2','4','7','8','23']+(['21'] if s<='2023-24' else [])
if __name__=='__main__':
    g=load(); nn=[]; T=pd.concat([cbb.teams(s)[['id','name','conf','net','rank','w','l']].assign(season=s) for s in cbb.SEASONS]); T['id']=T.id.astype(str)
    T.loc[(T.season=='2009-10')&(T.conf=='62'),'conf']='43'; T['cn']=T.conf.map(NM); assert T.cn.notna().all()
    R=[]
    for s in cbb.SEASONS:
        d=g[g.season==s].reset_index(drop=True); r=fit(d,1e-3)['rat']; r.index=[i.split('|')[1] for i in r.index]; T.loc[T.season==s,'srs']=T[T.season==s].id.map(r-r.mean()).values
        c=T[T.season==s].set_index('id').conf; x=d.assign(hc=d.home.map(c),ac=d.away.map(c)); x=x[(x.hc!=x.ac)&x.hc.notna()&x.ac.notna()]; H=3.1*(1-x.neutral)
        for k,t in T[(T.season==s)].groupby('conf'):
            if len(t)<5: continue
            n=t.net.sort_values(ascending=False).values; q=len(n)//4; o=pd.concat([x[x.hc==k].assign(v=lambda z:z.m-3.1*(1-z.neutral),w=lambda z:z.m>0,o=lambda z:z.ac),x[x.ac==k].assign(v=lambda z:-z.m+3.1*(1-z.neutral),w=lambda z:z.m<0,o=lambda z:z.hc)]); P=o[o.o.isin(power(s))]
            R.append(dict(season=s,conf=k,name=NM[k],teams=len(n),avg=n.mean(),mid=n[q:len(n)-q].mean(),top=n[:4].mean(),best=n[0],bottom=n[-4:].mean(),srs=t.srs.mean(),top25=(t['rank']<=25).sum(),top50=(t['rank']<=50).sum(),out_w=int(o.w.sum()),out_l=int((~o.w).sum()),pow_w=int(P.w.sum()),pow_l=int((~P.w).sum()),pow_margin=P.v.mean() if len(P) else np.nan))
    R=pd.DataFrame(R); R.to_parquet('/tmp/teams/confs.parquet'); T.to_parquet('/tmp/teams/conf_teams.parquet')
    print('avg net vs own ratings r',round(R.avg.corr(R.srs),4))
    for k in ('avg','mid','top','pow_margin'):
        z=R[R.conf.isin(['2','4','7','8','21','23'])]; print(k,{s:[(a.name_,round(a.v,1)) for a in x.rename(columns={'name':'name_'}).assign(v=x[k]).nlargest(3,'v').itertuples()] for s,x in z.groupby('season')})
    print('best ever by avg',R.nlargest(8,'avg')[['season','name','avg','mid','top','top25','top50']].round(1).to_string()); print(R.nlargest(6,'top')[['season','name','top']].round(1).values.tolist())
    q=[]
    for s in cbb.SEASONS:
        t=T[T.season==s]; p=t.conf.isin(power(s)); q.append(dict(season=s,power=t[p].net.mean(),rest=t[~p].net.mean(),n_pow=p.sum(),rest25=((t['rank']<=25)&~p).sum(),rest50=((t['rank']<=50)&~p).sum(),big2=t[t.conf.isin(['7','23'])].net.mean(),best_rest=t[~p].nlargest(20,'net').net.mean(),sd=t.net.std(),same=t[t.name.isin(['x'])].net.sum()))
    Q=pd.DataFrame(q).set_index('season'); Q['gap']=Q.power-Q.rest; print(Q.round(1).to_string()); Q.to_parquet('/tmp/teams/conf_gap.parquet')
    # fixed membership: the 2009-10 schools of the big six, wherever they are now; and head to head: margin of power teams against the rest, home court out
    f=set(T[(T.season=='2009-10')&T.conf.isin(['2','4','7','8','21','23'])].id); print('same schools as 2009-10: gap',{s:round(t[t.id.isin(f)].net.mean()-t[~t.id.isin(f)].net.mean(),1) for s,t in T.groupby('season')})
    c=T.set_index(['season','id']).conf; d=g.assign(hp=[c.get((s,i)) in power(s) for s,i in zip(g.season,g.home)],ap=[c.get((s,i)) in power(s) for s,i in zip(g.season,g.away)]); d=d[d.hp!=d.ap]; d['v']=np.where(d.hp,d.m-3.1*(1-d.neutral),-d.m+3.1*(1-d.neutral)*1); print(d.assign(win=np.where(d.hp,d.m,-d.m)>0).groupby('season').agg(v=('v','mean'),win=('win','mean'),n=('v','size')).round(2).T.to_string())
    a=pd.read_parquet('/tmp/teams/asof.parquet'); a=a[a.cut=='dec']; a['p']=[c.get((s,i)) in power(s) for s,i in zip(a.season,a.team)]; print('December against December, results only, no preseason: gap',{s:round(x[x.p].srs.mean()-x[~x.p].srs.mean(),1) for s,x in a.groupby('season')})
    P=cbb.table('coaching_programs'); P=P[P.ncaa_seed.notna()&P.season.isin(cbb.SEASONS)]; P['team']=P.team.astype(str); P['pw']=[c.get((s,i)) in power(s) for s,i in zip(P.season,P.team)]; z=P[P.ncaa_result.isin(['S16','E8','F4','CH','NC'])]; print('Sweet 16 teams from outside the big conferences',z.groupby('season').pw.agg(lambda x:(~x).sum()).to_dict(),z.ncaa_result.value_counts().to_dict())
