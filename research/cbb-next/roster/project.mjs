// Next season's team rating from a roster. d: roster_builder.json. men: player ids, and signees {type:'fr'|'juco'|'intl', rank}.
// -> {net, lo, hi, men:[{id, rating, share, part}], open}. Shares add up to 5 (share x 40 = minutes a game).
export function project(d, team, men) {
  const T = d.teams[team], p = T.p / 10, c = T.c / 10, L = [], bit = (a, x) => a[0] + a[1] * p + a[2] * c + (a[3] + a[4] * p) * x + a[5] * Math.max(x - 2.6, 0);
  for (const m of men) {
    if (typeof m === 'object') {                                  // a newcomer: what men of his kind and ranking did at a school like this
      const s = d.signee[m.type], x = m.rank ? Math.log(700 / Math.min(Math.max(m.rank, 1), 700)) : 0, r = bit(s.r, x);
      L.push({ id: m, rating: r, v: m.type === 'fr' ? r + d.star * Math.max(r, 0) : r, z: bit(s.z, x) });
    } else {
      const q = d.men[m];                                         // [team, class, stay rating, stay score, move rating, x p, move score, x p]
      const r = q[0] === team ? q[2] : q[4] + q[5] * p + d.conf[0] * c, z = q[0] === team ? q[3] : q[6] + q[7] * p + d.conf[1] * c;
      L.push({ id: m, rating: r, v: r, z });
    }
  }
  const open = Math.max(d.fill.n - L.length, 0), spot = b => b[0] + b[1] * T.p + b[2] * T.c + b[3] * Math.max(T.p - 10, 0), r = spot(d.fill.r);      // an open spot: the kind of man a team this good, in a league this good, gets
  for (let i = 0; i < open; i++) L.push({ id: null, rating: r, v: r, z: spot(d.fill.z) });
  let lo = -40, hi = 40, a = 0; const sh = z => d.cap / (1 + Math.exp(-(z + a)));
  for (let i = 0; i < 60; i++) { a = (lo + hi) / 2; L.reduce((t, m) => t + sh(m.z), 0) < 5 ? lo = a : hi = a; }
  let S = 0; for (const m of L) { m.share = sh(m.z); m.part = d.b * m.share * m.v; S += m.part; }
  const net = T.b + S, w = d.range[Math.min(open, d.range.length - 1)];
  return { net, lo: net + w[0], hi: net + w[1], open, men: L.sort((x, y) => y.share - x.share) };
}
