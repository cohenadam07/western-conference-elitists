"""What the nightly job would run: nothing is fitted. Reads the site's committed public files (not the Data Room copies) and coefs.json, one man at a time in
plain Python, so it is also the second calculation of real.py. python3 daily.py 2026-27 2026-12-28 real_shooting.json"""
import sys,json,os,math,datetime as dt; sys.dont_write_bytecode=True
sys.path.insert(0,'/home/user/western-conference-elitists/pipeline/college')
import next_data as N; from scipy.stats import beta
HERE=os.path.dirname(os.path.abspath(__file__)); Cf=json.load(open(os.path.join(HERE,'coefs.json'))); KEYS=('fg3m','fg3a','ftm','fta','fga','min'); BIG={'Guard':74.,'Wing':77.5,'Forward':79.5,'Center':82.}
def totals(season,through=None):
    men,lg={},dict.fromkeys(KEYS,0.); g=N.logs(season); g=g[g.non_d1==0]
    if through: g=g[g.date<=through]
    for r in g[['player_id',*KEYS]].itertuples(index=False):
        m=men.setdefault(r.player_id,dict.fromkeys(KEYS,0.)|{'gp':0}); m['gp']+=1
        for k in KEYS: m[k]+=getattr(r,k); lg[k]+=getattr(r,k)
    return men,lg
def back(season,j): y=int(season[:4])-j; return f'{y}-{str(y+1)[2:]}'
def run(season,through):
    now,lg=totals(season,through); past=[totals(back(season,j)) if back(season,j) in N.SEASONS else ({},None) for j in (1,2,3)]; L3,LF=lg['fg3m']/lg['fg3a'],lg['ftm']/lg['fta']; zero=dict.fromkeys(KEYS,0.); out={}
    day=min(max((dt.date.fromisoformat(through)-dt.date(int(season[:4]),12,23)).days,0),59)/30-1; sc=lambda k,v:(v-Cf['scales'][k][0])/Cf['scales'][k][1]
    P=N.players(season); bio={i:(p,c,h,n,t) for i,p,c,h,n,t in zip(P.id,P.pos,P.cls,P.ht,P.name,P.team)}
    for i,a in now.items():
        if i not in bio: continue
        pos,cl,ht,name,team=bio[i]; h=[m.get(i,zero) for m,_ in past]
        w3=lambda k,f=lambda x,j:x: a[k]+.5*h[0][k]+.25*h[1][k]
        mv=lambda j,m,t,l:h[j][m]+(h[j][t]*(l-past[j][1][m]/past[j][1][t]) if past[j][1] else 0.)          # his makes, moved by how the league has moved
        ftn=w3('fta'); ft=(a['ftm']+.5*mv(0,'ftm','fta',LF)+.25*mv(1,'ftm','fta',LF)+15*LF)/(ftn+15)-LF; r3=sc('r3',(w3('fg3a')+3.85)/(w3('fga')+10))
        ht=float(ht) if ht==ht and ht else BIG.get(pos,77.); cl='Sr' if cl=='Gr' else cl
        z=dict(z_ft=sc('ft',ft),z_r3=r3,z_r32=r3*r3,z_mpg=(math.log(a['min']/a['gp']+1)-Cf['mpg'][0])/Cf['mpg'][1],z_ht=sc('ht',ht),fr=cl=='Fr',so=cl=='So',jr=cl=='Jr',day=day,
               z_sm=((a['fg3m']+.5*mv(0,'fg3m','fg3a',L3)+100*L3)/(a['fg3a']+.5*h[0]['fg3a']+100)-L3)/Cf['sm'])
        o=dict(name=name,team=team)
        for lab,m,t,l in (('threes','fg3m','fg3a',L3),('free_throws','ftm','fta',LF)):
            c=Cf[lab]; usual=min(max(l+c['base']+sum(b*z[k] for k,b in c['line'].items()),.02),.98); n=a[t]+c['last']*h[0][t]+c['older']*(h[1][t]+h[2][t])+c['usual_tries']
            p=min(max((a[m]+c['last']*mv(0,m,t,l)+c['older']*(mv(1,m,t,l)+mv(2,m,t,l))+c['usual_tries']*usual)/n,.01),.99); f=1/(1/(c['sure'][0]*n)+c['sure'][1]); o[lab]=(int(a[m]),int(a[t]),p,f,usual)
        out[i]=o
    return out,L3,LF
if __name__=='__main__':
    s,d,f=sys.argv[1:4]; out,L3,LF=run(s,d); rows=[]
    for i,o in out.items():
        r=[i,o['team']]; k=False
        for lab,lo in (('threes',20),('free_throws',15)):
            m,a,p,ph,u=o[lab]; ok=a>=lo; k|=ok; q=beta.ppf([.1,.9],p*ph,(1-p)*ph) if ok else None; r+=[m,a]+([round(100*x,1) for x in (p,*q,*([u] if lab=='threes' else []))] if ok else [None]*(4 if lab=='threes' else 3))
        if k: rows.append(r)
    rows.sort(key=lambda r:(-(r[4] or 0),r[0])); doc=dict(season=s,through=d,league=dict(threes=round(100*L3,1),free_throws=round(100*LF,1)),floor=dict(threes=20,free_throws=15),games='against D1 teams only',cols=['id','team']+['three_'+b for b in ('made','tries','real','low','high','usual_for_him')]+['ft_'+b for b in ('made','tries','real','low','high')],players=rows)
    json.dump(doc,open(f,'w'),separators=(',',':')); import gzip; print(len(rows),'men',os.path.getsize(f),'bytes, gzipped',len(gzip.compress(open(f,'rb').read())))
