"""A, step 2. The real percentage: (makes so far + w x earlier seasons' makes + k x what a shooter like him usually makes) / the same in attempts.
What a shooter like him makes is a line on his free throws, how often he shoots threes, his height and class. Fitted by the makes still to come, on earlier seasons."""
import os, numpy as np, pandas as pd
from scipy.optimize import minimize
from scipy.special import gammaln, betaln
W=os.environ.get('CBB_SHOOTING','/tmp/w/shooting/'); SH=dict(ft=(0,.08),r3=(.40,.20),v3=(5.,2.6),ht=(77.,3.3))
G={'Fr':'fr','So':'so','Jr':'jr','Sr':'sr','Gr':'sr'}
def side(d,t):
    """t='3': threes; t='f': free throws -> makes, attempts now; earlier; to come; league"""
    m,a,q,l=(('fg3m','fg3a','p3','lg3') if t=='3' else ('ftm','fta','pf','lgf')); return m,a,q,l
def feats(d):
    d=d.copy(); w=.5
    fa=d.fta+w*d.pfa1+w**2*d.pfa2; fm=d.ftm+w*d.pfm1+w**2*d.pfm2; d['ftn']=fa; d['ft']=(fm+15*d.lgf)/(fa+15)-d.lgf            # free throws, pulled
    A=d.fga+w*d.fga1+w**2*d.fga2; T=d.fg3a+w*d.p3a1+w**2*d.p3a2; M=d['min']+w*d.min1+w**2*d.min2
    d['r3']=(T+10*.385)/(A+10); d['v3']=40*(T+20*.105)/(M+20); d['sm']=(d.fg3m+w*d.p3m1+100*d.lg3)/(d.fg3a+w*d.p3a1+100)-d.lg3      # threes, pulled (for free throws)
    d['ht']=d.height_in.astype(float).fillna(d.pos.map({'Guard':74.,'Wing':77.5,'Forward':79.5,'Center':82.})).fillna(77.)
    c=d['class'].map(G); d['fr'],d['so'],d['jr']=[(c==k)*1. for k in ('fr','so','jr')]; d['big']=d.pos.isin(['Center','Forward'])*1.; d['guard']=(d.pos=='Guard')*1.
    for k,(m,s) in SH.items(): d['z_'+k]=(d[k]-m)/s
    d['z_mpg']=(np.log(d['min']/d.gp+1)-3.)/.45; d['day']=d.cut.map(dict(dec=0.,jan=28.,feb=59.,end=59.)).astype(float)/30-1 if 'days' not in d else d.days/30-1      # days since Dec 23
    d['z_r32']=d.z_r3**2; d['z_sm']=d.sm/.03; d['z_fth']=d.z_ft*d.z_r3; return d
X3=['z_ft','z_r3','z_mpg','fr','day']; XF=['z_sm','z_r3','z_r32','z_ht','z_mpg','fr','so','jr','day']     # chosen on 2017-18 to 2020-21 (choose_a.py)
def arrays(d,t):
    m,a,q,l=side(d,t); return [d[c].values.astype(float) for c in (m,a,q+'m1',q+'a1',q+'m2',q+'a2',q+'m3',q+'a3','r_'+m,'r_'+a,l)]
def mean(th,d,t,X):
    m,a,m1,a1,m2,a2,m3,a3,_,_,l=arrays(d,t); w1,w2,k=np.exp(th[0]),np.exp(th[1]),np.exp(th[2]); mu=l+th[3]+d[X].values@th[4:]
    mu=np.clip(mu,.02,.98); n=a+w1*a1+w2*(a2+a3)+k; return np.clip((m+w1*m1+w2*(m2+m3)+k*mu)/n,.01,.99),n,mu
def nll(p,M,A): return -(M*np.log(p)+(A-M)*np.log(1-p)).sum()
def fit(d,t,X,start=None):
    M,A=arrays(d,t)[8:10]; K=A.sum()
    th0=np.r_[np.log(.6),np.log(.3),np.log(100. if t=='3' else 15.),np.zeros(1+len(X))] if start is None else start
    f=lambda th: 1e4*nll(mean(th,d,t,X)[0],M,A)/K+.5*1e-4*((th[:3]-th0[:3])**2).sum()
    r=minimize(f,th0,method='L-BFGS-B',options=dict(maxiter=400,ftol=1e-13,gtol=1e-7)); return r.x
def bb(M,A,p,phi): return gammaln(A+1)-gammaln(M+1)-gammaln(A-M+1)+betaln(M+p*phi,A-M+(1-p)*phi)-betaln(p*phi,(1-p)*phi)
def fit_phi(d,t,X,th):
    """how sure: beta with precision 1/(1/(c n) + e). c: what an effective attempt is worth, e: how much a man changes"""
    p,n,_=mean(th,d,t,X); M,A=arrays(d,t)[8:10]; k=A>0
    f=lambda z:-bb(M[k],A[k],p[k],1/(1/(np.exp(z[0])*n[k])+np.exp(z[1]))).mean(); r=minimize(f,[0.,np.log(.0005)],method='Nelder-Mead',options=dict(xatol=1e-4,fatol=1e-9)); return np.exp(r.x)
def phi(ce,n): return 1/(1/(ce[0]*n)+ce[1])
