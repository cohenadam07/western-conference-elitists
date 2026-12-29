import gzip,json,os,urllib.request,concurrent.futures as cf
p=json.load(gzip.open('public/dataroom/parquet.json.gz'))
R='https://github.com/cohenadam07/western-conference-elitists/releases/download/'
jobs=[]
for k,v in p['tables'].items():
    if not k.startswith('cbb') : continue
    os.makedirs('/tmp/w/data/'+k[4:],exist_ok=True)
    for s,x in v['seasons'].items():
        a=x.get('asset') or f"cbb-{k[4:]}-{s}.{x['file_sha256'][:12]}.parquet"
        jobs.append((k,s,a,[x.get('release') or 'dataroom','dataroom-4','dataroom-2','dataroom-3']))
def go(j):
    k,s,a,rels=j; out=f'/tmp/w/data/{k[4:]}/{s}.parquet'
    if os.path.exists(out): return
    e=None
    for r in rels:
        try:
            b=urllib.request.urlopen(R+r+'/'+a,timeout=60).read(); open(out,'wb').write(b); return
        except Exception as x: e=x
    return (k,s,a,str(e))
with cf.ThreadPoolExecutor(8) as ex: bad=[b for b in ex.map(go,jobs) if b]
print(len(jobs),'jobs; bad',len(bad),bad[:5])
