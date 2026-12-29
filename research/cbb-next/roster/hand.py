"""Cases worked line by line from the page file, no functions from the model: try shares until they add to 5, then add up. Also past teams' ratings read off the site's own files."""
import json,math,gzip
d=json.load(open('roster_builder.json')) if __import__('os').path.exists('roster_builder.json') else json.load(open('/mnt/project-files/cbb-new-analytics/roster/roster_builder.json'))
s=json.load(gzip.open('/home/user/western-conference-elitists/public/cbb/s/2026-27.json.gz')); nm={str(p[0]):p[1] for p in s['players']}
for team,label,drop,add in (('127','Michigan State, all who can be back',None,None),('127','Michigan State without Fears','Jeremy Fears Jr.',None),('164','Rutgers plus Larry Johnson',None,'Larry Johnson')):
    men=[(nm[i],q[2],q[3]) for i,q in d['men'].items() if q[0]==team and q[1] in('Fr','So','Jr') and nm[i]!=drop]; t=d['teams'][team]
    if add: q=[q for i,q in d['men'].items() if nm[i]==add][0]; men.append((add,q[4]+q[5]*t['p']/10+d['conf'][0]*t['c']/10,q[6]+q[7]*t['p']/10+d['conf'][1]*t['c']/10))
    while len(men)<10: men.append(('open spot',d['fill']['r'][0]+d['fill']['r'][1]*t['p'],d['fill']['z'][0]+d['fill']['z'][1]*t['p']))
    a=-6.
    while sum(.95/(1+math.exp(-z-a)) for _,_,z in men)<5: a+=.0001
    tot=sum(.95/(1+math.exp(-z-a))*r for _,r,z in men); print(label,'| men',len(men),'| shares',round(sum(.95/(1+math.exp(-z-a)) for _,_,z in men),3),'| players',round(tot,2),'x',round(d['b'],3),'+ program',t['b'],'=',round(tot*d['b']+t['b'],2))
for y,t,n in (('2024-25','2390','Miami'),('2025-26','2390','Miami'),('2024-25','130','Michigan'),('2025-26','130','Michigan'),('2018-19','58','South Florida'),('2019-20','58','South Florida')): print(y,n,[x['net'] for x in json.load(gzip.open(f'/home/user/western-conference-elitists/public/cbb/teams/{y}.json.gz'))['teams'] if str(x['id'])==t])
