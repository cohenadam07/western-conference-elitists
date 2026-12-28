
/* ---------- the top 20 ---------- */
/* The best seasons at any position: the player rating times possessions, every game in full (savant-cbb.js, topSeasons). The rating
   page says how good a man is per possession; this one also asks how much of it his team got. */
function vTop20(){
  var sn=S.season;
  return Promise.all([load('s/'+sn+'.json'),astOf(sn)]).then(function(a){
    var d=a[0],T=M.topSeasons(d,20),over=seasonOver(sn),P=d.players,st=statOf('prtg');
    placesOf(sn,d,a[1]);
    var h='<div class="ap">'+listTop('top-20'),unit='Points added over an average D1 player in the same playing time';
    if(!T||!T.rows.length)return {html:h+listPanel(listHead(unit,'',sn)+empty(T?'No qualified players yet.':'The Top 20 comes with this season’s next update.'),[])+'</div>',cur:'players'};
    var young=T.rows.filter(function(r){return M.unsettled(d,st,r.i)!=null;}).length;
    h+=listPanel(listHead(unit,'Out of '+n0(T.of)+' qualified D1 players (30% of team minutes)'+(over?'':', through '+esc(dateShort(d.through))),sn),T.rows.map(function(r){
      var p=P[r.i];
      return listRow({i:r.i,id:p[C.id],rk:r.rank,pic:photo(p),name:p[C.name],meta:esc(tname(p[C.team]))+' · '+esc(p[C.pos]||'No position')+(p[C.cls]?' · '+esc(p[C.cls]):''),w:100*r.total/T.rows[0].total,un:M.unsettled(d,st,r.i),v:num(r.total),
        od:['Rating '+sg(r.rating),p[C.gp]+(p[C.gp]===1?' game, ':' games, ')+n0(r.poss)+' poss.']},sn);
    }),'t20');
    var note='<p class="pool-n">'+(sn<'2024-25'?'':'Sitting out garbage time doesn’t count against anyone.')+(young?' Striped bars are unsettled: '+(young===T.rows.length?'nobody here has':n0(young)+(young===1?' player here has not':' players here have not'))+' played '+st.k+' games yet.':'')+' The model’s view, not a verdict.</p>';
    var t1=T.rows[0];
    h+=note+'<details class="posn"><summary>How the number is worked out</summary><p>Each man’s <a href="#ratings">player rating</a> is points per 100 possessions against an average D1 player, on one scale for every position. Multiply it by his possessions. For '+esc(P[t1.i][C.name])+': '+sg(t1.rating)+' times '+n0(t1.full)+' possessions, divided by 100, is '+num(t1.total)+'.</p>'+(sn<'2024-25'?'':'<p>Blowouts: stars sit once a game is decided, so each game counts in full, at the share of it he plays while it is still undecided. '+esc(P[t1.i][C.name])+' played '+n0(t1.poss)+' possessions, which count as '+n0(t1.full)+'.</p>')+'<p>Playing time still counts, so a star who missed games or plays fewer minutes in close ones ranks lower here than on the <a href="#ratings">ratings page</a>. It counts this season only. The rating also reads his team’s strength and, until he has played a lot, his recruiting stars. Players a few points apart are even.'+(sn<'2024-25'?' '+esc(sn)+' is box score only and counts the possessions each man played, blowouts included, because lineups start in 2024-25.':'')+'</p></details></div>';
    return {html:h,cur:'players'};
  });
}
