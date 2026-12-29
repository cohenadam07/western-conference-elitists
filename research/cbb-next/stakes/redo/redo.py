"""The study's own scoring code on another folder of runs: python3 redo.py old|new"""
import sys,os; os.environ.update(OMP_NUM_THREADS='1'); sys.dont_write_bytecode=True
R='/home/user/western-conference-elitists/research/cbb-next/'; new=sys.argv[1]=='new'; what=sys.argv[2]; O='/tmp/nightly/redo/' + ('' if new else 'old/'); os.makedirs(O,exist_ok=True)
sys.path[:0]=[R+'stakes',R+'march','/tmp/w/lib']
if what=='score':
    s=open(R+'march/score.py').read(); assert s.count('{OUT}')==2
    s=s.replace("read_pickle(f'{OUT}","read_pickle(f'"+(O if new else '/tmp/w/march/bt/')).replace("to_pickle(f'{OUT}",f"to_pickle(f'{O}"); exec(compile(s,R+'march/score.py','exec'),{'__name__':'__main__','__file__':R+'march/score.py'})
else:
    import simx; simx.W=O
    if not new:
        for f in os.listdir('/tmp/w/stakes'):
            if f.startswith('bt_') and not os.path.exists(O+f): os.symlink('/tmp/w/stakes/'+f,O+f)
    if what=='need': exec(compile(open(R+'stakes/need.py').read(),R+'stakes/need.py','exec'),{'__name__':'__main__','__file__':R+'stakes/need.py'})
    else: exec(compile(open(R+'stakes/stakes.py').read(),R+'stakes/stakes.py','exec'),{'__name__':'__main__','__file__':R+'stakes/stakes.py'})
