"""Is the CHANGE right? Take a group, or one man, off a roster (or put one back on), project again, and set what we said beside what happened.
Open spots are filled to FILL men with an average signee for a team like this (fill()). Slopes: least squares, interval by drawing whole seasons."""
from base import *
from walk import *
FILL=10
def level(d): return np.column_stack([np.ones(len(d)),d.p1,d.cp,np.maximum(d.p1-10,0)]).astype(float)
def filler(tr,M):
    """an average signee (transfer, junior college, abroad, ranked freshman) by the team's last rating and its league's: his rating and his minutes score. Schools refill
    better every year since the portal opened, so a season counts half as much as the one two years after it"""
    a=tr[(tr.move==1)|((tr.known==0)&((tr.source!='hs')|tr.rk.notna()))]; r,z=val(a,M); A=level(a); w=.5**((tr.y.max()-a.y.values)/2); return np.linalg.solve((A.T*w)@A,(A.T*w)@np.column_stack([r,z]))
def proj(r,z,ix,nt,f,M,fb,fill=FILL):
    """team ratings from men given as arrays; f the teams in ix order"""
    n=np.bincount(ix,minlength=nt); k=np.maximum(fill-n,0); j=np.repeat(np.arange(nt),k); P=level(f)@fb
    r=np.concatenate([r,P[j,0]]); z=np.concatenate([z,P[j,1]]); ix=np.concatenate([ix,j]); s=solve(z,ix,nt); S=np.bincount(ix,s*r,nt); return team(f.assign(S=S,SF=0.,SO=0.),M),s
def boot(d,y,X,n=2000,seed=1):
    """slopes with a fixed effect for nothing: y on [1]+X; draws whole seasons"""
    A=np.column_stack([np.ones(len(d))]+[d[c] for c in X]).astype(float); v=d[y].values.astype(float); ys=d.y.values; u=np.unique(ys); XX=np.array([A[ys==k].T@A[ys==k] for k in u]); Xy=np.array([A[ys==k].T@v[ys==k] for k in u]); b=np.linalg.solve(XX.sum(0),Xy.sum(0)); g=np.random.default_rng(seed); B=[]
    for _ in range(n): i=g.integers(0,len(u),len(u)); B.append(np.linalg.solve(XX[i].sum(0),Xy[i].sum(0)))
    lo,hi=np.quantile(B,[.025,.975],0); return b[1:],lo[1:],hi[1:]
def say(b,i): return f'{b[0][i]:.2f} [{b[1][i]:.2f}, {b[2][i]:.2f}]'
def build(cut,ys=TEST):
    m,F=men(cut); seasons=sorted(m.y.unique()); have=[y for y in seasons if (y-1) in seasons]; MM=pd.read_pickle(W+f'fits_{cut}.pkl'); out=[];one=[]
    for y in ys:
        M=MM[y]; tr=m[m.y.isin(before(have,y,cut))].reset_index(drop=True); fb=filler(tr,M); te=m[m.y==y].reset_index(drop=True); f=F[F.y==y].sort_values('team').reset_index(drop=True); pos=dict(zip(f.team,range(len(f)))); nt=len(f); f['fb']=[fb]*nt
        ix=te.team.map(pos).values; r,z=val(te,M); full,sh=proj(r,z,ix,nt,f,M,fb); sh=sh[:len(te)]; f['full']=full; te['r'],te['z'],te['sh']=r,z,sh
        kind=np.where(te.known==0,np.where((te.cc==1),'fresh','other'),np.where(te.move==1,'trans','ret')); te['kind']=kind
        for g in ('trans','fresh','ret','other'): k=kind!=g; f['no_'+g]=proj(r[k],z[k],ix[k],nt,f,M,fb)[0]
        k=(kind=='ret'); f['open']=np.maximum(FILL-np.bincount(ix[k],minlength=nt),0); f['only_ret']=proj(r[k],z[k],ix[k],nt,f,M,fb)[0]
        # the men who left: on last season's roster, not this one's. Put back as if they had stayed
        L=m0(m,F,y,cut); L=L[~L.id.isin(te.id[te.move==0])&L.team.isin(pos)].reset_index(drop=True)
        rl,zl=val(L,M); il=L.team.map(pos).values; f['with_left']=proj(np.r_[r,rl],np.r_[z,zl],np.r_[ix,il],nt,f,M,fb)[0]
        L['r'],L['z']=rl,zl; nx=m[(m.y==y+1)&(m.gap==1)&(m.move==0)]; L['injured']=L.id.isin(nx.id)&~L.id.isin(te.id)
        k=(L.injured&(L.s0>=.0)).values; f['with_inj']=proj(np.r_[r,rl[k]],np.r_[z,zl[k]],np.r_[ix,il[k]],nt,f,M,fb)[0]
        out.append(f)
        # one man at a time: the best of each kind
        for g,T_,rr,zz,ii,sg in (('trans',te[kind=='trans'],None,None,None,1),('fresh',te[kind=='fresh'],None,None,None,1),('ret',te[kind=='ret'],None,None,None,1),('left',L,rl,zl,il,-1)):
            t=T_.assign(w=T_.r*(T_.sh if sg==1 else T_.s0)); t=t.loc[t.groupby('team').w.idxmax()]; ti=t.team.map(pos).values
            if sg==1: k=~te.index.isin(t.index); o=proj(r[k],z[k],ix[k],nt,f,M,fb)[0]; d=full-o
            else: o=proj(np.r_[r,t.r],np.r_[z,t.z],np.r_[ix,ti],nt,f,M,fb)[0]; d=full-o          # what losing him costs: negative
            one.append(pd.DataFrame(dict(y=y,team=f.team.values[ti],g=g,id=t.id.values,name=t.name.values if 'name' in t else '',r=t.r.values,d=d[ti],o=o[ti],full=full[ti],net=f.net.values[ti],inj=t.injured.values if sg<0 else False)))
    return pd.concat(out,ignore_index=True),pd.concat(one,ignore_index=True)
def m0(m,F,y,cut):
    """last season's men as next season's returners at the same school (whoever went and wherever)"""
    N=_N(cut); a=N[(N.y==y-1)&(N.n0>0)]; q=F[F.y==y].set_index('team'); b=N[(N.y==y-2)&(N.mins>0)].drop_duplicates('id').set_index('id')
    L=pd.DataFrame(dict(id=a.id.values,name=a.name.values,y=y,team=a.team.values,pos=a.pos.values,ht=a.ht.values,rk=a.rk.values,r0=a.r0.values,n0=a.n0.values,s0=a.s0.clip(upper=1).values,c=a.c.values)); g=lambda c: b[c].reindex(L.id).values
    L['rb']=pd.Series(g('prtg')).astype(float).fillna(0); L['nb']=pd.Series(g('mins')).fillna(0); L['sb']=np.where(L.nb>0,pd.Series(g('sh')).clip(upper=1),L.s0); L['gap']=0; L['known']=1; L['move']=0; L['source']='returning'
    for c in ('p1','cp'): L[c]=q[c].reindex(L.team).values
    L['o1']=L.p1; L['oc']=L.cp; L['nx']=a.nx.values if 'nx' in a else np.nan; L['cc']=(L.c+1).clip(2,5); L['rec']=np.log(700/L.rk.clip(1,700)).fillna(0.); return L[L.p1.notna()]
def changes(O,fb):
    """What adding a man was said to do to a team, beside the same sum with what he and his teammates then did (their final ratings and minutes). One man, and a school's
    whole transfer class. O: walk()'s men; fb: {season: its filler}, from build()"""
    R=[]
    def sh(z):
        lo,hi=-40.,40.
        for _ in range(45):
            a=(lo+hi)/2; s=CAP/(1+np.exp(-(z+a))); lo,hi=(a,hi) if s.sum()<5 else (lo,a)
        return s
    for (y,t),g in O.groupby(['y','team']):
        f=np.array([1,g.p1.iloc[0],g.cp.iloc[0],max(g.p1.iloc[0]-10,0)])@fb[y]; v,z,r1=g.v.values,g.z.values,g.r1.astype(float).fillna(-3).values; s1=np.clip(g.sh1.values*5/g.sh1.sum(),.002,.93); z1=np.log(s1/(CAP-s1))
        def T(k): n=max(FILL-k.sum(),0); return np.array([(sh(np.r_[zz[k],np.full(n,fz)])*np.r_[r[k],np.full(n,f[0])]).sum() for r,zz,fz in ((v,z,f[1]),(r1,z1,np.log(.35/(CAP-.35))))])
        al=np.ones(len(g),bool); full=T(al); mv=(g.move==1).values
        for i in np.flatnonzero((g.known==1).values&(g.sh.values>=.25)): k=al.copy(); k[i]=False; R.append((y,t,'transfer' if mv[i] else 'returner',1,*(full-T(k))))
        if mv.sum()>=2: R.append((y,t,'transfers',int(mv.sum()),*(full-T(~mv))))
    return pd.DataFrame(R,columns=['y','team','k','n','said','did'])
def spread(R):
    """8 in 10 changes lie between said + lo x s and said + hi x s, where s = sqrt(a x men changed + b x said squared)"""
    e=(R.did-R.said).values; X=np.column_stack([R.n,R.said**2]).astype(float); b=np.linalg.lstsq(X,e**2,rcond=None)[0]; return [round(float(x),3) for x in (*b,*np.quantile(e/np.sqrt(X@b),[.1,.9]))]
import functools
@functools.lru_cache(None)
def _N(cut):
    N=people(); N['id']=N.id.astype(str); N['team']=N.team.astype(str); N['rk']=pd.to_numeric(N.rr); N['ht']=pd.to_numeric(N.ht).fillna(N.pos.map({'Guard':74.,'Wing':77.,'Forward':80.,'Center':82.})).fillna(77.)
    if cut=='full': N['r0'],N['n0'],N['s0']=N.prtg.astype(float).fillna(-3),N.mins,N.sh
    else: N['r0'],N['n0'],N['s0']=N.now.astype(float).fillna(-3),N.dmins.fillna(0),N.dshare.fillna(0)
    N['c']=N.ci.clip(1,5); return N
if __name__=='__main__':
    for cut in sys.argv[1:] or ['full','dec']:
        f,o=build(cut); f.to_pickle(W+f'parts_{cut}.pkl'); o.to_pickle(W+f'one_{cut}.pkl'); print('=====',cut)
        for nm,ys in (('all',TEST),('dev',DEV),('check',CHECK)):
            q=f[f.y.isin(ys)].copy(); print(nm,'full slope',say(boot(q,'net',['full']),0),'miss',round((q.full-q.net).abs().mean(),2))
            for g in ('trans','fresh','other','ret'):
                q['d']=q.full-q['no_'+g]; b=boot(q,'net',['no_'+g,'d']); print('  ',g,'rest',say(b,0),'CHANGE',say(b,1),'sd',round(q.d.std(),2))
            q['d']=q.full-q.with_left; b=boot(q,'net',['with_left','d']); print('   left: rest',say(b,0),'CHANGE',say(b,1),'sd',round(q.d.std(),2))
            t=q[(q.with_inj-q.full).abs()>1e-9].copy(); t['d']=t.full-t.with_inj; b=boot(t,'net',['with_inj','d']); print('   hurt all season (came back the next)',len(t),'CHANGE',say(b,1),'mean said',round(t.d.mean(),2),'resid if ignored',round((t.net-t.with_inj).mean(),2),'d<-1:',(t.d<-1).sum(),round((t.net-t.with_inj)[t.d<-1].mean(),2),round(t.d[t.d<-1].mean(),2))
            print('   only returners known: miss',round((q.only_ret-q.net).abs().mean(),2),'slope',say(boot(q,'net',['only_ret']),0),'bias',round((q.net-q.only_ret).mean(),2))
            for g in ('trans','fresh','ret','left'):
                z=o[(o.g==g)&o.y.isin(ys)]; b=boot(z,'net',['o','d']); w=z.assign(e=z.net-z.o); c=[(round(x.d.mean(),1),round(x.e.mean(),1),len(x)) for _,x in w.groupby(pd.qcut(w.d,5))]; print('   best one',g,'CHANGE',say(b,1),'said/was/n',c)
