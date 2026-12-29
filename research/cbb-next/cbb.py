"""Shared loader for tonight's college studies. import sys; sys.path.insert(0,'/tmp/w/lib'); import cbb"""
import gzip,json,glob,os,functools
import pandas as pd, numpy as np
REPO='/home/user/western-conference-elitists/'; D='/tmp/w/data/'
SEASONS=['2009-10','2010-11','2013-14','2014-15','2015-16','2016-17','2017-18','2018-19','2019-20','2020-21','2021-22','2022-23','2023-24','2024-25','2025-26','2026-27']
def J(p): return json.load(gzip.open(REPO+'public/cbb/'+p+'.json.gz'))
def table(name,seasons=None,columns=None):
    """a Data Room table: games, player_games, possessions, units, coaching_stints, coaching_games, coaching_programs, coaching_roster_moves, player_seasons, pro_links ..."""
    fs=[f for f in sorted(glob.glob(D+name+'/*.parquet')) if seasons is None or os.path.basename(f)[:-8] in seasons]
    d=pd.concat([pd.read_parquet(f,columns=columns) for f in fs],ignore_index=True)
    if 'date' in d: d['date']=pd.to_datetime(d['date'])
    return d
@functools.lru_cache(None)
def players(season,kind='a'):
    """One row a player-season from the site's own table: bio columns, every stat (adjusted where there is one, else raw; kind='r' raw), samples as n_*.
    prtg/prtg_o/prtg_d = player rating (points per 100 over an average D1 player). pts etc are per possession fractions."""
    d=J('s/'+season); o=pd.DataFrame(d['players'],columns=d['cols']); o['season']=season
    x={k:(v.get(kind) or v['r']) for k,v in d['values'].items()}
    x.update({'S_'+k:v for k,v in d['samples'].items()})
    return pd.concat([o,pd.DataFrame(x)],axis=1)
def teams(season):
    d=J('teams/'+season); t=pd.DataFrame(d['teams']); t['season']=season; return t
