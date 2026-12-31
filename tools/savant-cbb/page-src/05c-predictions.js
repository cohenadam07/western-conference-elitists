/* ---------- predictions (#predictions; its accuracy charts are 05e-accuracy.js): /cbb/predictions/now.json, pipeline/college/predictions.py ---------- */
var PV={day:null,sort:'best',open:{},find:''},PD=null;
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
function vPredictions(sub){
  var sc=sub==='accuracy';
  return Promise.all([load('predictions/now.json'),load('predictions/accuracy.json').catch(function(){return null;})]).then(function(a){
    PD=a[0];AI=a[1];return sc&&AI?acLoad():null;
  }).then(function(G){
    var d=PD;
    return {cur:'predictions',html:'<div class="ap wide">'+pageTop('predictions',sc?'predictions/accuracy':'predictions',{why:'<wce-why k="cbb.predictions"></wce-why>'})+(sc?acPage(G):acStrip()+pGames())+
      '<details class="card full exp" id="phow"'+(PV.how?' open':'')+'><summary><h2>How it works</h2></summary><ul class="phow"><li><b>Before the season,</b> each player’s box score value and minutes are forecast from his last two seasons, his class and any transfer, then added up. How the team rated the last three seasons counts too, and so does its coach’s record of beating this forecast.</li><li><b>During it,</b> every result moves the rating, adjusted for opponent, site and pace. Part of any hot or cold shooting from three and at the line is taken out, because little of it lasts.</li><li><b>For each game,</b> it adds home court, that building’s own edge, travel, altitude, a second game in two days, who has played lately, and how each team earns its rating (rebounds and turnovers, for example).</li><li><b>Matchups are not in it.</b> We tested style against style, position against position, height, rematches and shot zones on past games. None made predictions better.</li><li><b>Each prediction locks</b> at least an hour before tip. The <a href="/cbb/predictions/locked-'+esc(d.season)+'.json">full list</a>, with the time each one was made, is open to anyone.</li><li><b>It does not read injury news.</b> It notices a regular is out only once he has missed a game. It never uses the betting line.</li><li><b>Typical miss</b> squares each miss, averages them and takes the root, so big misses count more.</li><li><b>Past seasons</b> were tested after the fact: each game was predicted from earlier games only, by a model built after most of them were played.</li></ul></details></div>'};
  });
}
document.addEventListener('click',function(e){
  var t=e.target.closest('[data-pd],[data-ps],[data-pg]');if(!t)return;var d=t.dataset;
  if(d.pd){PV.day=d.pd;PV.find='';}
  if(d.ps)PV.sort=d.ps;
  if(d.pg)PV.open[d.pg]=!PV.open[d.pg];
  render();
});
document.addEventListener('toggle',function(e){if(e.target.id==='phow')PV.how=e.target.open;},true);
document.addEventListener('input',function(e){if(e.target.id==='pfind'){PV.find=e.target.value;$('#plist').innerHTML=pList();}});
/* the home page's taste of it: the best games on the next day that has any */
function homeNext(doc){
  var none='No games between two Division I teams in the next three days.',title='Next games',L=[];
  if(doc){
    PD=doc;var T=doc.teams,today=etDay(Date.now()),days=pDays(),day=days.filter(function(x){return x>=today;})[0];
    if(day){title=(day===today?'Today’s':dayName(day,{weekday:'long'})+'’s')+' best games';
      L=doc.up.filter(function(g){return etDay(g.start)===day;}).sort(function(a,b){return T[b.h].net+T[b.a].net-T[a.h].net-T[a.a].net;}).slice(0,6).map(function(g){
        var hw=g.m>0,f=hw?g.h:g.a,o=hw?g.a:g.h,p=Math.min(99,Math.max(50,Math.round(hw?g.w:100-g.w)));
        return listRow({href:'#predictions',rk:'',pic:'<span class="pfp" aria-hidden="true">'+teamMark(f)+'</span>',name:T[f].s+' by '+Math.abs(g.m).toFixed(1),meta:(g.n?'vs ':hw?'vs ':'at ')+esc(T[o].s)+' · '+etTime(g.start),v:p+'%'},S.season);});}
  }
  return homeCard(title,'#predictions','Predictions',L,none);
}

