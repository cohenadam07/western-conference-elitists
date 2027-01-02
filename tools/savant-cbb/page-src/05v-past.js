/* ---------- how a finished season ended, and what it won ---------- */
/* Adam, Jan 1, 2027: "for past seasons on the team pages can we write the team accolades and how they ended up finishing? Same with player
   accolades". Teams: finish/<season>.json (pipeline/college/finishes.py, which says what a row holds), for seasons that are over. Players:
   awards.json (tools/savant-cbb/awards.mjs), awards other people vote on. Ours are never mixed in with them: wonCard in 05t-night.js. */
var NROUND=['National champions','Lost the national championship game','Final Four','Elite Eight','Sweet 16','Round of 32','Round of 64','First Four'];
var LROUND={0:'Won it',1:'Lost in the final',2:'Lost in the semifinals',3:'Lost in the quarterfinals',11:'Lost in the first round',12:'Lost in the second round',13:'Lost in the third round',14:'Lost in the fourth round'};
/* the Great West (through 2012-13) has no name in CONF until the seasons it ended in are on the page */
function leagueThen(id,sn){return id==='57'?'Great West':confName(id,sn);}
function pastOpp(id,sn){var t=TEAMS[id];return t?'<a href="#team-'+esc(id)+'/'+esc(sn)+'">'+esc(t.name)+'</a>':'a non-D1 team';}
/* "Beat Michigan 82–76 in the final": the last game they played there. g: [opponent, points, theirs, game id] */
function pastGame(g,won,sn,at){
  if(!g[0])return '';
  var sc=g[1]==null?'':' '+(TEAMS[g[0]]?gameLink(sn,g[3],g[1]+'–'+g[2]):g[1]+'–'+g[2]);
  return (won?'Beat ':'Lost to ')+pastOpp(g[0],sn)+'<span class="nw">'+sc+'</span>'+(at||'');
}
function finishRows(x,sn){
  var R=[['Record',x.o[0]+'–'+x.o[1],'']],c=x.c,lg=c?leagueThen(c[0],sn):'',n=x.n,t=x.t,v=x.v;
  if(c)R.push([lg,(c[4]>1?'Tied for ':'')+ord(c[3])+' of '+c[5],c[1]+'–'+c[2]+' in conference']);
  if(t){
    var ivy=c&&c[0]==='12'&&sn<'2016-17',nm=lg+(ivy?' playoff':' tournament');
    if(t[0]==null)R.push([nm,'Called off','COVID-19 stopped it in March']);
    else R.push([nm,ivy?(t[0]?'Lost it':'Won it'):LROUND[t[0]].replace(/^Lost in the/,t[2]==='w'?'Out in the':'Lost in the'),t[2]==='w'?'Withdrew over COVID-19 tests':pastGame(t.slice(1),t[0]===0,sn,t[0]===0&&!ivy?' in the final':'')]);
  }
  if(sn==='2019-20')R.push(['NCAA tournament','Called off','COVID-19 ended the season in March']);
  else if(n)R.push(['NCAA tournament',n[1]==null?'Made the field':NROUND[n[1]],'No. '+n[0]+' seed. '+(n[1]==null?'Its first game was called off over COVID-19 tests':pastGame(n.slice(2),n[1]===0,sn,n[1]===0?' in the final':''))]);
  else R.push(['NCAA tournament','Did not make it','']);
  (x.p||[]).forEach(function(p){R.push([p[0],LROUND[p[1]],pastGame(p.slice(2),p[1]===0,sn,p[1]===0?' in the final':'')]);});
  if(v){
    /* three of the NCAA's rows count the season's games differently, so its record is only quoted where the sums meet */
    var lost=v.rs+(parseInt(v.tr,10)||0)+(parseInt(v.nit,10)||0)-(/^1 loss/.test(v.nit||'')?1:0),left=v.left.split('-');
    R.push(['Vacated later',lost+(lost===1?' win':' wins'),'The NCAA took '+(lost===1?'it':'them')+' away afterward'+(n&&n[1]===0?', the title included':'')+(x.o[0]-lost===+left[0]?'. Official record: '+left[0]+'–'+left[1]:'')]);
  }
  return R;
}
/* Adam, Jan 1, 2027: "Instead of just saying postseason in games can it be what exact round?" rounds/<season>.json holds {game id: [event, round,
   game of a series]} for every conference tournament and postseason game (pipeline/college/finishes.py says what each is). A season in
   progress has one from the first conference tournament on. */
var NGAME=['','National championship','Final Four','Elite Eight','Sweet 16','Round of 32','Round of 64','First Four'];
var LGAME={1:'final',2:'semifinal',3:'quarterfinal',9:'third-place game',11:'first round',12:'second round',13:'third round',14:'fourth round'};
function roundsOf(sn){
  var x=IDX.seasons.filter(function(s){return s.season===sn;})[0]||{};
  return seasonOver(sn)||String(x.through||'')>='20'+sn.slice(5)+'-02-20'?load('rounds/'+sn+'.json').catch(function(){return null;}):Promise.resolve(null);
}
/* "Sweet 16", "Big Ten final", "NIT semifinal". post: the site's own flag, for a game with no name on file */
function gameWas(R,gid,sn,post){
  var x=R&&R.games[gid];if(!x)return post?'Postseason':'';
  if(x[0]==='NCAA')return NGAME[x[1]]||'NCAA tournament';
  var lg=/^\d+$/.test(x[0]),ev=lg?leagueThen(x[0],sn):x[0];
  if(x[0]==='12'&&sn<'2016-17')return ev+' playoff';
  return LGAME[x[1]]?ev+' '+LGAME[x[1]]+(x[2]?', game '+x[2]:''):ev+(lg?' tournament':'');
}
function roundTag(R,gid,sn,post){var t=gameWas(R,gid,sn,post);return t?'<span class="tag rd">'+esc(t)+'</span>':'';}
/* What they won. Each is somebody else's trophy: none is ours. */
function titlesOf(x,sn){
  var o=[],c=x.c,lg=c?leagueThen(c[0],sn):'',n=x.n;
  if(n&&n[1]===0)o.push(['National champions',1]);
  if(n&&(n[1]===1||n[1]===2))o.push(['Final Four',1]);
  if(c&&c[3]===1)o.push([lg+' regular season '+(c[4]>1?'co-champions':'champions')]);
  if(x.t&&x.t[0]===0)o.push([lg+(c[0]==='12'&&sn<'2016-17'?' playoff winners':' tournament champions')]);
  (x.p||[]).forEach(function(p){if(p[1]===0)o.push([p[0]+' champions']);});
  return o;
}
var PASTF=['accolades.json','awards.json','titles.json'];
function pastFiles(sn){return Promise.all(['finish/'+sn+'.json'].concat(PASTF).map(function(f){return load(f).catch(function(){return null;});})).then(function(a){return {fin:a[0],A:a[1],W:a[2],L:a[3]};});}
function finishCard(F,id,sn){
  var x=F&&F.teams[id];if(!x)return '';
  var T=titlesOf(x,sn);
  return '<section class="card fin" id="finish"><div class="hd"><h2>How they finished</h2><span class="meta">'+esc(sn)+', every game counted</span></div>'+(T.length?'<div class="won"><ul>'+T.map(function(t){return '<li'+(t[1]?' class="big"':'')+'>'+esc(t[0])+'</li>';}).join('')+'</ul></div>':'')
    +'<dl class="finr">'+finishRows(x,sn).map(function(r){return '<div><dt>'+esc(r[0])+'</dt><dd><b>'+esc(r[1])+'</b>'+(r[2]?'<small>'+r[2]+'</small>':'')+'</dd></div>';}).join('')+'</dl></section>';
}
/* Awards voted on or given by others, by the names they go by */
var REAL={poy:'National Player of the Year',mop:'Final Four Most Outstanding Player',lpoy:'% Player of the Year',con1:'Consensus All-American, 1st team',con2:'Consensus All-American, 2nd team',a1:'AP All-American, 1st team',a2:'AP All-American, 2nd team',a3:'AP All-American, 3rd team',dpoy:'NABC Defensive Player of the Year',frosh:'USBWA Freshman of the Year',cousy:'Bob Cousy Award, top point guard',west:'Jerry West Award, top shooting guard',erving:'Julius Erving Award, top small forward',malone:'Karl Malone Award, top power forward',kareem:'Kareem Abdul-Jabbar Award, top center',newell:'Pete Newell Big Man of the Year',henson:'Lou Henson Award, top mid-major player',ldpoy:'% Defensive Player of the Year',l1:'All-%, 1st team',l2:'All-%, 2nd team',l3:'All-%, 3rd team',lfoy:'% Freshman of the Year',lnewc:'% Newcomer of the Year',lsix:'% Sixth Man of the Year',lmip:'% Most Improved Player',ldef:'% All-Defensive team',lfr:'% All-Freshman team',lnew:'% All-Newcomer team'};
var VOTERS={ap:'AP',naismith:'Naismith',wooden:'Wooden',nabc:'NABC',usbwa:'USBWA'};
/* x: [what, more]. A league's own award (l...) names the league it was in that season. The American's teams go by AAC, so nobody reads
   "All-American" for a conference team */
function realName(x,s){return REAL[x[0]].replace('%',x[0].charAt(0)==='l'?(x[1]==='62'&&/^l\d/.test(x[0])?'AAC':leagueThen(x[1],s)):'')+(x[0]==='poy'?' ('+x[1].map(function(k){return VOTERS[k];}).join(', ')+')':'');}
/* Stat titles (Adam, Jan 1, 2027: "I also mean all savant and wce awards. Scoring title, etc."): titles.json, tools/savant-cbb/titles.mjs */
var TITLE={pts:['scoring',' a game',1],reb:['rebounding',' a game',1],ast:['assists',' a game',2],stl:['steals',' a game',2],blk:['blocks',' a game',2],m3:['made threes',' a game',2],fg:['field-goal %','%',1],p3:['3-point %','%',1],ft:['free-throw %','%',1]};
var HGROUPS=[['real','Awards won','Real awards, picked by voters: the national ones, and the conference’s own wherever we have its list.'],['titles','Stat titles','Led the country or the conference, every game counted. The national ones are the NCAA’s official leaders.'],['ours','Our All-Savant picks','Ours alone, by Savant value, with no votes.']];
/* everything he has won, [season, what, more], in the list it belongs to */
function honorsOf(id,A,W,L){
  var H={real:[],titles:[],ours:[]},at=function(k,l){return l.indexOf(k);},R=Object.keys(REAL),T=Object.keys(TITLE);
  ((W&&W.men[id])||[]).forEach(function(x){H.real.push(x);});
  ((A&&A.men[id])||[]).forEach(function(x){H[REAL[x[1]]?'real':'ours'].push(x);});
  ((L&&L.men[id])||[]).forEach(function(x){H.titles.push(x);});
  H.real.sort(function(x,y){return at(x[1],R)-at(y[1],R);});
  H.titles.sort(function(x,y){return (x[2]?1:0)-(y[2]?1:0)||at(x[1],T)-at(y[1],T);});
  return H;
}
function honorChip(x){
  var s=x[0],k=x[1],t=REAL[k]?null:TITLE[k],big=REAL[k]?/^(poy|mop|con1|a1)$/.test(k):t?!x[2]:/^(p|n)/.test(k);
  return '<li'+(big?' class="big"':'')+'>'+esc(REAL[k]?realName(x.slice(1),s):t?(x[2]?leagueThen(x[2],s):'National')+' '+t[0]+' title, '+x[3].toFixed(t[2])+t[1]:WON[k].replace('%',x[2]!=null?confName(x[2],s):''))+'</li>';
}
/* rows: [what is over the chips, its honors] */
function honorGroup(name,say,rows){return rows.length?'<div class="wong"><h3>'+name+'</h3><p>'+say+'</p>'+rows.map(function(r){return '<div class="won"><small>'+r[0]+'</small><ul>'+r[1].map(honorChip).join('')+'</ul></div>';}).join('')+'</div>':'';}
/* A team's: what its men won that season, and where our ratings had it first. F: {fin, A, W, L}, the four files */
function teamHonors(F,r,tb,names,sn){
  if(!F||!F.fin)return '';
  var lg=function(t){var x=F.fin.teams[t.id];return x&&x.c?x.c[0]:null;},mine=lg(r),H=names.map(function(n){return [n,honorsOf(n[0],F.A,F.W,F.L)];});
  var best=[['net','Best team',1],['adjo','Best offense',1],['adjd','Best defense',-1]].map(function(q){
    var first=function(L){return r[q[0]]!=null&&L.every(function(t){return t[q[0]]==null||q[2]*(r[q[0]]-t[q[0]])>=0;});};
    return first(tb.teams)?'<li class="big">'+q[1]+' in the country</li>':mine&&first(tb.teams.filter(function(t){return lg(t)===mine;}))?'<li>'+q[1]+' in the '+esc(leagueThen(mine,sn))+'</li>':'';
  }).join('');
  /* a league and season whose all-conference teams no source we may use has: said, so a blank is not read as nobody made it */
  var none=mine&&F.W&&F.W.lists&&(F.W.lists[sn]||[]).indexOf(mine)<0?' We don’t have the '+esc(leagueThen(mine,sn))+'’s all-conference teams for '+esc(sn)+'.':'';
  var h=HGROUPS.map(function(g){return honorGroup(g[1],g[2]+(g[0]==='real'?none:''),H.map(function(m){return [playerLink(m[0][0],m[0][1]),m[1][g[0]].filter(function(x){return x[0]===sn;})];}).filter(function(x){return x[1].length;}).sort(function(x,y){return y[1].length-x[1].length;}));}).join('')
    +(best?'<div class="wong"><h3>Our team ratings</h3><p>First by our opponent adjusted ratings.</p><div class="won"><ul>'+best+'</ul></div></div>':'');
  if(h&&none&&h.indexOf('<h3>'+HGROUPS[0][1]+'</h3>')<0)h='<div class="wong"><h3>'+HGROUPS[0][1]+'</h3><p>'+none.trim()+'</p></div>'+h;
  return h?'<section class="card full" id="honors"><div class="hd"><h2>Accolades</h2><span class="meta keep">'+esc(sn)+'</span></div><div class="wongs">'+h+'</div></section>':'';
}
