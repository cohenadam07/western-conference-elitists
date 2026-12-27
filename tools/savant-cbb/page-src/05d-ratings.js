
/* ---------- the player ratings ---------- */
/* One list for every position, by the player rating (pipeline/college/player_rating.py). It shares the All-Savant tab
   in the menu: Savant value says who has had the best season at his position, the rating how good he has been per possession. */
function bestTabs(cur){
  return '<nav class="btabs" aria-label="Best players">'+[['all-savant','All-Savant<i> Teams</i>'],['top-20','Top 20'],['ratings','Player ratings'],['ratings/why','Why it matters']].map(function(x){return '<a href="#'+x[0]+'"'+(x[0]===cur?' aria-current="page"':'')+'>'+x[1]+'</a>';}).join('')+'</nav>';
}
/* his photo over his team's logo, so a missing photo shows the logo */
function photo(p){
  var t=p[C.team];
  return '<span class="pfp" aria-hidden="true">'+(p[C.head]?'<img class="hs" alt="" width="48" height="48" loading="lazy" src="https://a.espncdn.com/i/headshots/mens-college-basketball/players/full/'+esc(p[C.id])+'.png" onerror="this.outerHTML=teamMark(\''+esc(t)+'\')">':teamMark(t))+'</span>';
}
function teamMark(t){return /^\d+$/.test(t)?'<img class="lg" alt="" width="48" height="48" loading="lazy" src="https://a.espncdn.com/i/teamlogos/ncaa/500/'+t+'.png" onerror="this.remove()">':'';}
/* Ranked: men who play at least half their team's minutes. The rating is per possession, so without a floor a bench man
   can sit among the stars. 50% keeps every AP All-American of 2020-21 to 2025-26; 60% loses two. */
var RANK_MIN=50;
function ranked(d,i,key){var c=d.values[key]&&d.values[key].r,s=d.values.min_share&&d.values.min_share.r;return !!(c&&s&&d.players[i][C.qual]&&M.ok(c[i])&&M.ok(s[i])&&+s[i]>=RANK_MIN);}
function ratingRank(d,i,key){
  if(!ranked(d,i,key))return null;
  var c=d.values[key].r,n=0,up=0;for(var j=0;j<c.length;j++)if(ranked(d,j,key)){n++;if(c[j]>c[i])up++;}
  return {rank:up+1,of:n};
}
function vRatings(){
  var sn=S.season;
  return Promise.all([load('s/'+sn+'.json'),load('rating-proof.json').catch(function(){return null;})]).then(function(a){
    var d=a[0],why=a[1];
    var kinds=[['prtg','Overall'],['prtg_o','Offense'],['prtg_d','Defense']],key=S.rkey||'prtg',V=d.values,c=V[key]&&V[key].r,over=seasonOver(sn),st=statOf('prtg');
    var h='<section class="trow"><div><h1>Player ratings</h1><p class="sub">How many points per 100 possessions better than an average D1 player each man makes his team, at any position. The model’s view, not a verdict.</p></div></section>'+bestTabs('ratings');
    h+='<div class="ctrls">'+seasonSel('hseason',IDX.seasons.map(function(x){return x.season;}).reverse(),sn)+'<span class="ctl">'+seg('rkey',kinds,key,'Rating')+'</span><span class="ctl">'+seg('rpos',[['all','All']].concat(posIn(d).map(function(k){return [k,k+'s'];})),S.rpos||'all','Position')+'</span></div>';
    if(!c)return {html:h+empty('Player ratings come with this season’s next update.'),cur:'allsavant'};
    var P=d.players,all=[];P.forEach(function(p,i){if(ranked(d,i,key))all.push(i);});
    all.sort(function(a,b){return c[b]-c[a]||(key==='prtg'?0:V.prtg.r[b]-V.prtg.r[a])||(String(P[a][C.id])<String(P[b][C.id])?-1:1);});
    var rk={},last=0;all.forEach(function(i,k){if(!k||c[all[k-1]]!==c[i])last=k+1;rk[i]=last;});
    var ids=S.rpos&&S.rpos!=='all'?all.filter(function(i){return P[i][C.pos]===S.rpos;}):all,n=Math.min(S.rmore||50,ids.length),best=c[all[0]];
    if(!ids.length)return {html:h+empty('Nobody has played enough yet.'),cur:'allsavant'};
    if(why)h+='<a class="whys2" href="#ratings/why">Add up a team’s players by last season’s ratings and you name the better of two teams <b>'+Math.round(why.judge.rating[1])+'%</b> of the time. <u>See why it matters</u></a>';
    var young=ids.filter(function(i){return M.unsettled(d,st,i)!=null;}).length;
    h+='<p class="pool-n">'+(over?'':'So far, through '+esc(dateShort(d.through))+'. ')+n0(all.length)+' D1 players who play at least half their team’s minutes'+(ids!==all?', showing '+esc(S.rpos.toLowerCase())+'s with their national rank':'')+'.'+(young?' Striped bars are unsettled: '+(young===ids.length?'nobody has':n0(young)+(young===1?' player has not':' players have not'))+' played '+st.k+' games yet.':'')+'</p>';
    h+='<ol class="prk">'+ids.slice(0,n).map(function(i){
      var p=P[i],s=V.min_share&&V.min_share.r[i],gp=M.unsettled(d,st,i);
      return '<li><a href="#player-'+esc(p[C.id])+'/'+esc(sn)+'"><span class="rn">'+rk[i]+'</span>'+photo(p)+'<span class="who2"><b>'+esc(p[C.name])+'</b><small>'+esc(tname(p[C.team]))+' · '+esc(p[C.pos])+(p[C.cls]?' · '+esc(p[C.cls]):'')+'</small><span class="tk" aria-hidden="true"><i class="'+(gp!=null?'h':'')+'" style="width:'+Math.max(1,Math.min(100,100*c[i]/best)).toFixed(1)+'%"></i></span></span><span class="od">'+(key==='prtg'?'<span>Offense '+sg(V.prtg_o.r[i])+'</span><span>Defense '+sg(V.prtg_d.r[i])+'</span>':'<span>Overall '+sg(V.prtg.r[i])+'</span>')+(M.ok(s)?'<span>'+Math.round(s)+'% <abbr title="Share of his team’s minutes">min</abbr></span>':'')+(gp!=null?'<span class="uns">Unsettled, '+gp+(gp===1?' game':' games')+'</span>':'')+'</span><span class="rv">'+sg(c[i])+'</span></a></li>';
    }).join('')+'</ol>';
    if(n<ids.length)h+='<button type="button" class="btn more" data-rmore="'+(n+50)+'">Show 50 more</button>';
    h+='<details class="posn"><summary>What the rating is, and why it can differ from Savant value</summary><p>Savant value adds up a season: points over a replacement at the same position, so playing more earns more. The rating is how good a man is per possession, on one scale for every position, so a man who plays 55% of the minutes can rank above a star who plays 90%. That is why the list keeps to men who play at least half their team’s minutes, and shows each man’s share.</p><p>It starts from opponent-adjusted scoring, passing, rebounding, steals and blocks. It then adds how strong his team is, his role, his recruiting stars and his position, each weighed by how well it explained the next season’s games. From 2024-25 it also adds what his lineups did beyond that.</p><p>It uses this season only, so early on it moves a lot. After two games a typical rating is 3 points from where the man finishes. After 10 it is within 2 points for three men in four, and we call it settled.</p><p>Players a point or so apart are even. Defense is the softer half: a box score sees steals, blocks and rebounds, not a man who stays in front of his man.'+(sn<'2024-25'?' '+esc(sn)+' is box score only, because lineups start in 2024-25.':'')+'</p></details>';
    return {html:h,cur:'allsavant'};
  });
}
/* on the card: the parts his rating adds up from */
var MADE=[['scoring','Scoring'],['playmaking','Passing, turnovers'],['rebounding','Rebounding'],['stocks','Steals and blocks'],['team','His team’s strength'],['minutes','Role and minutes'],['recruiting','Recruiting stars'],['position','Position'],['lineups','Lineups']];
function madeCard(d,i,sn){
  var c=d.values.prtg&&d.values.prtg.r,Q=d.rparts;if(!c||!M.ok(c[i])||!Q)return '';
  var rk=ratingRank(d,i,'prtg'),gp=M.unsettled(d,statOf('prtg'),i),rows=MADE.map(function(m){return [m[1],Q[m[0]][i],m[0]];}).filter(function(x){return Math.abs(x[1])>=0.05||(x[2]==='lineups'&&d.rating.lineups);});
  var top=Math.max.apply(null,rows.map(function(x){return Math.abs(x[1]);}).concat([4]));
  return '<section class="card" id="made"><div class="hd"><h2>What his rating is made of</h2><span class="meta">Points per 100 possessions, against an average D1 player</span></div><div class="made" role="list">'+rows.map(function(x){var w=50*Math.abs(x[1])/top;return '<div role="listitem"><span>'+esc(x[0])+'</span><span class="ax" aria-hidden="true"><i class="'+(x[1]<0?'dn':'')+'" style="width:'+w.toFixed(1)+'%;'+(x[1]<0?'right':'left')+':50%"></i></span><span class="mv">'+sg(x[1])+'</span></div>';}).join('')+
    '<div class="tot" role="listitem"><span>Player rating</span><span></span><span class="mv">'+sg(c[i])+'</span></div></div><p class="ctxnote">'+(rk?'No. '+n0(rk.rank)+' of '+n0(rk.of)+' players on at least half their team’s minutes in '+esc(sn)+'. <a href="#ratings">See the national ranking</a>. ':'No national rank: that takes half his team’s minutes. ')+(d.rating.lineups?'':'Lineups start in 2024-25, so this season is box score only. ')+''+(gp!=null?'Unsettled: '+gp+(gp===1?' game':' games')+' so far, and it takes about '+statOf('prtg').k+'. ':'')+'Parts are rounded, so they can miss the total by 0.1.</p></section>';
}
