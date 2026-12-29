// What his line would be somewhere else. doc.parts: [[weight, numbers learned on lines as they stood at that date]], one or two dates. now.prtg: the rating he is on pace for.
// p: {pos, ht, cls, league, team, share, now, n, before, n_before}; to: {league, team} (ratings, points per 100)
const dot=(a,b)=>a.reduce((s,x,i)=>s+x*b[i],0), num=x=>typeof x==='number'&&isFinite(x);
export function translate(doc,p,to,move=1){
  const all={};
  for(const [w,S] of doc.parts){ const o=one(S,p,to,move); for(const s in o) all[s]=o[s].map((v,i)=>(all[s]?.[i]||0)+w*v); }
  return all;
}
function one(S,p,to,move){
  const P=['Wing','Forward','Center'].map(k=>p.pos===k?1:0), h=((num(p.ht)?p.ht:77)-77)/3, c0=p.cls==='Fr'?1:0, c1=p.cls==='So'?1:0;
  const C0=p.league/10, T0=(p.team-p.league)/10, C1=to.league/10, T1=((to.team??to.league)-to.league)/10, who=[1,...P,h,c0,c1,C0,T0], dC=C1-C0, dT=T1-T0;
  const pull=(s,q,sm)=>{const n=num(p.now[s])?(p.n[sm]||0):0, nb=num(p.before?.[s])?(p.n_before[sm]||0)*q.w:0;
    return (n*(p.now[s]||0)+nb*(p.before?.[s]||0)+q.k*dot(q.mu,who))/(n+nb+q.k)};
  const r=pull('prtg',S._rating,'poss'), out={};
  for(const s in S){ if(s[0]==='_')continue; const q=S[s], m=pull(s,q,q.sample);
    const x=[1,m,...P,h,c0,c1,C0,T0,p.share,...(s==='prtg'?[]:[r]),move,move*m,0,dC,dT,move*dC,move*dT,move*dC*m,move*dT*m], y=dot(q.b,x);
    const sd=Math.max(q.floor,dot(q.rng,[1,y,1/Math.sqrt((p.n[q.sample]||0)+20),Math.abs(dC)])), [a,b]=q.lim||[-99,199], c=v=>Math.min(b,Math.max(a,v));
    out[s]=[c(y),c(y+q.q[0]*sd),c(y+q.q[1]*sd)]; }
  return out;
}
