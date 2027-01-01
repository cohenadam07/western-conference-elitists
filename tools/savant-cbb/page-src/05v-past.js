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
function finishCard(F,id,sn){
  var x=F&&F.teams[id];if(!x)return '';
  var T=titlesOf(x,sn);
  return '<section class="card fin" id="finish"><div class="hd"><h2>How they finished</h2><span class="meta">'+esc(sn)+', every game counted</span></div>'+(T.length?'<div class="won"><ul>'+T.map(function(t){return '<li'+(t[1]?' class="big"':'')+'>'+esc(t[0])+'</li>';}).join('')+'</ul></div>':'')
    +'<dl class="finr">'+finishRows(x,sn).map(function(r){return '<div><dt>'+esc(r[0])+'</dt><dd><b>'+esc(r[1])+'</b>'+(r[2]?'<small>'+r[2]+'</small>':'')+'</dd></div>';}).join('')+'</dl></section>';
}
/* Awards voted on or given by others, by the names they go by */
var REAL={poy:'National Player of the Year',mop:'Final Four Most Outstanding Player',con1:'Consensus All-American, 1st team',con2:'Consensus All-American, 2nd team',a1:'AP All-American, 1st team',a2:'AP All-American, 2nd team',a3:'AP All-American, 3rd team',dpoy:'NABC Defensive Player of the Year',frosh:'USBWA Freshman of the Year',cousy:'Bob Cousy Award, top point guard',west:'Jerry West Award, top shooting guard',erving:'Julius Erving Award, top small forward',malone:'Karl Malone Award, top power forward',kareem:'Kareem Abdul-Jabbar Award, top center',newell:'Pete Newell Big Man of the Year',henson:'Lou Henson Award, top mid-major player'};
var VOTERS={ap:'AP',naismith:'Naismith',wooden:'Wooden',nabc:'NABC',usbwa:'USBWA'};
function realName(x){return REAL[x[0]]+(x[0]==='poy'?' ('+x[1].map(function(k){return VOTERS[k];}).join(', ')+')':'');}
