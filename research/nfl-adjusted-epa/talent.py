import sys; sys.path.insert(0,'/tmp/w/src'); from model import *
def table():
    c=pd.read_parquet('/tmp/w/raw/contracts.parquet',columns=['gsis_id','year_signed','apy_cap_pct','years']).dropna(subset=['gsis_id']); c=c[c.year_signed>2005]
    c=c.groupby(['gsis_id','year_signed'],as_index=False).apy_cap_pct.max().sort_values('year_signed')
    p=pd.read_csv('/tmp/w/raw/players.csv',low_memory=False)[['gsis_id','position','draft_year','draft_pick','rookie_season','birth_date']].dropna(subset=['gsis_id']).drop_duplicates('gsis_id')
    reg=[]; 
    for y in range(2006,2027):
        r=pd.read_csv(f'/tmp/w/raw/reg_{y}.csv',low_memory=False,usecols=lambda k:k in('player_id','season','games','receiving_yards','targets','receiving_epa')); r['season']=y; reg.append(r)
    reg=pd.concat(reg).groupby(['player_id','season'],as_index=False).sum()
    sn=[]
    for y in range(2013,2027):
        s=pd.read_csv(f'/tmp/w/raw/snaps_{y}.csv'); s['gsis_id']=s.pfr_player_id.map(P2G); s['sh']=s[['offense_pct','defense_pct']].max(axis=1); sn.append(s.groupby('gsis_id').agg(sh=('sh','mean'),g=('sh','size')).reset_index().assign(season=y))
    sn=pd.concat(sn); sn['sv']=sn.sh*sn.g/17
    out=[]
    for y in range(2013,2027):
        t=p.copy(); t['season']=y; k=c[c.year_signed<=y].groupby('gsis_id').apy_cap_pct.last(); t['pay']=t.gsis_id.map(k).fillna(0)
        exp=(y-t.rookie_season.fillna(1990)).clip(0,20); t['exp']=exp
        t['draft']=np.where((exp<5),np.exp(-(t.draft_pick.fillna(260)-1)/40.),0.); t['rook']=(exp==0).astype(float)
        def lag(df,col,w=(1,.6,.35)):
            a=0;b=0
            for j,q in enumerate(w,1):
                m=df[df.season==y-j].set_index(df.columns[0] if 'player_id' in df else 'gsis_id'); 
                a=a+t.gsis_id.map(m[col]).fillna(0)*q; b=b+t.gsis_id.map(m['games' if 'games' in m else 'g']).notna()*q
            return a,b
        ry,g=lag(reg,'receiving_yards'); gm_,_=lag(reg,'games'); re,_=lag(reg,'receiving_epa'); tg,_=lag(reg,'targets')
        t['ypg']=ry/(gm_+6); t['rept']=re/(tg+60); sv,_=lag(sn,'sv'); t['psnap']=sv/2
        out.append(t)
    return pd.concat(out)[['gsis_id','season','position','pay','draft','rook','tshare','rate','psnap','exp']]
def cols(d,L,T,qb=False):
    n=len(d); L=L.copy(); L['season']=d.season.values[L.row]; M=L.merge(T,left_on=['p','season'],right_on=['gsis_id','season'],how='left').fillna({k:0 for k in('prate','pay','draft','rook','tshare','rate','psnap')})
    B={};K={}
    def s(m,c): return np.bincount(M.row[m],M.w[m]*M[c][m],minlength=n)
    for nm,m,cs in (('t:SK',(M.side==0)&(M.g=='SK'),['pay','draft','rook','tshare','rate','psnap']),('t:OL',(M.side==0)&(M.g=='OL'),['pay','draft','rook','psnap','prate']),('t:D',(M.side==1),['pay','draft','rook','psnap'])):
        X=np.column_stack([s(m,c) for c in cs]); X=(X-X.mean(0))/X.std(0); B[nm]=sp.csr_matrix(X); K[nm]=cs
    if qb:
        q=pd.DataFrame({'gsis_id':(d.qb if qb=='qb' else d.qbf).values,'season':d.season.values}).merge(T,on=['gsis_id','season'],how='left').fillna(0); X=q[['pay','draft','rook','psnap']].values.astype(float); X=(X-X.mean(0))/X.std(0); B['t:QB']=sp.csr_matrix(X); K['t:QB']=['pay','draft','rook','psnap']
    return B,K
if __name__=='__main__':
    T=table(); T.to_parquet('/tmp/w/talent.parquet'); print(T[(T.season==2025)&T.gsis_id.map(NAME).isin(['Davante Adams','Penei Sewell',"Ja'Marr Chase",'Malik Nabers'])].assign(n=lambda x:x.gsis_id.map(NAME)).to_string())
