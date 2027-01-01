/* ---------- one player, one game ---------- */
/* Adam, Dec 30, 2026: "there should be an entire page for Mo Krivas against St. John's ... basically everything we track in this game, and how
   it normally is, so we can see like, was it a hot game, a cold game". #night-<season>/<game>/<player>. The sums are in savant-cbb.js (night, gameScores). */
/* every man's usual game score: the average of his other games, where he has three */
function usualOf(rate,tb,files,gid){
  var u={};files.forEach(function(D){var G=M.gameScores(rate,tb,D),by={};Object.keys(G).forEach(function(k){if(k!==gid)Object.keys(G[k]).forEach(function(id){(by[id]=by[id]||[]).push(G[k][id]);});});Object.keys(by).forEach(function(id){if(by[id].length>2)u[id]=by[id].reduce(function(a,b){return a+b;},0)/by[id].length;});});
  return u;
}
var NGR=[['box','The box score',''],['shot','How he shot',''],['per','Per 40 minutes','A full game’s worth, so a short night and a long one compare'],['role','His role','How much he did, not how well']];
function nightWord(r){
  var z=r.z,t=r.place===1?'His best game of the season':r.place===r.of?'His worst game of the season':z>=1.2||z>=.4&&r.place<=r.of/4?'A hot night':z>=.4?'Better than usual':z>-.4?'About his usual':z>-1.2&&r.place<=r.of*.75?'Worse than usual':'A cold night';
  return t+'.';
}
/* the team's score with him on the floor and off it, from both teams' possessions. Null where they are not on file or don't add up. */
function floorOf(g,pid,Me,Op){
  if(!Me||!Op)return null;var o={on:[0,0,0],off:[0,0,0]},all=[0,0];
  [[Me,'five',0],[Op,'opp_five',1]].forEach(function(q){var k={};q[0].cols.forEach(function(c,i){k[c]=i;});q[0].rows.forEach(function(r){if(String(r[k.gid])!==g.gid)return;var s=o[(r[k[q[1]]]||[]).map(String).indexOf(pid)>=0?'on':'off'];s[q[2]]+=r[k.pts];all[q[2]]+=r[k.pts];if(!q[2])s[2]++;});});
  return all[0]===g.pf&&all[1]===g.pa&&o.on[2]?o:null;
}
function vNight(sn,gid,pid){
  if(!IDX.seasons.some(function(s){return s.season===sn;}))return Promise.resolve({html:empty('We don’t have that season.'),cur:'leaders'});
  S.season=sn;document.body.dataset.list=0;var none=function(){return null;},deep=sn>=GAMES_FROM;
  return Promise.all([load('s/'+sn+'.json'),load('teams/'+sn+'.json'),deep?load('next/wild-'+sn+'.json').catch(none):null,sn===IDX.current?NX('matchups').catch(none):null]).then(function(a){
    var d=a[0],i=d.players.findIndex(function(p){return p[C.id]===pid;}),p=d.players[i];
    if(!p)return {html:empty('No player with that id that season.'),cur:'leaders'};
    var me=String(p[C.team]);S.lastP=pid;S.lastT=p[C.team];
    return load('t/'+sn+'/'+me+'.json').then(function(T){
      var ix=T.roster.findIndex(function(r){return String(r[0])===pid;}),L=logMore(logOf(T,ix),T,a[1],d.tier==='box'),g=L.filter(function(x){return String(x.gid)===gid;})[0];
      if(!g)return {html:empty('He isn’t in the box score of that game.'),cur:'leaders'};
      /* what his team did in each game, for usage */
      var tm={};Object.keys(T.log).forEach(function(k){T.log[k].forEach(function(x){var t=tm[x[0]]=tm[x[0]]||[0,0];t[0]+=x[10]+.44*x[14]+x[17];t[1]+=x[7]>0?x[7]:0;});});
      var G=a[2]?M.gameScores(a[2].rate,a[1].teams,T):{};
      L.forEach(function(x){var t=tm[x.gid]||[0,0];x.tp=t[0];x.tm=t[1];x.score=G[x.gid]&&G[x.gid][pid]!=null?G[x.gid][pid]:null;});
      return Promise.all(deep&&!g.nd?[load('pos/'+sn+'/'+me+'.json').catch(none),load('pos/'+sn+'/'+g.opp+'.json').catch(none)]:[null,null]).then(function(b){
        var A=M.night(L,g),x={};(A||[]).forEach(function(r){x[r.key]=r;});
        var won=g.pf>g.pa,vs=(g.neutral||g.home?'vs ':'at ')+tname(g.opp),nm=M.surname(p[C.name]),at=L.indexOf(g),go=function(q,t){return q?'<a class="cap" href="#night-'+esc(sn)+'/'+esc(q.gid)+'/'+esc(pid)+'">'+t+'</a>':'';},played=L.filter(function(q){return q.min>0;}),pk=played.indexOf(g);
        var h='<div class="ap">'+backPill('#player-'+esc(pid)+'/'+esc(sn)+'/games',esc(p[C.name]))+'<header class="lhd gls ent">'+head(p)+'<div><h1>'+esc(p[C.name])+' '+esc(vs)+'</h1><p>'+esc(g.date)+' · '+esc(tname(me))+' '+(won?'won':'lost')+' '+g.pf+' to '+g.pa+(g.nd?' · not a Division I opponent':'')+'</p></div><div class="lhb">'+(deep&&!g.nd?'<a class="cap" href="#game-'+esc(sn)+'/'+esc(gid)+'">The whole game</a>':'')+'<a class="cap" href="#player-'+esc(pid)+'/'+esc(sn)+'">His page</a></div></header>';
        /* the verdict */
        h+='<section class="card full nvd"><div class="hd"><h2>'+(x.score?nightWord(x.score):A?esc(gameSay(M.against(L,g),g)):'His numbers that night')+(x.score?'<wce-why k="cbb.game"></wce-why>':'')+'</h2></div>';
        if(x.score)h+='<div class="nvs">'+'<div><small>Game score</small><b style="background:'+col(clamp(50+22*x.score.z,1,99))+';color:'+inkOn(col(clamp(50+22*x.score.z,1,99)))+'">'+num(x.score.v)+'</b></div><div><small>His usual</small><b>'+num(x.score.usual)+'</b></div><div><small>Among his games</small><b>'+ord(x.score.place)+'<em> best of '+x.score.of+'</em></b></div></div><p class="flw">'+esc(gameSay(M.against(L,g),g))+' Game score is one number for the night: points better than an average D1 player, adjusted for the opponent.</p>'+strip(played,g,sn,pid);
        else if(!deep)h+='<p class="flw">Game scores start in '+GAMES_FROM+'.</p>';
        h+='<p class="nln">'+[g.fgm+' of '+g.fga+' shooting',g.m3+' of '+g.a3+' from three',g.ftm+' of '+g.fta+' at the line',g.start?'started':'came off the bench'].join(' · ')+'</p>'+'<div class="lhb nav2">'+go(played[pk-1],'Game before')+go(pk>=0?played[pk+1]:null,'Next game')+'</div></section>';
        if(!A)h+='<section class="card full">'+(g.min>0?'<div class="gxp">'+(GL={L:L,T:T},gamePanel(g))+'</div>':empty('He has no minutes on file for this game.'))+'</section>';
        else{
          h+='<div class="cols ngc">'+NGR.map(function(q){return '<section class="card"><div class="hd"><h2>'+q[1]+'</h2>'+(q[2]?'<span class="meta keep">'+q[2]+'</span>':'')+'</div>'+nightTable(A.filter(function(r){return r.group===q[0];}))+'</section>';}).join('')+'</div>';
          h+='<p class="pool-n keep">Usual: his '+A[A.length-1].games+' other games against D1 teams this season. Percentages count every shot in them, not an average of nights. A bar is as long as the gap is big for him, by how much he swings from game to game. Red is good, blue is not, gray is only more or less. Rank: 1st is his best of the season, or his most for his role.</p>';
        }
        h+='<div class="cols ngc">'+floorNight(floorOf(g,pid,b[0],b[1]),T,ix,me,nm)+upAgainst(a[1],g,a[3],p[C.pos])+'</div>';
        h+='<p class="pool-n keep">Not on file for a single game: where his shots came from, who guarded him, and offensive and defensive rebounds apart.</p></div>';
        return {html:h,cur:'leaders',name:p[C.name]+' '+vs};
      });
    });
  });
}
function nightTable(R){
  var pc=function(k){return /^(ts|efg|fg2|fg3|ft|usg)$/.test(k);},f=function(r,v,own){return v==null?'—':pc(r.key)?num(v,0)+'%':own&&r.group!=='per'?String(Math.round(v)):num(v);},top=Math.max.apply(null,R.map(function(r){return r.of||0;}));
  return '<div class="gxr ngt"><div class="gxt" aria-hidden="true"><span></span><b>This game</b><small>Usual</small><i><u>Less</u><u>More</u></i><em>Rank</em></div>'+R.map(function(r){
    var z=r.z==null?0:clamp(r.z,-2.5,2.5),w=20*Math.abs(z),good=r.kind==='low'?-z:z,c=r.kind==='context'?cssv('--tend'):col(clamp(50+good*20,1,99));
    return '<div><span>'+r.label+(r.kind==='low'?'<em>Lower is better</em>':'')+'</span><b>'+f(r,r.v,1)+'</b><small>'+f(r,r.usual)+'</small><i role="img" aria-label="'+(r.diff==null?'none tried':sg(r.diff)+' against his usual')+'">'+(r.diff==null?'':'<s style="background:'+c+';width:'+w.toFixed(1)+'%;'+(z<0?'right':'left')+':50%"></s>')+'</i><em>'+(r.place==null?'':ord(r.place)+(r.of<top?'<small> of '+r.of+'</small>':''))+'</em></div>';}).join('')+'</div>';
}
/* every game's score as a bar, this one lit; a tap goes to that night */
function strip(L,g,sn,pid){
  var X=L.filter(function(x){return x.score!=null;}),hi=Math.max.apply(null,X.map(function(x){return x.score;}).concat([4])),lo=Math.min.apply(null,X.map(function(x){return x.score;}).concat([0])),w=hi-lo,z=100*hi/w;
  return '<div class="nst" role="list" aria-label="His game scores this season">'+X.map(function(x){var t=x.date+', '+(x.neutral||x.home?'vs ':'at ')+tname(x.opp)+': '+num(x.score);return '<a role="listitem" href="#night-'+esc(sn)+'/'+esc(x.gid)+'/'+esc(pid)+'"'+(x===g?' aria-current="true"':'')+' title="'+esc(t)+'" aria-label="'+esc(t)+'"><i style="top:'+(x.score>0?100*(hi-x.score)/w:z).toFixed(1)+'%;height:'+Math.max(1.5,100*Math.abs(x.score)/w).toFixed(1)+'%"></i></a>';}).join('')+'<u style="top:'+z.toFixed(1)+'%"></u></div><p class="nsk"><span>'+esc(X[0].date)+'</span><span>Game score, every game. Tap one</span><span>'+esc(X[X.length-1].date)+'</span></p>';
}
function floorNight(F,T,ix,me,nm){
  if(!F)return '';
  var n=function(s){return s[0]-s[1];},row=function(t,s){return '<div><small>'+t+'</small><b>'+(n(s)>0?'+':n(s)<0?'−':'')+Math.abs(n(s))+'</b><small>'+s[0]+' to '+s[1]+', '+s[2]+' possessions</small></div>';},u=T.fives&&T.fives.length?M.withWithout(T.fives,[ix],[]):null;
  return '<section class="card"><div class="hd"><h2>With him on the floor</h2></div><div class="flo two">'+row('With '+esc(nm),F.on)+row('Without him',F.off)+'</div><p class="flw">'+esc(own(tname(me)))+' score in this game while he was out there, and while he sat.'+(u&&u.net!=null?' Over the season '+esc(tname(me))+' is '+sg(u.net)+' per 100 possessions with him.':'')+' One game of this is mostly luck and who he played with.</p></section>';
}
/* what the other team is good at, by place in D1 */
/* ---------- who a defense slows down ---------- */
/* Adam, Dec 30, 2026: "how the other team usually performs against this type of player". next/matchups.json, made each morning by pipeline/college/next_matchups.py.
   Points and shots by position hold up on later games; making one position miss more than another never did, so true shooting is one number for everybody. */
var SLW=['Guards','Wings','Forwards','Centers'],pcs=function(v){v=Math.round(v);return (v>0?'+':v<0?'−':'')+Math.abs(v)+'%';},slWord=function(v){v=Math.round(v);return v?Math.abs(v)+'% '+(v<0?'less':'more')+' than usual':'about their usual';};
/* 100 is the hardest defense on that number, 0 the easiest */
function slPlace(D,id,f){var v=f(D.teams[id]),L=Object.keys(D.teams).map(function(k){return f(D.teams[k]);}),n=L.length;return clamp(100*(L.filter(function(x){return x>v;}).length+.5)/n,1,99);}
/* The two forecast columns carry the names Adam gave them, Dec 30, 2026: "Predicted scoring, predicted volume." */
/* Adam, Dec 30, 2026: "how does predicted volume increase for every position? Because of their pace?" The numbers are for the same minutes, so a
   fast team raises everybody. The line is there when a team is 5% or more off D1's pace and the shots we expect lean the same way: a fast team
   that still gives up fewer shots would read as a contradiction. An opponent's own pace is in his usual already, so what is left is theirs over D1's. */
function paceLine(name,tempo,lg,vol){
  var v=lg>0&&tempo>0?Math.round(100*(tempo/lg-1)):0,m=vol.reduce(function(a,b){return a+b;},0);
  return Math.abs(v)>=5&&v*m>0?esc(name)+' plays '+(v>0?'fast':'slow')+', so everybody gets about '+Math.abs(v)+'% '+(v>0?'more':'fewer')+' chances.':'';
}
function slowCard(D,id,tm,lg){
  var r=D&&D.teams[id];if(!r)return '';
  var pl=paceLine(tm.name,tm.tempo,lg,r.fga[1]),lo=Math.round(Math.min.apply(null,r.pts[1])),W=SLW.filter(function(q,i){return Math.round(r.pts[1][i])===lo;});
  var one=function(s,i){var v=r[s][1][i];return '<td class="r">'+chip(slPlace(D,id,function(t){return t[s][1][i];}),pcs(v))+'</td>';};
  return '<section class="card full" id="slow"><div class="hd"><h2>Who do they slow down?<wce-why k="cbb.slow"></wce-why></h2><span class="meta keep">Compared with what each player usually gets, through '+esc(dateShort(D.through))+'</span></div>'
    +'<p class="flw">'+(lo<-2?'<b>'+(W.length===4?'Everybody, about the same.':'Mostly '+acAnd(W).toLowerCase()+'.')+'</b> Expect them to score about '+slWord(lo)+'.':'<b>Nobody much.</b> Players score about as usual against them, or more.')+'</p>'
    +'<table class="tbl slw"><thead><tr><th></th><th class="r">Scoring so far</th><th class="r">Predicted scoring</th><th class="r">Predicted volume</th></tr></thead><tbody>'+SLW.map(function(q,i){return '<tr><td><b>'+q+'</b><small>'+r.n[i]+(r.n[i]===1?' night':' nights')+'</small></td><td class="r">'+(r.pts[0][i]==null?'—':pcs(r.pts[0][i]))+'</td>'+one('pts',i)+one('fga',i)+'</tr>';}).join('')
    +'</tbody></table>'+(pl?'<p class="flw">'+pl+'</p>':'')+'<p class="flw">'+slEx(r)+'</p><p class="ctxnote">Red is a harder defense, among '+Object.keys(D.teams).length+' D1 teams. Predicted is our forecast. It sits closer to zero than what has happened so far, because a few nights are mostly luck. How well players shoot (true shooting) next game: '+pcs(r.ts[1])+' for every position. No defense we tested makes one position miss more than another.</p></section>';
}
/* one cell said in words, for the position they are expected to hold down most */
function slEx(r){
  var i=r.pts[1].indexOf(Math.min.apply(null,r.pts[1])),a=Math.round(r.pts[1][i]),b=Math.round(r.fga[1][i]),w=function(v,n){return v?Math.abs(v)+'% '+(v<0?'fewer':'more')+' '+n:'about as many '+n;};
  return 'How to read it: the next '+SLW[i].toLowerCase().slice(0,-1)+' they play should score '+w(a,'points')+' than he usually does, on '+w(b,'shots')+', for the same minutes.';
}
/* ---------- who beats them ---------- */
/* Adam, Dec 30, 2026: "Same idea but the reverse, is there anyone who plays better against them than their baseline", then: "they all just say no
   position beats them. Remember how I wanted this to be descriptive. Basically like the mirror of The Who do they slow down ... let’s just say
   what positions do better against them if there’s any". So it leads with the positions that have scored more than usual so far (what happened),
   each with the forecast from the card above. It went by the forecast alone before, and 193 of 365 teams said nobody.
   The men are what happened too (next_matchups.py beaters). A big night against a team says nothing about the next one (matchups/beats.py). */
function slAmt(v,n){v=Math.round(v);return v?Math.abs(v)+'% '+(v<0?'fewer':'more')+' '+n:'About as many '+n;}
function beatUp(r){return SLW.map(function(q,i){return i;}).filter(function(i){return r.pts[0][i]!=null&&Math.round(r.pts[0][i])>0;}).sort(function(a,b){return r.pts[0][b]-r.pts[0][a];});}
function beatSay(r){
  var U=beatUp(r),B=U.filter(function(i){return Math.round(r.pts[0][i])>=3;}),few=SLW.filter(function(q,i){return r.pts[0][i]==null;});
  var t=B.length===4?'<b>Every position, so far.</b> '+SLW[B[0]]+' most of all.':B.length?'<b>'+acAnd(B.map(function(i,k){return k?SLW[i].toLowerCase():SLW[i];}))+', so far.</b>'
    :U.length?'<b>Nobody by much.</b> No position has scored even 3% more than usual against them.':'<b>No position, so far.</b> None has scored more than usual against them.';
  return t+(few.length?' Too few nights to judge '+acAnd(few).toLowerCase()+'.':'');
}
function beatEx(r,i){
  var n=r.n[i],f=slAmt(r.pts[1][i],'points');
  return 'So far this season, over '+(n<10?'only ':'')+n+(n===1?' night':' nights')+'. Next time we expect '+(/^About/.test(f)?'about their usual':f+' than usual')+'.';
}
function beatPos(r){
  var U=beatUp(r);if(!U.length)return '';
  return '<ul class="slp">'+U.map(function(i){return '<li><b>'+SLW[i]+'</b><b class="num">'+slAmt(r.pts[0][i],'points')+'</b><p>'+beatEx(r,i)+'</p></li>';}).join('')
    +'</ul><p class="ctxnote">Compared with their own usual, in the same minutes. What we expect next time sits closer to zero, because a few nights are mostly luck.</p>';
}
function beatCard(D,id,name,sn,d,byId){
  var r=D&&D.teams[id];if(!r||!r.up||!r.up[1])return '';var K={};D.best.forEach(function(c,i){K[c]=i;});
  var L=r.best.filter(function(b){return byId[b[K.player_id]]!=null;}),pc=Math.round(100*r.up[0]/r.up[1]);
  return '<section class="card full" id="beat"><div class="hd"><h2>Who beats them?<wce-why k="cbb.beat"></wce-why></h2><span class="meta keep">Compared with what each player usually does, through '+esc(dateShort(D.through))+'</span></div><p class="flw">'+beatSay(r)+'</p>'+beatPos(r)
    +(L.length?'<h3 class="bth">Best nights against '+esc(name)+'<small>Left: his usual game score. Right: that night.</small></h3><ol class="prk btl">'+L.map(function(b,i){
      var p=d.players[byId[b[K.player_id]]],w=b[K.team_pts]>b[K.opp_pts];
      return listRow({href:'#night-'+esc(sn)+'/'+esc(b[K.gid])+'/'+esc(p[C.id]),rk:i+1,pic:photo(p),name:p[C.name],meta:'<span class="gln">'+b[K.pts]+' pts, '+b[K.reb]+' reb, '+b[K.ast]+' ast</span>'+esc(tname(b[K.team_id]))+' '+(w?'won':'lost')+' '+b[K.team_pts]+'–'+b[K.opp_pts]+', '+esc(dateShort(b[K.date])),v:jump(num(b[K.usual]).replace('-','−'),num(b[K.score]).replace('-','−'),clamp(50+5*(b[K.score]-b[K.usual]),1,99))},sn);
    }).join('')+'</ol>':empty('Nobody has beaten his usual against them yet.'))
    +'<p class="flw"><b>A big night doesn’t mean he has their number.</b> Over 15 seasons, men who had one were back to about their usual the next time the teams met.</p><p class="ctxnote">Game score is points better than an average D1 player that night, adjusted for the opponent. His usual is the average of his other games against D1 teams this season. He needs eight games, and 10 minutes that night. All together, men beat their own usual on '+pc+'% of nights against them ('+r.up[0]+' of '+r.up[1]+'). For the average D1 team it is '+Math.round(D.up)+'%.</p></section>';
}
function slowLine(D,g,pos){
  var i=['Guard','Wing','Forward','Center'].indexOf(pos),r=D&&D.teams[String(g.opp)];if(!r||i<0||r.pts[0][i]==null)return '';
  return '<p class="flw slln">'+SLW[i]+' have scored <b>'+slWord(r.pts[0][i])+'</b> against them this season, over '+r.n[i]+(r.n[i]===1?' night':' nights')+'. Our forecast for the next one: <b>'+pcs(r.pts[1][i])+'</b>.<wce-why k="cbb.slow"></wce-why> <a href="#team-'+esc(g.opp)+'/'+esc(IDX.current)+'/style">Every position</a></p>';
}
function upAgainst(tb,g,D,pos){
  var r=tb.teams.filter(function(t){return String(t.id)===String(g.opp);})[0];if(!r)return '';
  var R=[['adjd','Defense overall'],['oefg','Making teams miss'],['otov','Forcing turnovers'],['oorb','Keeping teams off the offensive glass'],['oftr','Not fouling']].map(function(q){var x=teamPlaces(tb,q[0])(r);return x?'<div><span>'+q[1]+'</span><b>'+chip(clamp(100-100*(x.rank-.5)/x.of,1,99),ord(x.rank))+'</b></div>':'';}).join('');
  return '<section class="card"><div class="hd"><h2>What he was up against</h2></div><p class="flw">Where '+esc(own(tname(g.opp)))+' defense ranks among '+tb.teams.length+' D1 teams. Red is a harder night.</p><div class="kv2 one">'+R+'</div>'+slowLine(D,g,pos)+'</section>';
}
/* ---------- what he has won ---------- */
/* Adam, Dec 30, 2026: "Maybe accolades in general. Should be on there." Two lists that are never mixed: awards other people gave him (REAL in
   05v-past.js, from awards.json, and the AP's teams in accolades.json) and ours, each of which starts with All-Savant. Ours for finished seasons
   come from accolades.json (tools/savant-cbb/accolades.mjs, the same sums as the All-Savant tab); the season in progress is worked out here. */
var WON={p:'All-Savant Player of the Year',n1:'All-Savant 1st team',n2:'All-Savant 2nd team',n3:'All-Savant 3rd team',fp:'All-Savant Freshman of the Year',f:'All-Savant Freshman team',cp:'All-Savant % Player of the Year',ps:'All-Savant Co-Player of the Year',fps:'All-Savant Co-Freshman of the Year',cps:'All-Savant % Co-Player of the Year',c1:'All-Savant % 1st team',c2:'All-Savant % 2nd team',c3:'All-Savant % 3rd team'};
function wonNow(d,i){
  var t=aaOf(d),o=[],is=function(r){return r&&r.i===i;},won=function(k,w,c){if(w&&w.shared.some(is))o.push([k+(w.shared.length>1?'s':'')].concat(c||[]));},p=d.players[i],c=p[C.conf],n=aaTeam(d,i);if(!t)return o;
  won('p',M.playerOfYear(d));if(n)o.push(['n'+n]);
  if(p[C.cls]==='Fr'){won('fp',M.playerOfYear(d,null,'Fr'));if((t.cut(null,'Fr')[0]||[]).some(is))o.push(['f']);}
  if(c){won('cp',M.playerOfYear(d,c),c);t.cut(c,null).forEach(function(five,k){if(five.some(is))o.push(['c'+(k+1),c]);});}
  return o;
}
function wonCard(d,i,sn,A,W){
  var id=d.players[i][C.id],real={},ours={},add=function(by,s,x){(by[s]=by[s]||[]).push(x);};
  ((W&&W.men[id])||[]).forEach(function(x){add(real,x[0],x.slice(1));});
  ((A&&A.men[id])||[]).forEach(function(x){add(REAL[x[1]]?real:ours,x[0],x.slice(1));});
  if(A&&sn===IDX.current&&A.seasons.indexOf(sn)<0)wonNow(d,i).forEach(function(x){add(ours,sn,x);});
  var order=Object.keys(REAL),list=function(by,name){return Object.keys(by).sort().reverse().map(function(s){return '<div class="won"><small>'+esc(s)+(s===IDX.current&&!seasonOver(s)?' so far':'')+'</small><ul>'+by[s].map(name(s)).join('')+'</ul></div>';}).join('');};
  Object.keys(real).forEach(function(s){real[s].sort(function(x,y){return order.indexOf(x[0])-order.indexOf(y[0]);});});
  var R=list(real,function(){return function(x){return '<li'+(/^(poy|mop|con1|a1)$/.test(x[0])?' class="big"':'')+'>'+esc(realName(x))+'</li>';};}),O=list(ours,function(s){return function(x){return '<li'+(/^(p|n)/.test(x[0])?' class="big"':'')+'>'+esc(WON[x[0]].replace('%',x[1]!=null?confName(x[1],s):''))+'</li>';};});
  if(!R&&!O)return '';
  return '<section class="card" id="won"><div class="hd"><h2>Accolades</h2></div>'+(R?'<div class="wong"><h3>Awards he won</h3><p>National awards, picked by voters.</p>'+R+'</div>':'')+(O?'<div class="wong"><h3>Our All-Savant picks</h3><p>Ours alone, by Savant value, with no votes.</p>'+O+'</div>':'')+'</section>';
}
