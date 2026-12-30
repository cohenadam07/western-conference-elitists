/* ---------- a player's career, in charts ---------- */
/* Adam, Dec 29, 2026: "I want much more charts on the career part". Two headline charts (how good he was, what it added up to), what
   changed since the season before, where his shots came from, and a small chart for every stat. The career file (p/) has each season's
   box stats and percentiles; the ratings, Savant value and shot zones come from careerLines. */
function shortSn(s){return '’'+s.slice(2);}
/* one season of his: r (career row) and l, that season's line of numbers (M.careerRows), null if it did not load */
function careerOf(id,rows,lines){
  return rows.map(function(r,k){
    var l=lines[k],o={r:r,s:r.s,t:r.t};if(!l)return o;
    o.rating=l[0];o.rr=l[1]?{rank:l[1]}:null;o.value=l[2];o.vr=l[3]?{rank:l[3]}:null;o.un=l[4];o.aa=l[5];o.parts=l[7]||null;
    var all=l[6]?l[6].reduce(function(a,b){return a+b;},0):0;o.shots=all?{n:all,z:l[6].map(function(v){return 100*v/all;})}:null;
    return o;
  });
}
/* Those lines. The season on screen is in memory. The build writes the others small (career/, scripts/lib/cbb-careers.mjs), about 20 KB for
   a man instead of up to 5 MB of whole seasons; where that file isn't there, each season's own file gives the same numbers. */
var CLF={};
function careerFiles(id,rows,sn){return rows.some(function(r){return r.s!==sn;})?['career/'+String(id).slice(-2)+'.json']:[];}
function careerLines(id,rows,sn){
  var f=careerFiles(id,rows,sn)[0];
  return (f?load(f).catch(function(){return null;}):Promise.resolve(null)).then(function(F){
    return Promise.all(rows.map(function(r){
      var l=r.s!==sn&&F&&F.men[id]&&F.men[id][r.s];if(l)return l;
      return load('s/'+r.s+'.json').then(function(d){var i=d.players.findIndex(function(p){return p[C.id]===id;});if(!CLF[r.s])CLF[r.s]=M.careerRows(d,statOf('prtg'));return i<0?null:CLF[r.s](i);}).catch(function(){return null;});
    }));
  });
}
/* columns around zero, one a season. o: get, show, sub (a line under each season) */
function colChart(K,o,id,sn){
  var v=K.map(o.get).filter(M.ok),hi=Math.max.apply(null,v.concat([0])),lo=Math.min.apply(null,v.concat([0])),span=(hi-lo)||1,z=100*hi/span;
  return '<div class="cch" role="list" style="--n:'+K.length+';--z:'+z.toFixed(1)+'%">'+K.map(function(x){
    var y=o.get(x),yes=M.ok(y),h=yes?Math.max(1.2,100*Math.abs(y)/span):0;
    return '<a role="listitem" class="cc1'+(x.s===sn?' me':'')+'" href="#player-'+esc(id)+'/'+x.s+'/career"><span class="ccb'+(lo<0?' neg':'')+'">'+(yes?'<i class="'+(y<0?'dn':'')+(x.un!=null?' h':'')+'" style="height:'+h.toFixed(1)+'%;'+(y<0?'top:'+z.toFixed(1):'bottom:'+(100-z).toFixed(1))+'%"></i><b style="'+(y<0?'top:calc('+(z+h).toFixed(1)+'% + 3px)':'bottom:calc('+(100-z+h).toFixed(1)+'% + 3px)')+'">'+o.show(y)+'</b>':'<b class="no" style="bottom:calc('+(100-z).toFixed(1)+'% + 3px)">—</b>')+'</span><span class="ccl"><b>'+shortSn(x.s)+'</b>'+tinyLogo(x.t)+'<small>'+o.sub(x)+'</small></span></a>';}).join('')+'</div>';
}
/* a small chart for one stat: a bar a season, as tall as his percentile and coloured by it, his number on top */
function miniChart(k,label,K,val){
  var any=false,b=K.map(function(x){var v=val(x);if(v.pct!=null||v.fill!=null)any=true;return '<span class="mc1'+(v.thin?' thin':'')+'"><b>'+v.show+'</b><i class="tkv">'+(v.pct!=null?'<u style="height:'+Math.max(3,v.pct)+'%;background:'+col(v.pct)+'"></u><em style="'+(v.pct>=30?'color:'+inkOn(col(v.pct)):'bottom:calc('+v.pct+'% + 1px)')+'">'+v.pct+'</em>':v.fill!=null?'<u class="cx" style="height:'+v.fill.toFixed(0)+'%"></u>':'')+'</i><small>'+shortSn(x.s).slice(0,3)+'<span class="hide-s">'+x.s.slice(4)+'</span></small></span>';}).join('');
  if(!any)return '';
  var inner='<span class="mct">'+(k?'<span class="xn">'+label+'</span>':label)+'</span><span class="mcs" style="--n:'+K.length+'">'+b+'</span>';
  return k?exRow(k,'mc',inner):'<div class="mc">'+inner+'</div>';
}
var SHOTC=[['At the rim','#22395A'],['Rest of the paint','#5F7A9B'],['Mid-range','#A9B8C9'],['Three','#C2A263']];
function careerCharts(id,K,sn,p){
  var h='',now=K.filter(function(x){return x.s===sn;})[0],one=K.length===1,live=function(x){return x.s===IDX.current&&!seasonOver(x.s);},rk=function(q){return q?'No. '+n0(q.rank):'Not ranked';};
  if(one)h+='<p class="finding">'+esc(sn)+' is '+esc(M.surname(p[C.name]))+'’s first season on file, so there is nothing to compare it with yet. These charts gain a bar each season.</p>';
  if(K.some(function(x){return M.ok(x.rating);})){
    h+='<div class="cols two"><section class="card"><div class="hd"><h2>How good he’s been</h2><span class="meta keep">Player rating: points per 100 possessions over an average D1 player, opponent adjusted</span></div>'+colChart(K,{get:function(x){return x.rating;},show:function(v){return sg(v);},sub:function(x){return rk(x.rr);}},id,sn)+'</section>'
      +'<section class="card"><div class="hd"><h2>What it added up to</h2><span class="meta keep">Savant value: points added over an average D1 player, by season</span></div>'+colChart(K,{get:function(x){return x.value;},show:function(v){return num(v);},sub:function(x){return rk(x.vr)+(x.aa?'<br>'+AAN[x.aa-1]:'');}},id,sn)+'</section></div>'
      +'<p class="cnote">No. is his place in the country that season.'+(K.some(function(x){return x.aa;})?' A team under it is the All-Savant team he made, picked by Savant value at his position.':'')+(K.some(function(x){return x.un!=null;})?' Striped: under 10 games, still settling.':'')+(K.some(live)?' '+esc(IDX.current)+' is in progress, so its total is still growing.':'')+'</p>';
  }
  /* what changed */
  var at=K.indexOf(now),was=at>0?K[at-1]:null,ch='';
  if(now&&was&&now.parts&&was.parts&&M.ok(now.rating)&&M.ok(was.rating)){
    var D=MADE.map(function(m,j){return [m[1],Math.round(100*((now.parts[j]||0)-(was.parts[j]||0)))/100];}).filter(function(x){return Math.abs(x[1])>=.05;}).sort(function(a,b){return Math.abs(b[1])-Math.abs(a[1]);}),top=Math.max.apply(null,D.map(function(x){return Math.abs(x[1]);}).concat([1.5]));
    ch='<section class="card"><div class="hd"><h2>What changed since '+esc(was.s)+'</h2><span class="meta keep">Points of his player rating, '+esc(was.s)+' to '+esc(now.s)+'</span></div><div class="made" role="list">'+D.map(function(x){var w=50*Math.abs(x[1])/top;return '<div role="listitem"><span>'+esc(x[0])+'</span><span class="ax" aria-hidden="true"><i class="'+(x[1]<0?'dn':'')+'" style="width:'+w.toFixed(1)+'%;'+(x[1]<0?'right':'left')+':50%"></i></span><span class="mv">'+sg(x[1])+'</span></div>';}).join('')+'<div class="tot" role="listitem"><span>Player rating</span><span class="num">'+sg(was.rating)+' to '+sg(now.rating)+'</span><span class="mv">'+sg(now.rating-was.rating)+'</span></div></div><p class="ctxnote">Parts are rounded, so they can miss the total by 0.1. Lineups count from 2024-25.</p></section>';
  }
  var sh=K.filter(function(x){return x.shots&&x.shots.n>=20;}),mix='';
  if(sh.length)mix='<section class="card"><div class="hd"><h2>Where his shots come from</h2><span class="meta keep">Share of his shots by season. How much, not how good</span></div><div class="legend mixl">'+SHOTC.map(function(c){return '<span><i style="background:'+c[1]+'"></i>'+c[0]+'</span>';}).join('')+'</div><div class="mix">'+sh.map(function(x){return '<div><b>'+shortSn(x.s)+'</b><span role="img" aria-label="'+esc(x.s+': '+SHOTC.map(function(c,j){return c[0]+' '+Math.round(x.shots.z[j])+'%';}).join(', '))+'">'+x.shots.z.map(function(v,j){return v<.5?'':'<i style="flex:'+v.toFixed(1)+';background:'+SHOTC[j][1]+';color:'+(j<2?'#fff':'#131416')+'">'+(v>=9?Math.round(v)+'%':'')+'</i>';}).join('')+'</span></div>';}).join('')+'</div>'+(sh.length<K.length?'<p class="ctxnote">Shot locations start in 2022-23, and a season needs 20 of them.</p>':'')+'</section>';
  if(ch||mix)h+='<div class="cols two">'+ch+mix+'</div>';
  /* every stat */
  var CS=['pts','ts','fg3','ast_pct','tov_pct','orb_pct','drb_pct','stl_pct','blk_pct','usg','bi'],mm=miniChart('','Minutes a game',K,function(x){var v=x.r.m/Math.max(1,x.r.g);return {show:num(v,0),fill:Math.min(100,100*v/40)};});
  mm+=CS.map(function(k){return miniChart(k,esc(statOf(k).label)+(k==='pts'?' / '+S.per:''),K,function(x){var v=x.r.v[k]||[];return {show:M.ok(v[0])?esc(M.display(statOf(k),v[0],S.per)).replace('%',''):'—',pct:v[1]};});}).join('');
  h+='<section class="card full"><div class="hd"><h2>Every part of his game, by season</h2><span class="meta keep">Bar: percentile vs D1 at his position that season, adjusted for opponents where the stat has it. On top: his number. Tap one for what it means</span></div><div class="mms" style="--n:'+K.length+'">'+mm+'</div>'+(K.some(function(x){return !x.r.q;})?'<p class="ctxnote keep">No bar: under 30% of his team’s minutes that season, so he has no percentile.</p>':'')+'</section>';
  return h;
}
