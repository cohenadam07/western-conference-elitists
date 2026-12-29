"""What the rosters leak, whose change is right and whose is not, how sure one man is, who listed as a senior came back. -> checks.json"""
from marginal import *
def rq(v,k=2): return [round(float(x),k) for x in v]
C={}
for cut in ('full','dec'):
    f=pd.read_pickle(W+f'parts_{cut}.pkl'); m,F=men(cut); MM=pd.read_pickle(W+f'fits_{cut}.pkl'); have=[y for y in sorted(m.y.unique()) if y-1 in set(m.y)]; q=[];E=[]
    for y in TEST:
        M=MM[y]; tr=m[m.y.isin([x for x in have if x<y])].reset_index(drop=True); fb=filler(tr,M); te=m[m.y==y].reset_index(drop=True); g=f[f.y==y].sort_values('team').reset_index(drop=True); pos=dict(zip(g.team,range(len(g)))); ix=te.team.map(pos).values; r,z=val(te,M); nt=len(g); P=lambda k,fill=FILL: proj(r[k],z[k],ix[k],nt,g,M,fb,fill)[0]
        rk=pd.Series(z).groupby(ix).rank(ascending=False,method='first').values; g['top10']=P(rk<=10); g['top8']=P(rk<=8,8); up=((te.move==1)&(te.p1-te.o1>=8)).values; dn=((te.move==1)&(te.p1-te.o1<=-8)).values; sd=((te.move==1)&((te.p1-te.o1).abs()<8)).values; star=((te.known==0)&(te.rk<=25)).values; mid=((te.known==0)&(te.rk>25)&(te.rk<=100)).values
        for n,k in (('up',up),('down',dn),('side',sd),('top25',star),('r26_100',mid),('juco',((te.known==0)&(te.source=='juco')).values),('intl',((te.known==0)&(te.source=='intl')).values)): g['x_'+n]=P(~k); g['n_'+n]=np.bincount(ix,k,nt)
        q.append(g); full,sh=proj(r,z,ix,nt,g,M,fb); te['v'],te['sh']=r,sh[:len(te)]; te['p']=score(te,M)[0]; E.append(te)
    q=pd.concat(q,ignore_index=True); E=pd.concat(E,ignore_index=True); mi=lambda c: round(float((q[c]-q.net).abs().mean()),3); D={}
    D['leak']=dict(as_tested=mi('full'),men_hurt_all_season_put_back=mi('with_inj'),ten_likeliest_men_only=mi('top10'),eight_likeliest_only=mi('top8'),returners_only_open_spots_filled=mi('only_ret'),hurt_men=int(((q.with_inj-q.full).abs()>1e-9).sum()))
    D['change']={}
    for n in ('up','side','down','top25','r26_100','juco','intl'):
        q['d']=q.full-q['x_'+n]; t=q[q['n_'+n]>0]; b=boot(t,'net',['x_'+n,'d']); b2=boot(t[t.y>=2022],'net',['x_'+n,'d']); hi=t[t.d>=t.d.quantile(.8)]; D['change'][n]=dict(teams=len(t),slope=say(b,1),slope_2022on=say(b2,1),top_fifth_said=round(float(hi.d.mean()),2),top_fifth_was=round(float((hi.net-hi['x_'+n]).mean()),2),n=len(hi))
    s=q[(q.p1>=10)].copy(); s['d']=s.full-s.no_trans; s['dl']=s.full-s.with_left; D['strong_teams']=dict(n=len(s),arrivals=say(boot(s,'net',['no_trans','d']),1),departures=say(boot(s,'net',['with_left','dl']),1))
    h=q[(q.with_inj-q.full).abs()>1e-9].copy(); h['d']=h.full-h.with_inj; hh=h[h.d<=-1]; e=(hh.net-hh.with_inj); D['hurt']=dict(teams=len(h),slope=say(boot(h,'net',['with_inj','d']),1),big=len(hh),said=round(float(hh.d.mean()),2),was=round(float(e.mean()),2),pm=round(float(1.96*e.std()/np.sqrt(len(e))),2))
    # one man: his forecast part of the rating (rating x share) against what it was
    E['kind']=np.where(E.known==0,np.where(E.cc==1,'freshman','other new'),np.where(E.move==1,'transfer','returner')); E['c']=E.p*E.sh; E['e']=E.r1.astype(float).fillna(-3)*E.sh1-E.c; D['man']={}
    for kd,x in E[E.sh>=.35].groupby('kind'): D['man'][kd]=dict(n=len(x),minutes_lo_hi=rq(40*(x.sh1-x.sh).quantile([.1,.9]),1),part_lo_hi=rq(x.e.quantile([.1,.9]),1),part_sd=round(float(x.e.std()),2),rating_lo_hi=rq((x.r1.astype(float)-x.p)[x.mins1>=200].quantile([.1,.9]),1))
    sz=E[E.sh>=.35].assign(b=lambda x: pd.cut(x.c,[-9,0,1,2,3,5,20])); D['part_by_size']={str(k):dict(n=len(x),said=round(float(x.c.mean()),2),was=round(float((x.c+x.e).mean()),2),lo_hi=rq(x.e.quantile([.1,.9]),1)) for k,x in sz.groupby('b')}
    C[cut]=D
N=pd.read_pickle('/tmp/w/classes/N2.pkl'); N0=N[N.mins>0]; N=N[N.mins>=200]; ids=N0.groupby('y').id.apply(set).to_dict(); C['came_back']={}
for c in ('Fr','So','Jr','Sr','Gr'): C['came_back'][c]={str(y):round(float(N[(N.y==y)&(N.cls==c)].id.isin(ids[y+1]).mean()),3) for y in (2018,2020,2022,2023,2024,2025)}
C['same_school']={c:{str(y):round(float((N[(N.y==y)&(N.cls==c)].merge(N0[N0.y==y+1][['id','team']],on='id',how='left').eval('team_x==team_y')).mean()),3) for y in (2018,2022,2024,2025)} for c in ('Fr','So','Jr','Sr')}
json.dump(C,open(HERE+'checks.json','w'),indent=1)
for k,v in C.items():
    for a,b in v.items(): print(k,a,b)
