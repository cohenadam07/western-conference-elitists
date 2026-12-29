/* ---------- wins needed, the biggest games, who is better than we thought, and the portal class ---------- */
/* Files: /cbb/next/ wins, big-games, risers, portal (each morning), freshmen-past and recruits (once a year). Tests and limits:
   research/cbb-next/stakes/RESULTS.md and research/cbb-next/classes/RESULTS.md. wins and big-games come from the same runs as March odds. */
/* a team's total on a line. No line: no likely total is enough. The lowest likely total: every one is. */
function winsTo(t,k){return !t?'—':t[k]==null?'<span class="hc no">'+'none'+'</span>':'<span class="hc">'+(t[k]===t.lo?'any':t[k])+'</span>';}
function winsMeta(t,w,l){return w+'–'+l+(!t?'':t.n50==null?', must win the league':', headed for '+Math.round(t.proj));}
/* the sentence at the top of a team's card */
function winsSay(t,name){
  if(t.n50==null)return 'No likely win total gets '+name+' in more than half the time. They probably have to win their league tournament.';
  if(t.n90===t.lo)return 'Any likely finish gets '+name+' in.';
  return (t.n50===t.lo?'Any likely finish makes '+name+' at least a coin flip.':'<b>'+t.n50+' wins</b> makes '+name+' at least a coin flip'+(t.n90==null?'.':'. <b>'+t.n90+'</b> makes it safe.'))+(t.n50===t.lo&&t.n90!=null?' <b>'+t.n90+' wins</b> makes it safe.':'')+(t.n90==null?' No likely total makes it safe.':'');
}
function needOf(W,B,r,sn){
  var t=W&&W.season===sn&&W.teams[r.id];if(!t||!t.pct||!t.pct.length||!t.in&&!t.pct.some(function(p){return p>0;}))return '';
  /* the totals worth drawing: from the last hopeless one to the first sure one, nine at most */
  var P=t.pct.map(function(p,i){return [t.lo+i,p];}).filter(function(x){return x[1]!=null;}),a=0,b=P.length-1;
  var pr=Math.round(t.proj),lo=P.findIndex(function(x){return x[0]>=pr-1;}),hi=P.findIndex(function(x){return x[0]>=pr+1;});if(hi<0)hi=b;if(lo<0)lo=b;
  while(a<Math.min(b,lo)&&P[a+1][1]<3)a++;while(b>Math.max(a,hi)&&P[b-1][1]>=99)b--;
  while(b-a>8){if(Math.abs(P[a][0]-t.proj)>Math.abs(P[b][0]-t.proj))a++;else b--;}
  /* eight bars that all say more than 99%, or all less than 1%, say nothing: the sentence does */
  var sure=P.slice(a,b+1).every(function(x){return x[1]>=99.5;})?'More than 99%':P.slice(a,b+1).every(function(x){return x[1]<.5;})?'Less than 1%':'',nm=esc(r.name),h='<section class="card"><div class="hd"><h2>How many wins do they need?<wce-why k="cbb.wins"></wce-why></h2></div><p class="nsay">'+winsSay(t,nm)+'</p>'+(sure?'':'<ol class="wb">'+P.slice(a,b+1).map(function(x){return '<li'+(x[0]===Math.round(t.proj)?' class="on"':'')+'><span>'+x[0]+' wins</span><i aria-hidden="true"><b style="width:'+Math.max(1,x[1]).toFixed(1)+'%"></b></i><strong>'+pctTxt(x[1])+'</strong></li>';}).join('')+'</ol>')
    +'<p class="ctxnote keep">'+(sure?sure+' to make the NCAA tournament at every likely total. ':'Chance to make the NCAA tournament at each total. ')+'They are '+t.w+'–'+t.l+' and headed for about '+Math.round(t.proj)+(sure?'':' (in bold)')+'. Wins over D1 teams, before the league tournament. Through '+esc(dateShort(W.through))+'. <a href="#predictions/march">Everyone’s odds</a></p></section>';
  var g=B&&B.season===sn&&B.teams[r.id];
  var K={};if(B)B.team_cols.forEach(function(c,i){K[c]=i;});
  if(g&&g.length&&g.some(function(x){return x[K.if_loss]<99;})){
    h+='<section class="card"><div class="hd"><h2>Their biggest games left<wce-why k="cbb.stakes"></wce-why></h2></div><table class="tbl bg"><thead><tr><th>Game</th><th class="r">Win</th><th class="r">Lose</th></tr></thead><tbody>'+g.map(function(x){var s=x[K.site];return '<tr><td>'+(s<0?'at ':'vs ')+teamLink(x[K.opp])+'<small class="keep">'+esc(dateShort(x[K.date]))+(s===0?', neutral floor':'')+', '+Math.round(x[K.win_chance])+'% to win</small></td><td class="r">'+chip(x[K.if_win],pctTxt(x[K.if_win]))+'</td><td class="r">'+chip(x[K.if_loss],pctTxt(x[K.if_loss]))+'</td></tr>';}).join('')
      +'</tbody></table><p class="ctxnote keep">Their chance to make the NCAA tournament after each result. The five are close, so don’t read much into the order.</p></section>';}
  return h.split('<section').length>2?'<div class="cols">'+h+'</div>':h.replace('class="card"','class="card full"');   // alone, it takes the row
}

/* Big games: how far one night should move the odds */
var BV=[['field','Odds to make March'],['league','Odds to finish first']];
/* one game to come: each team's odds now, with a win and with a loss */
function stakeRow(D,K,r){
  var wd=['Sun','Mon','Tue','Wed','Thu','Fri','Sat'][new Date(r[K.date]+'T12:00:00Z').getUTCDay()];
  var one=function(s){var at=r[K.neutral]?'':s==='h'?'home, ':'away, ',id=r[K[s==='h'?'home':'away']],w=r[K.home_win];if(s==='a')w=100-w;return '<div class="gt"><a class="tm" href="#team-'+esc(id)+'/'+esc(D.season)+'">'+tinyLogo(id)+'<span><b>'+esc(tname(id))+'</b><small>'+at+Math.round(w)+'% to win</small></span></a><span>'+pctTxt(r[K[s+'_now']])+'</span><span>'+chip(r[K[s+'_win']],pctTxt(r[K[s+'_win']]))+'</span><span>'+chip(r[K[s+'_loss']],pctTxt(r[K[s+'_loss']]))+'</span></div>';};
  return '<li class="gm"><div class="gt gh"><span>'+wd+', '+esc(dateShort(r[K.date]))+(r[K.neutral]?', neutral floor':'')+'</span><span>Now</span><span>Win</span><span>Lose</span></div>'+one('a')+one('h')+'</li>';
}
function vBig(){
  if(BW[S.bview])return BW[S.bview]();
  return NX('big-games').then(function(D){
    var K=nxOf(D),v=S.bview==='league'?'league':'field',L=D[v],n=Math.min(S.rmore||12,L.length);
    var h='<div class="ap">'+pageTop('predictions','predictions/big-games',{why:'<wce-why k="cbb.stakes"></wce-why>'})+bigTabs();
    h+=listPanel('<div class="lh"><div>'+bigPick('bstake','What is at stake',BV.map(function(x){return '<option value="'+x[0]+'"'+(x[0]===v?' selected':'')+'>'+x[1]+'</option>';}).join(''))+'<p>Games from '+esc(dateShort(D.window[0]))+' to '+esc(dateShort(D.window[1]))+'. Results through '+esc(dateShort(D.through))+'.</p></div></div>',L.slice(0,n).map(function(r){return stakeRow(D,K,r);}))+(n<L.length?'<button type="button" class="btn more gls" data-rmore="'+(n+12)+'">Show '+Math.min(12,L.length-n)+' more</button>':'');
    h+=how('How it’s worked out',['It uses the same '+n0(D.runs)+' seasons as the <a href="#predictions/march">March odds</a>. We split them into the ones where a team wins this game and the ones where it loses, and count how often it gets in. Games are ranked by how far the result should move both teams, so an upset nobody expects doesn’t go on top.','We checked 50,120 past team games. When we said a result was worth 10 points of odds, it was worth about 11. For finishing first in the league, about 9.','<b>For a team on the bubble, every game is worth nearly the same:</b> about 14 points between a win and a loss. A bad loss costs about as much extra as a good win gains.','It doesn’t read injury news.']);
    return {html:h+'</div>',cur:'predictions'};
  });
}

/* Risers: the freshmen beside their recruiting rank, the most improved, and what every shooter really is */
var RV=[['fresh','Freshmen'],['improved','Most improved'],['shots','Shooters']],RF=[['best','Best so far'],['steals','Steals'],['top','Top recruits']];
function vRisers(){
  if(S.kview==='shots')return vShots();
  var v=S.kview==='improved'?'improved':'fresh';
  return Promise.all([NX('risers'),v==='fresh'?NX('freshmen-past'):null,v==='fresh'?NX('recruits'):null]).then(function(a){
    var R=a[0],past=a[1]&&a[1].classes,cls=v==='fresh'&&past&&past[S.rclass]?S.rclass:R.season;
    return load('s/'+cls+'.json').then(function(d){
      var at={},K={};d.players.forEach(function(p){at[p[C.id]]=p;});R[v].cols.forEach(function(c,i){K[c]=i;});
      var h='<div class="ap">'+pageTop('leaders','risers',{why:v==='fresh'?'<wce-why k="cbb.freshmen"></wce-why>':'<wce-why k="cbb.improved"></wce-why>'}),L=(cls===R.season?R[v].players:past[cls].players).filter(function(r){return at[r[K.id]];}),f=v==='fresh'?(RF.some(function(x){return x[0]===S.rfresh;})?S.rfresh:'best'):null,n,rows;
      h+='<div class="rctl">'+seg('kview',RV,v,'Which list')+(f?seg('rfresh',cls===R.season?RF:[['best','Best']].concat(RF.slice(1)),f,'Which freshmen'):'')+'</div>';
      if(v==='fresh'){
        /* a steal: in the class's top 50 by value, and recruited outside the top 50 or not ranked */
        rows=f==='steals'?L.filter(function(r){return r[K.class_rank]<=50&&(r[K.recruit_rank]==null||r[K.recruit_rank]>50);}):f==='top'?L.filter(function(r){return r[K.recruit_rank]&&r[K.recruit_rank]<=25;}).sort(function(x,y){return x[K.recruit_rank]-y[K.recruit_rank];}):L.filter(function(r){return r[K.class_rank]<=100;});
        n=Math.min(S.rmore||25,rows.length);
        var gone=f==='top'?Array.apply(null,Array(25)).map(function(x,i){return i+1;}).filter(function(q){return !rows.some(function(r){return r[K.recruit_rank]===q;});}):[];
        h+=listPanel('<div class="lh"><div><h2>'+(f==='top'?'The top 25 recruits, and where they '+(cls===R.season?'rank now':'finished'):f==='steals'?'Recruited outside the top 50, '+(cls===R.season?'now in the top 50':'and top 50 as freshmen'):'The best freshmen, by Savant value')+'</h2><p>'+esc(cls)+(cls===R.season?', through '+esc(dateShort(R.through)):', as freshmen')+'. Of '+n0(cls===R.season?R.fresh.of:past[cls].of)+' freshmen.'+(gone.length?' Not here, because they haven’t played for a D1 team or aren’t on file: No. '+gone.join(', ')+'.':'')+'</p></div></div><div class="flt">'+pick('rclass','Class',[[R.season,R.season+' freshmen']].concat(Object.keys(past).sort().reverse().map(function(s){return [s,s+' freshmen'];})),cls)+'</div>',rows.slice(0,n).map(function(r){
          var p=at[r[K.id]],q=r[K.recruit_rank],k=r[K.class_rank],nba=cls!==R.season&&r[K.nba]?' · played in the NBA':'';
          return listRow({id:p[C.id],rk:f==='top'?q:n0(k),pic:photo(p),name:p[C.name],meta:'<span class="gln">'+(f==='top'?n0(k)+(ordEnd(k))+' in the class':q?ord(q)+' as a recruit':'No recruiting rank on file')+'</span>'+esc(tname(p[C.team]))+nba,v:num(r[K.savant_value])},cls);
        }))+moreButton(n,rows.length);
        h+=worthOf(a[2])+how('Is it too early to say?',['Less than you’d think. Since 2017-18, the order at Christmas has matched the final order far better than the recruiting ranking did (.85 against .44 for the top 100 recruits, where 1 is perfect), and 74% of a Christmas top 25 finished in it.','<b>Slow starters rarely catch up as freshmen.</b> Of 62 top-25 recruits who were outside the class’s top 75 at Christmas, two finished in its top 25. But half of those old enough to judge reached the NBA.','Ranked by <a href="#best-seasons">Savant value</a>, which leaves recruiting rank out and counts playing time, so a good reserve sits low. A freshman here is in his first season on file. The classes of 2011-12 and 2012-13 are not tracked.']);
      }else{
        rows=L;n=Math.min(S.rmore||25,rows.length);var mx=rows.length?rows[0][K.gain_over_expected]:1;
        h+=listPanel('<div class="lh"><div><h2>Better than expected by</h2><p>Points per 100 possessions, against how players like him usually come back. Player ratings are last season’s and today’s. Through '+esc(dateShort(R.through))+'.</p></div></div>',rows.slice(0,n).map(function(r,i){
          var p=at[r[K.id]];return listRow({id:p[C.id],rk:i+1,pic:photo(p),name:p[C.name],meta:'<span class="gln">Rating '+sg(r[K.page_last])+' to '+sg(r[K.page_now])+'</span>'+esc(tname(p[C.team]))+(r[K.old_team]!==r[K.team]?', from '+esc(tname(r[K.old_team])):''),w:100*r[K.gain_over_expected]/mx,od:[num(r[K.ppg_last])+' to '+num(r[K.ppg])+' points a game'],v:sg(r[K.gain_over_expected])},R.season);
        }))+moreButton(n,rows.length);
        h+=how('How it’s worked out',['We know how players with his rating, minutes, size and class usually come back a year later. The gain is how much better than that he is on pace to finish. The gain leaves recruiting rank out. Part of any hot start is luck, so we take that part off: the gain here is what men like him have kept to the end of a season. He needs 300 minutes last season and 40% of his team’s minutes now: '+n0(R.improved.of)+' players.','<b>It is early, and the order will move.</b> Since 2017-18, about 8 of the 25 names here at Christmas were still in the top 25 at the end. As a group they were for real: we said they would finish 3.7 better than expected, and they did. A year later 63% of the gain was still there. A team on the rise lifts its players’ ratings a little, so expect a few of those here.']);
      }
      return {html:h+'</div>',cur:'leaders'};
    });
  });
}
function ordEnd(k){return ord(k).replace(/^[\d,]+/,'');}
function worthOf(W){
  if(!W)return '';
  return '<section class="lst"><div class="lens" aria-hidden="true"><i></i></div><div class="lh"><div><h2>What is a recruit worth?</h2><p>Of every 100 who played Division I. Starting: freshmen of '+esc(W.freshman_year_classes)+'. The NBA: '+esc(W.career_classes)+'.</p></div></div><table class="tt c2 rw"><thead><tr><th>Ranked</th><th class="r">Start as freshmen</th><th class="r">Reach the NBA</th></tr></thead><tbody>'+W.bands.map(function(b){return '<tr><td><b>'+esc(b.band.replace('-',' to ').replace('+',' and up'))+'</b></td><td class="r">'+chip(b.starts.pct,b.starts.pct)+'</td><td class="r">'+chip(b.nba.pct,b.nba.pct)+'</td></tr>';}).join('')+'</tbody></table></section>';
}

/* the portal class: what they did before, what was expected, what they have given */
function portalOf(D,r,sn,d,byId){
  var t=D&&D.season===sn&&D.teams[r.id],x=t&&t.in;if(!x||!t.men||!t.men.length)return '';
  var K={};D.men_cols.forEach(function(c,i){K[c]=i;});
  var men=t.men.filter(function(m){return byId[m[K.id]]!=null&&m[K.points]!=null;}).sort(function(a,b){return b[K.points]-a[K.points];}).slice(0,8),B=[['At their old schools',x.old],['Expected here',x.exp],['So far',x.add]],mx=Math.max.apply(null,B.map(function(b){return Math.abs(b[1]);}).concat([3]));
  return '<section class="card full"><div class="hd"><h2>How’s the portal class doing?<wce-why k="cbb.portal"></wce-why></h2></div><ol class="mo ptc">'+B.map(function(b,i){return '<li class="'+(i<2?'oth':'')+'"><span>'+b[0]+'</span><i aria-hidden="true"><b class="'+(b[1]<0?'dn':'')+'" style="width:'+(100*Math.abs(b[1])/mx).toFixed(1)+'%"></b></i><strong>'+sg(b[1])+'</strong></li>';}).join('')+'</ol><table class="tbl"><thead><tr><th>Player</th><th class="r">Expected</th><th class="r">So far</th></tr></thead><tbody>'+men.map(function(m){var p=d.players[byId[m[K.id]]];return '<tr><td><a href="#player-'+esc(p[C.id])+'/'+esc(sn)+'">'+esc(p[C.name])+'</a><small class="keep">from '+esc(tname(m[K.from_team]))+'</small></td><td class="r">'+sg(m[K.expected_points])+'</td><td class="r"><b>'+sg(m[K.points])+'</b></td></tr>';}).join('')
    +'</tbody></table><p class="ctxnote keep">Points added to the team’s rating: how good each man is, times how much he plays. '+x.n+' came from another D1 school and '+(x.n===1?'has':'have')+' played. Beating expectation one year says nothing about a school’s next class.</p></section>';
}
document.addEventListener('click',function(e){
  var t=e.target.closest('[data-bview],[data-kview],[data-rfresh],[data-shv]');if(!t)return;var d=t.dataset;S.rmore=null;
  if(d.bview){S.bview=d.bview;lastHash='predictions/big-games'+(BW[d.bview]?'/'+d.bview:'');history.replaceState(history.state,'','#'+lastHash);}if(d.kview)S.kview=d.kview;if(d.rfresh)S.rfresh=d.rfresh;if(d.shv)S.shv=d.shv;
  render();
});

/* Real three-point percentage: what he would make from here (research/cbb-next/shooting) */
var SV=[['best','Best'],['cool','Due to cool'],['heat','Due to heat up']];
function shotOf(D,id){var K=nxOf(D),r=D.players.filter(function(x){return x[0]===id;})[0];return r&&r[K.three_real]!=null?{m:r[K.three_made],a:r[K.three_tries],raw:100*r[K.three_made]/r[K.three_tries],real:r[K.three_real],lo:r[K.three_low],hi:r[K.three_high]}:null;}
function shotSay(s){var g=s.raw-s.real;return (g>=4?'Hot so far. ':g<=-4?'Cold so far. ':'About right so far. ')+'Bet on '+Math.round(s.real)+'% from here.';}
function vShots(){
  return Promise.all([NX('shooters'),load('s/'+IDX.current+'.json')]).then(function(a){
    var D=a[0],K=nxOf(D),at={},v=SV.some(function(x){return x[0]===S.shv;})?S.shv:'best',floor=v==='best'?D.floor.threes:40;a[1].players.forEach(function(p){at[p[C.id]]=p;});
    var L=D.players.filter(function(r){return at[r[K.id]]&&r[K.three_real]!=null&&r[K.three_tries]>=floor;}).map(function(r){return {r:r,raw:100*r[K.three_made]/r[K.three_tries],real:r[K.three_real]};});
    L.sort(function(x,y){return v==='best'?y.real-x.real:v==='cool'?(y.raw-y.real)-(x.raw-x.real):(y.real-y.raw)-(x.real-x.raw);});
    var n=Math.min(S.rmore||25,L.length);
    var h='<div class="ap">'+pageTop('leaders','risers',{why:'<wce-why k="cbb.real3"></wce-why>'})+'<div class="rctl">'+seg('kview',RV,'shots','Which list')+seg('shv',SV,v,'Which shooters')+'</div>';
    h+=listPanel('<div class="lh"><div><h2>'+(v==='best'?'The best three-point shooters, really':v==='cool'?'Shooting better than they are':'Better shooters than it looks')+'</h2><p>Big number: the three-point percentage to expect from here. At least '+floor+' tries. Through '+esc(dateShort(D.through))+'.</p></div></div>',L.slice(0,n).map(function(o,i){
      var p=at[o.r[K.id]];return listRow({href:'#player-'+esc(p[C.id])+'/'+esc(D.season)+'/shooting',id:p[C.id],rk:i+1,pic:photo(p),name:p[C.name],meta:'<span class="gln">'+Math.round(o.raw)+'% so far ('+o.r[K.three_made]+' of '+o.r[K.three_tries]+')</span>'+esc(tname(p[C.team])),v:Math.round(o.real)+'%'},D.season);
    }))+moreButton(n,L.length);
    h+=how('How can a 27% shooter be a 39% shooter?',['Thirty or sixty threes are mostly luck. So we use everything we know: this season, his earlier seasons, <b>his free throws</b>, how much of his game is threes, and how much he plays. His free throws say more about his next threes than his threes do.','We tested it on nine seasons. By Christmas, a man’s own percentage missed where he really was by 7.4 points. Ours missed by 1.8. At the very top we run about half a point high.','<b>Hot starts don’t last.</b> 864 men were at 45% or better by December 23 on 30 or more tries. The rest of the way they shot 36.5%.','It is an estimate of how good he truly is, and 8 times in 10 that is within about 2.6 points. What he actually makes will bounce around more, because a month of threes is still partly luck. It counts D1 opponents only, and doesn’t know who was guarding him. The model’s view, not a verdict.']);
    return {html:h+'</div>',cur:'leaders'};
  });
}
function shotCard(D,id){
  var s=D&&shotOf(D,id);if(!D)return '';
  return '<section class="card full"><div class="hd"><h2>How good a shooter is he, really?<wce-why k="cbb.real3"></wce-why></h2></div>'+(s?'<div class="ny"><div><small>Threes so far</small><strong>'+num(s.raw)+'%</strong></div><div><small>What to expect from here</small><strong>'+num(s.real)+'%</strong></div></div>'+rangeBar(s.lo,s.real,s.hi,15,60,s.raw)+'<p class="rgk"><span>15%</span><span>black line: so far</span><span>60%</span></p><p class="ctxnote keep"><b>'+shotSay(s)+'</b> He has made '+s.m+' of '+s.a+' against D1 teams, and we also count his earlier seasons and his free throws. His true level is probably between '+num(s.lo)+'% and '+num(s.hi)+'%. Any one month can still land outside that. <a href="#risers">More shooters</a></p>':empty('He needs '+D.floor.threes+' three-point tries against D1 teams first.'))+'</section>';
}

/* A team's Next season tab: tick who is back, add a transfer (research/cbb-next/roster/project.mjs, same sums) */
function project(d,team,men){
  var T=d.teams[team],p=T.p/10,c=T.c/10,f=d.fill,L=men.map(function(m){var q=d.men[m],home=q[0]===team;return {id:m,rating:home?q[2]:q[4]+q[5]*p+d.conf[0]*c,z:home?q[3]:q[6]+q[7]*p+d.conf[1]*c};}),open=Math.max(f.n-L.length,0),i,spot=function(b){return b[0]+b[1]*T.p+b[2]*T.c+b[3]*Math.max(T.p-10,0);};   // an open spot: the kind of man a team like this gets
  for(i=0;i<open;i++)L.push({id:null,rating:spot(f.r),z:spot(f.z)});
  var lo=-40,hi=40,a=0,sh=function(z){return d.cap/(1+Math.exp(-(z+a)));};
  for(i=0;i<60;i++){a=(lo+hi)/2;if(L.reduce(function(t,m){return t+sh(m.z);},0)<5)lo=a;else hi=a;}
  var sum=0;L.forEach(function(m){m.share=sh(m.z);m.part=d.b*m.share*m.rating;sum+=m.part;});
  var net=T.b+sum,w=d.range[Math.min(open,d.range.length-1)];
  return {net:net,lo:net+w[0],hi:net+w[1],open:open,men:L.sort(function(x,y){return y.share-x.share;})};
}
/* how far off adding n men has been: [low, high], 8 times in 10 */
function rbSpan(d,n,said){var c=d.change,s=Math.sqrt(c[0]*n+c[1]*said*said);return [said+c[2]*s,said+c[3]*s];}
function rbFor(D,team){   // the reader's roster for this team: everyone with a year left but the likely pros, until told otherwise
  var all=S.rbs=S.rbs||{};if(!all[team]||S.rbh&&rbWrite(D,all[team])!==S.rbh)all[team]=rbRead(D,team,S.rbh||'');   // each team keeps its own; a link wins
  return S.rb=all[team];
}
/* a roster someone shares (team-164/2026-27/build/5101669.4712…): the team's own men changed from everyone with a year left, then the men added. Only added men, or nothing: the
   opening roster, without the likely pros. "all": everyone. Anyone unknown is dropped */
function rbStart(D,team,all){var on={};Object.keys(D.men).forEach(function(m){var q=D.men[m];if(q[0]===team&&q[1]!=='Sr'&&q[1]!=='Gr')on[m]=1;});if(!all)rbPros(D,team).forEach(function(m){on[m]=0;});return on;}
function rbPros(D,team){return D.pros.filter(function(m){return D.men[m]&&D.men[m][0]===team;});}
function rbRead(D,team,s){
  var own=function(m){return Object.prototype.hasOwnProperty.call(D.men,m)&&D.men[m][0]===team;},on=rbStart(D,team,s.split('.').some(function(m){return m==='all'||own(m);})),add=[];
  s.split('.').forEach(function(m){var q=Object.prototype.hasOwnProperty.call(D.men,m)&&D.men[m];if(!q)return;if(q[0]===team)on[m]=on[m]?0:1;else if(add.indexOf(m)<0&&add.length<8)add.push(m);});
  return {team:team,on:on,add:add};
}
function rbWrite(D,B){
  var turned=function(was){return Object.keys(D.men).filter(function(m){return D.men[m][0]===B.team&&!!B.on[m]!==!!was[m];});},own=turned(rbStart(D,B.team,1));
  return (turned(rbStart(D,B.team)).length?own.length?own:['all']:[]).concat(B.add).join('.');
}
function vBuild(r,sn,d,byId){
  if(sn!==IDX.current)return Promise.resolve(onlyNow(sn,'The roster builder')+'<p class="pool-n"><a href="#team-'+esc(r.id)+'/'+esc(IDX.current)+'/build">See '+esc(IDX.current)+'</a></p>');
  return Promise.all([NX('roster'),NX('roster-past').catch(function(){return null;}),load('teams/'+sn+'.json')]).then(function(a){var D=a[0];
    if(!D.teams[r.id])return empty('Not enough games yet to build this one.');
    var B=rbFor(D,r.id),ids=Object.keys(B.on).filter(function(m){return B.on[m]&&D.men[m];}).concat(B.add),P=project(D,r.id,ids),by={},rk=1+a[2].teams.filter(function(t){return t.id!==r.id&&t.net>P.net;}).length,nm=function(m){return byId[m]==null?null:d.players[byId[m]];};
    P.men.forEach(function(m){if(m.id)by[m.id]=m;});RBD={D:D,d:d,byId:byId,team:r.id,ids:ids,net:P.net};
    var base=B.add.length?project(D,r.id,ids.filter(function(m){return B.add.indexOf(m)<0;})):null,by1=base&&P.net-base.net,sp=base&&rbSpan(D,B.add.length,by1),pro=rbPros(D,r.id).filter(nm),list=function(a){return a.length<2?a[0]:a.slice(0,-1).join(', ')+' and '+a[a.length-1];};
    var own=Object.keys(D.men).filter(function(m){return D.men[m][0]===r.id&&nm(m);}).sort(function(x,y){return D.men[y][3]-D.men[x][3];}),done=function(m){return D.men[m][1]==='Sr'||D.men[m][1]==='Gr';},young=own.filter(function(m){return !done(m);}),old=own.filter(done),row=function(m,add){var p=nm(m),x=by[m],q=D.men[m];
      return '<li class="'+(x?'on':'')+'"><button type="button" '+(add?'data-rbx':'data-rb')+'="'+esc(m)+'" aria-pressed="'+!!x+'"><i aria-hidden="true">'+(add?'×':x?'✓':'')+'</i><span><b>'+esc(p[C.name])+'</b><small>'+(add?'from '+esc(tname(q[0]))+(done(m)?' · '+esc(CLS2[q[1]])+', needs another year':''):esc(CLS2[q[1]]||'Class not listed'))+'</small></span></button><span>'+(x?Math.round(40*x.share)+' min':'')+'</span><strong>'+(x?sg(x.part):'')+'</strong></li>';};
    var h='<section class="card full"><div class="hd"><h2>Build next season’s team<wce-why k="cbb.roster"></wce-why></h2></div><div class="ny stk"><div><small>If this is next season’s team</small><strong>'+sg(P.net)+'</strong></div><div><small>That would rank today</small><strong>'+ord(rk)+'</strong></div><div><small>Team rating now</small><strong>'+sg(r.net)+'</strong></div></div>'+rangeBar(P.lo,P.net,P.hi,-30,50,r.net)
      +'<p class="rgk"><span>−30</span><span>average D1 team: 0</span><span>+50</span></p><p class="ctxnote keep"><b>A what-if, not a forecast.</b> It starts with everyone who has a year left'+(pro.length?', except '+list(pro.map(function(m){return esc(nm(m)[C.name]);}))+'. We give '+(pro.length>1?'them':'him')+' at least a 90% chance at the NBA, and since 2021-22 only 4 of 44 players like that were back at the same school':'')+'. Only 4 in 10 freshmen, sophomores and juniors are at the same school a year later, and we don’t guess '+(pro.length?'who else leaves':'who')+'. Tap to change it.</p><p class="ctxnote keep">With this roster: likely between '+sg(P.lo)+' and '+sg(P.hi)+'.'+(base?' <b>'+(B.add.length===1?esc(nm(B.add[0])[C.name])+' changes it by ':'The players you added change it by ')+sg(by1)+'</b>, after the minutes others lose. Likely between '+sg(sp[0])+' and '+sg(sp[1])+', depending on how the players do.':'')+'</p>'+(P.net>D.most?'<p class="ctxnote keep"><b>That is above anything we have tested.</b> The highest rating it gave any of 3,573 past teams was '+sg(D.most)+'. Expect less.</p>':'')
      +'<label class="rbq"><span class="vh">Add a player from another school</span><input type="search" id="rbq" autocomplete="off" placeholder="Add a player from another school"></label><div id="rbr" class="rbr"></div><p class="ctxnote keep"><a href="#ratings" data-mid="1">Best players outside the big leagues</a></p>'
      +'<div class="rbb"><button type="button" class="cap" data-rbs="1">Copy a link to this team</button><button type="button" class="cap" data-rbz="1">Start over</button></div>'
      +(B.add.length?'<h3 class="rbh">Added</h3><ul class="rb">'+B.add.map(function(m){return row(m,1);}).join('')+'</ul>':'')
      +'<h3 class="rbh">On the team now: tap who’s back</h3><div class="rbt" aria-hidden="true"><span>Minutes</span><span>Points added</span></div><ul class="rb">'+young.map(function(m){return row(m);}).join('')+'</ul>'+(old.length?'<h3 class="rbh">Seniors: tap one who gets another year</h3><ul class="rb">'+old.map(function(m){return row(m);}).join('')+'</ul>':'')
      +(P.open?'<p class="ctxnote keep">'+P.open+' open '+(P.open===1?'spot is':'spots are')+' filled with the kind of player a team this good, in a league this good, usually gets.</p>':'')+'</section>';
    if(rbWrite(D,B)!==(S.rbh||''))setTimeout(function(){if(RBD.team===r.id&&location.hash==='#team-'+r.id+'/'+IDX.current+'/build')rbAddr();},0);   // back on a team he already changed
    if(RBF){var to=RBF;RBF=null;pending.push(function(){var e=$('#view '+to);if(e)e.focus({preventScroll:true});});}
    return h+rbPast(a[1],r)+how('How good is it?',['We rebuilt 3,573 past teams, giving it the men who ended up on each roster and only what was known the December before. The typical miss was 4.8 points. Going by the team’s rating alone it was 6.1. The players’ own ratings move more over a summer than minutes do, so that is where most of the miss comes from.','<b>The change is what it does best.</b> When the men a team brought in should have added 10 points, they added about 10. When the men it lost should have cost 10, it lost about 10. One star alone is less sure: the best transfer has added about 8 for every 10 we said.','<b>It can’t judge one freshman.</b> We tested that and it failed, so recruits aren’t in it. Neither are junior college players or anyone from abroad.','Each man’s rating is the forecast on his own page, moved a little if he changes schools. Minutes are shared out among whoever is on the roster, 200 a game. Add three point guards and it won’t object: it doesn’t know positions, injuries or who gets along. The model’s view, not a verdict.']);
  });
}
/* how close it came on this team, every finished season (research/cbb-next/roster/past.py) */
/* the address always holds the roster on the page, so a reload or a copied address brings it back */
function rbAddr(){S.rbh=rbWrite(RBD.D,S.rb);lastHash='team-'+RBD.team+'/'+IDX.current+'/build'+(S.rbh?'/'+S.rbh:'');history.replaceState(history.state,'','#'+lastHash);}
function rbPast(Q,r){
  var L=Q&&Q.teams[r.id];if(!L||L.length<3)return '';
  var v=[].concat.apply([],L.map(function(x){return [x[1],x[2]];})),lo=Math.min.apply(null,v)-2,hi=Math.max.apply(null,v)+2,at=function(x){return (100*(x-lo)/(hi-lo)).toFixed(1);},miss=L.reduce(function(s,x){return s+Math.abs(x[2]-x[1]);},0)/L.length;
  return '<section class="card full"><div class="hd"><h2>How close has it been on '+esc(r.name)+'?</h2></div><div class="ny"><div><small>Typical miss on them</small><strong>'+num(miss)+'</strong></div><div><small>On every team</small><strong>'+num(Q.miss)+'</strong></div><div><small>Within 10, every team</small><strong>'+Math.round(Q.within[10])+'%</strong></div></div>'
    +'<div class="pst ph" aria-hidden="true"><span></span><span><i class="sd"></i> said <i class="ws"></i> was</span><span>Said</span><span>Was</span></div><ul class="psl">'+L.map(function(x){var a=at(Math.min(x[1],x[2])),b=at(Math.max(x[1],x[2]));return '<li class="pst"><span>'+esc(x[0])+'</span><span class="trk" aria-hidden="true"><b style="left:'+a+'%;width:'+(b-a).toFixed(1)+'%"></b><i class="sd" style="left:'+at(x[1])+'%"></i><i class="ws" style="left:'+at(x[2])+'%"></i></span><span>'+sg(x[1])+'</span><strong>'+sg(x[2])+'</strong></li>';}).join('')+'</ul>'
    +'<p class="ctxnote keep">Points of team rating. Each season was worked out from the seasons before it, as of December. We gave it the men who ended up on the roster, which nobody knows in advance.</p></section>';
}
var CLS2={Fr:'Freshman',So:'Sophomore',Jr:'Junior',Sr:'Senior',Gr:'Graduate'},RBD=null,RBF=null;
document.addEventListener('click',function(e){
  if(e.target.closest('[data-mid]')){S.rconf='mid';S.rcls='left';S.rpos='all';S.rkey='prtg';S.season=IDX.current;return;}
  var t=e.target.closest('[data-rb],[data-rbx],[data-rba],[data-rbs],[data-rbz]');if(!t||!S.rb)return;var d=t.dataset,i;
  if(d.rbs){var no=function(){t.textContent='Copy it from the address bar';};
    if(navigator.clipboard&&navigator.clipboard.writeText)navigator.clipboard.writeText(location.href).then(function(){t.textContent='Link copied';},no);else no();return;}
  if(d.rbz)S.rbs[RBD.team]=S.rb=rbRead(RBD.D,RBD.team,'');
  if(d.rb)S.rb.on[d.rb]=S.rb.on[d.rb]?0:1;
  if(d.rbx&&(i=S.rb.add.indexOf(d.rbx))>=0){S.rb.add.splice(i,1);RBF='[data-rbz]';}
  if(d.rba&&S.rb.add.indexOf(d.rba)<0&&S.rb.add.length<8){S.rb.add.push(d.rba);RBF='[data-rbx="'+CSS.escape(d.rba)+'"]';}
  rbAddr();
  render();
});
document.addEventListener('input',function(e){
  if(e.target.id!=='rbq'||!RBD)return;var v=fold(e.target.value.trim()),R=$('#rbr');
  if(S.rb.add.length>7){R.innerHTML='<p class="ctxnote keep">Eight is the most you can add. Take one out first.</p>';return;}
  R.innerHTML=v.length<2?'':RBD.d.players.filter(function(p){return RBD.D.men[p[C.id]]&&RBD.D.men[p[C.id]][0]!==RBD.team&&S.rb.add.indexOf(p[C.id])<0&&fold(p[C.name]).indexOf(v)>=0;}).sort(function(a,b){return RBD.D.men[b[C.id]][2]-RBD.D.men[a[C.id]][2];}).slice(0,6).map(function(p){var g=project(RBD.D,RBD.team,RBD.ids.concat(p[C.id])).net-RBD.net;return '<button type="button" data-rba="'+esc(p[C.id])+'"><span><b>'+esc(p[C.name])+'</b><small>'+esc(tname(p[C.team]))+' · '+esc(CLS2[p[C.cls]]||'')+'</small></span><strong>'+sg(g)+'</strong></button>';}).join('')||'<p class="ctxnote keep">Nobody by that name at another D1 school with a forecast.</p>';
});
