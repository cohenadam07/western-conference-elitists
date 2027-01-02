"""Second calculation for ideas 2 and 3, straight from the site's season files (public/cbb/s), sharing no code with the first."""
import gzip,json,collections,statistics as st
P='/home/user/western-conference-elitists/public/cbb/s/%s.json.gz'; S=['2009-10','2010-11','2013-14','2014-15','2015-16','2016-17','2017-18','2018-19','2019-20','2020-21','2021-22','2022-23','2023-24','2024-25','2025-26','2026-27']
B={}
for s in S:
    d=json.load(gzip.open(P%s)); c={k:i for i,k in enumerate(d['cols'])}; v=d['values']['prtg']['r']; f3=d['values']['fg3']['r']; n3=d['samples']['n_fg3a']; ms=d['values']['min_share']['r']
    for i,p in enumerate(d['players']): B[(p[c['id']],int(s[:4]))]=dict(name=p[c['name']],cls=p[c['cls']],age=p[c['age']],min=p[c['min']] or 0,r=v[i],f3=f3[i],n3=n3[i] or 0,ms=ms[i] or 0)
ch=collections.defaultdict(list)
for (i,y),a in B.items():
    b=B.get((i,y+1))
    if b and a['r'] is not None and b['r'] is not None and a['ms']>=40 and b['ms']>=40: ch[a['cls']].append(b['r']-a['r'])
print('change by class',{k:(len(v),round(st.mean(v),2)) for k,v in ch.items()})
# breakout at the same rating, by bench or starter and by three-point shooting; two eras
for lab,era in (('all',range(2009,2026)),('to 2017-18',range(2009,2018)),('2018-19 on',range(2018,2026))):
    T=collections.defaultdict(lambda:[0,0]); 
    for (i,y),a in B.items():
        b=B.get((i,y+1))
        if y not in era or not b or a['r'] is None or not 0<=a['r']<3 or a['min']<100 or b['min']<100: continue
        k=int(b['r'] is not None and b['r']>=5 and b['min']>=300); band=int(a['r'])
        g=[]; 
        if a['ms']<35: g.append('bench')
        if a['ms']>=60: g.append('starter')
        if a['n3']>=40 and a['f3'] is not None: g.append('hot3' if a['f3']>=38 else 'cold3' if a['f3']<31 else 'mid3')
        for q in g: T[(q,band)][0]+=k; T[(q,band)][1]+=1
    def adj(x,y):
        w=[min(T[(x,b)][1],T[(y,b)][1]) for b in range(3)]; f=lambda q:sum(wi*T[(q,b)][0]/max(1,T[(q,b)][1]) for b,wi in enumerate(w))/sum(w); return round(f(x),3),round(f(y),3)
    print(lab,'bench v starter',adj('bench','starter'),'hot v cold 3 (40+ tries)',adj('hot3','cold3'))
X=[(a['r'],B[(i,y+1)]['r']) for (i,y),a in B.items() if y>=2017 and (i,y+1) in B and a['r'] is not None and B[(i,y+1)]['r'] is not None and a['min']>=50 and B[(i,y+1)]['min']>=300 and y<2025+1]
print('rating repeats r=%.3f n=%d'%(st.correlation(*zip(*X)),len(X)))
for cl in ('Fr','So','Jr','Sr'): print(cl,[(a['name'],y,a['r']) for (i,y),a in sorted(B.items(),key=lambda z:-(z[1]['r'] or -9)) if a['cls']==cl and y<2026 and a['ms']>=40][:5])
