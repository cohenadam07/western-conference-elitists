/* ---------- best seasons ---------- */
/* The best seasons at any position: Savant value, the player rating without recruiting stars times possessions, every game in full
   (savant-cbb.js, seasonValue). The ratings say how good a man is per possession; this one also asks how much of it his team got. It
   opened as a Top 20 (Dec 27, 2026) and took over from the All-Savant Teams the next day, so it goes as far down as anyone wants and
   can be cut to a position, the freshmen or a conference, which is what those teams were for. */
function vSeasons(){
  var sn=S.season;
  return load('s/'+sn+'.json').then(function(d){
    var T=M.topSeasons(d,Infinity),over=seasonOver(sn),P=d.players,st=statOf('prtg'),unit='Points added over an average D1 player';
    placesOf(sn,d);
    var h='<div class="ap">'+pageTop('leaders','best-seasons',{why:WHYK['best-seasons'],more:HOWB})+howSheet(sn);
    if(!T||!T.rows.length)return {html:h+listPanel(listHead(unit,'',sn)+empty(T?'No qualified players yet.':'Best seasons come with this season’s next update.'),[])+'</div>',cur:'leaders'};
    var menus=whoMenus(d),rows=T.rows.filter(function(r){return inWho(P[r.i]);}),n=Math.min(S.rmore||50,rows.length),t1=T.rows[0];
    var young=rows.slice(0,n).filter(function(r){return M.unsettled(d,st,r.i)!=null;}).length;
    h+=listPanel(listHead(unit,whoLine(rows.length,T.of,d,over),sn,menus)+(rows.length?'':empty('Nobody here yet. Try another conference or position.')),rows.slice(0,n).map(function(r){
      var p=P[r.i];
      return listRow({i:r.i,id:p[C.id],rk:n0(r.rank),pic:photo(p),name:p[C.name],meta:whoMeta(p),w:100*r.total/t1.total,un:M.unsettled(d,st,r.i),v:num(r.total),
        od:['Rating '+sg(r.rating),p[C.gp]+(p[C.gp]===1?' game, ':' games, ')+n0(r.poss)+' poss.']},sn);
    }))+moreButton(n,rows.length);
    h+='<details class="posn"><summary>How the number is worked out</summary><p>It is called Savant value. Each man’s <a href="#ratings">player rating</a> is points per 100 possessions against an average D1 player, on one scale for every position. Take out the part that comes from recruiting stars, then multiply by his possessions. For '+esc(P[t1.i][C.name])+': '+sg(t1.rate)+' times '+n0(t1.full)+' possessions, divided by 100, is '+num(t1.total)+'.</p>'+(sn<'2024-25'?'':'<p>Blowouts: stars sit once a game is decided, so each game counts in full, at the share of it he plays while it is still undecided. '+esc(P[t1.i][C.name])+' played '+n0(t1.poss)+' possessions, which count as '+n0(t1.full)+'.</p>')+(young?'<p>Striped bars are unsettled: '+(young===n?'nobody here has':n0(young)+(young===1?' player here has not':' players here have not'))+' played '+st.k+' games yet.</p>':'')+'<p>It ranks men who play at least 30% of their team’s minutes. Playing time still counts, so a star who missed games or plays fewer minutes in close ones ranks lower here than on the <a href="#ratings">ratings page</a>. It counts this season only. It also reads how strong his team is: without that, big numbers on weak teams would crowd out better players. Players a few points apart are even.'+(sn<'2024-25'?' '+esc(sn)+' is box score only and counts the possessions each man played, blowouts included, because lineups start in 2024-25.':'')+' All of it is the model’s view, not a verdict.</p></details>'+posNote()+'</div>';
    return {html:h,cur:'leaders'};
  });
}

