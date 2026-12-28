/* ---------- how accurate the predictions are (#predictions/accuracy): /cbb/predictions/accuracy.json lists the files, each a
   season's graded games, one array a column. Every number on this tab is worked out here from those games. ---------- */
var AC={src:null,riv:null,rk:null,p:75,x:10,team:'',gid:null,day:null,all:false},AI=null,AG=null,ACD={},AR=null;
var AC_FEW=100;
/* the lists a reader can pick: the public record first, then the replays */
function acSources(){
  var F=AI.files,full=F.filter(function(f){return f.kind==='replay'&&f.last.slice(5)>='03-15'&&f.last.slice(5)<'05-01';}),o=[];
  F.filter(function(f){return f.kind==='locked';}).forEach(function(f){o.push({k:f.f,l:f.season+', the public record',f:[f],locked:true});});
  if(full.length>1)o.push({k:'all',l:full[full.length-1].season+' to '+full[0].season+' (replay)',f:full});
  F.filter(function(f){return f.kind==='replay';}).forEach(function(f){o.push({k:f.f,l:f.season+(full.indexOf(f)<0?' so far':'')+' (replay)',f:[f]});});
  return o;
}
function acSource(){var o=acSources();return o.filter(function(s){return s.k===AC.src;})[0]||o.filter(function(s){return s.locked&&s.f[0].n>=AC_FEW;})[0]||o.filter(function(s){return s.k==='all';})[0]||o[0];}
function acLoad(){
  var s=acSource();if(!s)return null;
  var riv=load('predictions/rivals.json').then(function(R){AR=R;},function(){});     // without it the page still draws, with no comparison
  return Promise.all(s.f.map(function(f){return load('predictions/'+f.f+'.json');})).then(function(D){return riv.then(function(){return D;});}).then(function(D){if(!ACD[s.k])ACD[s.k]=acGames(D);AG=ACD[s.k];AG.src=s;return AG;});
}
/* ---- other sites beside us: rivals.json, one typical miss a site over the same games. The page does no scoring here ---- */
var RIV={us:['WCE'],line:['Betting line','The closing betting line, on the same games as ours.'],espn:['ESPN','ESPN\u2019s BPI: the margin it showed before tip, on the same games as ours.'],
  evanmiya:['EvanMiya','His own score, from the test he published.'],kenpom:['KenPom','From EvanMiya\u2019s test. Read off his charts, so good to about a hundredth.'],torvik:['Torvik','From EvanMiya\u2019s test. Read off his charts, so good to about a hundredth.']};
function acSides(R){
  var P=R.published,o=[{k:'pub',l:'Last three seasons',us:P.us,n:P.us_n,rows:P.rows}].concat(R.live.map(function(x){return {k:x.f,l:x.kind==='locked'?'Since '+dayName(x.first,MD):'This season',us:x.us,n:x.n,locked:x.kind==='locked',x:x,rows:[{k:'espn',miss:x.espn},{k:'line',miss:x.line}]};}));
  o.forEach(function(s){s.rows=[{k:'us',miss:s.us}].concat(s.rows).sort(function(a,b){return a.miss-b.miss||(a.k==='us'?-1:1);});});
  return o.sort(function(a,b){return !!(b.locked&&b.n>=AC_FEW)-!!(a.locked&&a.n>=AC_FEW);});
}
function acAnd(L){return L.length<2?L.join(''):L.slice(0,-1).join(', ')+' and '+L[L.length-1];}
function acRivalSays(s){
  function who(f){return s.rows.filter(function(r){return r.k!=='us'&&f(r.miss-s.us);}).map(function(r){return r.k==='line'?'the betting line':RIV[r.k][0];});}
  var beat=who(function(d){return d>0;}),lost=who(function(d){return d<0;}),t;
  if(s.locked&&s.n<AC_FEW)return 'Us against the others: too early to judge';
  t=beat.length?'Closer than '+acAnd(beat):lost.length?acAnd(lost)+(lost.length>1?' are':' is')+' closer so far':'Dead level';
  if(beat.length&&lost.length)t+='. '+acAnd(lost)+(lost.length>1?' are':' is')+' closer still';
  t=t.replace(/(^|\. )the/g,'$1The');
  return s.x?t:'On past games, '+t.replace(/^(Closer|Dead)/,function(w){return w.toLowerCase();});
}
function acRivals(){
  if(!AR)return '';
  var S=acSides(AR),s=S.filter(function(x){return x.k===AC.riv;})[0]||S[0],P=AR.published,v=s.rows.map(function(r){return r.miss;}),lo=Math.floor(4*Math.min.apply(null,v)-.4)/4,hi=Math.ceil(4*Math.max.apply(null,v)+.4)/4,x=function(m){return (100*(m-lo)/(hi-lo)).toFixed(1)+'%';};
  var when=s.x?big(s.n)+' games, '+dayName(s.x.first,MD)+' to '+dayName(s.x.last,MD)+'. '+(s.locked?'Updates as games finish.':'From here on, picks are locked before tip and this updates by itself.'):P.first+' to '+P.last+', about '+big(Math.round(P.n/100)*100)+' games. As of '+dayName(P.on,{month:'short',day:'numeric',year:'numeric'})+'.';
  var fair=s.locked?'Every pick here was made before tip.':(s.x?'ESPN\u2019s picks were':'Their picks were')+' saved before the games. Ours come from a model built later, using only what was known each morning.';
  return '<section class="card full"><div class="hd"><h2>'+acRivalSays(s)+'</h2>'+seg('acriv',S.map(function(o){return [o.k,o.l];}),s.k,'Which games')+'</div><p class="pool-n">Points off the final margin in a typical game. Further left is better. '+when+'</p>'+
    '<div class="acv" style="--us:'+x(s.us)+'">'+s.rows.map(function(r){
      var open=AC.rk===r.k&&r.k!=='us',c=r.k==='us'?'us':r.k==='line'?'line':'';
      var row='<span>'+RIV[r.k][0]+'</span><i><u style="left:'+x(r.miss)+'"></u></i><b>'+r.miss.toFixed(2)+'</b>';
      return r.k==='us'?'<div class="acvr us">'+row+'</div>':'<button type="button" class="acvr '+c+'" data-acrk="'+r.k+'" aria-expanded="'+open+'">'+row+'</button>'+(open?'<p class="acvd">'+RIV[r.k][1]+(s.x?'':' <a href="'+esc(P.url)+'" target="_blank" rel="noopener">'+esc(P.title)+'</a>')+'</p>':'');
    }).join('')+'</div><p class="ctxnote">'+fair+' Tap a name for its source.</p></section>';
}
/* files to games. m said, act final, l the line: home margins. p the favorite's chance, e our miss, by how much the favorite won it by */
function acGames(D){
  var g=[],old=0,oldl=0,nl=0,has=true;
  D.forEach(function(d){
    var c=0;
    for(var i=0;i<d.m.length;i++){
      var m=d.m[i]/10,w=d.w[i]/10,act=d.hp[i]-d.ap[i],l=d.l[i]==null?null:d.l[i]/10,s=w>50||(w===50&&m>0)?1:w<50||m<0?-1:0;
      if(l!=null)c++;
      g.push({d:d.days[d.d[i]],y:d.season,h:d.teams[d.h[i]],a:d.teams[d.a[i]],n:d.n[i],h3:d.h3[i],h3a:d.h3a[i],a3:d.a3[i],a3a:d.a3a[i],hp:d.hp[i],ap:d.ap[i],m:m,act:act,l:l,p:s<0?100-w:w,pick:s,fm:Math.abs(m),by:s<0?-act:act,won:s?s*act>0:null,e:Math.abs(m-act),le:l==null?null:Math.abs(l-act)});
    }
    if(d.old){old+=d.old[0]*d.m.length;oldl+=(d.old[1]||0)*c;}else has=false;
    nl+=c;
  });
  if(nl<.75*g.length)nl=0;             // lines on a few of the games would shrink every chart to those few
  return {g:g,lined:nl,old:has?Math.sqrt(old/g.length):null,oldl:has&&nl?Math.sqrt(oldl/nl):null};
}
function acRoot(L,f){var s=0;L.forEach(function(x){var e=f(x);s+=e*e;});return Math.sqrt(s/L.length);}
function acShare(L,f){return L.length?100*L.filter(f).length/L.length:0;}
function acSum(G){
  var k=G.g.filter(function(x){return x.won!=null;}),s=G.g.map(function(x){return x.e;}).sort(function(a,b){return a-b;}),h=s.length>>1;
  return {n:G.g.length,won:acShare(k,function(x){return x.won;}),miss:acRoot(G.g,function(x){return x.e;}),half:s.length%2?s[h]:(s[h-1]+s[h])/2};
}
/* the same games for every row: those with a line, where the list has lines */
function acBeside(G){
  var L=G.lined?G.g.filter(function(x){return x.l!=null;}):G.g,home=0,at=0;
  L.forEach(function(x){if(!x.n){home+=x.act;at++;}});home=at?home/at:0;
  var r=[['Call every game even',acRoot(L,function(x){return x.act;}),'g'],['Home team by '+home.toFixed(1)+' every time',acRoot(L,function(x){return x.act-(x.n?0:home);}),'g']],o=G.lined?G.oldl:G.old;
  if(o)r.push(['Our team ratings alone',o,'g']);
  r.push(['WCE predictions',acRoot(L,function(x){return x.e;}),'us']);
  if(G.lined)r.push(['Closing betting line',acRoot(L,function(x){return x.le;}),'line']);
  return {n:L.length,rows:r};
}
/* favorites given about p%: within 2.5 either way, kept inside 50 to 100 */
function acSaid(G,p){
  var lo=Math.max(50,Math.min(p-2.5,95)),hi=Math.min(100,Math.max(p+2.5,55)),L=G.g.filter(function(x){return x.won!=null&&x.p>=lo&&(x.p<hi||hi===100);}),s=0;
  L.forEach(function(x){s+=x.p;});
  return {lo:lo,hi:hi,n:L.length,said:L.length?s/L.length:null,won:L.length?acShare(L,function(x){return x.won;}):null};
}
function acIn(G,x){var L=G.lined?G.g.filter(function(y){return y.l!=null;}):G.g;return {n:L.length,us:acShare(L,function(y){return y.e<=x+1e-9;}),line:G.lined?acShare(L,function(y){return y.le<=x+1e-9;}):null};}
/* by week of the season, counted from Nov 1; the last weeks join up until one has 30 games */
function acWeeks(G){
  var W={},L=G.lined?G.g.filter(function(x){return x.l!=null;}):G.g;
  L.forEach(function(x){var y=+x.y.slice(0,4),k=Math.floor((Date.parse(x.d)-Date.UTC(y,10,1))/6048e5);(W[k]=W[k]||[]).push(x);});
  var o=Object.keys(W).map(Number).sort(function(a,b){return a-b;}).map(function(k){return {k:k,L:W[k]};});
  while(o.length>1&&o[o.length-1].L.length<30){var z=o.pop();o[o.length-1].L=o[o.length-1].L.concat(z.L);}
  return o.map(function(w){return {d:new Date(Date.UTC(2026,10,1)+w.k*6048e5).toISOString().slice(0,10),n:w.L.length,us:acRoot(w.L,function(x){return x.e;}),line:G.lined?acRoot(w.L,function(x){return x.le;}):null};});
}
/* threes: our misses from smallest to largest, in five equal groups; how the side that beat our number shot, and the other side */
function acThrees(G){
  var L=G.g.filter(function(x){return x.h3a>0&&x.a3a>0&&x.act!==x.m;}).sort(function(a,b){return a.e-b.e;}),o=[],all=[0,0];
  L.forEach(function(x){all[0]+=x.h3+x.a3;all[1]+=x.h3a+x.a3a;});
  for(var k=0;k<5;k++){
    var q=L.slice(Math.round(k*L.length/5),Math.round((k+1)*L.length/5)),t=[0,0,0,0];
    q.forEach(function(x){var hot=x.act>x.m;t[0]+=hot?x.h3:x.a3;t[1]+=hot?x.h3a:x.a3a;t[2]+=hot?x.a3:x.h3;t[3]+=hot?x.a3a:x.h3a;});
    if(q.length)o.push({n:q.length,lo:q[0].e,hi:q[q.length-1].e,hot:100*t[0]/t[1],cold:100*t[2]/t[3]});
  }
  return {n:L.length,all:100*all[0]/all[1],g:o};
}
/* ---- the strip above the games ---- */
function acStrip(){
  var s=AI&&acSource();if(!s)return '';
  var w=0,p=0,n=0;s.f.forEach(function(f){w+=f.won;p+=f.picks;n+=f.n;});
  return '<a class="acs" href="#predictions/accuracy"><b>'+Math.round(100*w/p)+'%</b><span>of winners picked right, over '+big(n)+' games '+(s.locked?'locked before tip':'replayed from '+s.f[s.f.length-1].season+' to '+s.f[0].season)+'. <u>How accurate are we?</u></span></a>';
}
/* ---- drawing ---- */
function acSvg(box,H,label,draw){var W=box.clientWidth;if(!W)return;box.innerHTML='<svg class="gl" width="'+W+'" height="'+H+'" viewBox="0 0 '+W+' '+H+'" role="img" aria-label="'+esc(label)+'">'+draw(W,H)+'</svg>';}
function acPts(a){return a.map(function(q){return q[0].toFixed(1)+','+q[1].toFixed(1);}).join(' ');}
function acDrawSaid(){
  var b=$('#acsaid'),G=AG;if(!b)return;
  var r=acSaid(G,AC.p),bins=[];for(var c=52.5;c<100;c+=5){var t=acSaid(G,c);if(t.n>=20)bins.push(t);}
  acSvg(b,230,'How often favorites won, by the chance we gave them. '+bins.map(function(t){return 'Said '+Math.round(t.said)+'%, won '+Math.round(t.won)+'%';}).join('; '),function(W,H){
    var L=38,R=10,T=12,B=26,lo=30,x=function(v){return L+(W-L-R)*(v-50)/50;},y=function(v){return T+(H-T-B)*(100-Math.max(v,lo))/(100-lo);},s='';
    [40,60,80,100].forEach(function(v){s+='<line class="gr" x1="'+L+'" x2="'+(W-R)+'" y1="'+y(v)+'" y2="'+y(v)+'"/><text class="tk" x="0" y="'+(y(v)+4)+'">'+v+'%</text>';});
    [50,60,70,80,90,100].forEach(function(v){s+='<text class="tk" x="'+x(v)+'" y="'+(H-6)+'" text-anchor="'+(v===100?'end':'middle')+'">'+v+'%</text>';});
    s+='<line class="ref" x1="'+x(50)+'" y1="'+y(50)+'" x2="'+x(100)+'" y2="'+y(100)+'"/>';
    bins.forEach(function(t){var q=1.96*Math.sqrt(t.won*(100-t.won)/t.n);s+='<line x1="'+x(t.said)+'" x2="'+x(t.said)+'" y1="'+y(Math.min(100,t.won+q))+'" y2="'+y(t.won-q)+'" stroke="var(--hue)" stroke-width="2" opacity=".45"/><circle cx="'+x(t.said)+'" cy="'+y(t.won)+'" r="5" fill="var(--hue)" stroke="var(--surface)" stroke-width="2"/>';});
    if(r.n)s+='<line x1="'+x(r.said)+'" x2="'+x(r.said)+'" y1="'+T+'" y2="'+(H-B)+'" stroke="var(--text)" stroke-width="1"/><circle cx="'+x(r.said)+'" cy="'+y(r.won)+'" r="8" fill="none" stroke="var(--text)" stroke-width="2.5"/>';
    return s;
  });
  $('#acsaid-t').innerHTML=r.n?'We gave '+big(r.n)+' favorites about a <b>'+AC.p+'%</b> chance. They won <b>'+Math.round(r.won)+'%</b> of the time.'+(r.n<50?' Small sample.':''):'No favorite here had about a '+AC.p+'% chance.';
}
function acDrawIn(){
  var b=$('#acin'),G=AG;if(!b)return;
  var r=acIn(G,AC.x),pts=[],i;for(i=0;i<=30;i++)pts.push(acIn(G,i));
  acSvg(b,230,'Share of games within a number of points. '+[3,5,10,15,20].map(function(k){return 'Within '+k+': '+Math.round(pts[k].us)+'%'+(G.lined?', line '+Math.round(pts[k].line)+'%':'');}).join('; '),function(W,H){
    var L=38,R=10,T=12,B=26,x=function(v){return L+(W-L-R)*v/30;},y=function(v){return T+(H-T-B)*(100-v)/100;},s='',line=function(k){return acPts(pts.map(function(q,j){return [x(j),y(q[k])];}));};
    [0,25,50,75,100].forEach(function(v){s+='<line class="gr" x1="'+L+'" x2="'+(W-R)+'" y1="'+y(v)+'" y2="'+y(v)+'"/><text class="tk" x="0" y="'+(y(v)+4)+'">'+v+'%</text>';});
    [0,5,10,15,20,25,30].forEach(function(v){s+='<text class="tk" x="'+x(v)+'" y="'+(H-6)+'" text-anchor="'+(v===30?'end':'middle')+'">'+v+'</text>';});
    s+='<polygon points="'+x(0)+','+y(0)+' '+acPts(pts.slice(0,Math.floor(AC.x)+1).map(function(q,j){return [x(j),y(q.us)];}))+' '+x(Math.floor(AC.x))+','+y(0)+'" fill="var(--hue)" opacity=".16"/>';
    if(G.lined)s+='<polyline fill="none" stroke="var(--cmp)" stroke-width="2.5" points="'+line('line')+'"/>';
    return s+'<polyline fill="none" stroke="var(--hue)" stroke-width="2.5" points="'+line('us')+'"/><line x1="'+x(AC.x)+'" x2="'+x(AC.x)+'" y1="'+T+'" y2="'+(H-B)+'" stroke="var(--text)" stroke-width="1"/><circle cx="'+x(AC.x)+'" cy="'+y(r.us)+'" r="6" fill="var(--hue)" stroke="var(--surface)" stroke-width="2"/>';
  });
  $('#acin-t').innerHTML='We were within <b>'+AC.x+' point'+(AC.x===1?'':'s')+'</b> of the final margin in <b>'+Math.round(r.us)+'%</b> of games.'+(G.lined?' The betting line was in '+Math.round(r.line)+'%.':'');
}
function acDrawWeeks(){
  var b=$('#acwk'),w=AG.wk;if(!b||w.length<2)return;
  var i=AC.week!=null&&w[AC.week]?AC.week:w.length-1,one=AG.src.f.length===1;
  acSvg(b,230,'Typical miss by week. '+w.map(function(r){return dayName(r.d,MD)+': '+r.us.toFixed(1)+(r.line!=null?', line '+r.line.toFixed(1):'');}).join('; '),function(W,H){
    var L=30,R=14,T=14,B=28,all=[];w.forEach(function(r){all.push(r.us);if(r.line!=null)all.push(r.line);});
    var lo=Math.floor(Math.min.apply(null,all)-.5),hi=Math.ceil(Math.max.apply(null,all)),st=hi-lo>8?2:1,ev=Math.ceil(w.length/4),x=function(k){return L+(W-L-R)*k/(w.length-1);},y=function(v){return T+(H-T-B)*(hi-v)/(hi-lo);},s='';
    for(var n=lo;n<=hi;n+=st)s+='<line class="gr" x1="'+L+'" x2="'+(W-R)+'" y1="'+y(n)+'" y2="'+y(n)+'"/><text class="tk" x="0" y="'+(y(n)+4)+'">'+n+'</text>';
    w.forEach(function(r,k){if(k%ev===0)s+='<text class="tk" x="'+x(k)+'" y="'+(H-6)+'" text-anchor="'+(k?'middle':'start')+'">'+dayName(r.d,MD)+'</text>';});
    s+='<line x1="'+x(i)+'" x2="'+x(i)+'" y1="'+T+'" y2="'+(H-B)+'" stroke="var(--text)" stroke-width="1"/>';
    [['line','--cmp'],['us','--hue']].forEach(function(k){if(w[0][k[0]]==null)return;s+='<polyline fill="none" stroke="var('+k[1]+')" stroke-width="2.5" points="'+acPts(w.map(function(r,j){return [x(j),y(r[k[0]])];}))+'"/>'+w.map(function(r,j){return '<circle cx="'+x(j).toFixed(1)+'" cy="'+y(r[k[0]]).toFixed(1)+'" r="'+(j===i?6:4)+'" fill="var('+k[1]+')" stroke="var(--surface)" stroke-width="'+(j===i?2:0)+'"/>';}).join('');});
    return s;
  });
  var r=w[i];$('#acwk-t').innerHTML=(one?'Week of ':'Weeks of ')+dayName(r.d,MD)+': typical miss <b>'+r.us.toFixed(1)+'</b>'+(r.line!=null?', the line '+r.line.toFixed(1):'')+', over '+big(r.n)+' games.';
}
function acDrawThrees(){
  var b=$('#ac3');if(!b)return;var t=AG.t3;
  acSvg(b,250,'Three-point shooting by the size of our miss. '+t.g.map(function(q){return 'Missed by '+q.lo.toFixed(1)+' to '+q.hi.toFixed(1)+': '+q.hot.toFixed(1)+'% against '+q.cold.toFixed(1)+'%';}).join('; '),function(W,H){
    var L=38,R=16,T=22,B=44,lo=20,hi=50,x=function(k){return L+26+(W-L-R-52)*k/4;},y=function(v){return T+(H-T-B)*(hi-Math.max(lo,Math.min(hi,v)))/(hi-lo);},s='';
    [20,30,40,50].forEach(function(v){s+='<line class="gr" x1="'+L+'" x2="'+(W-R)+'" y1="'+y(v)+'" y2="'+y(v)+'"/><text class="tk" x="0" y="'+(y(v)+4)+'">'+v+'%</text>';});
    s+='<line class="ref" x1="'+L+'" x2="'+(W-R)+'" y1="'+y(t.all)+'" y2="'+y(t.all)+'"/>';
    t.g.forEach(function(q,k){s+='<line x1="'+x(k)+'" x2="'+x(k)+'" y1="'+y(q.hot)+'" y2="'+y(q.cold)+'" stroke="var(--barbase)" stroke-width="4"/><circle cx="'+x(k)+'" cy="'+y(q.hot)+'" r="7" fill="var(--hi)" stroke="var(--surface)" stroke-width="2"/><circle cx="'+x(k)+'" cy="'+y(q.cold)+'" r="7" fill="var(--lo)" stroke="var(--surface)" stroke-width="2"/><text class="ann" x="'+x(k)+'" y="'+(y(q.hot)-12)+'" text-anchor="middle">'+Math.round(q.hot)+'%</text><text class="ann" x="'+x(k)+'" y="'+(y(q.cold)+22)+'" text-anchor="middle">'+Math.round(q.cold)+'%</text><text class="tk" x="'+x(k)+'" y="'+(H-22)+'" text-anchor="middle">'+(k===4?Math.round(q.lo)+'+':Math.round(q.lo)+' to '+Math.round(q.hi))+'</text>';});
    return s+'<text class="tk" x="'+(L+(W-L-R)/2)+'" y="'+(H-4)+'" text-anchor="middle">how far off we were, in points</text>';
  });
}
/* every game: across, how much we favored a team by; up, how much it won by */
function acMine(){var v=fold(AC.team.trim());if(!v)return null;var hit=null;AG.names.forEach(function(t){if(!hit&&(fold(t[1])===v||fold(t[2])===v))hit=t[0];});return hit;}
function acDrawAll(){
  var b=$('#acall');if(!b)return;var W=b.clientWidth,H=Math.min(420,Math.max(300,W*.62)),k=window.devicePixelRatio||1,L=34,R=8,T=8,B=30,t=acMine(),g=AG.g;if(!W)return;
  var c=$('#acall canvas')||b.appendChild(document.createElement('canvas'));c.width=W*k;c.height=H*k;c.style.width=W+'px';c.style.height=H+'px';
  var X=c.getContext('2d'),x=function(v){return L+(W-L-R)*Math.min(v,40)/40;},y=function(v){return T+(H-T-B)*(60-Math.max(-40,Math.min(60,v)))/100;};
  X.scale(k,k);X.font='12px "IBM Plex Mono",monospace';X.fillStyle=cssv('--muted');X.lineWidth=1;X.strokeStyle=cssv('--grid');
  [-40,-20,20,40,60].forEach(function(v){X.beginPath();X.moveTo(L,y(v));X.lineTo(W-R,y(v));X.stroke();X.textAlign='left';X.fillText((v>0?'+':'\u2212')+Math.abs(v),0,y(v)+4);});
  X.fillText('0',0,y(0)+4);[0,10,20,30,40].forEach(function(v){X.textAlign=v===40?'right':v?'center':'left';X.fillText(v===40?'40+':v,x(v),H-10);});
  var al=t?.1:Math.max(.16,Math.min(.8,900/g.length)),hue=cssv('--hue'),bad=cssv('--hi');AG.xy=[];
  function dot(q,r,a){var px=x(q.fm),py=y(q.by);X.globalAlpha=a;X.fillStyle=q.won?hue:bad;X.beginPath();X.arc(px,py,r,0,7);X.fill();}
  g.forEach(function(q){dot(q,2,al);AG.xy.push([x(q.fm),y(q.by)]);});
  X.globalAlpha=1;X.fillStyle=cssv('--text');X.textAlign='right';X.fillText('our pick lost',W-R,y(-30));X.strokeStyle=cssv('--text');X.beginPath();X.moveTo(L,y(0));X.lineTo(W-R,y(0));X.stroke();
  X.setLineDash([5,4]);X.beginPath();X.moveTo(x(0),y(0));X.lineTo(x(40),y(40));X.stroke();X.setLineDash([]);
  if(t)g.forEach(function(q){if(q.h[0]===t||q.a[0]===t)dot(q,4.5,1);});
  var s=AC.gid!=null&&g[AC.gid];if(s){X.lineWidth=2.5;X.strokeStyle=cssv('--text');X.fillStyle=s.won?hue:bad;X.beginPath();X.arc(x(s.fm),y(s.by),7,0,7);X.fill();X.stroke();}
  c.setAttribute('role','img');c.setAttribute('aria-label',big(g.length)+' games: how much we favored a team by, against how much it won or lost by. The buttons below pick single games.');
  var M='';
  if(t){var N=g.filter(function(q){return q.h[0]===t||q.a[0]===t;}),V=N.filter(function(q){return q.won!=null;}),nm=(AG.names.filter(function(z){return z[0]===t;})[0]||[])[1];M='<p><b>'+esc(nm)+'</b>: right winner in '+V.filter(function(q){return q.won;}).length+' of '+V.length+' games, typical miss '+acRoot(N,function(q){return q.e;}).toFixed(1)+'.</p>';}
  else if(AC.team.trim())M='<p>No team called “'+esc(AC.team)+'” in this list.</p>';
  if(s){var f=s.pick<0?s.a:s.h,w=s.act>0?s.h:s.a;M+='<p class="acg"><b>'+esc(s.a[1])+' '+(s.n?'vs':'at')+' '+esc(s.h[1])+'</b>, '+dayName(s.d,{month:'short',day:'numeric',year:'numeric'})+'. We said '+(s.pick?esc(f[1])+' by '+s.fm.toFixed(1)+' ('+Math.round(s.p)+'%)':'even')+'. '+esc(w[1])+' won '+Math.max(s.hp,s.ap)+' to '+Math.min(s.hp,s.ap)+'. We missed by '+s.e.toFixed(1)+(s.le!=null?', the line by '+s.le.toFixed(1):'')+'.'+(s.h3a&&s.a3a?' From three: '+esc(s.a[1])+' '+s.a3+' of '+s.a3a+', '+esc(s.h[1])+' '+s.h3+' of '+s.h3a+'.':'')+'</p>';}
  $('#acall-t').innerHTML=M||'<p>Tap a dot to see the game, or find your team.</p>';
}
function acPick(kind){
  var t=acMine(),g=AG.g,P=[],b=null;g.forEach(function(q,i){if(!t||q.h[0]===t||q.a[0]===t)P.push(i);});if(!P.length)return;
  if(kind==='rand')b=P[Math.floor(Math.random()*P.length)];
  if(kind==='upset')P.forEach(function(i){if(g[i].won===false&&(b==null||g[i].p>g[b].p))b=i;});
  if(kind==='miss')P.forEach(function(i){if(b==null||g[i].e>g[b].e)b=i;});
  if(kind==='best')P.forEach(function(i){if(g[i].won&&(b==null||g[i].e<g[b].e||(g[i].e===g[b].e&&g[i].fm<g[b].fm)))b=i;});
  AC.gid=b;acDrawAll();
}
/* ---- the page ---- */
function acRecord(){
  var S=PD.score,lost=[],h;
  if(S.missed)lost.push(big(S.missed)+(S.missed===1?' D1 game had':' D1 games had')+' no prediction locked in time');
  if(S.void)lost.push(big(S.void)+(S.void===1?' was not':' were not')+' counted because the tip, teams or site changed');
  if(!S.n)h='<h2>The public record starts with the next game</h2><p class="pool-n">Only predictions locked before tip count toward it, and none of those games has finished yet. Until then, these charts replay past seasons.</p>';
  else h='<h2>'+(S.few?'The public record: too early to judge':S.us<=S.line?'The public record: closer than the betting line':'The public record: the betting line is closer so far')+'</h2><p class="pool-n">'+big(S.n)+' games locked before tip, '+dayName(S.first,MD)+' to '+dayName(S.last,MD)+'. Typical miss: ours <b>'+S.us.toFixed(2)+'</b>, the closing line <b>'+S.line.toFixed(2)+'</b>. Our margin was closer in '+big(S.closer)+' and farther off in '+big(S.farther)+'.'+(S.few?' Under '+AC_FEW+' games, luck decides most of this.':'')+'</p>';
  return '<section class="card full">'+h+(lost.length?'<p class="ctxnote">'+lost.join(', and ')+'.</p>':'')+'</section>';
}
function acResults(){
  var D=PD.score.n?PD.rec:(PD.replay||{}).rec||[],T=PD.teams;if(!D.length)return '';
  var days=D.map(function(r){return r.d;}).filter(function(d,i,a){return a.indexOf(d)===i;}).sort().reverse(),cur=days.indexOf(AC.day)>=0?AC.day:days[0];
  var L=D.filter(function(r){return r.d===cur;}).map(function(r){var m=r.hp-r.ap;return {r:r,m:m,e:Math.abs(r.m-m),le:Math.abs(r.l-m)};}).sort(function(a,b){return T[b.r.h].net+T[b.r.a].net-T[a.r.h].net-T[a.r.a].net;});
  function f(r,v,p){return Math.abs(v)<.05?'Even':esc(T[v>0?r.h:r.a].ab)+' '+Math.abs(v).toFixed(p);}
  return '<section class="card"><div class="hd"><h2>Latest results</h2>'+seg('acd',days.map(function(d){return [d,dayName(d,MD)];}),cur,'Results day')+'</div><p class="pool-n">'+(PD.score.n?'Locked before tip. ':'Replayed. ')+'Closer than the line in '+L.filter(function(x){return x.e<x.le;}).length+' of '+L.length+' games. Best teams first.</p><div class="twrap"><table class="tbl pres"><thead><tr><th>Game</th><th class="r">We said</th><th class="r">Final</th><th class="r hide-s">Line missed by</th><th class="r">Missed by</th></tr></thead><tbody>'+(AC.all?L:L.slice(0,8)).map(function(x){var r=x.r;return '<tr><td>'+esc(T[r.a].s)+' '+(r.n?'vs':'at')+' '+esc(T[r.h].s)+'</td><td class="r">'+f(r,r.m,1)+'</td><td class="r">'+f(r,x.m,0)+'</td><td class="r hide-s">'+x.le.toFixed(1)+'</td><td class="r"><b>'+x.e.toFixed(1)+'</b></td></tr>';}).join('')+'</tbody></table></div>'+(L.length>8?'<button type="button" class="btn" style="margin-top:12px" data-acall="1">'+(AC.all?'Show fewer':'Show all '+L.length)+'</button>':'')+'</section>';
}
function acPage(G){
  if(!G)return acRecord()+empty('The accuracy charts could not load. Refresh to try again.');
  var s=G.src,S=acSum(G),B=acBeside(G),few=S.n<AC_FEW,top=B.rows[0][1],us=B.rows.filter(function(r){return r[2]==='us';})[0][1],ln=B.rows.filter(function(r){return r[2]==='line';})[0],gap=ln?us-ln[1]:null;
  G.wk=G.wk||acWeeks(G);G.t3=G.t3||acThrees(G);
  if(!G.names){var N={};G.g.forEach(function(q){N[q.h[0]]=q.h;N[q.a[0]]=q.a;});G.names=Object.keys(N).map(function(k){return N[k];}).sort(function(a,b){return a[1]<b[1]?-1:1;});}
  var leg='<div class="legend"><span><i class="lgb"></i>WCE</span>'+(G.lined?'<span><i class="lgb" style="background:var(--cmp)"></i>Closing betting line</span>':'')+'</div>';
  var h=acRivals()+acRecord()+'<div class="pbar"><label class="ctl" for="acsrc">Games<select class="sel" id="acsrc">'+acSources().map(function(o){return '<option value="'+o.k+'"'+(o.k===s.k?' selected':'')+'>'+o.l+'</option>';}).join('')+'</select></label></div>'+
    '<div class="act"><div><b>'+S.won.toFixed(1)+'%</b>of winners picked right</div><div><b>'+S.half.toFixed(1)+'</b>points off or closer in half of games</div><div><b>'+big(S.n)+'</b>games graded</div></div>'+
    (few?'<p class="preplay">Under '+AC_FEW+' games, luck decides most of what you see here.</p>':'');
  h+='<div class="cols even ptwo"><section class="card"><div class="hd"><h2>When we say '+'<span id="acsaid-h">'+AC.p+'</span>%, does it happen?</h2></div><p class="acr" id="acsaid-t" aria-live="polite"></p><input type="range" class="acsl" id="acp" min="50" max="99" step="1" value="'+AC.p+'" aria-label="The chance we gave the favorite"><p class="pool-n">Slide to pick a win chance. Up: how often those favorites won. On the dashed line, they win exactly as often as we say. The thin bars are the range luck allows.</p><div id="acsaid" class="acbox"></div></section>'+
    '<section class="card"><div class="hd"><h2>How close do we get?</h2>'+leg+'</div><p class="acr" id="acin-t" aria-live="polite"></p><input type="range" class="acsl" id="acx" min="1" max="30" step="1" value="'+AC.x+'" aria-label="Points from the final margin"><p class="pool-n">Slide to pick how close counts. Across: points from the final margin. Up: share of games.</p><div id="acin" class="acbox"></div></section></div>';
  h+='<section class="card full"><div class="hd"><h2>'+(gap==null?'Closer than a guess, and closer than ratings alone':gap<=0?'Closer than the betting line':gap<.1?'About as close as the betting line':'Far closer than a guess. The betting line is closer still')+'</h2></div><p class="pool-n">Typical miss on the final margin, in points, over the same '+big(B.n)+' games'+(G.lined&&B.n<S.n?' (those with a betting line)':'')+'. Shorter is better.</p><div class="acbars">'+B.rows.map(function(r){return '<div class="'+r[2]+'"><span>'+r[0]+'</span><i><u style="width:'+(100*r[1]/top).toFixed(1)+'%"></u></i><b>'+r[1].toFixed(2)+'</b></div>';}).join('')+'</div><p class="ctxnote">College games swing: even the betting line misses by 11 or 12 in a typical season.'+(G.lined?'':' Our files have betting lines from 2025-26 on: pick that season above to see the line beside us.')+'</p></section>';
  h+='<section class="card full"><div class="hd"><h2>Every game, one dot each</h2><div class="legend"><span><i class="lgb"></i>We picked the winner</span><span><i class="lgb" style="background:var(--hi)"></i>We picked the loser</span></div></div><p class="pool-n">Across: how much we favored a team by. Up: how much it won by, in points. On the dashed line we were exactly right; below zero, our pick lost.</p><div class="pbar"><label class="vh" for="acteam">Find a team</label><input id="acteam" type="search" list="acteams" placeholder="Find a team" autocomplete="off" value="'+esc(AC.team)+'"><datalist id="acteams">'+G.names.map(function(t){return '<option value="'+esc(t[1])+'">';}).join('')+'</datalist><span class="acbt"><button type="button" class="btn" data-acp="upset">Biggest upset</button><button type="button" class="btn" data-acp="miss">Worst miss</button><button type="button" class="btn" data-acp="best">Best call</button><button type="button" class="btn" data-acp="rand">Random game</button></span></div><div id="acall-t" class="acsay" aria-live="polite"></div><div id="acall" class="acbox"></div></section>';
  var big3=G.t3.g[4];
  if(G.t3.n>=AC_FEW&&big3)h+='<section class="card full"><div class="hd"><h2>'+(big3.hot-big3.cold>8?'What fools us most: a hot night from three':'How teams shot from three when we missed')+'</h2><div class="legend"><span><i class="lgb" style="background:var(--hi)"></i>Team that beat our number</span><span><i class="lgb" style="background:var(--lo)"></i>Its opponent</span></div></div><p class="acr">In the fifth of games we missed by most, the team that beat our number shot <b>'+Math.round(big3.hot)+'%</b> from three. Its opponent shot <b>'+Math.round(big3.cold)+'%</b>.</p><p class="pool-n">Three-point percentage, in five equal groups of games from our closest calls to our worst. Dashed: every team in these games, '+G.t3.all.toFixed(1)+'%.</p><div id="ac3" class="acbox"></div><p class="ctxnote">Over nine seasons threes were about a third of our miss, more than anything else. We found no way to see a hot night coming, and no team that keeps fooling us from one half of a season to the next.</p></section>';
  h+='<div class="cols even ptwo">'+(G.wk.length>1?'<section class="card"><div class="hd"><h2>Do we get better as the season goes?</h2>'+leg+'</div><p class="acr" id="acwk-t" aria-live="polite"></p><p class="pool-n">Typical miss by week, in points; lower is better. Tap a week. The first weeks are the hardest: nobody has seen the new teams play.</p><div id="acwk" class="acbox"></div></section>':'')+acResults()+'</div>';
  pending.push(acDrawSaid,acDrawIn,acDrawThrees,acDrawWeeks,acDrawAll);
  return h;
}
document.addEventListener('input',function(e){
  var i=e.target.id;
  if(i==='acp'){AC.p=+e.target.value;$('#acsaid-h').textContent=AC.p;acDrawSaid();}
  if(i==='acx'){AC.x=+e.target.value;acDrawIn();}
  if(i==='acteam'){AC.team=e.target.value;AC.gid=null;acDrawAll();}
});
document.addEventListener('change',function(e){if(e.target.id==='acsrc'){AC.src=e.target.value;AC.gid=null;AC.week=null;render();}});
document.addEventListener('click',function(e){
  var t=e.target.closest('[data-acp],[data-acd],[data-acall],[data-acriv],[data-acrk]'),r,b;
  if(t){if(t.dataset.acriv){AC.riv=t.dataset.acriv;AC.rk=null;}if(t.dataset.acrk)AC.rk=AC.rk===t.dataset.acrk?null:t.dataset.acrk;if(t.dataset.acp){acPick(t.dataset.acp);return;}if(t.dataset.acd){AC.day=t.dataset.acd;AC.all=false;}if(t.dataset.acall)AC.all=!AC.all;render();return;}
  if(b=e.target.closest('#acall')){
    r=b.getBoundingClientRect();var X=e.clientX-r.left,Y=e.clientY-r.top,m=acMine(),d=600,k=null;
    AG.xy.forEach(function(q,i){var g=AG.g[i],z=(q[0]-X)*(q[0]-X)+(q[1]-Y)*(q[1]-Y);if(z<d&&(!m||g.h[0]===m||g.a[0]===m)){d=z;k=i;}});
    if(k!=null){AC.gid=k;acDrawAll();}
  }
  if(b=e.target.closest('#acwk')){r=b.getBoundingClientRect();AC.week=Math.max(0,Math.min(AG.wk.length-1,Math.round((e.clientX-r.left-30)/(r.width-44)*(AG.wk.length-1))));acDrawWeeks();}
});
