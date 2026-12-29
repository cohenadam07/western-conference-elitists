/* ---------- wins needed, the biggest games, who is better than we thought, and the portal class ---------- */
/* Files: /cbb/next/ wins, big-games, risers, portal (each morning), freshmen-past and recruits (once a year). Tests and limits:
   research/cbb-next/stakes/RESULTS.md and research/cbb-next/classes/RESULTS.md. wins and big-games come from the same runs as March odds. */
/* a team's total on a line. No line: no likely total is enough. The lowest likely total: every one is. */
function winsTo(t,k){return !t?'—':t[k]==null?'<span class="hc no">'+(t.n50==null?'—':'none')+'</span>':'<span class="hc">'+(t[k]===t.lo?'any':t[k])+'</span>';}
function winsMeta(t,w,l){return w+'–'+l+(!t?'':t.n50==null?', must win the league':', headed for '+Math.round(t.proj));}
/* the sentence at the top of a team's card */
function winsSay(t,name){
  if(t.n50==null)return 'No likely win total gets '+name+' in more than half the time. They probably have to win their league tournament.';
  if(t.n90===t.lo)return 'Any likely finish gets '+name+' in.';
  return (t.n50===t.lo?'Any likely finish makes '+name+' at least a coin flip.':'<b>'+t.n50+' wins</b> makes '+name+' a coin flip'+(t.n90==null?'.':'. <b>'+t.n90+'</b> makes it safe.'))+(t.n50===t.lo&&t.n90!=null?' <b>'+t.n90+' wins</b> makes it safe.':'')+(t.n90==null?' No likely total makes it safe.':'');
}
function needOf(W,B,r,sn){
  var t=W&&W.season===sn&&W.teams[r.id];if(!t||!t.pct||!t.pct.length||!t.in&&!t.pct.some(function(p){return p>0;}))return '';
  /* the totals worth drawing: from the last hopeless one to the first sure one, nine at most */
  var P=t.pct.map(function(p,i){return [t.lo+i,p];}).filter(function(x){return x[1]!=null;}),a=0,b=P.length-1;
  while(a<b&&P[a+1][1]<3)a++;while(b>a&&P[b-1][1]>=99)b--;
  while(b-a>8){if(Math.abs(P[a][0]-t.proj)>Math.abs(P[b][0]-t.proj))a++;else b--;}
  var nm=esc(r.name),h='<section class="card"><div class="hd"><h2>How many wins do they need?<wce-why k="cbb.wins"></wce-why></h2></div><p class="nsay">'+winsSay(t,nm)+'</p><ol class="wb">'+P.slice(a,b+1).map(function(x){return '<li'+(x[0]===Math.round(t.proj)?' class="on"':'')+'><span>'+x[0]+' wins</span><i aria-hidden="true"><b style="width:'+Math.max(1,x[1]).toFixed(1)+'%"></b></i><strong>'+pctTxt(x[1])+'</strong></li>';}).join('')
    +'</ol><p class="ctxnote keep">Chance to make the NCAA tournament at each total. They are '+t.w+'–'+t.l+' and headed for about '+Math.round(t.proj)+' (in bold). Wins over D1 teams, before the league tournament. Through '+esc(dateShort(W.through))+'. <a href="#predictions/march">Everyone’s odds</a></p></section>';
  var g=B&&B.season===sn&&B.teams[r.id];
  if(g&&g.length){var K={};B.team_cols.forEach(function(c,i){K[c]=i;});
    h+='<section class="card"><div class="hd"><h2>Their biggest games left<wce-why k="cbb.stakes"></wce-why></h2></div><table class="tbl bg"><thead><tr><th>Game</th><th class="r">Win</th><th class="r">Lose</th></tr></thead><tbody>'+g.map(function(x){var s=x[K.site];return '<tr><td>'+(s<0?'at ':'vs ')+teamLink(x[K.opp])+'<small class="keep">'+esc(dateShort(x[K.date]))+(s===0?', neutral floor':'')+', '+Math.round(x[K.win_chance])+'% to win</small></td><td class="r">'+chip(x[K.if_win],pctTxt(x[K.if_win]))+'</td><td class="r">'+chip(x[K.if_loss],pctTxt(x[K.if_loss]))+'</td></tr>';}).join('')
      +'</tbody></table><p class="ctxnote keep">Their chance to make the NCAA tournament after each result. The five are close, so don’t read much into the order.</p></section>';}
  return '<div class="cols">'+h+'</div>';
}

/* Big games: how far one night should move the odds */
var BV=[['field','NCAA tournament'],['league','League title']];
function vBig(){
  return NX('big-games').then(function(D){
    var K=nxOf(D),v=S.bview==='league'?'league':'field',L=D[v],n=Math.min(S.rmore||12,L.length),wd=function(d){return ['Sun','Mon','Tue','Wed','Thu','Fri','Sat'][new Date(d+'T12:00:00Z').getUTCDay()];};
    var h='<div class="ap">'+pageTop('predictions','predictions/big-games',{why:'<wce-why k="cbb.stakes"></wce-why>'})+'<div class="rctl">'+seg('bview',BV,v,'What is at stake')+'</div>';
    h+=listPanel('<div class="lh"><div><h2>'+(v==='field'?'Chance to make the NCAA tournament':'Chance to finish first in the league')+'</h2><p>Games from '+esc(dateShort(D.window[0]))+' to '+esc(dateShort(D.window[1]))+'. Results through '+esc(dateShort(D.through))+'.</p></div></div>',L.slice(0,n).map(function(r){
      var one=function(s){var id=r[K[s==='h'?'home':'away']],w=r[K.home_win];if(s==='a')w=100-w;return '<div class="gt"><a class="tm" href="#team-'+esc(id)+'/'+esc(D.season)+'">'+tinyLogo(id)+'<span><b>'+esc(tname(id))+'</b><small>'+Math.round(w)+'% to win</small></span></a><span>'+pctTxt(r[K[s+'_now']])+'</span><span>'+chip(r[K[s+'_win']],pctTxt(r[K[s+'_win']]))+'</span><span>'+chip(r[K[s+'_loss']],pctTxt(r[K[s+'_loss']]))+'</span></div>';};
      return '<li class="gm"><div class="gt gh"><span>'+wd(r[K.date])+', '+esc(dateShort(r[K.date]))+(r[K.neutral]?', neutral floor':'')+'</span><span>Now</span><span>Win</span><span>Lose</span></div>'+one('a')+one('h')+'</li>';
    }))+(n<L.length?'<button type="button" class="btn more gls" data-rmore="'+(n+12)+'">Show '+Math.min(12,L.length-n)+' more</button>':'');
    h+=how('How it’s worked out',['It uses the same '+n0(D.runs)+' seasons as the <a href="#predictions/march">March odds</a>. We split them into the ones where a team wins this game and the ones where it loses, and count how often it gets in. Games are ranked by how far the result should move both teams, so an upset nobody expects doesn’t go on top.','We checked 50,124 past team games. When we said a result was worth 10 points of odds, it was worth about 10.5.','<b>For a team on the bubble, every game is worth nearly the same:</b> about 15 points between a win and a loss. Losing to a bad team hurts about as much more as beating a good one helps.','It knows nothing about injuries.']);
    return {html:h+'</div>',cur:'predictions'};
  });
}

/* Risers: the freshmen beside their recruiting rank, and the most improved */
var RV=[['fresh','Freshmen'],['improved','Most improved']],RF=[['best','Best so far'],['steals','Steals'],['top','Top recruits']];
function vRisers(){
  var v=S.kview==='improved'?'improved':'fresh',now=IDX.current;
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
        h+=listPanel('<div class="lh"><div><h2>'+(f==='top'?'The top 25 recruits, and where they '+(cls===R.season?'rank now':'finished'):f==='steals'?'Recruited outside the top 50, '+(cls===R.season?'now in the top 50':'and top 50 as freshmen'):'The best freshmen, by Savant value')+'</h2><p>'+esc(cls)+(cls===R.season?', through '+esc(dateShort(R.through)):', as freshmen')+'. Of '+n0(cls===R.season?R.fresh.of:past[cls].of)+' freshmen.</p></div></div><div class="flt">'+pick('rclass','Class',[[R.season,R.season+' freshmen']].concat(Object.keys(past).sort().reverse().map(function(s){return [s,s+' freshmen'];})),cls)+'</div>',rows.slice(0,n).map(function(r){
          var p=at[r[K.id]],q=r[K.recruit_rank],k=r[K.class_rank],nba=cls!==R.season&&r[K.nba]?' · played in the NBA':'';
          return listRow({id:p[C.id],rk:f==='top'?q:n0(k),pic:photo(p),name:p[C.name],meta:'<span class="gln">'+(f==='top'?n0(k)+(ordEnd(k))+' in the class':q?ord(q)+' as a recruit':'No recruiting rank on file')+'</span>'+esc(tname(p[C.team]))+nba,v:num(r[K.savant_value])},cls);
        }))+moreButton(n,rows.length);
        h+=worthOf(a[2])+how('Is it too early to say?',['Less than you’d think. Since 2017-18, the order at Christmas has matched the final order far better than the recruiting ranking did (.85 against .44 for the top 100 recruits, where 1 is perfect), and 74% of a Christmas top 25 finished in it.','<b>Slow starters rarely catch up as freshmen.</b> Of 62 top-25 recruits who were outside the class’s top 75 at Christmas, two finished in its top 25. But half of those old enough to judge reached the NBA.','Ranked by <a href="#best-seasons">Savant value</a>, which leaves recruiting rank out and counts playing time, so a good reserve sits low. A freshman here is in his first season on file. The classes of 2011-12 and 2012-13 are not tracked.']);
      }else{
        rows=L;n=Math.min(S.rmore||25,rows.length);var mx=rows.length?rows[0][K.gain_over_expected]:1;
        h+=listPanel('<div class="lh"><div><h2>Most improved so far</h2><p>Points per 100 possessions better than players like him usually come back. Ratings: last season to now. Through '+esc(dateShort(R.through))+'.</p></div></div>',rows.slice(0,n).map(function(r,i){
          var p=at[r[K.id]];return listRow({id:p[C.id],rk:i+1,pic:photo(p),name:p[C.name],meta:'<span class="gln">Rating '+sg(r[K.rating_last])+' to '+sg(r[K.rating_now])+'</span>'+esc(tname(p[C.team]))+(r[K.old_team]!==r[K.team]?', from '+esc(tname(r[K.old_team])):''),w:100*r[K.gain_over_expected]/mx,od:[num(r[K.ppg_last])+' to '+num(r[K.ppg])+' points a game'],v:sg(r[K.gain_over_expected])},R.season);
        }))+moreButton(n,rows.length);
        h+=how('How it’s worked out',['We know how players with his rating, minutes, size and class usually come back a year later. The gain is how much better than that he is on pace to finish. The ratings here leave out recruiting rank. He needs 300 minutes last season and 40% of his team’s minutes now: '+n0(R.improved.of)+' players.','<b>It is early, and the order will move.</b> Since 2017-18, about 8 of the 25 names here at Christmas were still in the top 25 at the end. As a group they were for real: they kept 80% of the gain through the season, and 63% of a season’s gain was still there the year after.']);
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
  var t=e.target.closest('[data-bview],[data-kview],[data-rfresh]');if(!t)return;var d=t.dataset;S.rmore=null;
  if(d.bview)S.bview=d.bview;if(d.kview)S.kview=d.kview;if(d.rfresh)S.rfresh=d.rfresh;
  render();
});
