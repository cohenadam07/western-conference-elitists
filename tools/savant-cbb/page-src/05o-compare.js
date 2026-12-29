/* ---------- compare ---------- */
/* Any two player seasons since 2009-10: two men, or one man against himself (Adam, Dec 29, 2026). The address holds both,
   #compare/<id>/<season>/<id>/<season>, so a comparison can be shared. From the tab it opens on the two best ratings now; from a
   player's page, on him and his own last season, or the best man at his position if this is his first. */
function cmpHref(a,b){return '#compare/'+[a.id,a.s,b.id,b.s].map(encodeURIComponent).join('/');}
function shardOf(id){return load('p/'+String(id).slice(-2)+'.json').then(function(c){return c[id]||null;},function(){return null;});}
function vCompare(ida,sa,idb,sb){
  var side=function(id,s){return id?shardOf(id).then(function(car){if(!car)return null;var h=car.r.map(function(r){return r.s;});return {id:String(id),car:car,have:h,s:h.indexOf(s)>=0?s:h[h.length-1]};}):Promise.resolve(null);};
  return Promise.all([side(ida,sa),side(idb,sb)]).then(function(x){
    var A=x[0],B=x[1];
    if(A&&!B){var k=A.have.indexOf(A.s),o=A.have[k-1]||A.have[k+1];if(o)B={id:A.id,car:A.car,have:A.have,s:o};}
    if(A&&B)return [A,B];
    var sn=A?A.s:S.season;
    return load('s/'+sn+'.json').then(function(d){
      var P=d.players,rt=d.values.prtg&&d.values.prtg.r||[],me=A&&P.filter(function(p){return p[C.id]===A.id;})[0],q=[];
      P.forEach(function(p,i){if(p[C.qual]&&(!A||p[C.id]!==A.id)&&(!me||!me[C.pos]||p[C.pos]===me[C.pos])&&(!rt.length||M.rated(d,i,'prtg')))q.push(i);});
      q.sort(function(a,b){return (M.ok(rt[b])?rt[b]:-99)-(M.ok(rt[a])?rt[a]:-99);});
      return Promise.all([A||side(P[q[0]][C.id],sn),B||side(P[q[A?0:1]][C.id],sn)]);
    });
  }).then(function(x){return Promise.all([x[0],x[1],load('s/'+x[0].s+'.json'),load('s/'+x[1].s+'.json')]);}).then(function(a){
    var X=[a[0],a[1]],same=X[0].id===X[1].id,twin=same&&X[0].s===X[1].s;
    X.forEach(function(x,k){x.d=a[2+k];x.i=x.d.players.findIndex(function(p){return p[C.id]===x.id;});x.p=x.d.players[x.i];x.R=statRows(x.d,x.i,{poolName:'pos',adj:S.adj,gt:S.gt,per:S.per});x.at=M.places(x.d)(x.i);x.name=x.p[C.name];});
    S.cmp=X.map(function(x){return {id:x.id,s:x.s};});
    var tag=same?[shortSn(X[0].s),shortSn(X[1].s)]:[ini(X[0].name),ini(X[1].name)];if(!same&&tag[0]===tag[1])tag=X.map(function(x){return M.surname(x.name).slice(0,3).toUpperCase();});
    var who=same?[X[0].s,X[1].s]:X.map(function(x){return M.surname(x.name);});if(!same&&who[0]===who[1])who=X.map(function(x){return x.name;});
    document.body.dataset.list=1;
    var h='<div class="ap wide">'+backFromCard()+'<header class="lhd gls"><h1>Compare</h1><p>Any two player seasons since 2009-10, or one player against his own past.</p></header><div class="csides">'+X.map(function(x,k){
      return '<section class="lst cside"><div class="lens" aria-hidden="true"><i></i></div><a class="csw" href="#player-'+esc(x.id)+'/'+esc(x.s)+'">'+photo(x.p)+'<span><b>'+esc(x.name)+'</b><small>'+whoMeta(x.p)+'</small></span></a><div class="flt">'+seasonPick('cs'+k,x.have.slice().reverse(),x.s)+'<span class="cq"><label class="vh" for="cq'+k+'">Change this player</label><input type="search" id="cq'+k+'" data-cq="'+k+'" placeholder="Change player" autocomplete="off"><ul class="results" hidden></ul></span></div></section>';}).join('')+'</div>';
    /* quick picks: his own other seasons, then the best man at his position */
    var self=X[0].have.filter(function(s){return s!==X[0].s&&!(same&&s===X[1].s);}).reverse().slice(0,4).map(function(s){return '<a class="cap" href="'+cmpHref(X[0],{id:X[0].id,s:s})+'">His '+esc(s)+'</a>';});
    var Q=M.positionSeasons(X[0].d),b1=Q&&Q.rows.filter(function(r){return r.pos===X[0].p[C.pos]&&X[0].d.players[r.i][C.id]!==X[0].id;})[0],bp=b1&&X[0].d.players[b1.i];
    if(bp&&bp[C.id]!==X[1].id)self.push('<a class="cap" href="'+cmpHref(X[0],{id:bp[C.id],s:X[0].s})+'">'+esc(bp[C.name])+', '+(b1.posRank===1?'the top ':'No. '+b1.posRank+' ')+esc(b1.pos.toLowerCase())+'</a>');
    if(!same)self.push('<a class="cap" href="'+cmpHref(X[1],X[0])+'">Swap sides</a>');
    if(self.length)h+='<p class="cquick"><span>'+esc(M.surname(X[0].name))+' against</span>'+self.join('')+'</p>';
    if(twin)return {html:h+'<section class="card full">'+empty('That is the same season twice. Pick another season or another player on either side.')+'</section></div>',cur:'compare'};
    /* headline numbers */
    var HL=[['prtg','Player rating'],['value','Savant value'],['pts','Points / '+S.per],['ts','True shooting'],['usg','Usage'],['rapm','RAPM']],cell=function(x,k){var r=x.R[k],q=k==='prtg'?x.at.rating:k==='value'?x.at.top:null;return r.tracked&&!r.low?'<b>'+esc(r.shown)+'</b><small>'+(q?'No. '+n0(q.rank)+' in D1':r.pct!=null&&k!=='prtg'&&k!=='value'?ord(r.pct)+' percentile':'Not ranked')+'</small>':'<b>—</b><small>'+esc(r.low?'low sample':r.reason||'')+'</small>';};
    h+='<section class="card full"><div class="hd"><h2>Side by side</h2><span class="meta keep">Tap a number to see what it is</span></div><div class="chl"><div class="ch chh"><span>'+esc(who[0])+'</span><span></span><span>'+esc(who[1])+'</span></div>'+HL.map(function(k){var r=X.map(function(x){return x.R[k[0]];}),ok=r[0].tracked&&r[1].tracked&&!r[0].low&&!r[1].low&&k[0]!=='usg',w=ok?(r[0].value>r[1].value?0:r[1].value>r[0].value?1:-1):-1;return exRow(k[0],'ch','<span class="'+(w===0?'win':'')+'">'+cell(X[0],k[0])+'</span><span class="chn"><span class="xn">'+k[1]+'</span></span><span class="'+(w===1?'win':'')+'">'+cell(X[1],k[0])+'</span>');}).join('')
      +'<div class="ch"><span>'+X.map(function(x){return '<b>'+num(x.p[C.min]/Math.max(1,x.p[C.gp]))+'</b><small>'+x.p[C.gp]+' games</small>';}).join('</span><span class="chn">Minutes a game</span><span>')+'</span></div></div></section>';
    /* biggest gaps, settled numbers only */
    var gaps=REG.stats.filter(function(s){var r=X.map(function(x){return x.R[s.key];});return s.kind==='skill'&&s.group!=='Impact'&&r.every(function(q){return q.pct!=null&&!q.settling;});}).map(function(s){return {s:s,g:X[0].R[s.key].pct-X[1].R[s.key].pct};}).filter(function(x){return Math.abs(x.g)>=10;});
    var ahead=[0,1].map(function(k){return gaps.filter(function(x){return k?x.g<0:x.g>0;}).sort(function(a,b){return Math.abs(b.g)-Math.abs(a.g);}).slice(0,4);});
    if(gaps.length)h+='<div class="cols two">'+[0,1].map(function(k){return '<section class="card"><div class="hd"><h2>'+(same?'Better in '+esc(who[k]):esc(who[k])+' is better at')+'</h2></div>'+(ahead[k].length?'<ul class="gapl">'+ahead[k].map(function(x){return '<li><span>'+esc(x.s.label)+'</span><b>'+esc(X[k].R[x.s.key].shown)+'</b><small>to '+esc(X[1-k].R[x.s.key].shown)+'</small></li>';}).join('')+'</ul>':empty('Nothing by 10 percentile spots or more.'))+'</section>';}).join('')+'</div>';
    /* every percentile */
    h+='<section class="card full"><div class="hd"><h2>Every percentile</h2><span class="meta keep">Each against D1 players at his position in his own season'+(S.adj?', opponent adjusted where the stat has it':', not adjusted for opponents')+'</span></div><div class="ctrls">'+seg('adj',[[1,'Adjusted'],[0,'Raw']],S.adj?1:0,'Opponent adjustment')+'</div>'+legend();
    REG.groups.forEach(function(g){var ss=REG.stats.filter(function(s){return s.group===g&&!shaky(s)&&X[0].R[s.key].pct!=null&&X[1].R[s.key].pct!=null;});if(!ss.length)return;
      h+='<div class="grp"><h3>'+esc(g)+(g==='Context'?'<small>CONTEXT: how much, not how good</small>':'')+'</h3>'+ss.map(function(s){return exRow(s.key,'pr cmp','<div class="pl"><span class="xn">'+esc(s.label)+'</span></div><div class="bars">'+X.map(function(x,k){return '<b>'+esc(tag[k])+'</b>'+bar(x.R[s.key],s.label,'md',same?x.s:x.name);}).join('')+'</div><div class="pv"><span>'+esc(X[0].R[s.key].shown)+'</span><span>'+esc(X[1].R[s.key].shown)+'</span></div>');}).join('')+'</div>';});
    return {html:h+'</section></div>',cur:'compare'};
  });
}
/* the two search boxes: any player on the site, in his latest season */
document.addEventListener('input',function(e){
  var b=e.target.closest('[data-cq]');if(!b)return;
  var v=fold(b.value.trim()),l=b.parentNode.querySelector('.results'),k=+b.dataset.cq;if(!v||!SEARCH||!S.cmp){l.hidden=true;return;}
  var hits=findPlayers(v,7).map(function(p){var me={id:p[0],s:p[3]};return '<li><a href="'+(k?cmpHref(S.cmp[0],me):cmpHref(me,S.cmp[1]))+'">'+esc(p[1])+'<small>'+esc(tname(p[2])+' · '+(p[4]||'')+' · '+p[3])+'</small></a></li>';});
  l.innerHTML=hits.length?hits.join(''):'<li class="none">No players match.</li>';l.hidden=false;
});
document.addEventListener('keydown',function(e){
  if(!e.target.matches||!e.target.matches('[data-cq]'))return;var l=e.target.parentNode.querySelector('.results');
  if(e.key==='Escape')l.hidden=true;
  if(e.key==='Enter'){var a=l.querySelector('a');if(a&&!l.hidden)location.hash=a.getAttribute('href');}
});
document.addEventListener('click',function(e){if(!e.target.closest('.cq'))document.querySelectorAll('.cq .results').forEach(function(l){l.hidden=true;});});
