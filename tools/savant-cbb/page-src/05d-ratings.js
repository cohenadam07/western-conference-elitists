
/* ---------- the player ratings ---------- */
/* One list for every position, by the player rating (pipeline/college/player_rating.py). The Leaders tab opens here, with
   Savant value, the All-Savant teams and every other stat beside it; what they share is in 05h-lists.js. */
/* his photo over his team's logo, so a missing photo shows the logo */
function photo(p){return photoOf(p[C.id],p[C.team],p[C.head]);}
function photoOf(id,t,head){
  return '<span class="pfp" aria-hidden="true">'+(head&&!STAFF[id]?'<img class="hs" alt="" width="48" height="48" loading="lazy" src="https://a.espncdn.com/i/headshots/mens-college-basketball/players/full/'+esc(id)+'.png" data-t="'+esc(t)+'">':teamMark(t))+'</span>';
}
/* a missing photo gives way to the logo. Listened for here because a handler written into the tag can't see this script's functions */
document.addEventListener('error',function(e){var i=e.target;if(i.matches&&i.matches('img.hs[data-t]'))i.outerHTML=teamMark(i.dataset.t);},true);
function teamMark(t){return /^\d+$/.test(t)?'<img class="lg" alt="" width="48" height="48" loading="lazy" src="https://a.espncdn.com/i/teamlogos/ncaa/500/'+t+'.png" onerror="this.remove()">':'';}
/* who is ranked, and where: savant-cbb.js, the same rule the connector uses */
var ranked=M.rated,ratingRank=M.ratingRank;
function vRatings(){
  var sn=S.season;
  return Promise.all([withRoles(sn,load('s/'+sn+'.json')),load('rating-proof.json').catch(function(){return null;})]).then(function(a){
    var d=a[0],why=a[1];
    var kinds=[['prtg','Overall'],['prtg_o','Offense'],['prtg_d','Defense']],key=S.rkey||'prtg',V=d.values,c=V[key]&&V[key].r,over=seasonOver(sn),st=statOf('prtg');
    placesOf(sn,d);
    var h='<div class="ap">'+pageTop('leaders','ratings',{why:WHYK.ratings,more:HOWB+(why?'<a class="cap" href="#ratings/why">Why it matters</a>':'')})+howSheet(sn),unit='Points per 100 possessions over an average D1 player';
    if(!c)return {html:h+listPanel(listHead(unit,'',sn)+empty('Player ratings come with this season’s next update.'),[])+'</div>',cur:'leaders'};
    var P=d.players,all=[],menus=pick('rkey','Rating',kinds,key)+whoMenus(d);P.forEach(function(p,i){if(ranked(d,i,key))all.push(i);});
    all.sort(function(a,b){return c[b]-c[a]||(key==='prtg'?0:V.prtg.r[b]-V.prtg.r[a])||(String(P[a][C.id])<String(P[b][C.id])?-1:1);});
    var rk={},last=0;all.forEach(function(i,k){if(!k||c[all[k-1]]!==c[i])last=k+1;rk[i]=last;});
    var ids=all.filter(function(i){return inWho(P[i]);}),n=Math.min(S.rmore||50,ids.length),best=c[all[0]];
    if(!ids.length)return {html:h+listPanel(listHead(unit,'',sn,menus)+empty(all.length?'Nobody here has played enough. Try another position, class or conference.':'Nobody has played enough yet.'),[])+'</div>',cur:'leaders'};
    var young=all.filter(function(i){return M.unsettled(d,st,i)!=null;}).length;
    if(S.rconf==='mid'&&key==='prtg')h+='<section class="card full"><div class="hd"><h2>Who can play up a level? Don’t go by points.</h2></div><div class="ny"><div><small>Top fifth by this rating</small><strong>36%</strong></div><div><small>Top fifth by points</small><strong>19%</strong></div><div><small>Everyone who moved up</small><strong>13%</strong></div></div><p class="ctxnote keep">How many became stars (+5 or better) after moving up to a big league. 849 men since 2016-17, picked the December before.</p></section>';
    h+=listPanel(listHead(unit,whoLine(ids.length,all.length,d,over),sn,menus),ids.slice(0,n).map(function(i){
      var p=P[i],s=V.min_share&&V.min_share.r[i];
      return listRow({i:i,id:p[C.id],rk:n0(rk[i]),pic:photo(p),name:p[C.name],meta:whoMeta(p)+roleTag(p[C.id]),w:100*c[i]/best,un:M.unsettled(d,st,i),v:sg(c[i]),
        od:(key==='prtg'?['Offense '+sg(V.prtg_o.r[i]),'Defense '+sg(V.prtg_d.r[i])]:['Overall '+sg(V.prtg.r[i])]).concat(M.ok(s)?[Math.round(s)+'% <abbr title="Share of his team’s minutes">min</abbr>']:[])},sn);
    }));
    h+=moreButton(n,ids.length);
    if(S.rconf==='mid')h+=how('Does it work?',['Men who moved from these leagues up to a big one, ordered each December before they left. The order by this rating matched how good they were a year later at .49 (1 is perfect). Points a game matched at .21.','Even the best are no sure thing. Of the top fifth, 56% played at least 60% of their new team’s minutes. And these are the men a big school wanted: the rest would do worse. The model’s view, not a verdict.']);
    h+='<details class="posn"><summary>How the rating is worked out</summary><p>It is per possession, on one scale for every position, so a man who plays 55% of the minutes can rank above a star who plays 90%. That is why the list keeps to men who play at least half their team’s minutes, and shows each man’s share.</p>'+(young?'<p>Striped bars are unsettled: '+(young===all.length?'nobody has':n0(young)+(young===1?' player has not':' players have not'))+' played '+st.k+' games yet.</p>':'')+'<p>It starts from opponent-adjusted scoring, passing, rebounding, steals and blocks. It then adds how strong his team is, his role, his recruiting stars and his position, each weighed by how well it explained the next season’s games. From 2024-25 it also adds what his lineups did beyond that.</p><p>It uses this season only, so early on it moves a lot. After two games a typical rating is 3 points from where the man finishes. After 10 it is within 2 points for three men in four, and we call it settled.</p><p>Players a point or so apart are even. Defense is the softer half: a box score sees steals, blocks and rebounds, not a man who stays in front of his man.'+(sn<'2024-25'?' '+esc(sn)+' is box score only, because lineups start in 2024-25.':'')+' All of it is the model’s view, not a verdict.</p></details>'+posNote()+'</div>';
    return {html:h,cur:'leaders'};
  });
}
/* on the card: the parts his rating adds up from, and what goes into each (pipeline/college/player_rating.py, PARTS). Tap one to read it */
var MADE=[['scoring','Scoring','How well he scores and how much of the offense he takes on: his shooting efficiency, his share of the team’s plays, and how often he shoots threes and gets to the line. Opponent adjusted.'],
  ['playmaking','Passing, turnovers','The teammates’ baskets he sets up, less the ball he gives away. Opponent adjusted.'],
  ['rebounding','Rebounding','The share of rebounds he gets at each end while he’s on the floor. Opponent adjusted.'],
  ['stocks','Steals and blocks','Steals and blocks, the part of defense a box score sees. Opponent adjusted.'],
  ['team','His team’s strength','How good his team is, opponent adjusted, beyond what its box scores explain. It helps explain the next season’s games, so it counts.'],
  ['minutes','Role and minutes','How much his coach plays him. Coaches see things a box score misses, so a bigger share of the minutes says something good.'],
  ['recruiting','Recruiting stars','His stars out of high school. They matter most for a man who has hardly played, and fade as he plays more. Savant value leaves them out.'],
  ['position','Position','What the same box score has meant at his position. Big men add more than their box scores say, on average.'],
  ['lineups','Lineups','How his team did with him on the floor beyond what everyone’s ratings expected. From 2024-25.']];
function madeCard(d,i,sn){
  var c=d.values.prtg&&d.values.prtg.r,Q=d.rparts;if(!c||!M.ok(c[i])||!Q)return '';
  var rk=ratingRank(d,i,'prtg'),gp=M.unsettled(d,statOf('prtg'),i),rows=MADE.map(function(m){return [m[1],Q[m[0]][i],m[0]];}).filter(function(x){return Math.abs(x[1])>=0.05||(x[2]==='lineups'&&d.rating.lineups);});
  var top=Math.max.apply(null,rows.map(function(x){return Math.abs(x[1]);}).concat([4]));
  return '<section class="card" id="made"><div class="hd"><h2>What his rating is made of</h2><span class="meta">Points per 100 possessions, against an average D1 player</span></div><div class="made">'+rows.map(function(x){var w=50*Math.abs(x[1])/top;return exRow('m:'+x[2],'mrow','<span><span class="xn">'+esc(x[0])+'</span></span><span class="ax" aria-hidden="true"><i class="'+(x[1]<0?'dn':'')+'" style="width:'+w.toFixed(1)+'%;'+(x[1]<0?'right':'left')+':50%"></i></span><span class="mv">'+sg(x[1])+'</span>');}).join('')+
    '<div class="tot"><span>Player rating</span><span></span><span class="mv">'+sg(c[i])+'</span></div></div><p class="ctxnote keep">'+(rk?'No. '+n0(rk.rank)+' of '+n0(rk.of)+' players on at least half their team’s minutes in '+esc(sn)+'. <a href="#ratings">See the national ranking</a>. ':'No national rank: that takes half his team’s minutes. ')+(gp!=null?'Unsettled: '+gp+(gp===1?' game':' games')+' so far, and it takes about '+statOf('prtg').k+'.':'')+'</p><p class="ctxnote">'+(d.rating.lineups?'':'Lineups start in 2024-25, so this season is box score only. ')+'Parts are rounded, so they can miss the total by 0.1.</p></section>';
}
