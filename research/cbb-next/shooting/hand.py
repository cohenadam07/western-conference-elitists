"""Hand cases: every step of five men's numbers, from their game lines."""
import daily; o,L3,LF=daily.run('2026-27','2026-12-28'); c=daily.Cf['threes']; P=daily.N.players('2026-27')
for nm in ('Paul McNeil Jr.','Tyler Lundblade','Dallin Hall','Bruce Branch III','Oziyah Sellers'):
    i=P[P.name==nm].id.iloc[0]; h=[]
    for j in (1,2,3):
        s=daily.back('2026-27',j); g=daily.N.logs(s); g=g[g.non_d1==0]; q=g[g.player_id==i]; h.append((int(q.fg3m.sum()),int(q.fg3a.sum()),g.fg3m.sum()/g.fg3a.sum()))
    m,a,p,f,u=o[i]['threes']; mk=[x+n*(L3-l) for x,n,l in h]; top=m+c['last']*mk[0]+c['older']*(mk[1]+mk[2])+c['usual_tries']*u; bot=a+c['last']*h[0][1]+c['older']*(h[1][1]+h[2][1])+c['usual_tries']
    print(f"{nm}: now {m}/{a}; earlier {[x[:2] for x in h]}; usual for him {100*u:.1f}%; ({m}+{c['last']}x{mk[0]:.1f}+{c['older']}x{mk[1]+mk[2]:.1f}+{c['usual_tries']}x{u:.4f})/({bot:.1f}) = {100*top/bot:.2f}% ; the job says {100*p:.2f}%"); assert abs(top/bot-p)<1e-9
