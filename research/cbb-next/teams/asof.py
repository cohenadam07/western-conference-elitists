"""Idea 1, step 2. The facts as they stood on Dec 29 and on Selection Sunday, each season, with a player rating anyone could have had then:
boxrate = box lines so far + the team's results so far, weights fit on EARLIER seasons' finished ratings. -> /tmp/teams/asof.parquet, srs in it."""
from facts import *
from home import load, fit
RT=['pts','miss2','miss3','missft','reb','ast','tov','stl','blk','pf']
def feats(M,net):
    k=M['min']/(M['min']+150.); X=pd.DataFrame(dict(pts=M.pts,miss2=(M.fga-M.fg3a)-(M.fgm-M.fg3m),miss3=M.fg3a-M.fg3m,missft=M.fta-M.ftm,reb=M.reb,ast=M.ast,tov=M.tov,stl=M.stl,blk=M.blk,pf=M.pf)).mul(40/M['min'],axis=0)
    X=(X-X.mul(M['min'],axis=0).sum()/M['min'].sum()).mul(k,axis=0); X['c']=(1-k); X['net']=M.team_id.map(net).fillna(-6).values; X['netk']=X.net*(1-k); X['one']=1.; return X
def srs(g,s,cut): 
    d=g[(g.season==s)&(g.date<pd.Timestamp(cut))].reset_index(drop=True); f=fit(d,1e-3); r=f['rat']; r.index=[i.split('|')[1] for i in r.index]; return r-r.mean()
if __name__=='__main__':
    g=load(); XX=[];yy=[];ww=[]; out=[]
    for s in [x for x in cbb.SEASONS]:
        y=int(s[:4]); gg=g[g.season==s]; reg=gg[gg.postseason==0].date.max()
        full=men(s); fr=srs(g,s,'2099-01-01'); Xf=feats(full,fr); q=full.prtg.notna()&(full['min']>=200)
        cuts={'dec':f'{y}-12-29','sel':str((reg+pd.Timedelta(days=1)).date())}
        if s=='2026-27': cuts={'dec':cuts['dec']}
        if s=='2020-21': cuts.pop('dec') if False else None
        for k,c in cuts.items():
            M=men(s,c); r=srs(g,s,c)
            if len(XX)>=2:
                A,b,w=pd.concat(XX),np.concatenate(yy),np.concatenate(ww); Z=(A.T*w)@A+np.eye(A.shape[1])*50; co=np.linalg.solve(Z,(A.T*w)@b); X=feats(M,r); M['box']=X.values@co
                if k=='dec': j=M.merge(full[['team_id','player_id','prtg','min']],on=['team_id','player_id'],suffixes=('','_f')); j=j[(j.min_f>=400)&j.prtg_f.notna()]; print(s,k,'box rating vs finished rating r',round(j.box.corr(j.prtg_f),3),flush=True)
            else: M['box']=np.nan
            f=facts(s,c,'box',M); f['cut']=k; f['date']=c; f['srs']=f.team.map(r).values; out.append(f)
        XX.append(Xf[q]); yy.append(full.prtg[q].values); ww.append(full['min'][q].values/500.)
    out=pd.concat(out,ignore_index=True); out.to_parquet('/tmp/teams/asof.parquet'); print(len(out))
