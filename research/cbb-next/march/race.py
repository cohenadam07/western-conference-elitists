"""The conference race from the morning of December 29, eight past seasons: projected league wins, places and first place (alone or shared)
against what happened. Uses the runs backtest.py saved."""
import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from backtest import *
L = []
for T in TEST:
    o = pd.read_pickle(f'{OUT}{T}_12-29.pkl'); a = setup(T, f'{T[:4]}-12-29'); cf = a['cf']; o = o[o.index.isin(cf)].copy(); o['conf'] = o.index.map(cf); o['season'] = T
    g = pd.concat([a['played'], a['sched']]); g = g[(g.hc == g.ac) & (g.conf_game == 1)]
    w = {}; n = {}
    for h, v, m in zip(g.home, g.away, g.m):
        n[h] = n.get(h, 0) + 1; n[v] = n.get(v, 0) + 1; k = h if m > 0 else v; w[k] = w.get(k, 0) + 1
    o['lw'] = [w.get(t, 0) for t in o.index]; o['ln'] = [n.get(t, 0) for t in o.index]
    o['r'] = pd.Series(a['st']).reindex(o.index); s = a['played']; s = s[(s.hc == s.ac) & (s.conf_game == 1)]
    o['ln0'] = [((s.home == t) | (s.away == t)).sum() for t in o.index]
    o['gw'] = (o.now_w / (o.now_w + o.now_l)).fillna(.5) if 'now_l' in o else np.nan; L.append(o)
o = pd.concat(L).reset_index(names='team'); o = o[o.ln >= 6]; o = o[o.groupby(['season', 'conf']).lw.transform('size') >= 6]
o['pc'] = o.lw / o.ln; o['top'] = (o.pc >= o.groupby(['season', 'conf']).pc.transform('max') - 1e-9).astype(int); o['place'] = o.groupby(['season', 'conf']).pc.rank(ascending=False)
o['size'] = o.groupby(['season', 'conf']).pc.transform('size')
o['p'] = o.cshare; o['cwp'] = o.cw / o.ln
print(len(o), 'teams', o.groupby(['season', 'conf']).ngroups, 'races; sum of cshare a race', round(o.groupby(['season', 'conf']).p.sum().mean(), 2), 'champions or co-champions a race', round(o.groupby(['season', 'conf']).top.sum().mean(), 2))
q = o[(o.cw - o.lw).abs() < 99]
half = q.ln / 2; rate = q.groupby(['season', 'conf']).r.transform(lambda x: x - x.mean())
from sklearn.linear_model import LinearRegression as LR
b = {}
for T in TEST:
    i = q.season != T; m = LR(fit_intercept=False).fit(rate[i].to_frame(), (q.pc - .5)[i]); b[T] = m.coef_[0]
base = (.5 + rate * q.season.map(b)).clip(.02, .98) * q.ln
print('league wins, typical miss: ours', round((q.cw - q.lw).abs().mean(), 2), '| rating in a straight line', round((base - q.lw).abs().mean(), 2), '| every team .500', round((half - q.lw).abs().mean(), 2), '| the record so far', round((q.gw * q.ln - q.lw).abs().mean(), 2))
print('bias by third of projected', (q.lw - q.cw).groupby(pd.qcut(q.cwp, 5, labels=False)).mean().round(2).tolist())
print('within 1', round(((q.cw - q.lw).abs() <= 1).mean(), 3), 'within 2', round(((q.cw - q.lw).abs() <= 2).mean(), 3), 'within 3', round(((q.cw - q.lw).abs() <= 3).mean(), 3))
print('place: typical miss', round((o.cfin - o.place).abs().mean(), 2), 'places, in leagues of', round(o['size'].mean(), 1))
c = pd.cut(o.p, [-1, .02, .1, .25, .5, .75, 1.01]); print(o.groupby(c, observed=True).agg(n=('p', 'size'), said=('p', 'mean'), won=('top', 'mean')).round(3))
f = o.loc[o.groupby(['season', 'conf']).p.idxmax()]; print('favorite won or shared', int(f.top.sum()), 'of', len(f), 'said', round(f.p.mean(), 3))
f = o.assign(k=o.r).sort_values('k').groupby(['season', 'conf']).tail(1); print('best rating won or shared', int(f.top.sum()), 'of', len(f)); f = o.sort_values(['gw', 'r']).groupby(['season', 'conf']).tail(1); print('best record so far', int(f.top.sum()), 'of', len(f))
# what the page shows: first place with a tie split evenly
o['alone'] = o.top / o.groupby(['season', 'conf']).top.transform('sum'); c = pd.cut(o.cfirst, [-1, .02, .1, .25, .5, .75, 1.01]); print(o.groupby(c, observed=True).agg(n=('cfirst', 'size'), said=('cfirst', 'mean'), won=('alone', 'mean')).round(3))
f = o.loc[o.groupby(['season', 'conf']).cfirst.idxmax()]; print('tie split: favorite said', round(f.cfirst.mean(), 3), 'won', round(f.alone.mean(), 3), '| favorites by season', f.groupby('season').top.mean().round(2).to_dict())
o.to_pickle('/tmp/w/march/race.pkl')
