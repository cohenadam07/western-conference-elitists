
/* ---------- the top 20 ---------- */
/* The best seasons at any position: the player rating times possessions, every game in full (savant-cbb.js, topSeasons). The rating
   page says how good a man is per possession; this one also asks how much of it his team got. */
function vTop20(){
  var sn=S.season;
  return Promise.all([load('s/'+sn+'.json'),astOf(sn)]).then(function(a){
    var d=a[0],T=M.topSeasons(d,20),over=seasonOver(sn),P=d.players,st=statOf('prtg');
    var h='<section class="trow"><div><h1>Top 20 players'+(over?'':', so far')+'</h1><p class="sub">The best seasons at any position: points added over an average D1 player in the same playing time.</p></div></section>'+threeWays('top-20',d,a[1]);
    h+='<div class="ctrls t20c">'+seasonSel('hseason',IDX.seasons.map(function(x){return x.season;}).reverse(),sn)+'</div>';
    if(!T||!T.rows.length)return {html:h+empty(T?'No qualified players yet.':'The Top 20 comes with this season’s next update.'),cur:'players'};
    var young=T.rows.filter(function(r){return M.unsettled(d,st,r.i)!=null;}).length;
    h+='<p class="pool-n">'+(over?'':'Through '+esc(dateShort(d.through))+'. ')+'Sitting out garbage time doesn’t count against anyone. Pool: all '+n0(T.of)+' qualified D1 players (30% of team minutes).'+(young?' Striped bars are unsettled: '+(young===T.rows.length?'nobody here has':n0(young)+(young===1?' player here has not':' players here have not'))+' played '+st.k+' games yet.':'')+' The model’s view, not a verdict.</p>';
    h+='<ol class="prk t20">'+T.rows.map(function(r){
      var p=P[r.i],gp=M.unsettled(d,st,r.i);
      return '<li><a href="#player-'+esc(p[C.id])+'/'+esc(sn)+'"><span class="rn">'+r.rank+'</span>'+photo(p)+'<span class="who2"><b>'+esc(p[C.name])+'</b><small>'+esc(tname(p[C.team]))+' · '+esc(p[C.pos]||'No position')+(p[C.cls]?' · '+esc(p[C.cls]):'')+'</small><span class="tk" aria-hidden="true"><i class="'+(gp!=null?'h':'')+'" style="width:'+Math.max(1,100*r.total/T.rows[0].total).toFixed(1)+'%"></i></span></span><span class="od"><span>Rating '+sg(r.rating)+'</span><span>'+p[C.gp]+(p[C.gp]===1?' game, ':' games, ')+n0(r.poss)+' poss.'+'</span>'+(gp!=null?'<span class="uns">Unsettled, '+gp+(gp===1?' game':' games')+'</span>':'')+'</span><span class="rv">'+num(r.total)+'</span></a></li>';
    }).join('')+'</ol>';
    var t1=T.rows[0];
    h+='<details class="posn"><summary>How the number is worked out</summary><p>Each man’s <a href="#ratings">player rating</a> is points per 100 possessions against an average D1 player, on one scale for every position. Multiply it by his possessions. For '+esc(P[t1.i][C.name])+': '+sg(t1.rating)+' times '+n0(t1.full)+' possessions, divided by 100, is '+num(t1.total)+'.</p>'+(sn<'2024-25'?'':'<p>Blowouts: stars sit once a game is decided, so each game counts in full, at the share of it he plays while it is still undecided. '+esc(P[t1.i][C.name])+' played '+n0(t1.poss)+' possessions, which count as '+n0(t1.full)+'.</p>')+'<p>Playing time still counts, so a star who missed games or plays fewer minutes in close ones ranks lower here than on the <a href="#ratings">ratings page</a>. It counts this season only. The rating also reads his team’s strength and, until he has played a lot, his recruiting stars. Players a few points apart are even.'+(sn<'2024-25'?' '+esc(sn)+' is box score only and counts the possessions each man played, blowouts included, because lineups start in 2024-25.':'')+'</p></details>';
    return {html:h,cur:'players'};
  });
}
