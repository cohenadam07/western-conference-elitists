
/* ---------- How a game was won ----------
   The home side's chance at the start of every possession, worked out as in pipeline/college/next_wild.py (which makes the lists of
   wildest games and comebacks); lead.json carries its numbers, wild-<season>.json those of the single-game score. #game-<season>/<gid> */
var GAMES_FROM='2025-26';
function phi(z){   // the normal curve's share below z (W. J. Cody's erfc, short form: right to seven decimals)
  var x=Math.abs(z)/Math.SQRT2,t=1/(1+x/2),r=t*Math.exp(-x*x-1.26551223+t*(1.00002368+t*(.37409196+t*(.09678418+t*(-.18628806+t*(.27886807+t*(-1.13520398+t*(1.48851587+t*(-.82215223+t*.17087277)))))))));
  return z>0?1-r/2:r/2;
}
function phiInv(p){   // the point the normal curve has p below it (P. J. Acklam's, then one step of Newton)
  var a=[-39.69683028665376,220.9460984245205,-275.9285104469687,138.357751867269,-30.66479806614716,2.506628277459239],b=[-54.47609879822406,161.5858368580409,-155.6989798598866,66.80131188771972,-13.28068155288572],c=[-.007784894002430293,-.3223964580411365,-2.400758277161838,-2.549732539343734,4.374664141464968,2.938163982698783],d=[.007784695709041462,.3224671290700398,2.445134137142996,3.754408661907416],q,z;
  if(p>.5)return -phiInv(1-p);
  if(p<.02425){q=Math.sqrt(-2*Math.log(p));z=(((((c[0]*q+c[1])*q+c[2])*q+c[3])*q+c[4])*q+c[5])/((((d[0]*q+d[1])*q+d[2])*q+d[3])*q+1);}
  else{q=p-.5;var u=q*q;z=(((((a[0]*u+a[1])*u+a[2])*u+a[3])*u+a[4])*u+a[5])*q/(((((b[0]*u+b[1])*u+b[2])*u+b[3])*u+b[4])*u+1);}
  return z-(phi(z)-p)*Math.sqrt(2*Math.PI)*Math.exp(z*z/2);
}
/* the last two minutes, played out trip by trip beforehand (pipeline/college/next_lead.py): D is lead.json, its table for the team with the ball */
function playedOut(D,m,left,ball,mu){
  var k=D.end[0].length/31,has=function(m,mu){var x=clamp((mu-D.mus[0])/D.mus[1],0,k-1),i=Math.min(Math.floor(x),k-2),R=D.end[clamp(Math.round(left),1,D.end.length)-1],j=(clamp(m,-15,15)+15)*k+i;return (R[j]*(1-x+i)+R[j+1]*(x-i))/1000;},a=has(m,mu),b=1-has(-m,-mu);
  return ball>0?a:ball<0?b:(a+b)/2;
}
/* the home side's chance: its margin, seconds left (in overtime, of that overtime), who has the ball (1 home, -1 away), our pregame margin */
function winChance(D,m,left,ball,mu){
  var q=D.q,T=left/2400,z=(m+q[2]*ball+q[3]*mu*Math.pow(T,q[4]))/Math.sqrt(q[0]*q[0]+q[1]*q[1]*T),w=Math.abs(m)<=15?clamp((120-left)/90,0,1):0;
  return phi(w?(1-w)*z+w*phiInv(clamp(playedOut(D,m,left,ball,mu),.0005,.9995)):z);
}
/* both teams' possessions as one list, in order; null where they don't add up to the final score */
function flowOf(D,g,mu,H,A){
  var L=[],take=function(P,ball){var k={};P.cols.forEach(function(c,i){k[c]=i;});P.rows.forEach(function(r){if(String(r[k.gid])===g.gid&&(r[k.start]>0||r[k.pts]))L.push({ball:ball,per:r[k.period],start:r[k.start],end:r[k.end],first:r[k.first_action],pts:r[k.pts],had:ball*r[k.margin]});});};
  take(H,1);take(A,-1);var last=function(v){return v==null?-1:v;};
  L.sort(function(a,b){return a.per-b.per||b.start-a.start||b.end-a.end||last(b.first)-last(a.first)||b.ball-a.ball;});
  /* two possessions at the same second: the score each began with says which came first */
  for(var i=0;i<L.length-1;i++){var u=L[i],w=L[i+1];if(u.ball!==w.ball&&u.per===w.per&&u.start===w.start&&u.end===w.end&&last(u.first)===last(w.first)&&w.had+w.ball*w.pts===u.had&&u.had+u.ball*u.pts!==w.had){L[i]=w;L[i+1]=u;i++;}}
  var h=0,a=0;L.forEach(function(x){x.h=h;x.a=a;x.left=x.per===1?x.start+1200:x.start;x.at=x.per<3?1200*x.per-x.start:2400+300*(x.per-2)-x.start;x.p=winChance(D,h-a,x.left,x.ball,mu);if(x.ball>0)h+=x.pts;else a+=x.pts;});
  if(!L.length||h!==g.hp||a!==g.ap)return null;
  L.push({fin:true,h:h,a:a,per:L[L.length-1].per,left:0,start:0,at:L[L.length-1].per<3?2400:2400+300*(L[L.length-1].per-2),p:h>a?1:0,ball:0,pts:0});return L;
}
/* 100% and 0% are for the final horn */
function wpT(p,fin){var v=100*p;return fin?(p>.5?'100%':'0%'):v>99.9?'>99.9%':v<.1?'<0.1%':v<1||v>99?num(v,1)+'%':Math.round(v)+'%';}
function clockOf(x){if(x.fin)return 'Final';var s=Math.round(x.start),c=Math.floor(s/60)+':'+('0'+s%60).slice(-2);return c+(x.per===1?' left in the first half':x.per===2?' left':x.per===3?' left in overtime':' left in overtime '+(x.per-2));}
/* where on the clock, as a sentence ends */
function whenOf(x){return x.per===1&&x.start>=1200?'at the tip':x.per===2&&x.start>=1200?'at half time':'with '+clockOf(x);}
function gameLink(sn,gid,t){return sn>=GAMES_FROM?'<a class="gl" href="#game-'+esc(sn)+'/'+esc(gid)+'">'+t+'</a>':t;}
/* every man's score for this one game, as next_refresh.py scores() works it out; [] where the two box scores aren't whole */
function nightOf(R,TT,g,H,A){
  var T={},gp=0,o=0,d=0,L=[];TT.forEach(function(t){T[t.id]=t;gp+=t.gp;o+=t.adjo*t.gp;d+=t.adjd*t.gp;});o/=gp;d/=gp;
  var side=function(D,id,opp,site,pf){
    var s={min:0,pts:0,fga:0,fgm:0,fta:0,tov:0},men=[];
    Object.keys(D.log).forEach(function(i){D.log[i].forEach(function(x){if(String(x[0])!==g.gid)return;var m={id:String(D.roster[i][0]),name:D.roster[i][1],team:id,min:x[7]>0?x[7]:0,pts:x[8],fgm:x[9],fga:x[10],fta:x[14],reb:x[15],ast:x[16],tov:x[17],stl:x[18],blk:x[19],pf:x[20],opp:opp,site:site};if(m.min)men.push(m);Object.keys(s).forEach(function(k){s[k]+=m[k];});});});
    return {men:men,s:s,ok:s.pts===pf&&T[id]&&T[opp],pe:s.fga+.475*s.fta+s.tov-(s.fga-s.fgm+.12*s.fta)*(T[id]||{}).orb/100,used:s.fga+.44*s.fta+s.tov};
  },h=side(H,g.home,g.away,g.neutral?0:1,g.hp),a=side(A,g.away,g.home,g.neutral?0:-1,g.ap),poss=(h.pe+a.pe)/2;
  if(!h.ok||!a.ok)return L;
  [h,a].forEach(function(S1){S1.men.forEach(function(m){
    var on=m.min*5/S1.s.min*poss,v=0;Object.keys(R.value).forEach(function(k){v+=R.value[k]*(m[k]-on*R.avg[k]);});
    m.score=v-(T[m.opp].adjd-d)/100*poss*(m.fga+.44*m.fta+m.tov)/S1.used+R.oO*(T[m.opp].adjo-o)/100*on/5+R.site*m.site*on/poss/5;L.push(m);});});
  return L.sort(function(x,y){return y.score-x.score;});
}
/* our margin for the home side, made before the game. A replay stops the day the real predictions start; from then on they are in the locked file, listed in accuracy.json */
function madeFor(sn){
  return load('predictions/accuracy.json').then(function(d){
    return Promise.all(d.files.filter(function(f){return f.season===sn;}).sort(function(x,y){return (y.kind==='locked')-(x.kind==='locked');}).map(function(f){return load('predictions/'+f.f+'.json');}));
  }).then(function(q){return madeIn(q);});
}
function madeIn(q){
  return function(date,home,away){
    for(var j=0;j<q.length;j++)for(var P=q[j],i=0;i<P.d.length;i++)if(P.days[P.d[i]]===date&&String(P.teams[P.h[i]][0])===home&&String(P.teams[P.a[i]][0])===away)return P.m[i]/10;
    return null;
  };
}
function vGame(sn,gid){
  if(!sn||sn<GAMES_FROM||!IDX.seasons.some(function(s){return s.season===sn;}))return Promise.resolve({html:empty('Games are on file possession by possession from '+GAMES_FROM+'.'),cur:'predictions'});
  return Promise.all([load('games/'+sn+'.json'),load('teams/'+sn+'.json'),load('next/wild-'+sn+'.json'),madeFor(sn),load('next/lead.json'),roundsOf(sn)]).then(function(a){
    var k=nxOf(a[0]),r=a[0].rows.filter(function(x){return String(x[k.gid])===gid;})[0];
    if(!r||r[k.non_d1])return {html:empty('We don’t have that game. Games against teams outside Division I are left out.'),cur:'predictions'};
    var g={gid:gid,date:r[k.date],home:String(r[k.home]),away:String(r[k.away]),hp:r[k.home_pts],ap:r[k.away_pts],neutral:r[k.neutral],ot:r[k.ot],post:r[k.postseason]},mu=a[3](r[k.date],String(r[k.home]),String(r[k.away])),lost=false;
    var none=function(e){lost=true;return null;};S.season=sn;
    return Promise.all([load('pos/'+sn+'/'+g.home+'.json').catch(none),load('pos/'+sn+'/'+g.away+'.json').catch(none),load('t/'+sn+'/'+g.home+'.json').catch(none),load('t/'+sn+'/'+g.away+'.json').catch(none)]).then(function(b){
      var W=a[2],F=mu!=null&&b[0]&&b[1]?flowOf(a[4],g,mu,b[0],b[1]):null,N=b[2]&&b[3]?nightOf(W.rate,a[1].teams,g,b[2],b[3]):[],US=N.length?usualOf(W.rate,a[1].teams,[b[2],b[3]],gid):{},won=g.hp>g.ap,win=won?g.home:g.away,lose=won?g.away:g.home;
      document.body.dataset.list=2;
      var what=gameWas(a[5],gid,sn,g.post),tm=function(id,p){return '<a class="gsd" href="#team-'+esc(id)+'/'+esc(sn)+'">'+tinyLogo(id)+'<b>'+esc(tname(id))+'</b><strong'+(id===win?'':' class="l"')+'>'+p+'</strong></a>';};
      var h='<div class="ap">'+backPill('#predictions/big-games','Big games')+'<header class="lhd gls ghd"><h1 class="vh">'+esc(tname(g.away))+' '+g.ap+', '+esc(tname(g.home))+' '+g.hp+'</h1>'+tm(g.away,g.ap)+tm(g.home,g.hp)+'<p>'+esc(dateShort(g.date))+', '+String(g.date).slice(0,4)+' · '+(g.neutral?'neutral floor':'at '+esc(tname(g.home)))+(g.ot?' · '+(g.ot>1?g.ot+' overtimes':'overtime'):'')+(what?' · '+esc(what):'')+'</p></header>';
      h+='<section class="card full"><div class="hd"><h2>How it was won<wce-why k="cbb.winchance"></wce-why></h2></div>';
      if(!F&&lost)h+='<p class="ctxnote keep">This part didn’t load. Refresh to try again.</p>';
      else if(!F&&mu==null)h+='<p class="ctxnote keep">Not tracked: we have no prediction from before this game, and the chance to win starts from one.</p>';
      else if(!F)h+='<p class="ctxnote keep">Not tracked: the play-by-play for this game doesn’t match the box score, so we don’t draw it.</p>';
      else{
        var lo=0,big=0,ch=0,was=0,way=0,mine=function(x){return won?x.p:1-x.p;};
        F.forEach(function(x,i){if(i&&!x.fin&&mine(x)<mine(F[lo]))lo=i;if(!i)return;way+=Math.abs(x.p-F[i-1].p);if(Math.abs(x.p-F[i-1].p)>Math.abs(F[big+1].p-F[big].p))big=i-1;});
        F.forEach(function(x){var s=x.h>x.a?1:x.h<x.a?-1:0;if(s&&was&&s!==was)ch++;if(s)was=s;});
        var L=F[lo],dn=won?L.a-L.h:L.h-L.a,B=F[big],C=F[big+1],who=B.ball>0?g.home:g.away,up=function(x){return B.ball>0?x.p:1-x.p;};
        var li=function(n,t){return '<button type="button" data-gwi="'+n+'">'+t+'</button>';},at=S.gwg===gid&&S.gwi!=null?S.gwi:lo,sure=Math.abs(C.p-B.p)<.01,took=C.fin&&(up(C)>.5)!==(B.pts>0);
        h+='<div class="gwk">'+li(lo,'<b>'+esc(own(tname(win)))+' low point: '+wpT(mine(L))+'</b>, '+(L.at===0?'':dn>0?'down '+dn+' ':dn<0?'up '+(-dn)+' ':'tied ')+whenOf(L)+'.')+'</div>'
          +'<p class="gwc">Chance to win</p><div class="gwr" aria-live="polite"><span><small>'+esc(tname(g.away))+'</small><strong id="gwa"></strong></span><span class="m"><strong id="gws"></strong><small id="gwc"></small></span><span class="r"><small>'+esc(tname(g.home))+'</small><strong id="gwh"></strong></span></div>'+flowSvg(F,g)
          +'<input type="range" class="acsl" id="gwx" min="0" max="'+F[F.length-1].at+'" value="'+Math.ceil(F[at].at)+'" aria-label="Move through the game">'
          +'<ul class="gwf">'+(sure?'<li><b>It was never in doubt.</b></li>'
            :'<li>'+li(big,'<b>The biggest swing:</b> '+esc(tname(who))+' got the ball '+whenOf(B)+' and '+(B.pts?'scored '+B.pts:'came up empty')+(took?(up(C)>.5?', but won':', but lost'):'')+': '+wpT(up(B))+' to '+wpT(up(C),C.fin)+'.')+'</li>'
            +'<li><b>'+(ch?ch+(ch===1?' lead change.':' lead changes.'):'No lead changes.')+'</b> The odds swung '+num(way)+' times from one end to the other. A normal game this season: '+num(W.typical)+'.</li>')+'</ul>';
        S.gw=F;S.gwg=gid;pending.push(function(){gwDraw(at);});
      }
      h+='</section>';
      if(N.length)h+=listPanel('<div class="lh"><div><h2>Who played best<wce-why k="cbb.game"></wce-why></h2><p>Left: his usual. Right: this game, in points better than an average D1 player, adjusted for the opponent. Redder is further above his usual. Tap a player for every number</p></div></div>',N.slice(0,S.rmore?N.length:6).map(function(m,i){
        var u=US[m.id];return listRow({href:'#night-'+esc(sn)+'/'+esc(gid)+'/'+esc(m.id),id:m.id,rk:i+1,pic:photoOf(m.id,m.team,true),name:m.name,meta:esc(tname(m.team))+' · '+m.pts+' pts, '+m.reb+' reb, '+m.ast+' ast',v:u==null?num(m.score):jump(num(u),num(m.score),clamp(50+5*(m.score-u),1,99))},sn);
      }))+(S.rmore||N.length<7?'':'<button type="button" class="btn more gls" data-rmore="50">Show everyone</button>');
      h+=how('How the win chance works',['It starts from our own prediction for the game, made before tip-off, and adds the score, the time left and who has the ball. No betting line is used.','The last two minutes are played out one possession at a time, from what teams really do then: hold the ball, foul on purpose, hurry up threes.','We built it on 5,678 games of 2025-26 and tested it on the first 2,180 of 2026-27. Teams it gave 15% won 16% of the time, 25% won 27%, 75% won 69%, 85% won 83%.','<b>What it can’t see:</b> foul trouble, timeouts left and who is hurt.']);
      return {html:h+'<p class="pool-n"><a class="btn gls" href="#predictions/big-games/wild" data-bgo="'+esc(sn)+'">The wildest games of '+esc(sn)+'</a></p></div>',cur:'predictions',name:tname(g.away)+' at '+tname(g.home)};
    });
  });
}
/* time runs left to right, the home side's chance bottom to top; the words sit over the drawing so they keep their size on a phone */
function flowSvg(F,g){
  var end=F[F.length-1].at,X=function(t){return (1000*t/end).toFixed(1);},Y=function(p){return (100-100*p).toFixed(2);},d='M0,'+Y(F[0].p);
  F.forEach(function(x,i){if(i)d+='H'+X(x.at)+'V'+Y(x.p);});
  var c=function(id){return '#'+esc((TEAMS[id]||{}).color||'8B9099');},t=[[1200,'Half']];for(var o=2400;o<end;o+=300)t.push([o,o===2400?'OT':'']);
  return '<div class="gwb" id="gwb"><svg viewBox="0 0 1000 100" preserveAspectRatio="none" aria-hidden="true"><clipPath id="gwu"><rect x="0" y="0" width="1000" height="50"/></clipPath><clipPath id="gwd"><rect x="0" y="50" width="1000" height="50"/></clipPath>'
    +'<path clip-path="url(#gwu)" fill="'+c(g.home)+'" fill-opacity=".3" d="'+d+'V50H0Z"/><path clip-path="url(#gwd)" fill="'+c(g.away)+'" fill-opacity=".3" d="'+d+'V50H0Z"/>'
    +t.map(function(x){return '<path class="tk" d="M'+X(x[0])+',0V100"/>';}).join('')+'<path class="tk m" d="M0,50H1000"/><path class="ln" d="'+d+'"/></svg>'
    +'<span class="gwl t">'+tinyLogo(g.home)+esc(tname(g.home))+' more likely to win</span><span class="gwl b">'+tinyLogo(g.away)+esc(tname(g.away))+' more likely to win</span><i id="gwi"></i><u id="gwp"></u></div>'
    +'<div class="gwt" aria-hidden="true">'+t.filter(function(x){return x[1];}).map(function(x){return '<span style="left:'+(100*x[0]/end).toFixed(1)+'%">'+x[1]+'</span>';}).join('')+'</div>';
}
function gwDraw(n){   // n: that possession, whatever else happened in the same second; none: the last one the slider has passed
  var s=$('#gwx'),F=S.gw;if(!s||!F)return;var i=n||0,end=F[F.length-1].at;if(n==null){while(i+1<F.length&&F[i+1].at<=+s.value)i++;if(+s.value<end&&F[i].fin)i--;}else s.value=Math.ceil(F[n].at);
  S.gwi=i;var x=F[i];$('#gwh').textContent=wpT(x.p,x.fin);$('#gwa').textContent=wpT(1-x.p,x.fin);$('#gws').textContent=x.a+'–'+x.h;$('#gwc').textContent=clockOf(x);s.setAttribute('aria-valuetext',clockOf(x)+', '+$('#gws').textContent);
  $('#gwi').style.left=$('#gwp').style.left=(100*x.at/end)+'%';$('#gwp').style.top=(100-100*x.p)+'%';
}

/* ---------- Big games: what is coming, and what has been ---------- */
var BT=[['next','Coming up'],['wild','Wildest'],['comebacks','Comebacks'],['lead','Is my lead safe?']],BW={wild:function(){return vWild('wild');},comebacks:function(){return vWild('comebacks');},lead:vLead};
function bigTabs(){return '<div class="rctl">'+seg('bview',BT,BW[S.bview]?S.bview:'next','What to show')+'</div>';}
function vWild(v){
  var all=allSeasons().filter(function(s){return s>=GAMES_FROM;}),sn=all.indexOf(S.wsn)>=0?S.wsn:IDX.current;
  return NX('wild-'+sn).then(function(D){
    var K=nxOf(D),L=v==='wild'?D.wildest:D.comebacks,n=Math.min(S.rmore||25,L.length);
    var h='<div class="ap">'+pageTop('predictions','predictions/big-games',{why:'<wce-why k="cbb.winchance"></wce-why>',t:v==='wild'?'Which games went back and forth?':'Who came back from the dead?',s:v==='wild'?'How far the odds swung, all game long. Tap one to see it.':'The lowest a winner’s chances ever got. Tap one to see it.'})+bigTabs();
    h+=listPanel('<div class="lh"><div>'+bigPick('wsn','Season',all.map(function(s){return '<option'+(s===sn?' selected':'')+'>'+s+'</option>';}).join(''))+'<p>'+(v==='wild'?'Trips the odds made from one end to the other. A normal game: '+num(D.typical):'The winner’s chance at its lowest')+'. '+n0(D.games)+' games'+(sn===IDX.current?' through '+esc(dateShort(D.through)):'')+'.</p></div></div>',L.slice(0,n).map(function(r,i){
      var g=function(k){return r[K[k]];},hw=g('hp')>g('ap'),w=hw?'home':'away',l=hw?'away':'home',x={per:g('period'),start:g('left')>1200?g('left')-1200:g('left')};
      return listRow({href:'#game-'+esc(sn)+'/'+esc(g('gid')),rk:i+1,pic:'<span class="pfp" aria-hidden="true">'+teamMark(g(w))+'</span>',name:tname(g(w))+' '+Math.max(g('hp'),g('ap'))+', '+tname(g(l))+' '+Math.min(g('hp'),g('ap')),
        meta:v==='wild'?esc(dateShort(g('date')))+(g('ot')?' · '+(g('ot')>1?g('ot')+' overtimes':'overtime'):'')+' · '+g('changes')+' lead changes':'Down '+g('down')+' '+whenOf(x)+' · '+esc(dateShort(g('date'))),v:v==='wild'?num(g('drama')):wpT(g('low')/100)},sn);
    }))+moreButton(n,L.length);
    return {html:h+how('How it’s worked out',['After every possession we work out each team’s chance to win, from the score, the time, the ball and our own prediction before the game.',v==='wild'?'Then we add up every move. 1.0 is one trip from no chance to certain. Overtime games get more trips, because they get more time.':'Of '+n0(D.under5[1])+' winners, '+n0(D.under5[0])+' were under 5% at some point. The list leaves out long shots who only fell behind early: it takes a hole that would leave even an equal team under 10%.','We leave out the few games whose play-by-play doesn’t add up to the final score: '+n0(D.of-D.games)+' of '+n0(D.of)+'.'])+'</div>',cur:'predictions'};
  });
}
var LB=[['1','We have the ball'],['-1','They have it']],LF=[['1','Home'],['0','Neutral'],['-1','Away']];
function ldPick(id,label,first,at){return teamPick(id,label,first,S.ldn,at,function(t){S[id]=t;render();});}
function vLead(){
  return Promise.all([NX('lead'),NX('march')]).then(function(a){
    var D=a[0],M=a[1],K=nxOf(M);S.ld=D;S.ldh=M.home_pts;S.ldr={};M.rows.forEach(function(r){S.ldr[r[K.id]]=r[K.pts];});
    S.ldn=Object.keys(S.ldr).sort(function(x,y){return tname(x).localeCompare(tname(y));});
    S.ldat=D.trips.map(function(x){return x[0];});if(S.ldt==null)S.ldt=S.ldat.indexOf(300);if(!S.ldm)S.ldm=8;if(!S.ldb)S.ldb='1';if(S.ldf==null)S.ldf='0';
    pending.push(leadDraw);
    return {html:'<div class="ap">'+pageTop('predictions','predictions/big-games',{why:'<wce-why k="cbb.winchance"></wce-why>',t:'Is my lead safe?',s:'Type in the teams, set the lead and the time left. Of the leads we call 93% safe, 93% hold.'})+bigTabs()
      +'<section class="card full ldc"><div class="ldv"><span class="ldw1">Us</span>'+ldPick('lda','Our team','Any team',S.lda)+'<span class="ldw1">Them</span>'+ldPick('ldo','Their team','A team just as good',S.ldo)+'</div>'
      +(S.lda&&S.ldo&&S.lda!==S.ldo?'<div class="rctl">'+seg('ldf',LF,S.ldf,'Where the game is')+'</div>':'')
      +'<div class="ldn"><strong id="ldp" aria-live="polite"></strong><span id="lds"></span></div>'
      +'<label class="ldl" for="ldm"><span>Up by</span><b id="ldmv"></b></label><input type="range" class="acsl" id="ldm" min="1" max="25" value="'+S.ldm+'">'
      +'<label class="ldl" for="ldt"><span>Time left</span><b id="ldtv"></b></label><input type="range" class="acsl" id="ldt" min="0" max="'+(S.ldat.length-1)+'" value="'+S.ldt+'">'
      +'<div class="rctl">'+seg('ldb',LB,S.ldb,'Who has the ball')+'</div><ul class="gwf ldw" id="ldw"></ul></section>'
      +how('What goes into it',['<b>The two teams:</b> how good each one is, by the same strength our March odds use, and whose floor it is ('+num(S.ldh)+' points).','<b>The game so far:</b> the lead, the time left and who has the ball.','<b>How games really end:</b> the last two minutes are played out one possession at a time, learned from '+n0(D.late)+' real ones late in games. Holding the ball, fouling on purpose, free throws, hurried threes and overtime are all in there.'])
      +how('How we tested it',['We learned it on one season and scored it on the other, both ways: '+n0(D.games[0]+D.games[1])+' games. Leads we called 65% safe held 66% of the time, 85% held 85%, and 93% held 93%.','Late leads by situation: up 1 with the ball in the last 10 seconds, we say 92%, and 92% won. Up 3 while the other side has it, we say 95%, and 94% won.','<b>Tried, and it didn’t help:</b> how fast the teams play, whether the lead came from threes, and who’s hot over the last four minutes. Once you know the score and the teams, none of it tells you more.','<b>What it can’t see:</b> fouls to give, the bonus, timeouts left, foul trouble and who is hurt.'])+'</div>',cur:'predictions'};
  });
}
function leadDraw(){
  if(!$('#ldp'))return;var D=S.ld,t=S.ldat[S.ldt],m=+S.ldm,A=S.lda,O=S.ldo,real=A&&O&&A!==O,mu=real?S.ldr[A]-S.ldr[O]+S.ldf*S.ldh:0,at=function(m){return winChance(D,m,t,+S.ldb,mu);},p=at(m),safe=1,c=Math.floor(t/60)+':'+('0'+t%60).slice(-2),r=D.rows.filter(function(x){return x[0]===t&&x[1]===m;})[0],n=D.trips[S.ldt][1];
  var pc=Math.round(100*p);while(safe<60&&Math.round(100*at(safe))<95)safe++;   // the number the reader sees decides
  $('#ldp').textContent=wpT(p);$('#lds').textContent=pc>=95?'Safe. Not certain.':pc>=80?'Good, not safe.':pc>=50?'Anyone’s game.':'Up, but not favored.';$('#ldmv').textContent=m;$('#ldtv').textContent=t===1200?'Half time':c;$('#ldt').setAttribute('aria-valuetext',t===1200?'Half time':c);
  var need=(m+1)/n,li=['<b>It takes '+safe+' to be 95% safe</b> '+(t===1200?'at half time':'with '+c+' left')+'.'];
  if(n>=2)li.push('Each side has about <b>'+Math.round(n)+' more possessions</b>. To win, they’d have to outscore '+(real?esc(tname(A)):'us')+' by '+num(need)+' points on every one. A normal possession is worth '+num(D.trip)+'.');
  if(real)li.push(Math.abs(mu)<.5?'Before the tip, this one is a coin flip.':'Before the tip, our pick is '+esc(tname(mu>0?A:O))+' by '+num(Math.abs(mu))+'.');
  else if(A||O)li.push(A===O&&A?'Pick two different teams.':'Pick the other team to make it a real matchup.');
  if(r&&r[2]>=10)li.push('In real games, all teams up '+m+' then won <b>'+n0(r[3])+' of '+n0(r[2])+'</b>, whoever they played.');
  $('#ldw').innerHTML=li.map(function(x){return '<li>'+x+'</li>';}).join('');
}
document.addEventListener('input',function(e){var i=e.target.id;if(i==='gwx')gwDraw();if(i==='ldm'){S.ldm=+e.target.value;leadDraw();}if(i==='ldt'){S.ldt=+e.target.value;leadDraw();}});
document.addEventListener('change',function(e){var i=e.target.id;if(i==='wsn'){S.wsn=e.target.value;S.rmore=null;render();}if(i==='bstake'){S.bview=e.target.value;S.rmore=null;render();}});
document.addEventListener('click',function(e){var t=e.target.closest('[data-ldb],[data-ldf],[data-bgo],[data-gwi]');if(!t)return;if(t.dataset.gwi){gwDraw(+t.dataset.gwi);return;}if(t.dataset.bgo){S.wsn=t.dataset.bgo;return;}if(t.dataset.ldb)S.ldb=t.dataset.ldb;else S.ldf=t.dataset.ldf;render();});
/* a finger or a mouse on the chart moves the slider under it; a finger that was only scrolling past puts it back */
['pointerdown','pointermove','pointercancel'].forEach(function(k){document.addEventListener(k,function(e){
  if(k==='pointercancel'){if(S.gwo!=null&&$('#gwx'))gwDraw(S.gwo);S.gwo=null;return;}
  var b=e.target.closest&&e.target.closest('#gwb');if(!b){if(k==='pointerdown')S.gwo=null;return;}if(k==='pointerdown')S.gwo=S.gwi;
  var r=b.getBoundingClientRect(),s=$('#gwx');s.value=Math.round(+s.max*clamp((e.clientX-r.left)/r.width,0,1));gwDraw();});});
