"""The runs both ideas read: every past season from the morning of Dec 29 (settings from earlier seasons only) and this season."""
from simx import *; import pickle,time
import backtest as BT, now as NOW
def main(which):
    X=pd.read_pickle('/tmp/w/march/ahead.pkl'); params=S['params']
    for T in which:
        t=time.time()
        if T=='now':
            for part in range(int(os.environ.get('PARTS',5))):
                p=f'{W}now_{part}.pkl'
                if os.path.exists(p): continue
                r=run(params('2026-27',X),20000,NOW.inputs(),seed=101+part); pickle.dump(r.__dict__,open(p,'wb')); print(p,round(time.time()-t),'s',flush=True)
            continue
        p=f'{W}bt_{T}.pkl'
        if os.path.exists(p): continue
        a=BT.setup(T,f'{T[:4]}-12-29'); r=run(params(T,X),int(os.environ.get('N',10000)),a,seed=7); pickle.dump(r.__dict__,open(p,'wb'))
        o=pd.read_pickle(f'/tmp/w/march/bt/{T}_12-29.pkl').reindex(r.ids); m=bits(r.inn).mean(1); print(T,r.N,'runs; against round one: r',round(np.corrcoef(m,o.inn)[0,1],4),'largest gap',round(np.abs(m-o.inn).max(),3),round(time.time()-t),'s',flush=True)
if __name__=='__main__': main(sys.argv[1:] or BT.TEST+['now'])
