/* ---------- a player's games ---------- */
/* Adam, Dec 29, 2026: "I want to be able to like click that game and just see his numbers of that game ... Was he above his normal stuff?
   Was he below?" A row of the game log opens on that night against the average of his other games. The sums are in savant-cbb.js
   (against, logSplits), where the tests can reach them. */
var GL=null;   // the log on screen: {L, T, name}
/* what the cuts need that the log does not carry: days since his team's last game, and where the opponent's defense ranks. A game counts where
   the pipeline counts it: against D1, both teams' boxes on file and, in the box-score seasons, a minute at least (later ones count a few seconds). */
function logMore(L,T,tb,box){
  var R=T.results.slice().sort(function(a,b){return a[1]<b[1]?-1:1;}),day={},dfn={};
  R.forEach(function(g,k){day[g[0]]=k?Math.round((Date.parse(g[1])-Date.parse(R[k-1][1]))/864e5):null;});
  if(tb){var at=teamPlaces(tb,'adjd');tb.teams.forEach(function(r){var x=at(r);dfn[r.id]=x?x.rank:null;});}
  L.forEach(function(g){g.counts=!g.nd&&!oneBox(T,g)&&(g.min>0||!box);g.days=day[g.gid]==null?null:day[g.gid];g.dfn=dfn[g.opp]==null?null:dfn[g.opp];});
  return L;
}
function gameSay(A,g){
  var x={};A.forEach(function(r){x[r.key]=r;});
  var p=x.pts.diff,m=x.min.diff,t=x.ts.diff,n=Math.abs(p)<10?num(Math.abs(p)):Math.round(Math.abs(p));
  return (Math.abs(p)<1.5?'Scored about what he usually does':'Scored '+n+(p>0?' more':' fewer')+' than he usually does')+(Math.abs(m)<4?'':', in '+Math.round(Math.abs(m))+(m>0?' more':' fewer')+' minutes')+(t==null||g.fga+.475*g.fta<3?'':Math.abs(t)<5?', and shot about as well':t>0?', and shot better':', and shot worse')+'.';
}
function gamePanel(g){
  var A=g.min>0?M.against(GL.L,g):null,f=function(r,v){return v==null?'—':r.key==='ts'?num(v,0)+'%':String(v);},u=function(r){return r.usual==null?'—':r.key==='ts'?num(r.usual,0)+'%':num(r.usual);};
  var box=[['Minutes',g.min==null?'—':num(g.min,0)],['Points',g.pts],['Shots',g.fgm+' of '+g.fga],['Threes',g.m3+' of '+g.a3],['Free throws',g.ftm+' of '+g.fta]];
  var h='<div class="gxh"><b>'+(A?esc(gameSay(A,g)):'His numbers that night')+'</b><small>'+box.slice(2).map(function(b){return b[0]+' '+b[1];}).join(', ')+(g.start?'. Started':'. Came off the bench')+'</small></div>';
  if(!A)return h+'<p class="cnote">'+(g.min>0?'It takes 3 other games against D1 teams to say what is usual for him.':'He has no minutes on file for this game.')+'</p>'+(g.min>0?'<div class="gxr gx0">'+M.LOG_STATS.map(function(s){var v=s[0]==='ts'?M.logRow('',[g]).ts:g[s[0]];return '<div><span>'+s[1]+'</span><b>'+f({key:s[0]},s[0]==='min'?Math.round(v):v)+'</b></div>';}).join('')+'</div>':'');
  return h+'<div class="gxr"><div class="gxt" aria-hidden="true"><span></span><b>This game</b><small>Usual</small><i><u>Less</u><u>More</u></i></div>'+A.map(function(r){
    var z=r.z==null?0:clamp(r.z,-2.5,2.5),w=20*Math.abs(z),good=r.kind==='low'?-z:z,c=r.kind==='context'?cssv('--tend'):col(clamp(50+good*20,1,99));
    return '<div><span>'+r.label+(r.kind==='low'?'<em>Lower is better</em>':'')+'</span><b>'+f(r,r.key==='min'?Math.round(r.v):r.v)+'</b><small>'+u(r)+'</small><i role="img" aria-label="'+(r.diff==null?'no shots':sg(r.diff)+' against his usual')+'">'+(r.diff==null?'':'<s style="background:'+c+';width:'+w.toFixed(1)+'%;'+(z<0?'right':'left')+':50%"></s>')+'</i></div>';}).join('')
    +'</div><p class="cnote">Usual: the average of his '+A[0].games+' other games against D1 teams this season. A bar is as long as the gap is big for him, by how much he swings from game to game. Red is good, blue is not.'+(g.nd?' This one was against a team outside D1, so it counts in no average.':'')+' <a href="#night-'+esc(S.season)+'/'+esc(g.gid)+'/'+esc(S.lastP)+'">Every number from this game</a></p>';
}
function gameToggle(gid,on,show){
  var tr=document.querySelector('tr[data-g="'+gid+'"]');if(!tr||!GL)return;
  var nx=tr.nextElementSibling,is=nx&&nx.classList.contains('gx'),b=tr.querySelector('.gb');if(on==null)on=!is;
  if(on&&!is){var g=GL.L.filter(function(x){return x.gid===gid;})[0];tr.insertAdjacentHTML('afterend','<tr class="gx"><td colspan="13"><div class="gxp">'+gamePanel(g)+'</div></td></tr>');}
  if(!on&&is)nx.remove();
  tr.classList.toggle('on',on);if(b)b.setAttribute('aria-expanded',on);
  var k=GAMES.indexOf(gid);if(on&&k<0)GAMES.push(gid);if(!on&&k>=0)GAMES.splice(k,1);
  if(on&&show)tr.scrollIntoView({block:'center',behavior:matchMedia('(prefers-reduced-motion:reduce)').matches?'auto':'smooth'});
}
var GAMES=[];   // the games open on this page
document.addEventListener('click',function(e){
  var r=e.target.closest('tr[data-g]'),c=e.target.closest('[data-gc]');
  if(c){gameToggle(c.dataset.gc,true,true);return;}
  if(r&&!e.target.closest('a')&&!String(getSelection()))gameToggle(r.dataset.g);
});
/* ---- the cuts ---- */
/* the pipeline's, from possessions (sp), and the page's own, from the log. [key, name, group] */
var SPL=[['quality','Opponent quality','Who and where'],['dfn','Opponent’s defense','Who and where'],['quad','NET quad','Who and where'],['conf','Conference','Who and where'],
  ['site','Home / road','Who and where'],
  ['result','Wins / losses','How it went'],['margin','Close games','How it went'],['garbage','Garbage time','How it went'],
  ['form','Lately','When'],['month','Month','When'],['rest','Days off','When'],['start','Starter / bench','When'],['post','Postseason','When']];
/* Adam: "What's quad? Is that meant to be quarter?" The cutoffs are pipeline/college/build.py's (QUADS); lists.mjs holds this line to them */
var QUADW='Quad is short for quadrant, not quarter. The NCAA sorts every game into four by how good the opponent is and where it’s played. Quad 1 is the hardest: a top 30 team at home, a top 50 team on a neutral floor or a top 75 team away, by the NET, the NCAA’s own ranking. Quad 4 is the easiest. The committee that picks the tournament reads records this way.';
var SPLW={quad:QUADW,quality:'By our own team ratings, and by the AP poll. The groups overlap: a top 50 team is a top 100 team too.',dfn:'Where the other team ranks on points allowed per 100 possessions, opponent adjusted.',margin:'By the final score.',rest:'Days between his team’s games.',garbage:'Garbage time is when the game is already decided. With it in, the numbers are his whole season.',post:'The NCAA tournament, the NIT and the other events after the conference tournaments. No percentiles.'};
function splitCard(sp,own,sn){
  var tabs=SPL.filter(function(t){return sp[t[0]]||own[t[0]];});if(!tabs.length)return '';
  var cut=tabs.some(function(t){return t[0]===S.splitTab;})?S.splitTab:tabs[0][0],mine=!sp[cut],per=mine?40:S.per,G=[];
  tabs.forEach(function(t){if(G.indexOf(t[2])<0)G.push(t[2]);});
  var rows=mine?own[cut].map(function(r){return [r.name,r.g,r.min,r.pts,r.ts,r.efg,r.fg3,r.ast,r.reb,r.tov,null];}):sp[cut].map(function(r){return [cut==='quad'?r[0]+(/1$/.test(r[0])?', the hardest':/4$/.test(r[0])?', the easiest':''):r[0],r[1],r[2],r[4]*S.per,r[5],r[6],r[7],r[8]*S.per,r[9]*S.per,r[10],r[11]];});
  var u=mine?'/40 min':'/'+S.per;
  return '<section class="card full" id="splits"><div class="hd"><h2>Splits</h2><span class="meta">'+esc(sn)+', D1 opponents.'+(sp.quad?'':' NET quads: not tracked this season.')+' A split of a few games is a small sample.</span></div>'
    +'<div class="spm"><label class="ctl" for="splitsel"><span class="vh">Split by</span><select class="sel" id="splitsel">'+G.map(function(g){return '<optgroup label="'+g+'">'+tabs.filter(function(t){return t[2]===g;}).map(function(t){return '<option value="'+t[0]+'"'+(t[0]===cut?' selected':'')+'>'+t[1]+'</option>';}).join('')+'</optgroup>';}).join('')+'</select></label></div>'
    +'<div class="spt">'+G.map(function(g){return '<div class="tabs" role="group" aria-label="'+g+'"><span>'+g+'</span>'+tabs.filter(function(t){return t[2]===g;}).map(function(t){return '<button type="button" data-split="'+t[0]+'" aria-selected="'+(t[0]===cut)+'" aria-pressed="'+(t[0]===cut)+'">'+esc(t[1])+'</button>';}).join('')+'</div>';}).join('')+'</div>'
    +(SPLW[cut]||mine?'<p class="spw">'+(SPLW[cut]||'')+(mine?(SPLW[cut]?' ':'')+'Per 40 minutes here, a full game, because the game log has no possessions.':'')+'</p>':'')
    +'<div class="twrap"><table class="tbl"><thead><tr><th>Split</th><th class="r">G</th><th class="r hide-s">Min</th><th class="r">Pts'+u+'</th><th class="r">TS%</th><th class="r hide-s">eFG%</th><th class="r hide-s">3P%</th><th class="r">Ast'+u+'</th><th class="r hide-s">Reb'+u+'</th><th class="r hide-s">TOV%</th>'+(mine?'':'<th class="r hide-s">Usg</th>')+'</tr></thead><tbody>'
    +rows.map(function(r){return '<tr'+(r[0]==='All his games'?' class="tot"':'')+'><td>'+esc(r[0])+'</td><td class="r">'+r[1]+'</td><td class="r hide-s">'+num(r[2],0)+'</td><td class="r">'+num(r[3])+'</td><td class="r">'+num(r[4])+'</td><td class="r hide-s">'+num(r[5])+'</td><td class="r hide-s">'+num(r[6])+'</td><td class="r">'+num(r[7])+'</td><td class="r hide-s">'+num(r[8])+'</td><td class="r hide-s">'+num(r[9])+'</td>'+(mine?'':'<td class="r hide-s">'+num(r[10])+'</td>')+'</tr>';}).join('')+'</tbody></table></div></section>';
}
/* ---- on and off the floor ---- */
/* Adam: "I think we also have pretty wonky on-off numbers because a lot of the good players basically play all the time". He's right: the
   top 100 men by player rating have a median of about 200 possessions on the bench. So on/off is no longer a percentile. The card says
   what happened, how far luck alone could move it, and where the better answer is. */
function shaky(s){return /^(onoff|oc_)/.test(s.key);}
function floorCard(d,T,i,ix,R,sn){
  if(!T.fives||!T.fives.length||ix<0)return '';
  var on=M.withWithout(T.fives,[ix],[]),off=M.withWithout(T.fives,[],[ix]);if(!on.poss||on.net==null)return '';
  var gap=off.net==null?null:on.net-off.net,mg=off.poss?M.onOffMargin(on.poss,off.poss):null,rp=R.rapm&&R.rapm.tracked&&!R.rapm.low?R.rapm:null,h='<section class="card" id="floor"><div class="hd"><h2>On and off the floor</h2><span class="meta">His team’s points per 100 possessions, less the other team’s. Garbage time out. '+esc(R.onoff&&R.onoff.tracked?statOf('onoff').note:'')+'</span></div>';
  h+='<div class="flo"><div><small>With him on</small><b>'+sg(on.net)+'</b><small>'+n0(on.poss)+' possessions</small></div><div><small>With him off</small><b>'+(off.net==null?'—':sg(off.net))+'</b><small>'+n0(off.poss)+' possessions</small></div><div><small>Difference</small><b>'+(gap==null?'—':sg(gap))+'</b><small>'+(mg==null?'':'give or take '+Math.round(mg))+'</small></div></div>';
  if(gap!=null){
    var lo=gap-mg,hi=gap+mg,top=Math.max(30,Math.abs(lo),Math.abs(hi))*1.04,x=function(v){return (50+50*v/top).toFixed(1);};
    h+='<div class="flb" role="img" aria-label="The difference is '+sg(gap)+'. Luck alone could put it anywhere from '+sg(lo,0)+' to '+sg(hi,0)+'."><i style="left:'+x(lo)+'%;right:'+(100-x(hi)).toFixed(1)+'%"></i><u></u><s style="left:'+x(gap)+'%"></s><small style="left:'+x(lo)+'%">'+sg(lo,0)+'</small><small style="left:50%">0</small><small style="left:'+x(hi)+'%">'+sg(hi,0)+'</small></div>'
      +'<p class="flw">'+(lo<0&&hi>0?'<b>Too close to call.</b> Luck alone can move this by '+Math.round(mg)+' points either way, and that range has zero in it.':'<b>More than luck, by itself.</b> The whole range is '+(gap>0?'above':'below')+' zero. It still doesn’t know who else was on the floor.')+(off.poss<on.poss/2?' Good college players hardly sit, so there is little to compare him with.':'')+'</p>';
  }
  h+='<p class="flw">'+(rp?'<b>RAPM is the better read: '+esc(rp.shown)+'.</b> It counts the nine others out there with him.':'<b>RAPM is the better read,</b> since it counts the nine others out there with him.'+(R.rapm&&R.rapm.tracked&&R.rapm.n?' His settles in enough to use at '+n0(REG.rapm_min)+' possessions, and he has '+n0(R.rapm.n)+'.':''))+'</p>';
  var oc=REG.stats.filter(function(s){return s.key.indexOf('oc_')===0&&R[s.key].tracked&&M.ok(R[s.key].value);});
  if(oc.length)h+='<details class="flm"><summary>What changed when he was on</summary><div class="kv2">'+oc.map(function(s){return '<div><span>'+esc(s.label.replace('On/off: ','').replace(/^./,function(c){return c.toUpperCase();}))+'</span><b>'+esc(R[s.key].shown)+'</b></div>';}).join('')+'</div><p class="cnote">On minus off. No percentiles, for the same reason: too little time without him.</p></details>';
  return h+'</section>';
}
/* the men picked in With / Without, in words */
function wwSay(on,off,names){
  var n=function(L){return L.map(function(i){return esc(M.surname(names[i][1]));}).join(', ');};
  return on.length||off.length?[on.length?'With '+n(on):'',off.length?(on.length?'w':'W')+'ithout '+n(off):''].filter(Boolean).join(', '):'Nobody picked yet';
}
/* Adam, Dec 30, 2026: "when I switch between adjusted and raw, like basically nothing changes. Is that correct?" It is: most schedules
   even out, and most stats have no adjusted version. So the switch says what it moves for this player. */
function adjSay(d,i,o){
  var set=function(a){return Object.assign({},o,{adj:a});},L=REG.stats.filter(function(s){return M.hasAdj(d,s.key);}).map(function(s){return {s:s,a:M.row(d,REG,s,i,set(true)),r:M.row(d,REG,s,i,set(false))};}).filter(function(x){return x.a.pct!=null&&x.r.pct!=null&&!x.a.low;});
  if(!L.length)return '';
  L.sort(function(x,y){return Math.abs(y.a.pct-y.r.pct)-Math.abs(x.a.pct-x.r.pct);});
  var b=L[0],g=Math.abs(b.a.pct-b.r.pct),n=L.filter(function(x){return Math.abs(x.a.pct-x.r.pct)>=5;}).length;
  return '<p class="adjs"><b>What Adjusted changes for him:</b> '+(g<5?'very little. His opponents have been about average for these stats. The most any percentile moves is '+g+'.':n+' of '+L.length+' percentiles move by 5 or more. The biggest is '+esc(b.s.label)+': '+ord(b.r.pct)+' raw, '+ord(b.a.pct)+' adjusted.')+' The other stats have one version.</p>';
}
/* Best at and Worst at go to their own row in the percentiles */
document.addEventListener('click',function(e){
  var a=e.target.closest('[data-to]');if(!a)return;e.preventDefault();
  var r=document.querySelector('#pcts [data-ex="'+a.dataset.to+'"]>summary');if(!r)return;
  r.scrollIntoView({block:'center',behavior:matchMedia('(prefers-reduced-motion:reduce)').matches?'auto':'smooth'});r.focus({preventScroll:true});r.classList.add('lit');setTimeout(function(){r.classList.remove('lit');},2000);
});
