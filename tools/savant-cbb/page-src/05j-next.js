/* ---------- March odds, best games, NBA chances, and what comes next ---------- */
/* Files: /cbb/next/ (research/cbb-next/pack.py). Each number, its test and its limits are in research/cbb-next/<study>/RESULTS.md.
   This season only, except the best games (2009-10 on) and what a team is made of (every season). */
var NX=function(f){return load('next/'+f+'.json');};
function pctTxt(v){return v==null?'—':v>=99.5?'>99%':v<0.5?'<1%':Math.round(v)+'%';}
/* a chance is never shown surer than its test: above 90 the NBA model's own groups are too small to tell 92 from 97 */
function proTxt(v){return v==null||v<0.5?'<1%':v>=90?'90%+':Math.round(v)+'%';}
/* a number on the site's own scale. p: 0 to 100, red is good, blue is not (Adam, Dec 30, 2026: "red for good and blue for bad (compared to the rest)") */
function chip(p,t){var c=col(clamp(p,1,99));return '<span class="hc" style="background:'+c+';color:'+inkOn(c)+'">'+t+'</span>';}
/* where a value stands among the rest, 0 to 100. The same text gets the same color, so two teams at <1% never differ */
function among(L,txt){var V={},n=L.length;L.forEach(function(v){var t=txt(v);if(!V[t])V[t]={v:v,n:0};V[t].n++;});var T=Object.keys(V).sort(function(a,b){return V[a].v-V[b].v;}),at={},k=0;T.forEach(function(t){at[t]=100*(k+V[t].n/2)/n;k+=V[t].n;});return function(v){return at[txt(v)];};}
/* a chance after a win or a loss, by how far it moves from where it is now */
function moved(now,v){return 50+2*(v-now);}
function nxOf(d){var o={};d.cols.forEach(function(c,i){o[c]=i;});return o;}
function onlyNow(sn,what){return sn===IDX.current?'':'<p class="pool-n keep">'+what+' is worked out for '+esc(IDX.current)+' only.</p>';}
function how(title,ps){return '<details class="posn"><summary>'+title+'</summary>'+ps.map(function(p){return '<p>'+p+'</p>';}).join('')+'</details>';}

/* March: every team's odds, from the rest of the season played out 100,000 times */
var MV=[['odds','Tournament odds',[['in','Makes it'],['s16','Sweet 16'],['f4','Final Four'],['title','Title']]],
  ['league','Conference race',[['league_finish','Record'],['league_first','Finish first'],['league_title','Win tourney']]],
  ['wins','Wins they need',[['n50','Coin flip'],['n90','Safe']]],
  ['resume','Whose record is best',[['wab','Wins above bubble']]]];
/* Each view has its own address: #predictions/march, /league, /wins, /resume, and one for every league's race, /big-ten */
function raceOf(c){return confName(c,IDX.current).toLowerCase().replace(/[^a-z0-9]+/g,'-');}
function vMarch(at){
  var to=!at?'odds':MV.some(function(x){return x[0]===at;})?at:'league';S.mrace=to==='league'&&at!=='league'?at:null;
  if(S.mview!==to){S.mview=to;S.mwho=to==='wins'?'bubble':'all';S.msort=null;}
  if(to==='league')return vRace();
  return Promise.all([NX('march'),NX('wins').catch(function(){return null;})]).then(function(a){
    var D=a[0],W=a[1]&&a[1].season===D.season?a[1].teams:null,K=nxOf(D),MVS=MV.filter(function(x){return x[0]!=='wins'||W;}),v=MVS.filter(function(x){return x[0]===S.mview;})[0]||MVS[0],cols=v[2],key=v[0]==='wins'?'in':cols.some(function(c){return c[0]===S.msort;})?S.msort:cols[v[0]==='odds'?3:0][0];
    var cf={};D.rows.forEach(function(r){var t=TEAMS[r[0]];if(t&&t.conf)cf[t.conf]=1;});if(!cf[S.tconf])S.tconf='all';
    var L=Object.keys(cf).sort(function(a,b){return confName(a).localeCompare(confName(b));}),bub=S.mwho==='bubble';
    var all=D.rows.slice().sort(function(a,b){return b[K[key]]-a[K[key]]||b[K.in]-a[K.in];}),place={};all.forEach(function(r,i){place[r[0]]=i&&all[i-1][K[key]]===r[K[key]]?place[all[i-1][0]]:i+1;});
    var rows=all.filter(function(r){return (S.tconf==='all'||String((TEAMS[r[0]]||{}).conf)===S.tconf)&&(!bub||r[K.in]>=25&&r[K.in]<=75);}),n=S.tmore?rows.length:Math.min(40,rows.length);
    var cell=function(c,r){if(v[0]==='wins')return '<td class="r wn">'+winsTo(W[r[0]],c[0])+'</td>';var x=r[K[c[0]]],t=c[0]==='wab'?chip(50+13*x,sg(x)):chip(spot[c[0]](x),pctTxt(x));return '<td class="r'+(c[0]===key?' by':'')+'">'+t+'</td>';};
    var spot={};cols.forEach(function(c){if(v[0]==='odds')spot[c[0]]=among(D.rows.map(function(r){return r[K[c[0]]];}),pctTxt);});
    var line={};D.rows.filter(function(r){return r[K.in]>=50&&r[K.seed];}).sort(function(a,b){return a[K.seed]-b[K.seed];}).forEach(function(r,i){line[r[0]]=1+Math.floor(i/4);});   // seeds handed out in order, four to a line
    var meta=function(r){return v[0]==='wins'?r[K.in]===0&&r[K.league_title]>0&&!W[r[0]].pct.some(function(x){return x>0;})?r[K.now_w]+'–'+r[K.now_l]+', can’t yet':winsMeta(W[r[0]],r[K.now_w],r[K.now_l]):v[0]==='resume'?r[K.now_w]+'–'+r[K.now_l]+' vs D1':r[K.now_w]+'–'+r[K.now_l]+(line[r[0]]?', '+line[r[0]]+' seed':r[K.in]===0&&r[K.league_title]>0?', can’t yet':'');};
    var h='<div class="ap">'+pageTop('predictions','predictions/march',{why:'<wce-why k="cbb.march"></wce-why>'});
    h+='<section class="lst"><div class="lens" aria-hidden="true"><i></i></div><div class="lh"><div>'+bigPick('mview','What to show',MVS.map(function(x){return '<option value="'+x[0]+'"'+(x===v?' selected':'')+'>'+x[1]+'</option>';}).join(''))+'<p>'+(v[0]==='resume'?'Wins more than a bubble team would have against the same schedule':v[0]==='wins'?'Wins over D1 teams before the league tournament that make it 50% and 90% likely they get in':n0(D.sims)+' ways the rest of the season could go')+'. Through '+esc(dateShort(D.through))+'.'+'</p></div></div><div class="flt">'
      +pick('mwho','Teams',[['all','Every team'],['bubble','On the bubble']],bub?'bubble':'all')+pick('tconf','Conference',[['all','All of D1']].concat(L.map(function(c){return [c,confName(c)];})),S.tconf)+'</div>'
      +(rows.length?'<table class="tt'+wideRank(rows.slice(0,n).map(function(r){return place[r[0]];}))+' c'+cols.length+'"><thead><tr><th class="r"><span class="vh">Rank</span></th><th>Team</th>'+cols.map(function(c){return v[0]==='wins'?'<th class="r">'+c[1]+'</th>':'<th class="r"'+(c[0]===key?' aria-sort="descending"':'')+'><button type="button" class="th" data-msort="'+c[0]+'">'+c[1]+'</button></th>';}).join('')+'</tr></thead><tbody>'
      +rows.slice(0,n).map(function(r){return '<tr><td class="r rn">'+place[r[0]]+'</td><td class="tm"><a href="#team-'+esc(r[0])+'/'+esc(D.season)+'">'+tinyLogo(r[0])+'<span><b>'+esc(tname(r[0]))+'</b><small>'+meta(r)+'</small></span></a></td>'+cols.map(function(c){return cell(c,r);}).join('')+'</tr>';}).join('')+'</tbody></table>':empty('No team here is between 25% and 75%. Try another conference.'))+'</section>';
    if(n<rows.length)h+='<button type="button" class="btn more gls" data-tmore="1">Show all '+rows.length+'</button>';
    h+=how('How good are these odds?',['We went back to December 29 of eight past seasons and asked the same question with only what was known that day. Teams we gave a 9% chance made the field 8% of the time, 39% was 47%, 60% was 62%, 91% was 92%. One group fell short: 78 teams we gave about 78%, and 68% of them got in. A formula built from rating, results so far and league missed by 6% more than we did, the AP poll by 28% more.','<b>Trust the odds of making it most.</b> For league tournaments and the Sweet 16 we do about as well as a formula that knows only the ratings. Eight champions is too few to prove the title odds. The team we liked most each year got 19% on average, and two of the eight won it.','<b>Seeds are a rough guide this early.</b> From late December they missed by about two lines on average, no better than putting teams in order of rating.'])
      +(v[0]==='wins'?how('How to read the wins',['<b>Coin flip</b> is the first win total that got them in at least half the time, <b>safe</b> the first that did 9 times in 10. “Any” means every likely total gets there. “None” means no likely total is enough, so they have to win their league tournament.','We checked it from December 29 of eight past seasons. Teams that finished exactly on the coin-flip number got in 56 of 89 times (63%), and exactly on the safe number 58 of 58. We had said 95%, so some year one will miss.']):'')
      +how('How it works',['Every game left is played with our <a href="#predictions">predictions</a>, then the league tournaments, then a selection that copies what the committee has done (it goes by wins above bubble, rating and wins over good teams), then the bracket. That is one season. We do it '+n0(D.sims)+' times and count. A team’s true strength is allowed to be off, and to drift, by as much as it has in past seasons.','<b>Wins above bubble:</b> +3.0 means three more wins than an ordinary bubble team would have against the same opponents in the same places. In 14 tournaments it got 459 of 507 at-large teams right; our own rating got 431 and plain wins 326. It says who gets in, not who wins once they’re there.','“Can’t yet” marks the four schools still moving up from Division II: Mercyhurst, New Haven, West Florida and West Georgia. They can win their league but can’t play in the NCAA tournament this season.','It doesn’t read injury news. A player who sat out his team’s last game is treated as missing for a week, as half missing for two weeks more, then as back. This is the first 76-team field, so the last few spots are the least sure. Some league tournament formats aren’t announced and use last season’s. Records count Division I opponents only.']);
    return {html:h+'</div>',cur:'predictions'};
  });
}

/* The race in one league: the table as it should end, and the games that decide it. Or every league's favorite, one row a league. */
function vRace(){
  return Promise.all([NX('march'),NX('big-games').catch(function(){return null;})]).then(function(a){
    var D=a[0],B=a[1]&&a[1].through===D.through?a[1]:null,K=nxOf(D),L={},cols=MV[1][2],key=cols.some(function(c){return c[0]===S.msort;})?S.msort:'league_finish',dir=key==='league_finish'?1:-1;
    D.rows.forEach(function(r){var t=TEAMS[r[0]];if(t&&t.conf&&r[K.league_games])(L[t.conf]=L[t.conf]||[]).push(r);});
    var ids=Object.keys(L),c=ids.filter(function(x){return raceOf(x)===S.mrace;})[0]||null,nm=c&&confName(c),one=c?(/^(CUSA|America East)$/.test(nm)?'':'the ')+nm:'';
    var byName=ids.slice().sort(function(x,y){return confName(x).localeCompare(confName(y));}),bids=function(x){return L[x].reduce(function(s,r){return s+r[K.in];},0)/100;};
    var h='<div class="ap">'+pageTop('predictions','predictions/march',{why:'<wce-why k="cbb.march"></wce-why>',t:c?'Who wins '+esc(one)+'?':'Who wins each league?',s:c?'How the table should end, and the games that decide it.':'Pick a league to see its race.'});
    var head='<div class="lh"><div>'+bigPick('mview','What to show',MV.map(function(x){return '<option value="'+x[0]+'"'+(x[0]==='league'?' selected':'')+'>'+x[1]+'</option>';}).join(''))+'<p>'+(c?n0(D.sims)+' ways the rest of the season could go':'Chance to finish first. On the right, how many teams we expect in the NCAA tournament')+'. Through '+esc(dateShort(D.through))+'.'+'</p></div></div><div class="flt">'+pick('mconf','Conference',[['all','Every league']].concat(byName.map(function(x){return [x,confName(x)];})),c||'all')+'</div>';
    if(!c)h+=listPanel(head,ids.sort(function(x,y){return bids(y)-bids(x);}).map(function(x,i){
      var t=L[x].slice().sort(function(p,q){return q[K.league_first]-p[K.league_first];}),f=t[0];
      return listRow({href:'#predictions/march/'+raceOf(x),rk:i+1,pic:'<span class="pfp" aria-hidden="true">'+tinyLogo(f[0])+'</span>',name:confName(x),meta:t.slice(0,3).filter(function(r){return r[K.league_first]>=1;}).map(function(r){return esc(tname(r[0]))+' '+pctTxt(r[K.league_first]);}).join(', '),v:num(bids(x))+'<small>teams</small>'},D.season);
    }),'rcs');
    else{
      var spot={};['league_first','league_title'].forEach(function(k){spot[k]=among(L[c].map(function(r){return r[K[k]];}),pctTxt);});
      var rows=L[c].slice().sort(function(p,q){return dir*(p[K[key]]-q[K[key]])||p[K.league_finish]-q[K.league_finish];});
      h+='<section class="lst"><div class="lens" aria-hidden="true"><i></i></div>'+head+'<table class="tt c3"><thead><tr><th class="r"><span class="vh">Place</span></th><th>Team</th>'+cols.map(function(x){return '<th class="r"'+(x[0]===key?' aria-sort="'+(dir>0?'ascending':'descending')+'"':'')+'><button type="button" class="th" data-msort="'+x[0]+'">'+x[1]+'</button></th>';}).join('')+'</tr></thead><tbody>'
        +rows.map(function(r,i){var w=Math.round(r[K.league_w]);return '<tr><td class="r rn">'+(i+1)+'</td><td class="tm"><a href="#team-'+esc(r[0])+'/'+esc(D.season)+'">'+tinyLogo(r[0])+'<span><b>'+esc(tname(r[0]))+'</b><small>'+r[K.league_now_w]+'–'+r[K.league_now_l]+' so far</small></span></a></td><td class="r wn'+(key==='league_finish'?' by':'')+'">'+w+'–'+(r[K.league_games]-w)+'</td>'+['league_first','league_title'].map(function(k){return '<td class="r'+(k===key?' by':'')+'">'+chip(spot[k](r[K[k]]),pctTxt(r[K[k]]))+'</td>';}).join('')+'</tr>';}).join('')+'</tbody></table></section>';
      var G=B&&B.races&&B.races[c];
      if(G&&G.length)h+=listPanel('<div class="lh"><div><h2>Games that decide it<wce-why k="cbb.stakes"></wce-why></h2><p>Chance to finish first, with a win and with a loss. The biggest game comes first.</p></div></div>',G.map(function(r){return stakeRow(B,nxOf(B),r);}));
    }
    h+=how('How good are these odds?',['We went back to December 29 of eight past seasons, 253 races in all. Teams we gave a 16% chance finished first 16% of the time, 35% was 34%, 60% was 62%. The few we were surest of (84%) did it only 70% of the time, but that is 28 teams.','A team’s projected league wins missed by 1.9 on average.','<b>We don’t pick better favorites than a good rating does.</b> Ours won or shared 133 of the 253, the best-rated team 129. That gap is too small to mean much. What the odds add is how open a race is.'])
      +how('How it works',['Every game left is played '+n0(D.sims)+' times with our <a href="#predictions">predictions</a>, then the league tournament. <b>Record</b> is the average, and the table is in order of average finish. Teams that tie for first split it evenly, as every league breaks ties its own way.']);
    return {html:h+'</div>',cur:'predictions',name:c?nm+' race':''};
  });
}

/* Best games: one number for one night */
/* The year menu (Adam, Dec 30, 2026: "can we have a filter to look by year?"): best-games.json holds this season and all of them together, and each
   finished season has a best-games-of file. March opens on every season, because this one's hasn't been played until March. */
var GV=[['season','Whole season'],['week','This week'],['march','In March']];
function vGames(){
  var years=IDX.seasons.map(function(s){return s.season;}).sort().reverse(),v=GV.some(function(g){return g[0]===S.gview;})?S.gview:'season',yr=v==='week'?IDX.current:S.gyear==='all'||years.indexOf(S.gyear)>=0?S.gyear:v==='march'?'all':IDX.current,past=yr!=='all'&&yr!==IDX.current;
  /* Starters or bench here is that night's: the list is of games, so a man's one start off a season on the bench counts as a start. The lists come cut in two (next_refresh.py, by_role) */
  return Promise.all([NX('best-games'),past?NX('best-games-of-'+yr):null]).then(function(a){
    var D=a[0],K=nxOf(D),g=function(r,k){return r[K[k]];},F=past?a[1]:D,rm=rolePick(F.roles,D.roles),ro=roleOn(),G=ro?F.roles[ro]:F,L=past?G[v==='march'?'march':'all']:v==='week'?G.week:yr==='all'?G[v==='march'?'march':'all']:v==='march'?G.march.filter(function(r){return g(r,'season')===yr;}):G.season,n=Math.min(S.rmore||30,L.length);
    var line=function(r){return [[g(r,'pts'),'pts'],[g(r,'reb'),'reb'],[g(r,'ast'),'ast'],[g(r,'stl'),'stl'],[g(r,'blk'),'blk']].filter(function(x,i){return i<1||x[0]>(i<3?3:2);}).map(function(x){return x[0]+' '+x[1];}).join(', ');};
    var h='<div class="ap">'+pageTop('leaders','best-games',{why:'<wce-why k="cbb.game"></wce-why>'}),old=v!=='week'&&yr!==IDX.current;
    h+='<div class="rctl">'+seg('gview',GV,v,'Which games')+'</div>';
    h+=listPanel('<div class="lh"><div><h2>Points better than an average D1 player that night</h2><p>'+(past?esc(yr)+(v==='march'?', conference and NCAA tournaments':', '+n0(a[1].scored)+' box scores'):yr==='all'?n0(D.scored)+' box scores since 2009-10; 2011-12 and 2012-13 are not tracked':(v==='week'?'The last seven days, through ':'Through ')+esc(dateShort(D.through)))+(ro?'. Only games he '+(ro==='bench'?'came off the bench':'started')+(yr==='all'?'. Starters are on file from 2013-14 on':'')+'.':'')+'</p></div></div>'+(v==='week'&&!rm?'':'<div class="flt">'+(v==='week'?'':pick('gyear','Season',[['all','All seasons']].concat(years.map(function(y){return [y,y];})),yr))+rm+'</div>')+(L.length?'':empty(past?'No March games on file for '+esc(yr)+'. That season was cut short by the pandemic.':'No March games yet this season. Pick another year.')),L.slice(0,n).map(function(r,i){
      var y=String(g(r,'date')).slice(0,4),won=g(r,'team_pts')>g(r,'opp_pts');
      return listRow({href:'#player-'+esc(g(r,'player_id'))+'/'+esc(g(r,'season'))+'/games',id:g(r,'player_id'),rk:i+1,pic:photoOf(g(r,'player_id'),g(r,'team_id'),g(r,'season')>='2017-18'),name:g(r,'player'),
        meta:'<span class="gln">'+line(r)+'</span>'+esc(tname(g(r,'team_id')))+(g(r,'site')<0?' at ':' vs ')+esc(tname(g(r,'opponent_id')))+' · '+'<span class="nw">'+(won?'W ':'L ')+g(r,'team_pts')+'–'+g(r,'opp_pts')+'</span> · '+esc(dateShort(g(r,'date')))+(old?', '+y:''),v:num(g(r,'score'))},g(r,'season'));
    }))+moreButton(n,L.length);
    h+=how('How the number is worked out',['Everything in his box score is worth points: a made two +0.63, a made three +1.63, a miss −0.44, an assist +0.84, a rebound +0.55, a steal +1.08, a block +0.57, a turnover −0.70. A made shot is worth less than its points because it uses up a possession. Then we adjust for who he played and where. Zero is what an average Division I player does.','Add up a team’s men and you get close to how much better it played: over 60,824 team games it matches the adjusted margin better than the usual game score does (correlation .82 against .79).','Overtime counts, so extra minutes help. About 1 game in 100 is missing, because its box score isn’t on file or doesn’t add up to the final score.','<b>What it can’t see:</b> most defense. Guarding someone well leaves nothing in a box score. One night is what happened, not how good he is: the <a href="#ratings">player ratings</a> say that.']);
    return {html:h+'</div>',cur:'leaders'};
  });
}

/* NBA chances */
function vPros(){
  var sn=IDX.current;
  return Promise.all([NX('players'),withRoles(sn,load('s/'+sn+'.json'))]).then(function(a){
    var N=a[0].players,d=a[1],ps=S.pkind==='any'?0:1;if(S.season!==sn)S.season=sn;
    PLACES[sn]=null;
    var menus=whoMenus(d),L=[];d.players.forEach(function(p,i){var x=N[p[C.id]];if(x&&x.nba)L.push({i:i,p:p,x:x.nba});});
    var pr=d.values.prtg&&d.values.prtg.r;L.sort(function(a,b){return b.x[ps]-a.x[ps]||b.x[1-ps]-a.x[1-ps]||(pr?(pr[b.i]||-99)-(pr[a.i]||-99):0);});
    var val=function(v){return v>=90?90:v;};L.forEach(function(o,k){o.rk=k&&val(L[k-1].x[ps])===val(o.x[ps])&&val(o.x[ps])===90?L[k-1].rk:k+1;});
    var rows=L.filter(function(o){return inWho(o.p);}),n=Math.min(S.rmore||50,rows.length);
    var h='<div class="ap">'+pageTop('leaders','nba-chances',{why:'<wce-why k="cbb.nba"></wce-why>'});
    h+='<div class="rctl">'+seg('pkind',[['reg','Lasts in the NBA'],['any','Plays in the NBA']],ps?'reg':'any','Which chance')+'</div>';
    h+=listPanel('<div class="lh"><div><h2>'+(ps?'Chance he plays 1,000 or more NBA minutes':'Chance he plays even one NBA minute')+'</h2><p>Within eight seasons. Through '+esc(dateShort(a[0].through))+roleSay(d)+'.</p></div></div><div class="flt">'+menus+'</div>'+(rows.length?'':empty('Nobody here yet. Try another conference or position.')),rows.slice(0,n).map(function(o){
      var p=o.p;return listRow({href:'#player-'+esc(p[C.id])+'/'+esc(sn)+'/next',id:p[C.id],rk:n0(o.rk)+(o.x[ps]>=90&&o.rk===1?'<span class="vh"> (tied)</span>':''),pic:photo(p),name:p[C.name],meta:whoMeta(p)+roleTag(p[C.id]),w:o.x[ps],od:[(ps?'Plays: ':'Lasts: ')+proTxt(o.x[1-ps])],v:proTxt(o.x[ps])},sn);
    }))+moreButton(n,rows.length);
    h+=how('How good is it?',['We stood in each spring from 2018 to 2024, rated every player with only what was known then, and waited. Of the 100 players it liked most each year, <b>71 played in the NBA</b>. Of the 100 best by our player rating, 58 did. Of the top 100 recruits, 44. Of the 100 top scorers, 31.','Around Christmas, where we are now, it is 66 of 100.','<b>The top is the shakiest part.</b> At Christmas in past seasons we gave a player 75% or better to last 44 times. On average we said 89%, and 80% of them did. On who plays at all we are closer: of the 206 given 75% or better, we said 88% and 87% did.'])
      +how('What matters, and what doesn’t',['<b>Helps:</b> how strong his team is, minutes, height, assists, recruiting rank, blocks, steals, and free-throw shooting. <b>Being young for it helps a lot:</b> of freshmen with a player rating of 4 to 6, 40% stuck in the NBA; of seniors with the same rating, 5%.','<b>Doesn’t:</b> three-point percentage. On players it had never seen, it added nothing. How often he shoots threes does count, and so does his free-throw percentage.','It has no wingspan, injuries or scouting. We know the birthday of about one player in five. For everyone else, age counts only if he is clearly a year or more behind his class. Height and weight are the latest we have, not the ones from that season. Above 90% the past groups are too small to tell players apart, so they tie. The model’s view, not a verdict.'])+posNote();
    return {html:h+'</div>',cur:'leaders'};
  });
}

/* a player's Next tab: NBA chance, next season, another league, and whether a hot streak is real */
function rangeBar(lo,mid,hi,a,b,now){var x=function(v){return (100*Math.max(0,Math.min(1,(v-a)/(b-a)))).toFixed(1);};return '<span class="rg" aria-hidden="true"><i style="left:'+x(lo)+'%;right:'+(100-x(hi)).toFixed(1)+'%"></i><b style="left:'+x(mid)+'%"></b>'+(M.ok(now)?'<u style="left:'+x(now)+'%"></u>':'')+'</span>';}
var YRN=[null,'freshman','sophomore','junior','senior'],TRL={mpg:['Minutes',0,40,1],ppg:['Points',0,30,1],rpg:['Rebounds',0,12,1],apg:['Assists',0,9,1],usg:['Usage %',8,38,0],ts:['True shooting %',40,72,0],fg3:['Three-point %',18,50,0],prtg:['Player rating',-8,14,1]};
function trDot(a,b){return a.reduce(function(s,x,i){return s+x*b[i];},0);}
/* the same sums as research/cbb-next/translate/translate.mjs, which matches the study's own code to .001 on 150 players */
function translate(T,m,to){   // T.parts: [[weight, numbers learned on lines as they stood at that date]], one or two dates
  var all={};T.parts.forEach(function(q){var o=trOne(T,q[1],m,to);T.show.forEach(function(s){all[s]=o[s].map(function(v,i){return (all[s]?all[s][i]:0)+q[0]*v;});});});return all;
}
function trOne(T,Q,m,to){
  var q0=Q._rating,P=['Wing','Forward','Center'].map(function(k){return m[0]===k?1:0;}),h=((M.ok(m[1])?m[1]:77)-77)/3,c0=m[2]==='Fr'?1:0,c1=m[2]==='So'?1:0,C0=m[3]/10,T0=(m[4]-m[3])/10,C1=to/10,who=[1].concat(P,[h,c0,c1,C0,T0]),dC=C1-C0,dT=0-T0;
  var N=function(a,s){return a?a[T.samples.indexOf(s)]:null;},pull=function(s,q,sm){var i=T.show.indexOf(s),a=s==='prtg'?m[10]:m[6][i],b=m[8]&&m[8][i],n=M.ok(a)?N(m[7],sm)||0:0,nb=M.ok(b)?(N(m[9],sm)||0)*q.w:0;return (n*(a||0)+nb*(b||0)+q.k*trDot(q.mu,who))/(n+nb+q.k);};
  var r=pull('prtg',q0,'poss'),out={};
  T.show.forEach(function(s){var q=Q[s],v=pull(s,q,q.sample),x=[1,v].concat(P,[h,c0,c1,C0,T0,m[5]],s==='prtg'?[]:[r],[1,v,0,dC,dT,dC,dT,dC*v,dT*v]),y=trDot(q.b,x),sd=Math.max(q.floor,trDot(q.rng,[1,y,1/Math.sqrt((N(m[7],q.sample)||0)+20),Math.abs(dC)])),l=q.lim||[-99,199],c=function(z){return Math.min(l[1],Math.max(l[0],z));};
    out[s]=[c(y),c(y+q.q[0]*sd),c(y+q.q[1]*sd)];});
  return out;
}
function nextTab(X,T,p,d,i,sn){
  var id=p[C.id],x=X&&X.players[id]||{},h='',lastName=esc(p[C.name]);
  if(sn!==IDX.current)return onlyNow(sn,'What’s next for a player')+'<p class="pool-n"><a href="#player-'+esc(id)+'/'+esc(IDX.current)+'/next">See '+esc(IDX.current)+'</a></p>';
  // NBA
  var nb=x.nba||[0,0],bar=function(l,v,s){return '<div class="nb"><span>'+l+'<small>'+s+'</small></span><i aria-hidden="true"><b style="width:'+Math.min(100,Math.max(1,v)).toFixed(0)+'%"></b></i><strong>'+proTxt(v)+'</strong></div>';};
  h+='<div class="cols"><section class="card"><div class="hd"><h2>Will he play in the NBA?<wce-why k="cbb.nba"></wce-why></h2></div>'+(p[C.min]>=20?bar('Plays','' +nb[0],'at least one NBA minute')+bar('Lasts',nb[1],'1,000 or more NBA minutes'):empty('He needs 20 minutes against Division I teams first.'))
    +(x.start&&x.start[1]<=100?'<p class="ctxnote keep">On box scores alone, his rating is '+(x.start[1]===1?'the best':'the '+ord(x.start[1])+'-best')+' by a '+YRN[x.start[0]]+' at this point of a season since 2009-10, of '+n0(X.class_pool[x.start[0]])+' '+YRN[x.start[0]]+' seasons (2011-12 and 2012-13 not tracked).</p>':'')+'<p class="ctxnote keep"><a href="#nba-chances">See everyone’s chances</a></p></section>';
  // next season
  if(x.next){var now=d.values.prtg&&d.values.prtg.r[i];
    h+='<section class="card"><div class="hd"><h2>How good will he be next season?<wce-why k="cbb.nextseason"></wce-why></h2></div><div class="ny"><div><small>Rating now</small><strong>'+sg(now)+'</strong></div><div><small>Next season, if he’s back</small><strong>'+sg(x.next[0])+'</strong></div></div>'+rangeBar(x.next[1],x.next[0],x.next[2],-10,18,now)+'<p class="rgk"><span>−10</span><span>average D1 player: 0</span><span>+18</span></p><p class="ctxnote keep">Likely between '+sg(x.next[1])+' and '+sg(x.next[2])+'. In our tests about 8 in 10 players who came back landed inside the band. Those who then hardly played tended to land low in it. The roster builder uses this same number.'+(M.ok(now)&&now-x.next[0]>1?' A very good start usually settles a little.':'')+'</p></section>';}
  h+='</div>';
  // somewhere else
  var m=T&&T.men[id];
  if(m&&M.ok(m[3])&&M.ok(m[4])){var L=Object.keys(T.leagues).filter(function(c){return c!==String(p[C.conf]);}),home=T.leagues[p[C.conf]];if(L.indexOf(S.trl)<0)S.trl=L.filter(function(c){return ['7','23','8'].indexOf(c)>=0;})[0]||L[0];
    var o=translate(T,m,T.leagues[S.trl]);
    h+='<section class="card full"><div class="hd"><h2>What would he do in another league?<wce-why k="cbb.translate"></wce-why></h2></div><div class="ctrls trc">'+pick('trl','League',L.map(function(c){return [c,confName(c)];}),S.trl)+'</div><div class="trt" role="table"><div role="row" class="trh"><span role="columnheader">On a typical '+esc(confName(S.trl))+' team</span><span role="columnheader">Now</span><span role="columnheader">There</span><span role="columnheader" class="hide-s">Likely range</span></div>'
      +T.show.map(function(s,k){var t=TRL[s],a=m[6][k],f=function(v){return s==='prtg'?sg(v):v.toFixed(t[3]);};return '<div role="row"><span role="cell">'+t[0]+'</span><span role="cell">'+(M.ok(a)?f(a):'—')+'</span><span role="cell"><b>'+f(o[s][0])+'</b></span><span role="cell" class="rgc">'+rangeBar(o[s][1],o[s][0],o[s][2],t[1],t[2],a)+'<small>'+f(o[s][1])+' to '+f(o[s][2])+'</small></span></div>';}).join('')
      +'</div><p class="ctxnote keep">Learned from more than 5,000 players who changed schools, and it leans on his last season too. It is the average for men who did move there, including some who hardly played. If nobody at that level wants him, expect less. It doesn’t use his recruiting rank, so its rating can differ from the one above.</p><h3 class="rbh">Put him on a team</h3><div class="ctrls trc">'+pick('rbto','Team',[['','Choose a team']].concat(Object.keys(TEAMS).filter(function(t){return TEAMS[t].now&&t!==String(p[C.team]);}).map(function(t){return [t,tname(t)];}).sort(function(a,b){return a[1].localeCompare(b[1]);})),'')+'</div><p class="ctxnote keep">See how much better they would be next season with him.</p></section>';}
  // hot streak
  if(x.form){var F=x.form,one=function(l,b,a,r){var u=num(b+r);return '<tr><td>'+l+'</td><td class="r">'+num(b)+'</td><td class="r">'+num(a)+'</td><td class="r"><b>'+u+'</b></td></tr>';};
    h+='<section class="card full"><div class="hd"><h2>Will his last five games last?<wce-why k="cbb.form"></wce-why></h2></div><table class="tbl"><thead><tr><th></th><th class="r">Before</th><th class="r">Last five</th><th class="r">Expect from here</th></tr></thead><tbody>'+one('Points a game',F[3],F[4],F[5])+one('Minutes a game',F[0],F[1],F[2])+'</tbody></table><p class="ctxnote keep">About half of a jump in points lasts, and most of a jump in minutes. A hot three-point stretch doesn’t: the hottest shooters go right back to average.</p></section>';}
  return h;
}

/* what a team is made of: each man's rating times his share of the minutes, adding up to the team's rating */
var MF=[['ht','Average height',function(v){return Math.floor(v/12)+'′'+(v%12).toFixed(1)+'″';},['tallest','shortest']],['exp','Experience',function(v){return v.toFixed(1)+' yrs';},['oldest','youngest']],['ret','Back from last season',function(v){return Math.round(v)+'%';},['most','least']],['new_tr','New from another D1 school',function(v){return Math.round(v)+'%';},['most','least']],['fr','Freshmen',function(v){return Math.round(v)+'%';},['most','least']],['oth','JUCO, D2, overseas',function(v){return Math.round(v)+'%';},['most','least']]];
/* bars that start at a zero line, so further left is always worse (Adam, Dec 30, 2026: "Shouldn't a bigger negative be less to the
   right?"). Give it every number of the list; it gives back a bar. */
function zeroBars(all){
  var lo=Math.min.apply(null,all.concat([0])),hi=Math.max.apply(null,all.concat([0])),w=Math.max(hi-lo,3),z=lo===0?0:hi===0?100:-100*lo/w;
  return function(v){var x=100*Math.abs(v)/w;return '<i aria-hidden="true"><b class="'+(v<0?'dn':'')+'" style="left:'+(v<0?z-x:z).toFixed(1)+'%;width:'+x.toFixed(1)+'%"></b><u style="left:'+z.toFixed(1)+'%"></u></i>';};
}
function madeOf(Y,r,names,sn){
  var K=nxOf(Y),t=Y.teams[r.id];if(!t||!M.ok(t[K.men])||r.w+r.l<5)return '';          // under five games the men and the rating can be 15 apart
  var nm={};names.forEach(function(n){nm[n[0]]=n[1];});
  var P=(t[K.parts]||[]).filter(function(q){return nm[q[0]];}).sort(function(a,b){return (r.net<-3?1:-1)*(a[1]-b[1]);}),top=P.slice(0,5),rest=t[K.men]-top.reduce(function(s,q){return s+q[1];},0),left=r.net-t[K.men],zb=zeroBars(top.map(function(q){return q[1];}).concat([rest],Math.abs(left)>2?[left]:[]));
  var row=function(l,v){return '<li class="oth"><span>'+l+'</span>'+zb(v)+'<strong>'+sg(v)+'</strong></li>';};
  var h='<section class="card full" id="madeof"><div class="hd"><h2>Where does the '+sg(r.net)+' come from?<wce-why k="cbb.madeof"></wce-why></h2></div><ol class="mo">'+top.map(function(q){return '<li><a href="#player-'+esc(q[0])+'/'+esc(sn)+'">'+esc(nm[q[0]])+'</a>'+zb(q[1])+'<strong>'+sg(q[1])+'</strong></li>';}).join('')+row('Everyone else',rest)+(Math.abs(left)>2?row('Not explained by the men',left):'')+'</ol>'
    +'<p class="ctxnote">Each man’s player rating times his share of the minutes. Added up, the men come to '+sg(t[K.men])+', and the team’s net rating is '+sg(r.net)+'. About three teams in four land within 2 points.</p>';
  h+='<div class="mf">'+MF.map(function(f){var v=t[K[f[0]]];if(!M.ok(v))return '<div><small>'+f[1]+'</small><strong>—</strong><span>not tracked</span></div>';var rk=1,of=0,lw=0;Object.keys(Y.teams).forEach(function(k){var w=Y.teams[k][K[f[0]]];if(M.ok(w)){of++;if(w>v)rk++;if(w<v)lw++;}});return '<div><small>'+f[1]+'</small><strong>'+f[2](v)+'</strong><span>'+(function(lo,n){return n>of/3?'about average':(n===1?'':ord(n)+' ')+f[3][lo?1:0]+' of '+of;})(rk>of/2,rk>of/2?lw+1:rk)+'</span></div>';}).join('')+'</div><p class="ctxnote">Shares of the minutes played; the last four add to 100. JUCO, D2, overseas: any other newcomer, from a junior college, Division II or abroad, or with no earlier D1 season on file. Experience: a freshman is 1 and a graduate 5. None of these six says who will improve or win in March once you know how good a team is. We tested all of them.</p></section>';
  return h;
}
var ALK={efg:['both shoot well','both shoot poorly'],tov:['both turn it over','both take care of the ball'],orb:['both crash the boards','neither crashes the boards'],ftr:['both live at the line','neither gets to the line'],oefg:['both let opponents shoot well','both make opponents miss'],otov:['both force turnovers','neither forces turnovers'],drb:['both finish on the defensive glass','both give up second chances'],oftr:['both foul a lot','neither fouls much'],tempo:['both play fast','both play slow'],r3:['both live on threes','neither takes many threes'],or3:['both give up threes','both run opponents off the line'],ht:['both are tall','both are small'],exp:['both are old','both are young'],gap:['both lean on one star','both spread it around']};
var RES={FF:'played in the First Four',R64:'lost in the first round',R32:'reached the second round',S16:'reached the Sweet 16',E8:'reached the Elite Eight',F4:'reached the Final Four',NC:'reached the title game',CH:'won the title'};
function likeOf(W,H,r){
  var w=W&&W.teams[r.id],e=H&&H.teams[r.id],h='';
  if(w)h+='<section class="card"><div class="hd"><h2>Which old team are they?</h2></div><ol class="tw">'+w.map(function(q){var ex=RES[q[3]];return '<li><a href="#team-'+esc(q[1])+'/'+esc(q[0])+'">'+tinyLogo(q[1])+'<span><b>'+esc(q[0])+' '+esc(q[2])+'</b><small>'+(function(s){return s.charAt(0).toUpperCase()+s.slice(1);})(q[4].slice(0,2).map(function(a){return ALK[a[0]][a[1]==='+'?0:1];}).join(', '))+(ex?' · '+ex:q[3]?' · '+esc(q[3]):q[0]==='2019-20'?' · no tournament was played':' · missed the tournament')+'</small></span></a></li>';}).join('')+'</ol><p class="ctxnote keep">'+(w[0][6]>3.2?'<b>Nobody is very close.</b> No team on file plays much like this one. ':'')+'For fun. We tested it, and what the old team did says nothing about March. The names change a lot before then, too.</p></section>';
  if(e){var tier=e[3]==='above'?'One of the toughest places to play':e[3]==='below'?'One of the easiest places to play':e[0]>=H.average+0.8?'Probably tougher than most':e[0]<=H.average-0.8?'Probably easier than most':'About average';
    h+='<section class="card"><div class="hd"><h2>How tough is their gym?<wce-why k="cbb.homecourt"></wce-why></h2></div><div class="ny"><div><small>Home court is worth</small><strong>'+num(e[0])+' points</strong></div><div><small>Average D1 school</small><strong>'+num(H.average)+' points</strong></div></div>'+rangeBar(e[0]-e[1],e[0],e[0]+e[1],0,8,H.average)+'<p class="rgk"><span>0</span><span>points a game</span><span>8</span></p><p class="ctxnote keep"><b>'+tier+'.</b> From '+n0(e[2])+' home games since 2009-10 that were expected to be close, give or take '+num(e[1])+'. It is home against away, so a team that travels badly looks tougher at home.</p></section>';}
  return h?'<div class="cols">'+h+'</div>':'';
}
document.addEventListener('click',function(e){
  var t=e.target.closest('[data-msort],[data-gview],[data-pkind]');if(!t)return;var d=t.dataset;
  if(d.msort)S.msort=d.msort;if(d.gview){S.gview=d.gview;S.rmore=null;}if(d.pkind){S.pkind=d.pkind;S.rmore=null;}
  render();
});
