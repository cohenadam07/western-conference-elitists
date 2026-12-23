import sys; sys.path.insert(0,'/tmp/w/src'); from model import *; from talent import cols; from pass2 import blocks; import pickle
d=pd.read_parquet('pass.parquet'); L=pd.read_parquet('passL.parquet'); T=pd.read_parquet('talent2.parquet')
I=pd.concat([pd.read_csv(f'raw/inj_{y}.csv',low_memory=False) for y in range(2016,2027)])
I=I[I.position=='QB']; I['s']=np.where(I.report_status.isin(['Questionable','Doubtful','Probable']),'q',np.where(I.practice_status.fillna('').str.contains('Limited|Did Not')&~I.practice_primary_injury.fillna('').str.contains('Rest|Not Injury',case=False),'l','n'))
I=I[I.s!='n'].drop_duplicates(['season','week','gsis_id']).set_index(['season','week','gsis_id']).s
d['qb_hurt']=I.reindex(pd.MultiIndex.from_frame(d[['season','week','qb']])).values; print(d.qb_hurt.value_counts(dropna=False).to_dict()); d.to_parquet('pass.parquet')
B,K=blocks(d,L); b,k=cols(d,L,T,'qb'); B={**{x:B[x] for x in B if x.startswith('c:')},**b,**{x:B[x] for x in B if not x.startswith('c:')}}; K.update(k)
y=d.qb_epa.values; G=Gram(y-y.mean(),B,d.season,fixed=[k for k in B if k[:2]=='t:' or k in('c:season','c:home field')]); pickle.dump((G,K,y.mean()),open('G3.pkl','wb'),protocol=4)
