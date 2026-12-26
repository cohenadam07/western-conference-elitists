/* ---------- predictions (#predictions, #predictions/scoreboard): /cbb/predictions/now.json, pipeline/college/predictions.py ---------- */
var PV={day:null,sort:'best',open:{},find:'',rec:{},all:{}},PD=null;
var ET={timeZone:'America/New_York'};
function etDay(s){return new Date(s).toLocaleDateString('en-CA',ET);}
function etTime(s){return new Date(s).toLocaleTimeString('en-US',{timeZone:ET.timeZone,hour:'numeric',minute:'2-digit'})+' ET';}
function dayName(d,o){return new Date(d+'T12:00:00Z').toLocaleDateString('en-US',Object.assign({timeZone:'UTC'},o));}
var MD={month:'short',day:'numeric'};
function big(n){return n.toLocaleString('en-US');}
function pBy(m,h,a){return Math.abs(m)<.05?'Even':esc(PD.teams[m>0?h:a].s)+' by '+Math.abs(m).toFixed(1);}
function logo(id){return /^\d+$/.test(id)?'<img class="plg" src="https://a.espncdn.com/i/teamlogos/ncaa/500/'+id+'.png" alt="" width="32" height="32" loading="lazy" onerror="this.remove()">':'';}
/* whole numbers, never a tie: the favorite keeps the point */
function pScore(g){var h=Math.round(g.hp),a=Math.round(g.ap);if(h===a){if(g.m>0){h=Math.ceil(g.hp);a=h-1;}else{a=Math.ceil(g.ap);h=a-1;}}return [h,a];}
function pWhy(g){
  var H=PD.teams[g.h],A=PD.teams[g.a],rows=[['Team strength',pBy(g.m-g.hc-g.who-g.rest,g.h,g.a)],['Home court and travel',g.n?'Neutral floor':pBy(g.hc,g.h,g.a)]];
  if(Math.abs(g.who)>=.05)rows.push(['Who has been playing',pBy(g.who,g.h,g.a)]);
  if(Math.abs(g.rest)>=.05)rows.push(['Second game in two days',pBy(g.rest,g.h,g.a)]);
  return '<div class="pwhy"><dl class="kv">'+rows.map(function(r){return '<dt>'+r[0]+'</dt><dd>'+r[1]+'</dd>';}).join('')+'<dt class="sum">Prediction</dt><dd class="sum">'+pBy(g.m,g.h,g.a)+'</dd></dl>'+
    '<table class="tbl"><thead><tr><th>Rank of '+PD.n_teams+' in D1</th><th class="r">Overall</th><th class="r">Off</th><th class="r">Def</th></tr></thead><tbody>'+[[g.a,A],[g.h,H]].map(function(x){var t=x[1];return '<tr><td>'+teamLink(x[0])+'</td><td class="r">'+t.rk+'</td><td class="r">'+t.o+'</td><td class="r">'+t.d+'</td></tr>';}).join('')+'</tbody></table>'+
    '<p>About two games in three like this finish between <b>'+pBy(g.m-g.sd,g.h,g.a)+'</b> and <b>'+pBy(g.m+g.sd,g.h,g.a)+'</b>.</p>'+
    '<p>The preseason forecast is still '+A.pre+'% of '+esc(A.s)+'’s rating and '+H.pre+'% of '+esc(H.s)+'’s.</p></div>';
}
function pCard(g,dated){
  var H=PD.teams[g.h],A=PD.teams[g.a],s=pScore(g),hw=g.m>0,f=hw?H:A,p=Math.min(99,Math.max(50,Math.round(hw?g.w:100-g.w))),o=!!PV.open[g.gid];
  function row(t,pts,win,id){return '<span class="pt'+(win?' w':'')+'">'+logo(id)+'<span class="nm">'+esc(t.s)+' <small>No. '+t.rk+' · '+t.w+'-'+t.l+'</small></span><span class="sc">'+pts+'</span></span>';}
  return '<article class="pg"><button type="button" aria-expanded="'+o+'" data-pg="'+esc(g.gid)+'"><span class="pm"><span>'+(dated?dayName(etDay(g.start),{weekday:'short',month:'short',day:'numeric'})+', ':'')+etTime(g.start)+(new Date(g.start)-PD.lock*6e4<Date.now()?' · Locked':'')+(g.tv.length?' · '+esc(g.tv[0]):'')+'</span><span>'+(g.n?'Neutral'+(g.c?', '+esc(g.c):''):'at '+esc(H.s))+'</span></span>'+row(A,s[1],!hw,g.a)+row(H,s[0],hw,g.h)+
    '<span class="wp"><i class="f" style="width:'+p+'%">'+esc(f.ab)+' '+p+'%</i>'+(p<85?'<i class="o">'+(100-p)+'%</i>':'')+'</span><span class="say"><b>'+pBy(g.m,g.h,g.a)+'</b><u>'+(o?'Hide':'Why')+'</u></span></button>'+(o?pWhy(g):'')+'</article>';
}
function pDays(){return PD.up.map(function(g){return etDay(g.start);}).filter(function(d,i,a){return a.indexOf(d)===i;}).sort();}
function pList(){
  var T=PD.teams,v=fold(PV.find.trim()),days=pDays(),net=function(g){return T[g.h].net+T[g.a].net;};
  if(!days.length)return empty('No games between two Division I teams in the next three days.');
  var L=PD.up.filter(v?function(g){return [g.h,g.a].some(function(t){return fold(T[t].s+' '+T[t].ab).indexOf(v)>=0;});}:function(g){return etDay(g.start)===PV.day;});
  L.sort(v||PV.sort==='time'?function(a,b){return a.start<b.start?-1:a.start>b.start?1:0;}:PV.sort==='best'?function(a,b){return net(b)-net(a);}:function(a,b){return Math.abs(a.m)-Math.abs(b.m);});
  return L.map(function(g){return pCard(g,!!v);}).join('')||empty('No game for “'+PV.find+'” from '+dayName(days[0],MD)+' to '+dayName(days[days.length-1],MD)+'.');
}
function pGames(){
  var days=pDays(),today=etDay(Date.now());
  if(days.indexOf(PV.day)<0)PV.day=days.filter(function(d){return d>=today;})[0]||days[days.length-1];
  return '<div class="pbar">'+(days.length?'<span class="seg pdays" role="group" aria-label="Day">'+days.map(function(d){return '<button type="button" data-pd="'+d+'" aria-pressed="'+(d===PV.day)+'">'+dayName(d,{weekday:'short',month:'short',day:'numeric'})+'<small>'+PD.up.filter(function(g){return etDay(g.start)===d;}).length+' games</small></button>';}).join('')+'</span>':'')+
    seg('ps',[['best','Best teams'],['close','Closest'],['time','Tip time']],PV.sort,'Order')+'<label class="vh" for="pfind">Find a team</label><input id="pfind" type="search" placeholder="Find a team" autocomplete="off" value="'+esc(PV.find)+'"></div>'+
    '<div class="pgrid" id="plist">'+pList()+'</div><p class="pool-n">Games against teams outside Division I are not predicted. “No.” is where our predictive rating ranks a team among '+PD.n_teams+' D1 teams, not the AP poll.</p>';
}
function pChart(box,w){
  var W=box.clientWidth,H=230;if(!W||w.length<2)return;
  var L=30,R=14,t=26,b=28,all=[];w.forEach(function(r){all.push(r.us,r.line);});
  var lo=Math.floor(Math.min.apply(null,all)-.5),hi=Math.ceil(Math.max.apply(null,all)),step=hi-lo>8?2:1,every=Math.ceil(w.length/4),s='<svg class="gl" width="'+W+'" height="'+H+'" viewBox="0 0 '+W+' '+H+'" role="img" aria-label="Typical miss by week. '+w.map(function(r){return r.d+': WCE '+r.us+', line '+r.line;}).join('; ')+'">';
  function x(i){return L+(W-L-R)*i/(w.length-1);}
  function y(n){return t+(H-t-b)*(hi-n)/(hi-lo);}
  for(var n=lo;n<=hi;n+=step)s+='<line class="gr" x1="'+L+'" x2="'+(W-R)+'" y1="'+y(n)+'" y2="'+y(n)+'"/><text class="tk" x="0" y="'+(y(n)+4)+'">'+n+'</text>';
  w.forEach(function(r,i){if(i%every===0)s+='<text class="tk" x="'+x(i)+'" y="'+(H-6)+'" text-anchor="'+(i?'middle':'start')+'">'+dayName(r.d,MD)+'</text>';});
  [['line','--cmp'],['us','--hue']].forEach(function(k){s+='<polyline fill="none" stroke="var('+k[1]+')" stroke-width="2.5" points="'+w.map(function(r,i){return x(i).toFixed(1)+','+y(r[k[0]]).toFixed(1);}).join(' ')+'"/>'+w.map(function(r,i){return '<circle cx="'+x(i).toFixed(1)+'" cy="'+y(r[k[0]]).toFixed(1)+'" r="4" fill="var('+k[1]+')"/>';}).join('');});
  box.innerHTML=s+'</svg>';
}
/* one scoreboard: the locked games', or the replay's. id keeps their controls apart */
function pBoard(D,id,kind){
  var S=D.score,T=PD.teams,sp=dayName(S.first,MD)+' to '+dayName(S.last,MD),cells=[[S.us,'WCE predictions'],[S.line,'Closing betting line']].concat(S.old?[[S.old,'Team ratings on the Teams page']]:[]);
  var h='<section class="card full"><div class="hd"><h2>'+(S.few?'Too early to judge':S.us<=S.line?'We have been closer than the betting line':'The betting line is still closer than we are')+'</h2><span class="meta">'+big(S.n)+' '+kind+' D1 games, '+sp+'</span></div><p class="pool-n">Typical miss on the final margin, in points. Lower is better.'+(S.few?' Under 100 games, luck decides most of this.':'')+'</p><div class="pbig">'+cells.map(function(c){return '<div><b>'+c[0].toFixed(2)+'</b>'+c[1]+'</div>';}).join('')+'</div><p class="ctxnote">'+(S.win==null?'':'We picked the winner in '+S.win+'% of games, and the line’s favorite won '+S.lwin+'%. ')+'Our margin was closer than the line’s in '+big(S.closer)+' and farther off in '+big(S.farther)+'.</p></section>';
  if(S.weeks.length>1){h+='<section class="card full"><div class="hd"><h2>Typical miss by week</h2><div class="legend"><span><i class="lgb"></i>WCE</span><span><i class="lgb" style="background:var(--cmp)"></i>Closing line</span></div></div><p class="pool-n">In points, by the week’s first day. The first week is the hardest: nobody has seen the new teams play.</p><div id="'+id+'-wk" style="min-height:230px"></div></section>';pending.push(function(){var b=$('#'+id+'-wk');if(b)pChart(b,S.weeks);});}
  h+='<div class="cols even ptwo">';
  if(!S.few){var c=S.cal.filter(function(x){return x.n>=50;}),g=c.reduce(function(a,b){return Math.abs(b.said-b.won)>Math.abs(a.said-a.won)?b:a;});
    h+='<section class="card"><div class="hd"><h2>Do the odds mean what they say?</h2></div><p class="pool-n">How often favorites won, by the chance we gave them. The mark is the chance we gave.</p><div class="pcal">'+S.cal.map(function(x){return '<div><div class="l"><b>'+x.lo+' to '+x.hi+'% favorites</b><span>'+big(x.n)+' games'+(x.n<50?', small sample':'')+'</span></div><div class="tr"><i style="width:'+Math.max(x.won,28)+'%">won '+Math.round(x.won)+'%</i><s style="left:calc('+x.said+'% - 1.5px)"></s></div></div>';}).join('')+'</div><p class="ctxnote">The biggest gap is '+g.lo+' to '+g.hi+'%: we gave those favorites '+Math.round(g.said)+'% and they won '+Math.round(g.won)+'%.</p></section>';}
  var days=D.rec.map(function(r){return r.d;}).filter(function(d,i,a){return a.indexOf(d)===i;}).sort().reverse(),cur=days.indexOf(PV.rec[id])>=0?PV.rec[id]:days[0];
  var L=D.rec.filter(function(r){return r.d===cur;}).map(function(r){var m=r.hp-r.ap;return {r:r,m:m,e:Math.abs(r.m-m),le:Math.abs(r.l-m)};}).sort(function(a,b){return T[b.r.h].net+T[b.r.a].net-T[a.r.h].net-T[a.r.a].net;});
  function f(r,v,p){return Math.abs(v)<.05?'Even':esc(T[v>0?r.h:r.a].ab)+' '+Math.abs(v).toFixed(p);}
  h+='<section class="card"><div class="hd"><h2>Latest results</h2>'+seg('pr',days.map(function(d){return [id+' '+d,dayName(d,MD)];}),id+' '+cur,'Results day')+'</div><p class="pool-n">Closer than the line in '+L.filter(function(x){return x.e<x.le;}).length+' of '+L.length+' games. Best teams first.</p><div class="twrap"><table class="tbl pres"><thead><tr><th>Game</th><th class="r">We said</th><th class="r">Final</th><th class="r hide-s">Line missed by</th><th class="r">Missed by</th></tr></thead><tbody>'+(PV.all[id]?L:L.slice(0,8)).map(function(x){var r=x.r;return '<tr><td>'+esc(T[r.a].s)+' '+(r.n?'vs':'at')+' '+esc(T[r.h].s)+'</td><td class="r">'+f(r,r.m,1)+'</td><td class="r">'+f(r,x.m,0)+'</td><td class="r hide-s">'+x.le.toFixed(1)+'</td><td class="r"><b>'+x.e.toFixed(1)+'</b></td></tr>';}).join('')+'</tbody></table></div>'+(L.length>8?'<button type="button" class="btn" style="margin-top:12px" data-pall="'+id+'">'+(PV.all[id]?'Show fewer':'Show all '+L.length)+'</button>':'')+'</section></div>';
  return h;
}
function pScoreboard(){
  var S=PD.score,R=PD.replay,h='',lost=[];
  if(S.missed)lost.push(big(S.missed)+(S.missed===1?' D1 game had':' D1 games had')+' no prediction locked in time');
  if(S.void)lost.push(big(S.void)+(S.void===1?' was not':' were not')+' counted because the tip, teams or site changed');
  h+=S.n?pBoard({score:S,rec:PD.rec},'lk','locked'):'<section class="card full"><div class="hd"><h2>The scoreboard starts with the next game</h2></div><p class="pool-n">Only predictions locked before tip count here. None of those games has finished yet.</p></section>';
  if(lost.length)h+='<p class="ctxnote">'+lost.join(', and ')+'.</p>';
  if(R)h+='<p class="preplay"><b>Before the scoreboard began: a replay.</b> These '+big(R.score.n)+' games were predicted after the fact, each from earlier games only. They are not part of the record.</p>'+pBoard(R,'rp','replayed');
  return h;
}
function vPredictions(sub){
  return load('predictions/now.json').then(function(d){
    PD=d;var sc=sub==='scoreboard';
    function tab(k,l,on){return '<button type="button" role="tab" aria-selected="'+on+'" data-ptab="'+k+'">'+l+'</button>';}
    return {cur:'predictions',html:'<section class="trow"><div><h1>Predictions</h1><p class="sub">A score and a win chance for every coming game between two Division I teams, locked before tip and graded in public. Results through '+esc(dateShort(d.through))+'.</p></div></section><div class="tabs" role="tablist" aria-label="Predictions">'+tab('','Games',!sc)+tab('/scoreboard','Scoreboard',sc)+'</div>'+(sc?pScoreboard():pGames())+
      '<section class="card full exp"><div class="hd"><h2>How it works</h2></div><ul class="phow"><li><b>Before the season,</b> each player’s Savant value and minutes are forecast from his last two seasons, his class and any transfer, then added up. How the team rated the last three seasons counts too, and so does its coach’s record of beating this forecast.</li><li><b>During it,</b> every result moves the rating, adjusted for opponent, site and pace. Part of any hot or cold shooting from three and at the line is taken out, because little of it lasts.</li><li><b>For each game,</b> it adds home court, that building’s own edge, travel, altitude, a second game in two days, who has played lately, and how each team earns its rating (rebounds and turnovers, for example).</li><li><b>Matchups are not in it.</b> We tested style against style, position against position, height, rematches and shot zones on past games. None made predictions better.</li><li><b>Each prediction locks</b> at least an hour before tip. The <a href="/cbb/predictions/locked-'+esc(d.season)+'.json">full list</a>, with the time each one was made, is open to anyone.</li><li><b>It does not read injury news.</b> It notices a regular is out only once he has missed a game. It never uses the betting line.</li><li><b>Typical miss</b> squares each miss, averages them and takes the root, so big misses count more.</li></ul></section>'};
  });
}
document.addEventListener('click',function(e){
  var t=e.target.closest('[data-pd],[data-ps],[data-pg],[data-pr],[data-pall],[data-ptab]');if(!t)return;var d=t.dataset;
  if(d.ptab!=null){location.hash='#predictions'+d.ptab;return;}
  if(d.pd){PV.day=d.pd;PV.find='';}
  if(d.ps)PV.sort=d.ps;
  if(d.pg)PV.open[d.pg]=!PV.open[d.pg];
  if(d.pr){var k=d.pr.split(' ');PV.rec[k[0]]=k[1];PV.all[k[0]]=false;}
  if(d.pall)PV.all[d.pall]=!PV.all[d.pall];
  render();
});
document.addEventListener('input',function(e){if(e.target.id==='pfind'){PV.find=e.target.value;$('#plist').innerHTML=pList();}});

