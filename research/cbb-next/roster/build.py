"""This season's file for the page (inputs through Dec 23, 2026; next season 2027-28) and 200 random rosters to check the browser's sum.
  python3 build.py    -> roster_builder.json, /tmp/w/roster/js_check.json"""
from marginal import *
from marginal import _N
cut='dec'; Y=2027
m,F=men(cut); have=[y for y in sorted(m.y.unique()) if y-1 in set(m.y) and y<=2025]; tr=m[m.y.isin(have)].reset_index(drop=True); M=fit(tr,F); fb=filler(tr,M)
N=_N(cut); now=N[N.y==2026]; T=(now.r0*now.s0).groupby(now.team).sum(); net=N.groupby(['y','team']).net.first().astype(float); conf=now.groupby('team').tconf.first()
f=pd.DataFrame(dict(team=T.index,p1=T.values)); f['y']=Y; f['p2']=[net.get((2025,t),np.nan) for t in f.team]; f['p3']=[net.get((2024,t),np.nan) for t in f.team]; f['p2']=f.p2.fillna(f.p1); f['p3']=f.p3.fillna(f.p2); f['newc']=0; f['new']=0; f['conf']=f.team.map(conf); f['cp']=f.groupby('conf').p1.transform('mean'); f=f.round(dict(p1=3,cp=3)); f['S']=0.; f['SF']=0.; f['SO']=0.; f['base']=team(f,M)
FF=f.copy(); 
def lines(kind,dest=None):
    """this season's men as next season's: staying, or going to a school rated dest=(p1, cp)"""
    L=m0(m,FF,Y,cut); 
    if kind=='move': L['move']=1; L['p1'],L['cp']=dest
    return L,*score(L,M)
L,rs,zs=lines('stay'); _,r0,z0=lines('move',(0.,0.)); _,rp,zp=lines('move',(10.,0.)); _,rc,zc=lines('move',(0.,10.)); assert np.ptp(rc-r0)<1e-9 and np.ptp(zc-z0)<1e-9
cls=now.drop_duplicates('id').set_index('id').cls
men_={i:[t,cls[i] if isinstance(cls[i],str) else None,*np.round([a,b,c,d-c,e,g-e],4).tolist()] for i,t,a,b,c,d,e,g in zip(L.id,L.team,rs,zs,r0,rp,z0,zp)}
def newman(type_,rank,p1,cp):
    d=pd.DataFrame(dict(known=[0],move=[0],p1=[p1],cp=[cp],o1=[-6.],rec=[np.log(700/np.clip(rank,1,700)) if rank else 0.],cc=[1 if type_=='fr' else 3],source=[dict(fr='hs',juco='juco',intl='intl')[type_]],ht=[77.],s0=[0.],sb=[0.],gap=[0],n0=[0.],nb=[0.],r0=[0.],rb=[0.],pos=['Wing'])); r,z=score(d,M); return float(r[0]),float(z[0])
def coefs(t):
    """[const, p, cp, rec, rec x p, max(rec-2.6, 0)] by evaluating the line"""
    ln=lambda x: 700/np.exp(x); g=lambda p,c,x: np.array(newman(t,ln(x) if x else None,p,c)); k=g(0,0,0); P=g(10,0,0)-k; C=g(0,10,0)-k; X=g(0,0,1)-k; XP=g(10,0,1)-k-P-X; H=(g(0,0,4)-k-4*X)/1.4; return [np.round([k[i],P[i],C[i],X[i],XP[i],H[i]],5).tolist() for i in (0,1)]
sg={t:dict(zip('rz',coefs(t))) for t in ('fr','juco','intl')}
P=pd.read_pickle(W+'parts_dec.pkl'); q=P[P.y.isin(TEST)]; e1=(q.net-q.full).quantile([.1,.9]).round(1).tolist(); e2=(q.net-q.only_ret).quantile([.1,.9]).round(1).tolist(); n=7      # the range widens from a full roster to one with only the returners in
rng_=[[round(e1[k]+(e2[k]-e1[k])*min(i,n)/n,1) for k in (0,1)] for i in range(n+1)]
b=M['bt']; doc=dict(season='2026-27',next='2027-28',through='2026-12-23',cap=CAP,b=round(float(b[1]),5),star=round(float(b[2]/b[1]),5),conf=[round(float((rc-r0)[0]),5),round(float((zc-z0)[0]),5)],fill=dict(n=FILL,r=np.round(fb[:,0],5).tolist(),z=np.round(fb[:,1],5).tolist()),range=rng_,signee=sg,
  man_range={'returner':[-1.5,1.8],'transfer':[-1.5,1.7],'freshman':[-1.6,1.9]},field=sorted([round(float(net[(2025,t)]),1) for (y,t) in net.index if y==2025],reverse=True),teams={r.team:dict(b=round(float(r.base),4),p=float(r.p1),c=float(r.cp)) for r in f.itertuples()},men=men_)
ck=json.load(open(HERE+'checks.json'))['dec']['man']; doc['man_range']={k:ck[k]['part_lo_hi'] for k in ('returner','transfer','freshman')}
s=json.dumps(doc,separators=(',',':'),allow_nan=False); open(HERE+'roster_builder.json','w').write(s); import gzip; print('KB',len(s)//1024,'gz',len(gzip.compress(s.encode(),9))//1024,'men',len(men_),'teams',len(f)); print({k:doc[k] for k in ('b','star','conf','fill','range','signee','man_range')})
# 200 random rosters, straight through base.py (its own tables, nothing from the file)
def direct(t,ids,sig):
    a=L[L.id.isin(ids)].copy(); g=f[f.team==t]; a['move']=(a.team!=t)*1; a['p1'],a['cp']=float(g.p1.iloc[0]),float(g.cp.iloc[0]); r,z=val(a,M); rr,zz=list(r),list(z)
    for ty,rk in sig:
        x,y=newman(ty,rk,float(g.p1.iloc[0]),float(g.cp.iloc[0])); rr.append(x*(1+(b[2]/b[1] if ty=='fr' and x>0 else 0))); zz.append(y)
    return float(proj(np.array(rr),np.array(zz),np.zeros(len(rr),int),1,g.reset_index(drop=True),M,fb)[0][0])
if __name__=='__main__':
    R=np.random.default_rng(11); out=[]; tt=f.team.values
    for _ in range(200):
        t=R.choice(tt); own=[i for i in L.id[L.team==t] if R.random()<.6]; oth=list(R.choice(L.id[L.team!=t].values,R.integers(0,7),replace=False)); sig=[(R.choice(['fr','fr','juco','intl']),None if R.random()<.3 else int(R.integers(1,400))) for _ in range(R.integers(0,4))]; sig=[(str(a),c if a=='fr' else None) for a,c in sig]; ids=own+oth; 
        if not ids: continue
        out.append(dict(team=t,men=[str(i) for i in ids]+[dict(type=a,**({'rank':c} if c else {})) for a,c in sig],net=direct(t,ids,sig)))
    json.dump(out,open(W+'js_check.json','w'))
    # every team with everyone but its seniors and graduates back
    nm=now.groupby('team').tname.first(); al=[]
    for t in tt: ids=[i for i in L.id[L.team==t] if cls[i] not in ('Sr','Gr')]; al.append((nm[t],t,len(ids),round(direct(t,ids,[]),1)))
    al=sorted(al,key=lambda x:-x[3]); print(al[:15])
