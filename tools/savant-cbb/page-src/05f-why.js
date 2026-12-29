/* ---------- why the player rating matters (#ratings/why) ----------
   /cbb/rating-proof.json (finished seasons) and rating-proof-now.json (the season in progress), from
   pipeline/college/rating_proof.py: one row a team a season, what it did and what three guesses said it would do, each
   made from last season's numbers and this season's minutes. Every figure on the page is worked out here from those rows,
   but for the groups, which need every game. */
var WY={m:'rating',s:null,team:'',i:null,pair:null,said:null,right:0,of:0,seen:{}},WD=null,WG=null;
var WM=[['rating','Player rating'],['points','Points per game'],['team','Last season']];
var WHAT={rating:'the players’ ratings from last season',points:'the players’ points per game last season',team:'how good the team was last season'};
function whyLoad(){
  return Promise.all([load('rating-proof.json'),load('rating-proof-now.json').catch(function(){return null;})]).then(function(a){
    var rows=[],done=a[0],now=a[1]&&a[1].seasons[0]===IDX.current&&done.seasons.indexOf(IDX.current)<0?a[1]:null;
    [done,now].forEach(function(d){if(d)d.net.forEach(function(v,i){rows.push({s:d.seasons[d.s[i]],id:d.teams[d.t[i]][0],n:d.teams[d.t[i]][1],net:v/10,rating:d.rating[i]/10,points:d.points[i]/10,team:d.team[i]/10,fresh:d.new[i]});});});
    WD={rows:rows,done:done,now:now,seasons:done.seasons.concat(now?now.seasons:[]).reverse()};return WD;
  });
}
/* how far off a guess is, and how often it has the better of two teams of one season ahead (a tie is half) */
function whyMiss(L,m){return Math.sqrt(L.reduce(function(a,r){return a+(r[m]-r.net)*(r[m]-r.net);},0)/L.length);}
function whyPairs(L,m){
  var by={},ok=0,n=0;L.forEach(function(r){(by[r.s]=by[r.s]||[]).push(r);});
  Object.keys(by).forEach(function(s){var g=by[s];for(var i=0;i<g.length;i++)for(var j=0;j<i;j++){var a=g[i].net-g[j].net,b=g[i][m]-g[j][m];if(!a)continue;n++;ok+=a*b>0?1:b===0?.5:0;}});
  return 100*ok/n;
}
function whyRows(){return WD.rows.filter(function(r){return WY.s==='all'?r.s!==(WD.now&&WD.now.seasons[0]):r.s===WY.s;});}
function whyTeam(L){var v=fold(WY.team.trim());if(!v)return null;var h=L.filter(function(r){return fold(r.n)===v;})[0]||(v.length>2&&L.filter(function(r){return fold(r.n).indexOf(v)===0;})[0]);return h?h.id:'';}
function whyDots(){
  var b=$('#whyd');if(!b||!b.clientWidth)return;
  var L=whyRows(),m=WY.m,W=b.clientWidth,H=Math.min(460,Math.max(320,W*.72)),k=window.devicePixelRatio||1,l=34,R=10,T=10,B=34,lim=44,t=whyTeam(L);
  var c=$('#whyd canvas')||b.appendChild(document.createElement('canvas'));c.width=W*k;c.height=H*k;c.style.width=W+'px';c.style.height=H+'px';
  var X=c.getContext('2d'),cl=function(v){return Math.max(-lim,Math.min(lim,v));},x=function(v){return l+(W-l-R)*(cl(v)+lim)/(2*lim);},y=function(v){return T+(H-T-B)*(lim-cl(v))/(2*lim);};
  X.scale(k,k);X.font='12px "IBM Plex Mono",monospace';X.lineWidth=1;X.fillStyle=cssv('--muted');X.strokeStyle=cssv('--grid');
  [-40,-20,0,20,40].forEach(function(v){X.beginPath();X.moveTo(l,y(v));X.lineTo(W-R,y(v));X.stroke();X.textAlign='left';X.fillText(sg(v,0),0,y(v)+4);X.textAlign='center';X.fillText(sg(v,0),x(v),H-14);});
  X.strokeStyle=cssv('--text');X.setLineDash([5,4]);X.beginPath();X.moveTo(x(-lim),y(-lim));X.lineTo(x(lim),y(lim));X.stroke();X.setLineDash([]);
  X.textAlign='left';X.fillText('better than the guess',l+6,T+14);X.textAlign='right';X.fillText('worse than the guess',W-R-4,H-B-8);
  var many=L.length>600,hue=cssv(m==='rating'?'--hue':'--tend');WD.xy=[];
  function dot(r,q,a){X.globalAlpha=a;X.beginPath();X.arc(x(r[m]),y(r.net),q,0,7);X.fill();}
  X.fillStyle=hue;L.forEach(function(r){dot(r,many?2:3.5,t?.14:many?.32:.6);WD.xy.push([x(r[m]),y(r.net)]);});
  if(t){X.fillStyle=cssv('--cmp');L.forEach(function(r){if(r.id===t)dot(r,6,1);});}
  X.globalAlpha=1;var s=WY.i!=null&&L[WY.i];
  if(s){X.fillStyle=cssv('--cmp');dot(s,7,1);X.strokeStyle=cssv('--text');X.lineWidth=2.5;X.stroke();}
  c.setAttribute('role','img');c.setAttribute('aria-label',big(L.length)+' teams: what '+WHAT[m]+' said, against how good each team was. The buttons and the search below pick single teams.');
  var h='';
  if(s)h=whySay(s,m);
  else if(t){var N=L.filter(function(r){return r.id===t;});h=N.length===1?whySay(N[0],m):'<p><b>'+esc(N[0].n)+'</b>: '+N.length+' seasons, typically '+whyMiss(N,m).toFixed(1)+' points off. Tap one of its dots.</p>';}
  else if(t==='')h='<p>No team called “'+esc(WY.team)+'” here.</p>';
  $('#whyd-t').innerHTML=h||'<p>Tap a dot, or find your team.</p>';
  $('#whyd-n').innerHTML='<div><b>'+Math.round(whyPairs(L,m))+'%</b>of the time, the better of two teams was ahead in the guess</div><div><b>'+whyMiss(L,m).toFixed(1)+'</b>points per 100 off, typically</div>';
}
function whySay(r,m){
  var d=r.net-r[m],live=WD.now&&r.s===WD.now.seasons[0];
  return '<p><b>'+esc(r.n)+', '+esc(r.s)+'</b>. The guess: '+sg(r[m])+'. '+(live?'So far: ':'It finished at ')+sg(r.net)+(Math.abs(d)<1?', almost exactly right.':', '+Math.abs(d).toFixed(1)+(d>0?' better':' worse')+' than the guess.')+(r.fresh>=40&&m!=='team'?' '+r.fresh+'% of its playing time went to men with no season before it.':'')+'</p>';
}
function whyPick(kind){
  var L=whyRows(),m=WY.m,b=null,e=function(i){return Math.abs(L[i][m]-L[i].net);};
  if(kind==='rand')b=Math.floor(Math.random()*L.length);
  else L.forEach(function(r,i){if(b==null||(kind==='miss'?e(i)>e(b):r.net>=15&&(L[b].net<15||e(i)<e(b))))b=i;});
  WY.team='';if($('#whyteam'))$('#whyteam').value='';WY.i=b;whyDots();
}
/* two players who score the same on teams about as strong, one far better by the rating. Settled, ranked men from the top conferences. */
function whyPool(d){
  var P=d.players,V=d.values,st=statOf('prtg'),pt=M.column(d,'pts',{adj:false,gt:false});
  return P.map(function(p,i){return i;}).filter(function(i){return ranked(d,i,'prtg')&&M.unsettled(d,st,i)==null&&M.ok(pt[i])&&pt[i]*70>=14&&P[i][C.head]&&REG.high_major.indexOf(String(P[i][C.conf]))>=0;}).map(function(i){return {i:i,p:Math.round(pt[i]*700)/10,r:V.prtg.r[i],t:d.rparts.team[i],n:d.rparts.recruiting[i]};});
}
function whyDeal(){
  var L=WG.pool,tries=0;WY.said=null;WY.pair=null;
  while(tries++<4000){
    var a=L[Math.floor(Math.random()*L.length)],b=L[Math.floor(Math.random()*L.length)],k=Math.min(a.i,b.i)+'-'+Math.max(a.i,b.i);
    if(a.i===b.i||Math.abs(a.p-b.p)>.3||Math.abs(a.r-b.r)<4||Math.abs(a.t-b.t)>1||Math.abs(a.n-b.n)>1||Math.max(a.r,b.r)<6||WY.seen[k])continue;
    WY.seen[k]=1;WY.pair=[a,b];return;
  }
}
function whyGame(){
  var b=$('#whyg');if(!b)return;if(!WY.pair){b.innerHTML='<p class="pool-n">This season’s pairs come once enough players have settled.</p>';return;}
  var d=WG.d,P=d.players,said=WY.said,win=WY.pair[0].r>WY.pair[1].r?0:1,q=d.rparts,w=WY.pair[win].i,o=WY.pair[1-win].i;
  var h='<div class="whyp">'+WY.pair.map(function(x,k){var p=P[x.i];return '<button type="button" data-whyc="'+k+'"'+(said==null?'':' disabled')+' class="'+(said==null?'':k===win?'win':'lose')+'">'+photo(p)+'<b>'+esc(p[C.name])+'</b><small>'+esc(tname(p[C.team]))+' · '+esc(p[C.pos])+'</small><span>'+x.p.toFixed(1)+' points per 70</span>'+(said==null?'<u>Tap if he helps more</u>':'<em>'+sg(x.r)+'</em>')+'</button>';}).join('')+'</div>';
  if(said!=null){
    var top=MADE.map(function(m){return [m[1].toLowerCase().replace(', ',' and '),q[m[0]][w]-q[m[0]][o]];}).sort(function(a,c){return c[1]-a[1];}).filter(function(x){return x[1]>=.5;}).slice(0,3);
    h+='<div class="whya" aria-live="polite"><p><b>'+(said===win?'Right.':'Not this time.')+'</b> '+esc(P[w][C.name])+' rates '+(WY.pair[win].r-WY.pair[1-win].r).toFixed(1)+' points per 100 higher on the same scoring. Where it comes from: '+top.map(function(x){return esc(x[0])+' ('+sg(x[1])+')';}).join(', ')+'.</p><button type="button" class="btn" data-whyn="1">Next pair</button><span class="pool-n">You have '+WY.right+' of '+WY.of+'</span></div>';
  }
  b.innerHTML=h;
}
/* where it runs high or low */
var WGR=[['Players who changed teams',[['up','To a much better team'],['side','To a similar team'],['down','To a much weaker team']]],['Year in school',[['fr','Freshmen'],['so','Sophomores'],['jr','Juniors and seniors']]],['Position',[['guard','Guards'],['wing','Wings'],['forward','Forwards'],['center','Centers']]],['The highest-rated tenth',[['star','All of them'],['star55','On 50 to 60% of minutes'],['starweak','On a weak team']]]];
function whyGroups(){
  var G=WD.done.groups,lim=2.2,x=function(v){return 50+50*Math.max(-lim,Math.min(lim,v))/lim;};
  return WGR.map(function(g){return '<h3>'+g[0]+'</h3><div class="whyr" role="list">'+g[1].map(function(r){
    var v=G[r[0]],sure=Math.abs(v[0])>v[1],lo=x(v[0]-v[1]),hi=x(v[0]+v[1]);
    return '<div role="listitem"><span>'+r[1]+'</span><i class="'+(sure?'':'even')+'" aria-hidden="true"><s style="left:'+lo.toFixed(1)+'%;width:'+(hi-lo).toFixed(1)+'%"></s><u style="left:'+x(v[0]).toFixed(1)+'%"></u></i><b>'+(sure?Math.abs(v[0]).toFixed(1)+(v[0]>0?' too high':' too low'):'Fair')+'</b></div>';
  }).join('')+'</div>';}).join('');
}
function whyBars(rows,fmt,max,min){return '<div class="acbars">'+rows.map(function(r){return '<div'+(r[2]?' class="us"':'')+'><span>'+r[0]+'</span><i aria-hidden="true"><u style="width:'+(100*(r[1]-min)/(max-min)).toFixed(1)+'%"></u></i><b>'+fmt(r[1])+'</b></div>';}).join('')+'</div>';}
function vWhy(){
  return Promise.all([whyLoad(),load('s/'+IDX.current+'.json')]).then(function(a){
    var D=a[0],d=a[1],nw=D.now&&D.now.seasons[0],old=D.rows.filter(function(r){return r.s!==nw;}),y=D.done.seasons,span=y[0]+' to '+y[y.length-1];
    if(!WY.s)WY.s=nw||'all';
    if(!WG||WG.d!==d){WG={d:d,pool:d.values.prtg?whyPool(d):[]};WY.pair=null;}
    if(!WY.pair)whyDeal();
    var pr=WM.map(function(m){return [m[1],whyPairs(old,m[0]),m[0]==='rating'];}),fr=[[0,10,'Under 10%'],[10,25,'10 to 25%'],[25,40,'25 to 40%'],[40,101,'40% or more']].map(function(b){var L=old.filter(function(r){return r.fresh>=b[0]&&r.fresh<b[1];});return ['<b>'+b[2]+'</b> of minutes, '+big(L.length)+' teams',whyMiss(L,'rating'),true];});
    document.body.dataset.list=0;
    var h='<div class="ap wide"><a class="back" href="#ratings">Player ratings</a><header class="lhd gls"><h1>Why the player rating matters</h1><p>Points per game tells you who shoots a lot. The rating tells you who helps his team win.</p></header>';
    h+='<section class="card full"><div class="hd"><h2>Add up the players, and you get the team</h2></div><p class="whyl">Take each player’s number from <b>last</b> season. Put him on the team he plays for <b>now</b>. Add up the men on the floor. That is the guess, before a word about how this season went. Each dot is a team.</p>'+
      '<div class="ctrls"><span class="ctl">'+seg('whym',WM,WY.m,'Guess from')+'</span><label class="ctl" for="whys">Season<select class="sel" id="whys">'+(nw?'<option value="'+nw+'"'+(WY.s===nw?' selected':'')+'>'+nw+' so far</option>':'')+'<option value="all"'+(WY.s==='all'?' selected':'')+'>'+span+'</option>'+D.seasons.filter(function(s){return s!==nw;}).map(function(s){return '<option value="'+s+'"'+(WY.s===s?' selected':'')+'>'+s+'</option>';}).join('')+'</select></label></div>'+
      '<div class="act whyn" id="whyd-n" aria-live="polite"></div><div class="acbox" id="whyd"></div><p class="pool-n keep">Across: the guess. Up: how good the team was. Both in points per 100 possessions over an average D1 team. On the dashed line, the guess was perfect.</p>'+
      '<div class="acsay" id="whyd-t" aria-live="polite"></div><div class="ctrls"><input type="search" id="whyteam" placeholder="Find a team" aria-label="Find a team" list="whytl" value="'+esc(WY.team)+'"><datalist id="whytl">'+D.rows.filter(function(r){return r.s===D.seasons[0];}).map(function(r){return '<option value="'+esc(r.n)+'">';}).join('')+'</datalist><span class="acbt"><button type="button" class="btn" data-whyb="best">Best call on a good team</button><button type="button" class="btn" data-whyb="miss">Worst miss</button><button type="button" class="btn" data-whyb="rand">Random team</button></span></div></section>';
    h+='<section class="card full"><div class="hd"><h2>Same scoring. Who helps his team more?</h2></div><p class="pool-n">Two players this season who score the same per 70 possessions, on teams about as strong. The rating has them at least 4 points per 100 apart.</p><div id="whyg"></div></section>';
    h+='<section class="card full"><div class="hd"><h2>Pick any two teams. Which one is better?</h2></div><p class="whyl">The players’ ratings from the year before get it right <b>'+Math.round(pr[0][1])+'%</b> of the time. Points per game gets '+Math.round(pr[1][1])+'%, and a coin gets 50%.</p>'+whyBars(pr,function(v){return v.toFixed(1)+'%';},100,50)+'<p class="pool-n">Bars start at 50%, a coin flip. '+big(old.length)+' teams, '+span+', every pair within a season.</p></section>';
    h+='<section class="card full"><div class="hd"><h2>Where to trust it, and where not to</h2></div><p class="whyl">We checked '+big(D.done.men)+' player-seasons against the games they played the year after. It is fair to players who change teams. It sells freshmen short, because they get better. And it is too kind to stars on weak teams.</p><div class="whyax" aria-hidden="true"><span></span><i><em>too low</em><em>too high</em></i><span></span></div>'+whyGroups()+'<p class="pool-n">In points per 100 possessions. The band is the range the true number is likely in (95%). Gray means too close to call. Compared with other men who played 30% of their team’s minutes, '+esc(D.done.seasons.length)+' seasons.</p></section>';
    h+='<section class="card full"><div class="hd"><h2>New faces are the hard part</h2></div><p class="whyl">A freshman has no rating from last season. When 40% or more of a team’s minutes go to men like him, the guess is typically '+fr[3][1].toFixed(1)+' points off, against '+fr[0][1].toFixed(1)+' for a team with few.</p>'+whyBars(fr,function(v){return v.toFixed(1);},Math.max.apply(null,fr.map(function(r){return r[1];}))*1.05,0)+'<p class="pool-n">Typical miss in points per 100, by the share of a team’s minutes that went to men with no D1 season the year before. '+span+'. Lower is better.</p></section>';
    h+='<section class="card full"><details class="posn"><summary>How the test works, and what it can’t say</summary><p>Every guess knows who played and how much, because the question is whether the ratings are right about the players, not whether anyone saw the injuries coming. To forecast games, use <a href="#predictions">Predictions</a>.</p><p>No season is graded with weights that had seen it: each season’s ratings use weights learned on earlier seasons only, and each guess is set on the other seasons. Every guess also knows how many minutes went to men with no season before, and how good the program was. The team guess is last season’s rating of the team, pulled toward average.</p><p>It is a team test. Add up five or ten players and the noise cancels. One player’s rating has more of it, so treat two men a point apart as even.</p></details></section>';
    pending.push(whyDots,whyGame);
    return {html:h+'</div>',cur:'leaders'};
  });
}
document.addEventListener('click',function(e){
  var t=e.target.closest('[data-whym],[data-whyb],[data-whyc],[data-whyn]'),b;
  if(t){
    if(t.dataset.whym){WY.m=t.dataset.whym;document.querySelectorAll('[data-whym]').forEach(function(x){x.setAttribute('aria-pressed',x===t);});whyDots();}
    if(t.dataset.whyb)whyPick(t.dataset.whyb);
    if(t.dataset.whyc!=null&&WY.said==null){WY.said=+t.dataset.whyc;WY.of++;if(WY.pair[WY.said].r>WY.pair[1-WY.said].r)WY.right++;whyGame();}
    if(t.dataset.whyn){whyDeal();whyGame();}
    return;
  }
  if(b=e.target.closest('#whyd')){
    var r=b.getBoundingClientRect(),x=e.clientX-r.left,y=e.clientY-r.top,k=null,best=700,L=whyRows(),own=whyTeam(L);
    WD.xy.forEach(function(q,i){var s=(q[0]-x)*(q[0]-x)+(q[1]-y)*(q[1]-y);if(own&&L[i].id!==own)s+=300;if(s<best){best=s;k=i;}});
    if(k!=null){WY.i=k;whyDots();}
  }
});
document.addEventListener('change',function(e){if(e.target.id==='whys'){WY.s=e.target.value;WY.i=null;whyDots();}});
document.addEventListener('input',function(e){if(e.target.id==='whyteam'){WY.team=e.target.value;WY.i=null;whyDots();}});
