import gzip,json,os,urllib.request
p=json.load(gzip.open('/home/user/western-conference-elitists/public/dataroom/parquet.json.gz'))
print([k for k in p['tables'] if k.startswith('nba')])
R='https://github.com/cohenadam07/western-conference-elitists/releases/download/'
os.makedirs('/tmp/w/nba',exist_ok=True)
for t in ['nba.player_games','nba-player_games','nba_player_games']:
  if t in p['tables']:
    for s,x in p['tables'][t]['seasons'].items():
        if s<'2009-10': continue
        a=f"nba-player_games-{s}.parquet" if s!="2026-27" else x["asset"]
        out=f'/tmp/w/nba/{s}.parquet'
        if os.path.exists(out): continue
        ok=None
        for r in [x.get('release') or 'dataroom','dataroom','dataroom-2','dataroom-3','dataroom-4']:
            try: open(out,'wb').write(urllib.request.urlopen(R+r+'/'+a,timeout=60).read()); ok=1; break
            except Exception as e: err=e; 
        if not ok: print(s,a,err); os.path.exists(out) and os.remove(out)
