"""Checks by hand: totals against round one's count, single cases counted with plain loops."""
from publish import *
if __name__=='__main__':
    d=pd.read_pickle(W+'need.pkl'); bad=0
    for T in BT.TEST: o=pd.read_pickle(f'/tmp/w/march/bt/{T}_12-29.pkl').fin_w; x=d[d.season==T].set_index('team').w; bad+=int((o.reindex(x.index)!=x).sum())
    print('final totals that differ from round one:',bad,'of',len(d)); print('interval check, Brier by plain loop:',round(sum((p-y)**2 for p,y in zip(d.p.tolist(),d.y.tolist()))/len(d),4))
    r=load('2025-26'); d5=d[(d.season=='2025-26')&d.n50.notna()]; print('2025-26 teams that ended on or one off their 50% total:\n',d5[(d5.w-d5.n50).abs()<=1][['name','w','l','n50','n90','p','now','y']].round(2).sort_values('p').iloc[::4].to_string())
    k=load_now(); hw,inn=bits(k.hw)[:,:k.N],bits(k.inn)[:,:k.N]; doc=json.load(open(HERE+'/big-games.json')); nd=json.load(open(HERE+'/wins-needed.json'))
    for row in doc['field'][:2]:
        j=list(k.sc.gid).index(row[0]); i=k.ids.index(row[2]); a=[0,0]; b=[0,0]
        for x,y in zip(hw[j].tolist(),inn[i].tolist()): a[x]+=1; b[x]+=y
        print('game',row[0],'home side by loop: win',round(100*b[1]/a[1],1),'loss',round(100*b[0]/a[0],1),'file',row[7],row[8])
    for t in ('96','2509'):
        i=k.ids.index(t); a=nd['teams'][t]; c={}
        for x,y in zip(k.w[i].tolist(),inn[i].tolist()): c.setdefault(x,[0,0]); c[x][0]+=1; c[x][1]+=y
        print(teams('2026-27').name[t],'by loop',{q:round(100*c[q][1]/c[q][0],1) for q in range(a['lo'],a['lo']+len(a['pct']))},'file',dict(zip(range(a['lo'],40),a['pct'])))
    m=0; assert all(all(x<=y for x,y in zip(v['pct'],v['pct'][1:])) for v in nd['teams'].values()); print('teams',len(nd['teams']),'every table rises; sum of odds',round(sum(v['in'] for v in nd['teams'].values())/100,1),'(field 76)')
