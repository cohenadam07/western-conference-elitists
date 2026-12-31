/* ---------- the tabs, and the tabs inside them ---------- */
/* Every page is a tab, then a question. Three tabs with a row of tabs each, in the order a reader meets them, and Compare; a player and
   a team have a row of their own (subTabs). This one list is where a switch, a headline and an address come from, so they cannot disagree.
   [address, name, the question, one line on the answer, then both again for a season that is over].
   The first two questions are Adam's wording (Dec 27, 2026). On Dec 29 he named the best seasons Savant value and asked for
   teams from the same number against a man's own position: the All-Savant teams. */
var TABS={
  leaders:[['ratings','Player ratings','Who’s the best?','How good he is right now, and our best guess at what’s next.','Who was the best?','How good he was that season, and our best guess at what came next.'],
    ['savant-value','Savant value','Who’s having the best season?','How good he is, times how much he’s played. No votes, no hype.','Who had the best season?','How good he was, times how much he played. No votes, no hype.'],
    ['all-savant','All-Savant','Who’s the best at each position?','Savant value against an average player at the same position. No votes.','Who was the best at each position?','Savant value against an average player at the same position. No votes.'],
    ['leaders','Stat leaderboard','Who leads in what?','Pick any stat and see who’s on top.','Who led in what?','Pick any stat and see who was on top.'],
    ['best-games','Best games','Who had the best game?','One number for one night, adjusted for the opponent.'],
    ['nba-chances','NBA chances','Who’s going pro?','The chance every college player makes it, from players like him since 2009-10.'],
    ['risers','Risers','Who’s better than we thought?','Steals, big jumps and shooters, each against what we expected.']],
  teams:[['teams','Team ratings','Who’s the best team?','Points better than an average D1 team per 100 possessions, opponent adjusted.','Who was the best team?','Points better than an average D1 team per 100 possessions, opponent adjusted.'],
    ['teams/style','How they play','How do they win?','Shooting, turnovers, rebounds, free throws and where the shots come from.','How did they win?','Shooting, turnovers, rebounds, free throws and where the shots came from.']],
  predictions:[['predictions','Games','Who wins next?','A score and a win chance for every game between two D1 teams, locked before tip.'],
    ['predictions/march','March odds','Who’s in, and who wins it?','We play out the rest of the season 100,000 times and count.'],
    ['predictions/big-games','Big games','Which games matter most?','How far one night can move a team’s odds.'],
    ['predictions/accuracy','How accurate?','How good are we?','Every prediction graded in public, beside everyone else’s.']]
};
var TABN={leaders:'Leaders',teams:'Teams',predictions:'Predictions'};
/* addresses that were public before their pages moved; render() sends them on, so an old link still opens the page that answers it */
var MOVED={'top-20':'savant-value','best-seasons':'savant-value','all-americans':'all-savant','teams/schedule':'teams'};
function tabRow(label,list,cur){return '<nav class="lsw gls" aria-label="'+esc(label)+'">'+list.map(function(l){return '<a href="#'+esc(l[0])+'"'+(l[0]===cur?' aria-current="page"':'')+'>'+l[1]+'</a>';}).join('')+'</nav>';}
/* the top of a page: its row of tabs, its question and one line. o: why (the light bulb), more (its buttons) */
function pageTop(sec,cur,o){
  var L=TABS[sec],k=L.map(function(l){return l[0];}).indexOf(cur),t=L[k],i=t[4]&&seasonOver(S.season)?4:2;o=o||{};
  document.body.dataset.list=k;   // where the two dots behind the glass rest
  return backFromCard()+tabRow(TABN[sec],L,cur)+'<header class="lhd gls"><h1><span class="vh">'+t[1]+': </span>'+(o.t||t[i])+(o.why||'')+'</h1><p>'+(o.s||t[i+1])+'</p>'+(o.more?'<div class="lhb">'+o.more+'</div>':'')+'</header>';
}
/* a player's or a team's own tabs: #player-<id>/<season>/<tab>, the first with no name of its own */
function subTabs(base,sn,list,cur,label){
  document.body.dataset.list=list.map(function(l){return l[0];}).indexOf(cur);
  return tabRow(label,list.map(function(l){return [base+'/'+sn+(l[0]?'/'+l[0]:''),l[1]];}),base+'/'+sn+(cur?'/'+cur:''));
}
/* the light bulb beside each question (WHY-CARE.md) */
var WHYK={ratings:'<wce-why k="cbb.prtg"></wce-why>','savant-value':'<wce-why k="cbb.value"></wce-why>','all-savant':'<wce-why k="cbb.value_pos"></wce-why>'};
var HOWB='<button type="button" class="cap" data-sheet="how" aria-haspopup="dialog">How the lists differ</button>';
/* ---------- the lists that rank players ---------- */
/* Player ratings and Savant value answer different questions, and the All-Savant teams are Savant value against a man's own position. No
   player is featured up there; tapping any player opens his place on all three (savant-cbb.js, places). How each number is built and what it is better at telling you is in the sheet; the claims are tested
   in tools/savant-cbb/lists.mjs. */
/* who is on a list: a position, a class and a conference, each with a menu of its own (Adam, Dec 29, 2026: "position and age should be 2
   separate ones"). Class stands in for age: every man has one, and most have no birthdate on file. Shared by the lists of the Leaders tab,
   the All-Savant teams included, so a pick stays on from one to the next. A pick the season does not have falls back to everyone. */
var CLO=['Fr','So','Jr','Sr','5th','Gr'],CLN=Object.assign({'5th':['5th-year+ player','5th-year+ players','5th-year+']},M.CLASS);
/* S.rcls is 'all', 'left' (a year or more left) or the classes picked, 'Fr+So' (Adam, Dec 30, 2026: "make it so people can select multiple grades") */
function rcSet(){return S.rcls==='all'?null:S.rcls==='left'?['Fr','So','Jr']:S.rcls.split('+');}
function rcKeep(L,have){var k=CLO.filter(function(c){return L&&L.indexOf(c)>=0&&have.indexOf(c)>=0;}).join('+');return !k||k===have.join('+')?'all':k==='Fr+So+Jr'?'left':k;}
function wordList(L,or){return L.length<2?L.join(''):L.slice(0,-1).join(', ')+(or?' or ':' and ')+L[L.length-1];}
function rcName(c){return c==='5th'?'5th year or more':CLN[c][1].charAt(0).toUpperCase()+CLN[c][1].slice(1);}
function rcButton(k){return 'Show '+(k==='all'?'every class':k==='left'?'a year or more left':wordList(k.split('+').map(function(c){return CLN[c][1];})));}
/* the class menu: a sheet with a tick for each class, because a phone's own menu takes one pick or reopens. What was picked is drawn when the sheet closes */
function classPick(have,noPos){
  var L=rcSet()||[],on=S.rcls==='left'&&noPos?'':S.rcls,tick=function(k,t,c){return '<label class="ck"><input type="checkbox" data-rc="'+k+'"'+(c?' checked':'')+'><span>'+t+'</span></label>';},
    t=on==='all'?'Every class':on==='left'?'A year or more left':L.length===1?rcName(L[0]):L.map(function(c){return c==='5th'?'5th+':c;}).join(' + ');
  return '<label class="ctl" for="rcls"><button type="button" class="sel" id="rcls" data-sheet="rclsd" aria-haspopup="dialog" aria-label="Class: '+esc(t)+'">'+esc(t)+'</button></label>'
    +'<dialog class="sheet clsd" id="rclsd" closedby="any" aria-labelledby="rclst" data-have="'+have.join('+')+'" data-was="'+S.rcls+'"><div class="sheeth"><h2 id="rclst">Class</h2><button type="button" class="shx" data-shut aria-label="Close"><svg viewBox="0 0 16 16" aria-hidden="true"><path d="m4 4 8 8M12 4l-8 8"/></svg></button></div><p class="shn">Pick as many as you like.</p><div class="ckl">'
    +tick('all','Every class',S.rcls==='all')+have.map(function(c){return tick(c,rcName(c),L.indexOf(c)>=0);}).join('')+(noPos?'':tick('left','A year or more left',S.rcls==='left'))+'</div><button type="button" class="ckd" data-shut>'+esc(rcButton(S.rcls))+'</button></dialog>';
}
function rcRead(el){return rcKeep(CLO.filter(function(c){var b=el.querySelector('[data-rc="'+c+'"]');return b&&b.checked;}),el.dataset.have.split('+'));}
document.addEventListener('change',function(e){
  var k=e.target.dataset&&e.target.dataset.rc;if(!k)return;
  var el=e.target.closest('dialog'),box=function(c){return el.querySelector('[data-rc="'+c+'"]');},on=e.target.checked;
  if(k==='all'||k==='left')CLO.forEach(function(c){var b=box(c);if(b)b.checked=k==='left'&&on&&['Fr','So','Jr'].indexOf(c)>=0;});
  var now=rcRead(el);box('all').checked=now==='all';if(box('left'))box('left').checked=now==='left';
  el.querySelector('.ckd').textContent=rcButton(now);
});
document.addEventListener('close',function(e){var el=e.target;if(el.id!=='rclsd'||!el.isConnected)return;var k=rcRead(el);if(k!==el.dataset.was){S.rcls=k;S.rmore=null;render();}},true);
/* Starters or the bench (Adam, Dec 31, 2026: "for CBB savant all lists and stat leaderboards as an additional filter"). The rule is the Sixth
   Man award's: a bench player came off the bench in more games than he started. The build counts it from the starting five in every game
   log (scripts/lib/cbb-roles.mjs), {start:{id:[starts, games]}, bench:{...}} a season, or {why} for a season whose box scores leave too many
   starters out. A man in neither is in neither list, and the line over a list says how many. RO: the season on screen's, set as its menu is drawn. Best games goes by
   that night instead (05j-next.js). No file, no menu. */
var RO=null;
function withRoles(sn,p){return Promise.all([p,load('roles/'+sn+'.json').catch(function(){return null;})]).then(function(a){a[0].ro=a[1];return a[0];});}
function roleOn(){return S.rrole==='start'||S.rrole==='bench'?S.rrole:null;}
function inRole(id){var k=roleOn();return !k||!!(RO&&RO[k]&&RO[k][id]);}
function rolePick(has,none){
  if(!has)S.rrole='all';
  return has?pick('rrole','Role',[['all','Starters and bench'],['start','Starters'],['bench','Bench']],roleOn()||'all'):none?pick('rrole','Role',[['all','Starters not on file']],'all'):'';
}
function roleMenu(d){RO=d.ro||null;return rolePick(RO&&RO.start,RO&&RO.why);}
function roleTag(id){var k=roleOn(),x=k&&RO&&RO[k]&&RO[k][id];return x?' · <span class="nw">started '+x[0]+' of '+x[1]+'</span>':'';}
/* end: the full stop, where nothing comes after it */
function roleSay(d,end){
  var k=roleOn();if(!k||!RO||!RO.start)return '';
  var out=d.players.filter(function(p){return p[C.qual]&&!RO.start[p[C.id]]&&!RO.bench[p[C.id]];}).length,was=seasonOver(d.season);
  return '. '+(k==='bench'?'Bench: came off the bench in more games than he started':'Starters: started at least half of his games')+(out?'. '+n0(out)+(out===1?' man is':' men are')+' left out, because too many of '+(out===1?'his':'their')+' box scores '+(was?'didn’t':'don’t')+' name the starters':'')+(end||'');
}
function whoMenus(d,noPos){
  var pos=posIn(d),cf={},cl={};d.players.forEach(function(p){if(!p[C.qual])return;if(p[C.conf])cf[p[C.conf]]=1;if(CLN[clsKey(p)])cl[clsKey(p)]=1;});var have=CLO.filter(function(k){return cl[k];});
  var L=Object.keys(cf).sort(function(a,b){return confName(a,d.season).localeCompare(confName(b,d.season));});
  if(pos.indexOf(S.rpos)<0)S.rpos='all';
  S.rcls=rcKeep(rcSet(),have);
  if(!cf[S.rconf]&&S.rconf!=='mid')S.rconf='all';
  return (noPos?'':pick('rpos','Position',[['all','Every position']].concat(pos.map(function(k){return [k,k+'s'];})),S.rpos))+classPick(have,noPos)+pick('rconf','Conference',[['all','All of D1']].concat(noPos?[]:[['mid','Outside the big leagues']],L.map(function(c){return [c,confName(c,d.season)];})),S.rconf)+roleMenu(d);
}
/* Adam, Dec 30, 2026: "let's just add a freshman toggle to the savant value instead of having an entire section in the riser section" */
function freshSwitch(d){return d.players.some(function(p){return p[C.qual]&&p[C.cls]==='Fr';})?seg('fro',[['0','Everyone'],['1','Freshmen']],S.rcls==='Fr'?'1':S.rcls==='all'?'0':'','Everyone or freshmen'):'';}
document.addEventListener('click',function(e){var b=e.target.closest('[data-fro]');if(b){S.rcls=b.dataset.fro==='1'?'Fr':'all';S.rmore=null;render();}});
function inWho(p){var L=rcSet();return inRole(p[C.id])&&(S.rpos==='all'||p[C.pos]===S.rpos)&&(!L||L.indexOf(clsKey(p))>=0)&&(S.rconf==='all'||(S.rconf==='mid'?REG.high_major.indexOf(String(p[C.conf]))<0:String(p[C.conf])===S.rconf));}
/* the men a pick leaves, in words: "freshman guards", "seniors", "players", "bench guards", "starters" */
function whoWord(n){var L=S.rcls==='left'?null:rcSet(),k=n===1?0:1,ro=roleOn();if(ro==='start'&&!L&&S.rpos==='all')return (k?'starters':'starter')+(S.rcls==='left'?' with a year or more left':'');return (ro==='bench'?'bench ':ro?'starting ':'')+(S.rpos==='all'?(L?wordList(L.map(function(c){return CLN[c][k];}),!k):k?'players':'player'):(L?wordList(L.map(function(c){return CLN[c][2];}),!k)+' ':'')+S.rpos.toLowerCase()+(k?'s':''))+(S.rcls==='left'?' with a year or more left':'');}
/* the line over a list: how many men, and that a cut list keeps the national rank */
function whoLine(n,of,d,over){
  var cut=S.rpos!=='all'||S.rcls!=='all'||S.rconf!=='all'||roleOn(),w=whoWord(n);
  return (cut?n0(n)+' '+(S.rconf==='all'||S.rconf==='mid'?'D1':esc(confName(S.rconf,d.season)))+' '+w+(S.rconf==='mid'?' outside the ACC, Big 12, Big East, Big Ten, Pac-12 and SEC':'')+', ranked nationally':n0(of)+' D1 players')+(over?'':', through '+esc(dateShort(d.through)))+roleSay(d,'.');
}
function whoMeta(p){return esc(tname(p[C.team]))+' · '+esc(p[C.pos]||'No position')+(p[C.cls]?' · '+esc(clsOf(p)):'');}
function moreButton(n,of){return n<of?'<button type="button" class="btn more gls" data-rmore="'+(n+50)+'">Show '+Math.min(50,of-n)+' more</button>':'';}
/* What the glass has behind it: CBB Savant's own mark, two sliders with a blue dot and a red one, drawn across the window. It sits
   outside the view, so the dots can slide when the list changes. (03f-lists.css) */
document.body.insertAdjacentHTML('afterbegin','<div class="gbg" aria-hidden="true"><i></i><b></b><i></i><b></b></div>');
/* One row of a list. o: i (his row in the season file, null if it is not there), id, rk, pic, name, meta, w (bar, 0 to 100), un (games, when unsettled) or small (what else to say of a thin sample), od (his numbers, shown where there is room), v, and href for a row that is not a player. It
   opens on his place on every list. */
var PLACES={};   // season -> function of a row
function listRow(o,sn){
  var thin=o.un!=null?'Unsettled, '+o.un+(o.un===1?' game':' games'):o.small;
  var h='<span class="rn">'+o.rk+'</span>'+o.pic+'<span class="who2"><b>'+esc(o.name)+'</b><small>'+o.meta+'</small>'+(o.w==null?'':'<span class="tk" aria-hidden="true"><i class="'+(thin?'h':'')+'" style="width:'+Math.max(1,Math.min(100,o.w)).toFixed(1)+'%"></i></span>')+(thin?'<small class="uns">'+thin+'</small>':'')+'</span><span class="od">'+(o.od||[]).map(function(x){return '<span>'+x+'</span>';}).join('')+'</span><span class="rv">'+o.v+'</span>';
  return '<li>'+(o.i==null||!PLACES[sn]?'<a class="lr" href="'+(o.href||'#player-'+esc(o.id)+'/'+esc(sn))+'">'+h+'</a>':'<details data-place="'+o.i+'" data-sn="'+esc(sn)+'"><summary class="lr">'+h+'</summary><div class="plc"></div></details>')+'</li>';
}
/* The panel a list is drawn in. Browsers stop blurring behind a sheet taller than a few screens, so the glass is a lens the size of the
   window that stays in view inside the panel (03f-lists.css). */
function listPanel(head,rows,cls){return '<section class="lst"><div class="lens" aria-hidden="true"><i></i></div>'+head+(rows.length?'<ol class="prk'+(cls?' '+cls:'')+'">'+rows.join('')+'</ol>':'')+'</section>';}
function placeCard(sn,i){
  var d=PLACES[sn].doc,x=PLACES[sn](i),p=d.players[i],r=x.rating,t=x.top,V=d.values,cur=+document.body.dataset.list,ms=V.min_share&&V.min_share.r[i];
  var pos=String(p[C.pos]||'').toLowerCase(),q=x.pos,R=[['Player rating',r&&r.rank,r?sg(V.prtg.r[i])+' per 100 possessions: offense '+sg(V.prtg_o.r[i])+', defense '+sg(V.prtg_d.r[i]):M.ok(ms)&&ms<M.RATED_SHARE?'Under half his team’s minutes':'No rating this season'],
    ['Savant value',t&&t.rank,t?num(t.total)+' points over an average D1 player, in '+n0(t.poss)+' possessions':'Too few minutes to be ranked'],
    ['Among '+(pos||'hi')+'s',q&&q.posRank,q?num(q.total)+' points over an average D1 '+pos:'Too few minutes to be ranked']];
  if(!pos)R.pop();
  return '<p class="plh">Further right is higher on that list'+(M.ok(ms)?'. He '+(seasonOver(sn)?'played ':'plays ')+Math.round(ms)+'% of his team’s minutes.':'')+'</p><div class="pls">'+R.map(function(a,k){
    return '<div class="pl1'+(k===cur?' on':'')+'"><span>'+a[0]+'</span><i aria-hidden="true">'+(a[1]?'<u style="left:'+(100*M.slide(a[1])).toFixed(1)+'%"></u>':'')+'</i><b>'+(a[1]?ord(a[1]):'Not ranked')+'</b><small>'+a[2]+'</small></div>';}).join('')
    +'<div class="plx" aria-hidden="true"><i><span>1,000th</span><span>100th</span><span>10th</span><span>1st</span></i></div></div><a class="cap" href="#player-'+esc(p[C.id])+'/'+esc(sn)+'">'+esc(p[C.name])+'’s full page</a>';
}
function placesOf(sn,d){PLACES[sn]=d&&d.values.prtg?M.places(d):null;if(PLACES[sn])PLACES[sn].doc=d;}
/* filled when it is first opened, before it opens, so it slides to its full height */
function fillPlace(el){var b=el.querySelector('.plc');if(b&&!b.firstChild)b.innerHTML=placeCard(el.dataset.sn,+el.dataset.place);}
document.addEventListener('click',function(e){var s=e.target.closest('details[data-place]>summary');if(s)fillPlace(s.parentNode);});
document.addEventListener('toggle',function(e){if(e.target.matches('details[data-place]'))fillPlace(e.target);},true);
function howSheet(sn){
  var floor=sn>='2024-25',W=TABS.leaders.slice(0,3),k=seasonOver(sn)?4:2,R=[['Built from','His box score, adjusted for opponents. Then how strong his team is, his role, recruiting stars and position'+(floor?', and what his lineups did beyond that':'')+'.','The player rating with recruiting stars taken out, times how much he’s played.'],
    ['Playing time','Per possession, so minutes don’t help him.','Adds up all season. A game he misses earns nothing.'],
    ['Use it for','Who’s better right now, and how good a team will be. Add up its players and it calls next season’s games closer than points per game does.','Who had the best season. No votes go into it, and its top 15 each year still holds more than half of the AP’s All-Americans since 2009-10.']];
  return '<dialog class="sheet" id="how" closedby="any" aria-labelledby="howt"><div class="sheeth"><h2 id="howt">Three lists, three questions</h2><button type="button" class="shx" data-shut aria-label="Close"><svg viewBox="0 0 16 16" aria-hidden="true"><path d="m4 4 8 8M12 4l-8 8"/></svg></button></div>'
    +'<ul class="shq">'+W.map(function(l){return '<li><small>'+l[1]+'</small><b>'+l[k]+'</b><span>'+l[k+1]+'</span></li>';}).join('')+'</ul>'
    +'<h3>The numbers behind them</h3><table class="wayt"><thead><tr><td></td><th scope="col">Player rating<small>looks ahead</small></th><th scope="col">Savant value<small>looks back</small></th></tr></thead><tbody>'+R.map(function(r){return '<tr><th scope="row">'+r[0]+'</th><td>'+r[1]+'</td><td>'+r[2]+'</td></tr>';}).join('')+'</tbody></table>'
    +'<p class="shn">The All-Savant teams use Savant value too, counted from the average man at his own position instead of the average D1 player. A center starts ahead of a wing on the first two lists; here he doesn’t.</p><p class="shn">Both numbers are points against an average D1 player, and both are the model’s view, not a verdict.</p></dialog>';
}
/* the sheet slides away before it closes, on browsers that cannot animate a closing dialog themselves too */
function shut(el){
  if(!el.open||el.dataset.closing!=null)return;
  el.dataset.closing='';
  setTimeout(function(){delete el.dataset.closing;if(el.open)el.close();},matchMedia('(prefers-reduced-motion:reduce)').matches?0:260);
}
document.addEventListener('click',function(e){
  var b=e.target.closest('[data-sheet]');
  if(b){var el=document.getElementById(b.dataset.sheet);if(el&&!el.open)el.showModal();return;}
  if(e.target.closest('[data-shut]')){shut(e.target.closest('dialog'));return;}
  if(e.target.matches('dialog.sheet')&&!('closedBy' in HTMLDialogElement.prototype)){   // a tap outside it, where closedby is not supported (Safari)
    var r=e.target.getBoundingClientRect();
    if(e.clientY<r.top||e.clientY>r.bottom||e.clientX<r.left||e.clientX>r.right)shut(e.target);
  }
});
/* the top of a list: what the number is, who is in it, the season beside them, and the menus that cut it on a row of their own */
function pick(id,label,opts,v){return '<label class="ctl" for="'+id+'"><span class="vh">'+label+'</span><select class="sel" id="'+id+'">'+opts.map(function(o){return '<option value="'+esc(o[0])+'"'+(o[0]===v?' selected':'')+'>'+esc(o[1])+'</option>';}).join('')+'</select></label>';}
function seasonPick(id,list,v){return pick(id,'Season',list.map(function(x){return [x,x];}),v);}
function allSeasons(){return IDX.seasons.map(function(x){return x.season;}).reverse();}
/* title: words, or a menu's own options where the title is the thing to pick (by: its id, label and value) */
function listHead(title,sub,sn,menus,by){
  return '<div class="lh"><div>'+(Array.isArray(title)?bigPick(by[0],by[1],title.map(function(o){return '<option value="'+esc(o[0])+'"'+(o[0]===by[2]?' selected':'')+'>'+esc(o[1])+'</option>';}).join('')):'<h2>'+title+'</h2>')+(sub?'<p>'+sub+'</p>':'')+'</div><div class="lhm">'+seasonPick('hseason',allSeasons(),sn)+'</div></div>'+(menus?'<div class="flt">'+menus+'</div>':'');
}
function bigPick(id,label,opts){return '<label class="ctl big" for="'+id+'"><span class="vh">'+label+'</span><select class="sel" id="'+id+'">'+opts+'</select></label>';}
/* ---------- small print ---------- */
/* How a number was counted, where it comes from and what it takes to settle are worth having and not worth reading twice, so a card
   keeps them behind the i beside its title. What a reader must not miss stays out (class keep): a small sample, a stat not tracked,
   the pool the percentiles are ranked in. The Predictions pages do their own. */
var NOTES={};   // the cards a reader has opened, by title
/* the first thing the i shows: the card in one bold line (Adam, Dec 30, 2026: "a bold, one line answer to the question at the top"). By the start of its title. */
var IN1=[
  ['Percentiles','How he ranks among D1 players at his position. 99 is the best and 50 is the middle.'],
  ['What his rating is made of','Where the points in his player rating come from. Added together, they make the rating.'],
  ['On and off the floor','One season of this is mostly luck, so don’t judge him by it.'],
  ['Profile','Who he is, with his age on February 1 of that season.'],
  ['Accolades','What he has won. Ours go by the numbers, the AP’s by votes.'],
  ['Lineup spots','Our best guess at the positions he really plays, from who is out there with him.'],
  ['Splits','How he does in different kinds of games. Most splits are too few games to lean on.'],
  ['Game log','Every game he played, with the ones against non-D1 teams marked.'],
  ['Shot chart: where','Where he shoots from, and whether he makes more or fewer than D1 does from there.'],
  ['Shot chart, shot clock','Where and when he shoots, and how he does late in close games.'],
  ['Shot clock','How well he shoots early, midway and late in a possession.'],
  ['Clutch and after','How he does late in close games and right after a timeout. Usually it’s a small sample.'],
  ['Season by season','His whole college career, a row a season. The small number is where he ranked.'],
  ['Nearest players','The players his numbers look most like, at about the same age. It isn’t a forecast.'],
  ['Coaches who used','Coaches who have used players like him. It doesn’t say he would play better for them.'],
  ['What changed since','Which parts of his game moved his rating up or down since that season.'],
  ['Where does the','Each man’s share of the team’s rating: how good he is, times how much he plays.'],
  ['Roster','Who plays, how good he is, and how much he has added this season.'],
  ['Results','How their latest games went.'],
  ['Who do they slow down','The redder the square, the harder a night that position has against them.'],
  ['Who beats them','The positions that have scored more than usual against them so far, and the best nights anyone has had.'],
  ['Four factors','The four things that win games, for them and for the teams they play.'],
  ['Play context','How well they score and defend, by how the possession started.'],
  ['Team shot chart','Where they shoot from, and whether they make more or fewer than D1 does from there.'],
  ['Most-used lineups','The groups that play together most, and how much they outscore the other team by.'],
  ['Pairs','How the team does with both men out there, pulled toward its average when they have played little.'],
  ['With / Without','How the team does with the players you pick, and without them.'],
  ['Who assists whom','Which players set each other up, and how many points it has been worth.'],
  ['Rotation map','When each man is usually on the floor, minute by minute.']
];
function in1(t){var r=IN1.filter(function(x){return t.indexOf(x[0])===0;})[0];return r?r[1]:'';}
function tuck(root){
  root.querySelectorAll('section.card').forEach(function(c){
    var h=c.querySelector('.hd>h2'),n=0;if(!h)return;
    c.querySelectorAll('.ctxnote,.pool-n,.hd>span.meta,p.meta,.pl>small,h3>small,.tbl td:first-child small').forEach(function(x){
      if(x.classList.contains('keep')||x.closest('details:not(.prx),.exp')||(x.tagName==='SMALL'&&!x.closest('.pl')&&x.textContent.length<15)||/^CONTEXT/.test(x.textContent))return;
      x.classList.add('fine');n++;
    });
    if(!n)return;
    var k=h.textContent,on=!!NOTES[k];c.classList.toggle('notes',on);
    h.insertAdjacentHTML('afterend','<button type="button" class="ib" data-notes="'+esc(k)+'" aria-expanded="'+on+'" aria-label="About these numbers: '+esc(k)+'"><wce-i>i</wce-i></button>');
    if(in1(k))h.nextSibling.insertAdjacentHTML('afterend','<p class="fine in1">'+esc(in1(k))+'</p>');
  });
}
document.addEventListener('click',function(e){
  var b=e.target.closest('[data-notes]');if(!b)return;
  var on=NOTES[b.dataset.notes]=!NOTES[b.dataset.notes];b.setAttribute('aria-expanded',on);b.closest('.card').classList.toggle('notes',on);
});
