"""Second calculation of upboard.py, no shared code: the site's own season files, finished seasons instead of December. Men who left a team outside
the site's high-major leagues for one inside them, by last season's rating or points a game; who rated +5 or better there?"""
import gzip,json,glob,os
R=os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)),'../../../public/cbb'))+'/'; J=lambda p: json.load(gzip.open(R+p+'.json.gz')); HM=set(J('registry')['high_major'])
S={}
for y in range(2015,2026):
    d=J(f's/{y}-{(y+1)%100:02d}'); c={k:i for i,k in enumerate(d['cols'])}; v=d['values']; S[y]={p[c['id']]:(str(p[c['team']]),str(p[c['conf']]) in HM,v['prtg']['r'][i],(p[c['min']] or 0),p[c['gp']] or 1,v['pts']['r'][i]) for i,p in enumerate(d['players'])}
A=[]
for y in range(2016,2026):
    L=[(a[2],(a[5] or 0)/70*a[3]*1.7/a[4],b[2]) for i,b in S[y].items() if (a:=S[y-1].get(i)) and a[0]!=b[0] and b[1] and not a[1] and a[2] is not None and b[2] is not None and a[3]>=250 and b[3]>=100]
    n=len(L); 
    for k in (0,1):
        for r,m in enumerate(sorted(L,key=lambda m:m[k])): A.append((k,int(5*r/n),m[2]))
for k,nm in ((0,'by rating'),(1,'by points a game')): print(nm,[(len(x:=[a[2] for a in A if a[0]==k and a[1]==f]),round(sum(x)/len(x),2),round(sum(z>=5 for z in x)/len(x),2)) for f in range(5)])
