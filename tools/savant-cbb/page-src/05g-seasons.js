/* ---------- Savant value, and the All-Savant teams ---------- */
/* The best seasons at any position: Savant value, the player rating without recruiting stars times possessions, every game in full
   (savant-cbb.js, seasonValue). The ratings say how good a man is per possession; this one also asks how much of it his team got. It
   opened as a Top 20 (Dec 27, 2026), took over from the All-Savant Teams the next day, and has carried the name Savant value since
   Dec 29. Its title is a menu: the same points counted from an average D1 player, or from the average man at his own position. */
var VBY=[['','Against all of D1','Points over an average D1 player. '],['position','Against his position','Points over an average player at his position. ']];
function vSeasons(by){
  var sn=S.season;by=by==='position'?by:'';
  return withRoles(sn,load('s/'+sn+'.json')).then(function(d){
    var T=M.topSeasons(d,Infinity),Q=by&&M.positionSeasons(d),L=by?Q:T,over=seasonOver(sn),P=d.players,st=statOf('prtg'),title=[VBY,['vby','Counted from',by]],unit=VBY[by?1:0][2];
    placesOf(sn,d);
    var h='<div class="ap">'+pageTop('leaders','savant-value',{why:WHYK['savant-value'],more:HOWB})+howSheet(sn);
    if(!L||!L.rows.length)return {html:h+listPanel(listHead(title[0],unit,sn,'',title[1])+empty(T?'No qualified players yet.':'Savant value comes with this season’s next update.'),[])+'</div>',cur:'leaders'};
    var menus=whoMenus(d),rows=L.rows.filter(function(r){return inWho(P[r.i]);}),n=Math.min(S.rmore||50,rows.length),t1=L.rows[0],one=by&&Q.posOf[S.rpos];
    var young=rows.slice(0,n).filter(function(r){return M.unsettled(d,st,r.i)!=null;}).length;
    h+='<div class="rctl">'+freshSwitch(d)+'</div>'+listPanel(listHead(title[0],unit+(one?n0(rows.length)+(S.rconf==='all'?' D1 ':' '+esc(confName(S.rconf,sn))+' ')+whoWord(rows.length)+', ranked among all '+n0(one)+' '+S.rpos.toLowerCase()+'s'+roleSay(d,'.'):whoLine(rows.length,L.of,d,over)),sn,menus,title[1])+(rows.length?'':empty('Nobody here yet. Try another position, class or conference.')),rows.slice(0,n).map(function(r){
      var p=P[r.i];
      return listRow({i:r.i,id:p[C.id],rk:n0(one?r.posRank:r.rank),pic:photo(p),name:p[C.name],meta:whoMeta(p)+roleTag(p[C.id]),w:100*r.total/t1.total,un:M.unsettled(d,st,r.i),v:num(r.total),
        od:['Rating '+sg(r.rating),by&&!one?ord(r.posRank)+' of '+n0(Q.posOf[r.pos])+' '+r.pos.toLowerCase()+'s':r.gp+(r.gp===1?' game, ':' games, ')+n0(r.poss)+' poss.']},sn);
    }))+moreButton(n,rows.length);
    h+='<details class="posn"><summary>How Savant value is worked out</summary><p>Each man’s <a href="#ratings">player rating</a> is points per 100 possessions against an average D1 player, on one scale for every position. Take out the part that comes from recruiting stars'+(by?', take off what the average man at his position rates (below)':'')+', then multiply by his possessions. For '+esc(P[t1.i][C.name])+': '+(by?sg(t1.rate)+' less '+esc(t1.pos.toLowerCase())+'s’ '+sg(t1.zero,2)+', ':sg(t1.rate)+' ')+'times '+n0(t1.full)+' possessions, divided by 100, is '+num(t1.total)+'.</p>'+(by?zeroLine(Q.zero,sn):'')+'<p>Blowouts: stars sit once a game is decided, so a game decided by 15 or more counts at the share of a game he plays in closer ones. '+esc(P[t1.i][C.name])+' played '+n0(t1.poss)+' possessions, which count as '+n0(t1.full)+'.</p>'+(young?'<p>Striped bars are unsettled: '+(young===n?'nobody here has':n0(young)+(young===1?' player here has not':' players here have not'))+' played '+st.k+' games yet.</p>':'')+'<p>It ranks men who play at least 30% of their team’s minutes. Playing time still counts, so a star who missed games or plays fewer minutes in close ones ranks lower here than on the <a href="#ratings">ratings page</a>. It counts this season only. It also reads how strong his team is: without that, big numbers on weak teams would crowd out better players. Players a few points apart are even.'+(sn<'2024-25'?' '+esc(sn)+' is box score only.'+(d.full&&Object.keys(d.full.back).length?' '+n0(Object.keys(d.full.back).length)+' men get back games their season stats leave out because the other team’s box score has an error.':''):'')+' All of it is the model’s view, not a verdict.</p></details>'+posNote()+'</div>';
    return {html:h,cur:'leaders'};
  });
}
/* what an average man at each position rates, which is where the position version counts from */
function zeroLine(z,sn){return '<p>The average man at each position in '+esc(sn)+', per 100 possessions and against all of D1: '+['Guard','Wing','Forward','Center'].filter(function(k){return z[k]!=null;}).map(function(k){return k.toLowerCase()+'s '+sg(z[k],2);}).join(', ')+'.</p>';}

/* The All-Savant teams: Savant value at his own position, no votes (savant-cbb.js, allAmericans). Three teams of five for the country, or
   for one conference, one class, or one class in one conference, and a Player of the Year over them. The AP's own All-Americans are the
   outside check, never an input (lists.mjs). */
var AAS={};   // season -> the teams, worked out once for a season on screen
function aaOf(d){var k=d.season;return AAS[k]&&AAS[k].doc===d?AAS[k].t:(AAS[k]={doc:d,t:M.allAmericans(d)}).t;}
/* the national team a man is on: 1, 2, 3 or 0 */
function aaTeam(d,i){var t=aaOf(d),k=t?t.national.findIndex(function(five){return five.some(function(r){return r.i===i;});}):-1;return k+1;}
/* poy: the Player of the Year, who gets a badge on his card where nothing else on the page names him */
function aaCard(d,r,sn,poy){
  var p=d.players[r.i],nm=String(p[C.name]||''),k=nm.indexOf(' '),last=k>0?nm.slice(k+1):nm,gp=M.unsettled(d,statOf('prtg'),r.i),pos=r.pos.toLowerCase();
  return '<a class="ast-card" href="#player-'+esc(p[C.id])+'/'+esc(sn)+'"><span class="ast-por'+(p[C.head]?'':' noimg')+'"><span class="ast-pos">'+esc(r.pos)+'</span>'+(p[C.head]?'<img src="https://a.espncdn.com/i/headshots/mens-college-basketball/players/full/'+esc(p[C.id])+'.png" alt="" loading="lazy" decoding="async" onerror="this.parentNode.classList.add(\'noimg\');this.remove()">':'')+'<span class="ast-init">'+teamMark(p[C.team])+'</span></span><span class="ast-body"><span class="ast-first">'+esc(k>0?nm.slice(0,k):' ')+'</span><b class="ast-last'+(last.length>13?' xlong':'')+'">'+esc(last)+'</b><span class="ast-meta">'+esc(tname(p[C.team]))+(p[C.cls]?' · '+esc(clsOf(p)):'')+(poy?'':roleTag(p[C.id]))+(r.filled?'. Fills a '+esc(r.filled.toLowerCase())+' spot':'')+(gp!=null?'<span class="uns">Unsettled, '+gp+(gp===1?' game':' games')+'</span>':'')+(poy&&poy.shared.some(function(w){return w.i===r.i;})?'<span class="ast-poy">'+(poy.shared.length>1?'Co-':'')+'Player of the Year'+(seasonOver(sn)?'':' so far')+'</span>':'')+'</span><span class="ast-num">'+num(r.total)+'<small>'+(r.posRank===1?'Best ':ord(r.posRank)+' among ')+pos+(r.posRank===1?'':'s')+'</small></span></span></a>';
}
function aaPanel(title,five,d,sn,menus,sub){
  return '<section class="lst five"><div class="lens" aria-hidden="true"><i></i></div><div class="lh"><div><h2>'+title+'</h2>'+(sub?'<p>'+sub+'</p>':'')+'</div>'+(menus?'<div class="lhm">'+menus+'</div>':'')+'</div>'+(five.length?'<div class="ast-row">'+five.map(function(r){return aaCard(d,r,sn);}).join('')+'</div>':empty('No qualified players yet.'))+'</section>';
}
/* Over the teams: the most Savant value at any position, or, when others are within 3% of it, the better man per possession, and
   then the card says so (playerOfYear). It is shared only with a man less than a point from the winner. A row, not a poster: no one player is the page (Adam, Dec 27, 2026) */
function poyCard(d,w,sn,who,far,of){
  var L=w.shared,C2=w.close,most=C2?C2[0].total:w.total,nm=function(x){return esc(d.players[x.i][C.name]);},had=function(L){return wordList(L.map(function(x,k){return nm(x)+(k?' ':' had ')+num(x.total);}));};
  var tie=L.length<2?'':', so they share it.',near=L.length>2?'within a point of '+nm(w):'less than a point apart',say=!C2?'':C2.length===L.length&&tie?'A tie: '+had(L)+', '+near+tie:'A close one: '+had(C2)+', within 3%. So it goes to the better player per 100 possessions: '+C2.slice().sort(function(a,b){return b.rate-a.rate;}).map(function(x){return nm(x)+' '+sg(x.rate,2);}).join(', ')+'.'+(tie?' '+wordList(L.map(nm))+' are '+near+tie:'');
  return '<section class="lst poy"><div class="lens" aria-hidden="true"><i></i></div>'+L.map(function(r){
    var p=d.players[r.i],gp=M.unsettled(d,statOf('prtg'),r.i);
    return '<a href="#player-'+esc(p[C.id])+'/'+esc(sn)+'">'+photo(p)+'<span><small>'+who+(tie?'Co-':'')+'Player of the Year'+far+'</small><b>'+esc(p[C.name])+'</b><small>'+whoMeta(p)+roleTag(p[C.id])+(gp!=null?'. Unsettled, '+gp+(gp===1?' game':' games'):'')+'</small></span><span class="poyv"><b>'+num(r.total)+'</b><small>'+(r.total===most?'The most':most-r.total<.95?'Less than a point from the most':'Within 3% of the most')+' Savant value '+of+', at any position</small></span></a>';
  }).join('')+(say?'<p>'+say+'</p>':'')+'</section>';
}
var AAN=['1st team','2nd team','3rd team'];
function vAllSavant(){
  var sn=S.season;
  return withRoles(sn,load('s/'+sn+'.json')).then(function(d){
    var t=aaOf(d),over=seasonOver(sn),far=over?'':', so far',season=seasonPick('hseason',allSeasons(),sn),unit='Points over an average D1 player at his position'+(over?'':', through '+esc(dateShort(d.through)));
    placesOf(sn,d);
    var h='<div class="ap">'+pageTop('leaders','all-savant',{why:WHYK['all-savant'],more:HOWB+'<a class="cap" href="#savant-value/position">The full list by position</a>'})+howSheet(sn);
    if(!t)return {html:h+listPanel(listHead(unit,'',sn)+empty('The teams come with this season’s next update.'),[])+'</div>',cur:'leaders'};
    /* whose teams: a conference, a class, starters or the bench, or any of them together */
    var menus=whoMenus(d,true),cf=S.rconf==='all'||S.rconf==='mid'?null:S.rconf,cl=rcSet(),ro=roleOn(),among=(cl||ro)&&function(p){return (!cl||cl.indexOf(clsKey(p))>=0)&&inRole(p[C.id]);},cut=cf||cl||ro,teams=cut?t.cut(cf,among):t.national,poy=M.playerOfYear(d,cf,among);
    var who=(cf?esc(confName(cf,sn))+' ':'')+(cl?wordList(cl.map(function(c){return CLN[c][2].charAt(0).toUpperCase()+CLN[c][2].slice(1);}))+' ':''),whose=who+(ro==='bench'?'Bench ':ro?'Starters’ ':''),name='All-Savant '+who+(ro==='bench'?'Bench ':ro?'Starters ':''),of=cut?'by a '+(cf?esc(confName(cf,sn))+' ':'')+(cl?wordList(cl.map(function(c){return CLN[c][0];}),true)+(ro==='bench'?' off the bench':ro?' who starts':''):ro==='bench'?'bench player':ro?'starter':'player'):'in the country';
    h+='<div class="flt aaf">'+menus+season+'</div>';
    if(poy)h+=poyCard(d,poy,sn,cut?whose:'All-Savant ',far,of);
    h+=teams.map(function(five,k){return aaPanel(name+AAN[k]+far,five,d,sn,'',k?'':unit+(five.length<5?'. Only '+five.length+' play enough to be ranked':'')+roleSay(d,'.'));}).join('');
    if(!teams.length)h+=aaPanel(name+'1st team'+far,[],d,sn,'',roleSay(d,'.').slice(2));
    h+='<details class="posn"><summary>How the teams are picked</summary><p>By one number and no votes: <a href="#savant-value">Savant value</a>, counted from the average D1 man at the same position instead of the average D1 player. So a center is compared with centers, and a wing with wings.</p>'+zeroLine(t.zero,sn)+'<p>Each team is two guards, two wings or forwards, and a center, by this site’s positions. A man makes one team. Pick a conference, a class, starters or the bench, or any of them together, and the teams are picked again from those men alone, still counted against all of D1. If nobody there is ranked at a position, the spot goes to the next best man, and the card says so. A second or third team shows only where there are enough men to fill it.</p><p>The Player of the Year is the man with the most Savant value at any position, so he’s counted from the average D1 player, not from his position. If anyone is within 3% of the top total, that is too close to call, so it goes to whoever of them was better per possession: his player rating without the part from recruiting stars. It is shared only with a man less than a point from the winner. The rule is the same every season, and for a conference or a class.</p><p>The check: in our 15 finished seasons since 2009-10, more than half of the players the AP’s voters named All-Americans are on our three teams that year. Their votes are never used to pick ours.</p><p>Missed games count: a player adds nothing on a night he doesn’t play. '+(over?'':'These are the standings so far, and they move every night. ')+'The model’s view, not a verdict.</p></details>'+posNote()+'</div>';
    return {html:h,cur:'leaders'};
  });
}
