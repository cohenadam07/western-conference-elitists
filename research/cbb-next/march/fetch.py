"""Remaining 2026-27 schedule, conference membership and late-December AP polls from ESPN's open core feed.
Gentle: 4 requests a second at most, every answer kept on disk in /tmp/w/march. No keys. ~2,900 requests the first time, 0 after."""
import json, os, re, time, urllib.request, sys, threading, concurrent.futures as cf
W='/tmp/w/march/'; B='https://sports.core.api.espn.com/v2/sports/basketball/leagues/mens-college-basketball'
os.makedirs(W+'ev',exist_ok=True); lock=threading.Lock(); last=[0.]; n=[0]
def get(url,path):
    if os.path.exists(path): return json.load(open(path))
    for k in range(4):
        with lock:
            time.sleep(max(0,last[0]+.25-time.time())); last[0]=time.time(); n[0]+=1
        try:
            b=urllib.request.urlopen(url.replace('http://','https://'),timeout=30).read(); open(path,'wb').write(b); return json.loads(b)
        except Exception as e: err=e; time.sleep(2*(k+1))
    print('failed',url,err); return None
ids=lambda d:[re.search(r'/(\d+)\?',i['$ref']).group(1) for i in d['items']]
def main():
    g=get(B+'/seasons/2027/types/2/groups/50/children?limit=60',W+'groups.json'); conf={}
    for c in ids(g):
        i=get(f'{B}/seasons/2027/types/2/groups/{c}',f'{W}g{c}.json'); t=get(f'{B}/seasons/2027/types/2/groups/{c}/teams?limit=60',f'{W}gt{c}.json')
        conf[c]=dict(name=i.get('shortName') or i['name'],teams=ids(t))
    json.dump(conf,open(W+'conf27.json','w')); print({v['name']:len(v['teams']) for v in conf.values()})
    for y in list(range(2010,2028)):
        for w in (7,8): get(f'{B}/seasons/{y}/types/2/weeks/{w}/rankings/1',f'{W}ap{y}_{w}.json')
    ev=[]
    for a,b in (('20261224','20261228'),('20261229','20270115'),('20270116','20270131'),('20270201','20270214'),('20270215','20270228'),('20270301','20270316')):
        d=get(f'{B}/events?dates={a}-{b}&groups=50&limit=1000',f'{W}l{a}.json'); assert d['pageCount']==1,d['count']; ev+=ids(d)
    print(len(ev),'events'); os.makedirs(W+'ev',exist_ok=True)
    def one(e):
        d=get(f'{B}/events/{e}',f'{W}ev/{e}.json')
        if not d: return
        c=d['competitions'][0]; s={x['homeAway']:x['id'] for x in c['competitors']}
        return dict(gid=e,start=d['date'],home=s.get('home'),away=s.get('away'),neutral=int(bool(c['neutralSite'])),conf=int(bool(c.get('conferenceCompetition'))),note=' '.join(x.get('headline') or '' for x in c.get('notes') or []))
    with cf.ThreadPoolExecutor(4) as ex: r=[x for x in ex.map(one,ev) if x]
    json.dump(r,open(W+'sched27.json','w')); print(len(r),'games saved;',n[0],'requests')
main()
