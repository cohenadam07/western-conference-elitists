"""Idea 2, second test: a week later. Every past season run again from the first ratings a week on; did each team's odds move the way its results that week said?"""
from stakes import *
if __name__=='__main__':
    X=pd.read_pickle('/tmp/w/march/ahead.pkl'); L=pd.read_pickle(W+'past_long.pkl'); rows=[]
    for T in BT.TEST:
        d=f'{int(T[:4])+1}-01-05'; p=f'{W}wk_{T}.pkl'
        if not os.path.exists(p):
            r=run(S['params'](T,X),10000,BT.setup(T,d),seed=11); pd.Series(bits(r.inn)[:,:r.N].mean(1),index=r.ids).to_pickle(p)
        z=pd.read_pickle(p); x=L[(L.season==T)&(L.date<d)].fillna(dict(d=0)); x['said']=(x.won-x.p)*x.d; g=x.groupby('team').agg(now=('now','first'),said=('said','sum'),move=('move','sum'),games=('gid','size'),surprise=('won','sum'),p=('p','sum')); g['later']=z.reindex(g.index); g['season']=T; rows.append(g.reset_index())
    q=pd.concat(rows).dropna(); q.to_pickle(W+'week.pkl'); q=q[(q.now>.02)&(q.now<.98)]; ch=q.later-q.now; print(len(q),'teams between 2% and 98% with a game that week')
    print('real change in odds against the change our game swings said: r',round(np.corrcoef(ch,q.said)[0,1],3),'slope',slope(q,q[['said']].values,ch.values),'typical change',round(ch.std(),3),'left over',round((ch-q.said).std(),3)); print('baseline, wins above expected only: r',round(np.corrcoef(ch,q.surprise-q.p)[0,1],3)); 
    a=ch.abs(); print('size of the change against: expected move r',round(a.corr(q.move),3),'| closeness to 50% on Dec 29 r',round(a.corr(-(q.now-.5).abs()),3),'| number of games r',round(a.corr(q.games),3)); h=q.assign(a=a).sort_values('move',ascending=False); print('teams by expected move, fifths: said',[round(float(v.move.mean()),3) for v in [h.iloc[k] for k in np.array_split(np.arange(len(h)),5)]],'odds really moved',[round(float(v.a.mean()),3) for v in [h.iloc[k] for k in np.array_split(np.arange(len(h)),5)]])
