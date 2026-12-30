"""Round two's page files (public/cbb/next/), packed from stakes/ and classes/ in /mnt/project-files/cbb-new-analytics. Numbers are copied, never changed.
wins, big-games, risers and portal change every day in season; freshmen-past and recruits once a year."""
import gzip,json,os
S='/mnt/project-files/cbb-new-analytics/'; O=os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','..','public','cbb','next','')
J=lambda f: json.load(open(S+f))
def put(n,d):
    b=json.dumps(d,separators=(',',':'),ensure_ascii=False).encode(); open(O+n+'.json.gz','wb').write(gzip.compress(b,9,mtime=0)); print(n,os.path.getsize(O+n+'.json.gz')//1024,'KB')
w=J('stakes/wins-needed.json'); T=w['season']; put('wins',{k:(int(w[k]) if k=='runs' else w[k]) for k in ('season','through','runs','teams')})
b=J('stakes/big-games.json'); put('big-games',dict(season=T,through=b['through'],window=b['window'],runs=int(b['runs']),cols=b['cols'],field=b['field'][:40],league=b['league'][:40],team_cols=b['team_cols'],teams={k:v['field'] for k,v in b['teams'].items()}))
f=J('classes/freshmen.json'); m=J('classes/most_improved.json'); cl=f['classes']; now=cl.pop(T)
put('risers',dict(season=T,through=f['through'],fresh=dict(cols=f['cols'],of=now['of'],players=now['players']),improved=dict(cols=m['cols'],of=m['seasons'][T]['of'],players=m['seasons'][T]['players'])))
put('freshmen-past',dict(cols=f['cols'],classes=cl))
r=J('classes/recruit_worth.json'); put('recruits',{k:r[k] for k in ('through','freshman_year_classes','career_classes','bands')})
p=J('classes/portal_classes.json'); put('portal',dict(season=T,through=p['through'],men_cols=p['men_cols'],teams=p['seasons'][T]))
