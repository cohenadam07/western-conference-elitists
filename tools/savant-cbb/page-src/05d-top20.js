
/* ---------- the top 20 ---------- */
/* All of D1 on one list by overall value (college_value.overall). It shares the All-Savant tab in the menu: the two
   pages answer the same question two ways, by position and in one line. */
function bestTabs(cur){
  return '<nav class="btabs" aria-label="Best players">'+[['all-savant','All-Savant Teams'],['top-20','Top 20']].map(function(x){return '<a href="#'+x[0]+'"'+(x[0]===cur?' aria-current="page"':'')+'>'+x[1]+'</a>';}).join('')+'</nav>';
}
function vTop20(){
  var sn=S.season;
  return load('s/'+sn+'.json').then(function(d){
    var T=M.topOverall(d,20),early=earlyNote(sn),over=seasonOver(sn);
    var h='<section class="trow"><div><h1>Top 20 players'+(over?'':', so far')+'</h1><p class="sub">The best of '+esc(sn)+' at any position, by overall value: points added over a replacement-level D1 player. The model’s view, not a verdict.</p></div></section>'+bestTabs('top-20');
    h+='<div class="ctrls t20c">'+seasonSel('hseason',IDX.seasons.map(function(x){return x.season;}).reverse(),sn)+'</div>';
    if(!T||!T.ids.length)return {html:h+empty(T?'No qualified players yet.':'Overall value comes with this season’s next update.'),cur:'allsavant'};
    if(!over)h+='<p class="pool-n">Through '+esc(dateShort(d.through))+'. '+(early?'Striped bars: the season has barely started, so expect big moves.':'Every game still to come can move it.')+'</p>';
    var c=d.values.ovalue.r,best=c[T.ids[0]],rank=0;
    h+='<ol class="t20">'+T.ids.map(function(i,k){
      var p=d.players[i],v=c[i];if(!k||c[T.ids[k-1]]!==v)rank=k+1;
      return '<li><a href="#player-'+esc(p[C.id])+'/'+esc(sn)+'"><span class="tn">'+rank+'</span>'+head(p)+'<span class="tb"><span class="tp"><b>'+esc(p[C.name])+'</b><small>'+esc(tname(p[C.team]))+' · '+esc(p[C.pos])+(p[C.cls]?' · '+esc(p[C.cls]):'')+'</small></span><span class="tt" aria-hidden="true"><i class="'+(early?'h':'')+'" style="width:'+Math.max(1,100*v/best).toFixed(1)+'%"></i></span></span><span class="tv">'+num(v)+'</span></a></li>';
    }).join('')+'</ol>';
    var O=d.overall||{},w=O.worth||{};
    h+='<p class="pool-n">Pool: all '+n0(T.of)+' qualified D1 players (30% of team minutes). <a href="#leaders" data-lstat="ovalue">See the full list in Leaders</a></p>';
    h+='<details class="posn"><summary>How a guard and a center get on one list</summary><p>Savant value compares a player with others at the same position, so it can’t say whether the best guard helped more than the best center. Overall value adds what each position is worth on the floor, measured from '+n0(O.stretches)+' lineup stretches of 2024-25 and 2025-26, each read against the rest of its own game. Per 100 possessions, next to a guard with the same rate, '+['Wing','Forward','Center'].map(function(k){return 'a '+k.toLowerCase()+' '+sg(w[k],2);}).join(', ')+' points. Then everyone is held to one replacement level, the 25th percentile of all qualified players.</p><p>Those position numbers are estimates, give or take about half a point. Redrawing them inside that range changes about one name in 20, so treat players a few points apart as even.'+(sn>='2024-25'?'':' '+esc(sn)+' is box score only: lineups start in 2024-25.')+'</p></details>';
    return {html:h,cur:'allsavant'};
  });
}
