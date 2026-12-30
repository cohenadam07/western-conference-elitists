"""What moving a level costs, with returning men as the control; which skills travel; how much of it is selection."""
from model import *; import cbb_path,cbb,json,sys
rng=np.random.default_rng(7); B=200
from levels_cut import lv,LV
D=load(); D=D[D.y1<=2025].reset_index(drop=True); D['l0']=lv(D.conf_p,D.conf,D.y); D['l1']=lv(D.conf_p1,D.conf1,D.y1); D['step']=D.l0-D.l1
H=['mpg','ppg','rpg','apg','pts70','usg','ts','fg3','fg3a70','fg2','ft','ast70','tov','reb70','orb','drb','stl','blk','pf70','prtg','gs40']
pr=fit(D,'prtg',('A',)); D['r']=rating(D,pr)
grp={'up2':lambda d:d.step>=2,'up1':lambda d:d.step==1,'side':lambda d:d.step==0,'down1':lambda d:d.step==-1,'down2':lambda d:d.step<=-2}
out={'levels_cut':LV,'moves':{k:int((f(D)&(D.move==1)).sum()) for k,f in grp.items()},'cost':{},'travel':{},'slope':{}}
def Xs(d,m,s):
    c=['p_Wing','p_Forward','p_Center','h','c0','c1','C0','T0']; return np.column_stack([np.ones(len(d)),m]+[d[x].values for x in c]+[d.share.values/100]+([d.r.values] if s!='prtg' else [])).astype(float)
for s in H:
    p=fit(D[D.move==0],s,('A',)); e=D[ok1(D,s)&D[s].notna()]; m=shrink(e,s,p); X=Xs(e,m,s); y=e[s+'1'].values.astype(float); w=wt(e,s); st=(e.move==0).values
    G={k:(f(e)&(e.move==1)).values for k,f in grp.items()}; base=e[s].values.astype(float)
    def calc(i):
        a=i[st[i]]; b=wls(X[a],y[a],w[a]); r={}
        for k,g in G.items():
            j=i[g[i]]; r[k]=np.average(y[j]-X[j]@b,weights=w[j])
        # one line for every mover: cost per level, by the size of the league gap, up and down apart
        j=i[~st[i]]; d=(e.conf_net1.values[j]-e.conf_net.values[j])/10; z=y[j]-X[j]@b
        XX=np.column_stack([np.ones(len(j)),np.maximum(d,0),np.minimum(d,0)]); q=wls(XX,z,w[j],0); r['per10_up'],r['per10_dn'],r['move0']=q[1],q[2],q[0]
        r['per10']=wls(XX[:,[0]]@np.array([[1.]])*0+np.column_stack([np.ones(len(j)),d]),z,w[j],0)[1]
        # carry over: slope of next season on the pulled-in line, men who moved up against men who stayed
        for k,j in (('stay',i[st[i]]),('up',i[(G['up1']|G['up2'])[i]]),('moved',i[~st[i]])):
            f=np.isfinite(m[j]); A=np.column_stack([np.ones(len(j)),m[j]]); r['s_'+k]=wls(A,y[j],w[j],0)[1]
            u=np.cov(m[j],y[j],aweights=w[j]); r['c_'+k]=u[0,1]/np.sqrt(u[0,0]*u[1,1])
        r['keep']=r['s_up']/r['s_stay']; r['up-side']=np.average(r['up1'])-r['side']
        return r
    n=len(e); pt=calc(np.arange(n)); ids,inv=np.unique(e.id.values,return_inverse=True); order=np.argsort(inv); st_=np.searchsorted(inv[order],np.arange(len(ids)+1))
    bs=[]
    for _ in range(B):
        pick=rng.integers(0,len(ids),len(ids)); bs.append(calc(np.concatenate([order[st_[q]:st_[q+1]] for q in pick])))
    bs=pd.DataFrame(bs); lo,hi=bs.quantile(.025),bs.quantile(.975)
    out['cost'][s]={k:[round(float(pt[k]),3),round(float(lo[k]),3),round(float(hi[k]),3)] for k in pt}
    c=out['cost'][s]; print(f"{s:7}",' '.join(f"{k} {c[k][0]:.2f} [{c[k][1]:.2f},{c[k][2]:.2f}]" for k in ('up2','up1','side','down1','down2','per10_up','per10_dn')),flush=True)
    print('        ',' '.join(f"{k} {c[k][0]:.2f} [{c[k][1]:.2f},{c[k][2]:.2f}]" for k in ('c_stay','c_up','s_stay','s_up','keep')),flush=True)
json.dump(out,open(OUT+'levels.json','w'))
print(out['moves'])
