
/* ---------- the top 20 ---------- */
/* The best seasons at any position: the player rating times possessions played (savant-cbb.js, topSeasons). The rating
   page says how good a man is per possession; this one also asks how much of it his team got. */
function vTop20(){
  var sn=S.season;
  return load('s/'+sn+'.json').then(function(d){
    var T=M.topSeasons(d,20),over=seasonOver(sn),P=d.players,st=statOf('prtg');
    var h='<section class="trow"><div><h1>Top 20 players'+(over?'':', so far')+'</h1><p class="sub">The best seasons of '+esc(sn)+' at any position: how good he was, times how much he played. The model’s view, not a verdict.</p></div></section>'+bestTabs('top-20');
    h+='<div class="ctrls t20c">'+seasonSel('hseason',IDX.seasons.map(function(x){return x.season;}).reverse(),sn)+'</div>';
    if(!T||!T.rows.length)return {html:h+empty(T?'No qualified players yet.':'The Top 20 comes with this season’s next update.'),cur:'allsavant'};
    var young=T.rows.filter(function(r){return M.unsettled(d,st,r.i)!=null;}).length;
    h+='<p class="pool-n">'+(over?'':'Through '+esc(dateShort(d.through))+'. ')+'Points added over an average D1 player in the same playing time. Pool: all '+n0(T.of)+' qualified D1 players (30% of team minutes).'+(young?' Striped bars are unsettled: '+(young===T.rows.length?'nobody here has':n0(young)+(young===1?' player here has not':' players here have not'))+' played '+st.k+' games yet.':'')+'</p>';
    h+='<ol class="prk t20">'+T.rows.map(function(r){
      var p=P[r.i],gp=M.unsettled(d,st,r.i);
      return '<li><a href="#player-'+esc(p[C.id])+'/'+esc(sn)+'"><span class="rn">'+r.rank+'</span>'+photo(p)+'<span class="who2"><b>'+esc(p[C.name])+'</b><small>'+esc(tname(p[C.team]))+' · '+esc(p[C.pos]||'No position')+(p[C.cls]?' · '+esc(p[C.cls]):'')+'</small><span class="tk" aria-hidden="true"><i class="'+(gp!=null?'h':'')+'" style="width:'+Math.max(1,100*r.total/T.rows[0].total).toFixed(1)+'%"></i></span></span><span class="od"><span>Rating '+sg(r.rating)+'</span><span>'+n0(r.poss)+' possessions, '+p[C.gp]+(p[C.gp]===1?' game':' games')+'</span>'+(gp!=null?'<span class="uns">Unsettled, '+gp+(gp===1?' game':' games')+'</span>':'')+'</span><span class="rv">'+num(r.total)+'</span></a></li>';
    }).join('')+'</ol>';
    var a=T.rows[0];
    h+='<details class="posn"><summary>How the number is worked out</summary><p>Each man’s <a href="#ratings">player rating</a> is points per 100 possessions against an average D1 player, on one scale for every position. Multiply it by the possessions he played. For '+esc(P[a.i][C.name])+': '+sg(a.rating)+' times '+n0(a.poss)+' possessions, divided by 100, is '+num(a.total)+'.</p><p>Playing time counts, so a star who missed games or sits out big wins ranks lower here than on the <a href="#ratings">ratings page</a>. It counts this season only. The rating also reads his team’s strength and, until he has played a lot, his recruiting stars. All-Savant Teams use Savant value, which compares each man with his own position instead. Players a few points apart are even.'+(sn<'2024-25'?' '+esc(sn)+' is box score only, because lineups start in 2024-25.':'')+'</p></details>';
    return {html:h,cur:'allsavant'};
  });
}
