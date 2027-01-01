(function(){
'use strict';
var M=window.SavantCBB,C=M.COL,$=function(s){return document.querySelector(s);};
var API='/cbb/',cache={},REG,IDX,SEARCH,LINKS={},BYK={},TEAMS={};
var S={rotPrev:false,season:null,pool:'pos',adj:true,gt:false,per:70,lstat:'pts',lmin:null,rpos:'all',rcls:'all',rconf:'all',rrole:'all',tsort:null,tview:{},tconf:'all',tmore:false,tab5:'5',tshot:'own',splitTab:'site',wwA:null,wwOn:[],wwOff:[],cmp:null,lastP:null,lastT:null};
function esc(s){return String(s==null?'':s).replace(/[&<>"]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c];});}
function ord(n){var s=['th','st','nd','rd'],v=n%100;return n+(s[(v-20)%10]||s[v]||s[0]);}
function sg(v,d){d=d==null?1:d;if(v==null||!isFinite(v))return '—';if(Math.abs(v)<0.5*Math.pow(10,-d))return (0).toFixed(d);return (v>=0?'+':'−')+Math.abs(v).toFixed(d);}
/* B321: the seasons on box scores alone keep player lines only where they add up to the final */
// B533: how many of a team's D1 games had usable play-by-play, where that is not all of them. `what` names the part that rests on them.
function pbpOf(r,what){var n=r&&r.pbpg,g=r&&r.gp;return n==null||!g||n>=g?'':(what?' · '+what+' from ':': ')+n+' of '+g+(what?' games, the ones with full play-by-play':' games')+(n<g/2?' (small sample)':'');}
function short(T){var b=T.box_games;return b&&b[0]<b[1]?' · Player lines on file for '+b[0]+' of the team’s '+b[1]+' games: ESPN’s box scores for the rest are incomplete, and those games are in no player’s numbers.':'';}
/* B331: a game ESPN has only this team's box for */
function oneBox(T,g){return (T.one_box||[]).indexOf(g.gid)>=0;}
function num(v,d){return v==null||!isFinite(v)?'—':(+v).toFixed(d==null?1:d);}
function ini(n){return String(n||'').split(/[\s-]+/).map(function(w){return w.charAt(0);}).join('').toUpperCase().slice(0,3);}
/* An adjusted value with no raw value is no value: no attempts, so no number, no percentile and no place in a pool. The
   seasons finished before Dec 2026 still hold them until each is rebuilt (B224: Edey 2023-24, 34.1% from three on none). */
function noGhosts(d){var V=d&&d.values||{};Object.keys(V).forEach(function(k){var v=V[k];[['r','a'],['rg','ag']].forEach(function(s){var r=v[s[0]],a=v[s[1]];if(r&&a)for(var i=0;i<a.length;i++)if(r[i]==null)a[i]=null;});});return d;}
/* His class as a reader sees it. The source stops at Senior and a finished season says Gr for everybody past his fourth year, so years/<season>.json
   names the men whose own record proves which year it is (pipeline/college/class_years.py, B619): "5th year", "6th year" (Adam, Dec 30, 2026: "Sure if we're
   100% certain on the grades"). The rest keep the label they have. Only the word and the class menu read it: percentile pools and numbers go by p[C.cls]. */
function markYears(d,Y){var m=Y&&Y.men;if(m)d.players.forEach(function(p){var n=m[p[C.id]];if(n&&(p[C.cls]==='Sr'||p[C.cls]==='Gr'))p.nth=n;});return d;}
function clsOf(p,long){return p.nth?ord(p.nth)+' year':long?CLS2[p[C.cls]]||'':p[C.cls];}
function clsKey(p){return p.nth?'5th':p[C.cls];}
/* nine men whose only photo at ESPN is from a coaching or staff job years later (looked at one by one, Jan 1, 2027: every photo of a man who
   left college by 2017-18): they get their team's logo, like anyone without a college photo */
var STAFF={31709:1,32493:1,31989:1,40973:1,37526:1,42250:1,56434:1,66724:1,66866:1};
function noStaff(d){if(d&&d.players)d.players.forEach(function(p){if(STAFF[p[C.id]])p[C.head]=0;});return d;}
function load(p,low){if(!cache[p]){var sn=/^s\/(.*)$/.exec(p);cache[p]=Promise.all([(window.wceLoad?wceLoad.fetch:fetch)(API+p,low?{priority:'low'}:undefined).then(function(r){if(!r.ok)throw new Error(p+': '+r.status);return r.json();}),sn?load('years/'+sn[1],low).catch(function(){return null;}):null]).then(function(a){var d=a[0];if(sn)noStaff(d);return sn?M.withSeasonValue(noGhosts(markYears(d,a[1]))):/^teams\//.test(p)?M.withMarketGap(d):p==='registry.json'?M.withValueWords(d):d;}).catch(function(e){delete cache[p];throw e;});}return cache[p];}
function cssv(n){return getComputedStyle(document.documentElement).getPropertyValue(n).trim();}
var SC={};function readScale(){SC={lo:cssv('--lo'),mid:cssv('--mid'),hi:cssv('--hi')};}
function hex(h){h=h.replace('#','');return [parseInt(h.slice(0,2),16),parseInt(h.slice(2,4),16),parseInt(h.slice(4,6),16)];}
function col(p){var a=hex(SC.lo),m=hex(SC.mid),b=hex(SC.hi),x,y,t;if(p<=50){x=a;y=m;t=p/50;}else{x=m;y=b;t=(p-50)/50;}return 'rgb('+x.map(function(c,i){return Math.round(c+(y[i]-c)*t);}).join(',')+')';}
function inkOn(c){var v=c.match(/\d+/g).map(Number),L=(0.2126*v[0]+0.7152*v[1]+0.0722*v[2])/255;return L>0.55?'#111214':'#FFFFFF';}
var CONF={1:'America East',2:'ACC',3:'A-10',4:'Big East',5:'Big Sky',6:'Big South',7:'Big Ten',8:'Big 12',9:'Big West',10:'CAA',11:'CUSA',12:'Ivy',13:'MAAC',14:'MAC',16:'MEAC',18:'MVC',19:'NEC',20:'OVC',21:'Pac-12',22:'Patriot',23:'SEC',24:'SoCon',25:'Southland',26:'SWAC',27:'Sun Belt',29:'WCC',30:'WAC',44:'Mountain West',45:'Horizon',46:'ASUN',49:'Summit',57:'Great West',62:'American'};
/* two leagues took new names on July 1, 2026: the Metro (MAAC) and the United Athletic (WAC) */
var CONF27={13:'Metro',30:'UAC'};
function confName(id,sn){return ((sn||S.season)>='2026-27'&&CONF27[id])||CONF[id]||'Independent';}
function tname(id){return (TEAMS[id]&&TEAMS[id].name)||'Non-D1';}
function own(t){return /['’]s$/.test(t)?t:t+'’s';}   // St. John's, not St. John's’s
function teamLink(id){var t=TEAMS[id];if(!t)return '<span class="pos">Non-D1 opponent</span>';return '<a href="#team-'+id+'"><span class="sw" style="background:#'+esc(t.color||'8B9099')+'"></span>'+esc(t.name)+'</a>';}
function loadCB(p){var k='cbcs:'+p;if(!cache[k])cache[k]=(window.wceLoad?wceLoad.fetch:fetch)('/cbcs/'+p).then(function(r){if(!r.ok)throw new Error(p+': '+r.status);return r.json();}).catch(function(e){delete cache[k];throw e;});return cache[k];}
var CBCS='/cbb-coaching-savant#c=';
function playerLink(id,name){return '<a href="#player-'+esc(id)+'">'+esc(name)+'</a>';}
/* his college photo; with none on file, or one that fails to load, his team's logo (teamMark, 05d-ratings.js) */
function head(p){return p[C.head]?'<img class="hs" alt="" width="64" height="64" loading="lazy" src="https://a.espncdn.com/i/headshots/mens-college-basketball/players/full/'+esc(p[C.id])+'.png" data-t="'+esc(p[C.team])+'">':teamMark(p[C.team]);}
function statOf(k){return BYK[k];}
function seg(attr,opts,v,label){return '<span class="seg" role="group" aria-label="'+esc(label)+'">'+opts.map(function(o){return '<button type="button" data-'+attr+'="'+o[0]+'" aria-pressed="'+(String(o[0])===String(v))+'">'+esc(o[1])+'</button>';}).join('')+'</span>';}
function legend(){return '<div class="legend"><span>Poor<i class="grad"></i>Elite</span><span><i class="lgk"></i>Before adjusting for opponents</span><span><i class="lgh"></i>Small sample</span><span><i class="lgdm"></i>Likely to settle<wce-why k="cbb.settle"></wce-why></span></div>';}
function empty(msg){return '<p class="empty">'+esc(msg)+'</p>';}
function dateShort(d){var m=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'],p=String(d).split('-');var a=p.length===3?p.slice(1):p;return m[+a[0]-1]+' '+(+a[1]);}

/* ---------- bars: same as the prototype and NBA Savant ---------- */
function bar(r,label,size,who){
  var a=r.pct,raw=(r.raw!=null&&r.raw!==a)?r.raw:null,lp=r.settling?r.likelyPct:null,c=col(a),s=statOf(r.key);
  var lab=(who?who+', ':'')+label+': '+ord(a)+' percentile'+(raw!=null?' after adjusting for opponents, '+ord(raw)+' before':'')+(lp!=null?'; small sample, likely to settle near the '+ord(lp):'');
  var h='<span class="bar'+(size?' '+size:'')+'" role="img" aria-label="'+esc(lab)+'"><i class="g" style="left:25%"></i><i class="g" style="left:50%"></i><i class="g" style="left:75%"></i><i class="f'+(r.settling?' h':'')+'" style="width:'+a+'%;background-color:'+c+'"></i>';
  if(raw!=null)h+='<i class="k" style="left:'+raw+'%"></i>';
  if(lp!=null)h+='<i class="d" style="left:'+lp+'%"></i>';
  if(a>=(/rob/.test(size)?70:size?80:84)){var e=a;[raw,lp].forEach(function(x){if(x!=null&&x<a&&a-x<9)e=Math.min(e,x);});h+='<i class="n" style="right:calc('+(100-e)+'% + 6px);color:'+(r.settling?'var(--text)':inkOn(c))+'">'+a+'</i>';}
  else{var o=a;[raw,lp].forEach(function(x){if(x!=null&&x>=a&&x-a<10)o=Math.max(o,x);});h+='<i class="n" style="left:calc('+o+'% + 7px)">'+a+'</i>';}
  return h+'</span>';
}
function prow(r){
  var s=statOf(r.key),l='<span class="xn">'+esc(s.label)+'</span><wce-why k="cbb.'+r.key+'"></wce-why>';
  if(!r.tracked)return exRow(r.key,'pr off','<div class="pl">'+l+'</div><span class="bar none">'+esc(r.reason==='no value'?'no value this season':r.reason)+'</span><div class="pv">—</div>');
  if(r.low)return exRow(r.key,'pr off','<div class="pl">'+l+'</div><span class="bar none">low sample, '+esc(r.n==null?0:r.n)+' '+esc(s.floor_unit||'possessions in the pool')+'</span><div class="pv">'+esc(r.shown)+'</div>');
  var sm=r.settling?'<small>'+(s.lower?'Lower is better. ':'')+'Likely to settle at '+esc(r.likelyShown)+'</small>':(s.lower?'<small>Lower is better</small>':(r.early?'<small class="keep">Early</small>':''));
  /* B113: both samples of on/off; B114: a toggle that cannot move this stat says so */
  if(r.sides&&s.sample==='oo_n')sm+='<small>'+esc(r.sides.on==null?0:r.sides.on)+' possessions on the floor, '+esc(r.sides.off==null?0:r.sides.off)+' off</small>';
  if(r.fixed&&r.fixed.gt&&S.gt!==(r.fixed.gt==='in'))sm+='<small>Garbage time always '+r.fixed.gt+' for this stat</small>';
  if(s.pool==='all'&&S.pool!=='all')sm+='<small>Always against all of D1</small>';
  return exRow(r.key,'pr'+(r.settling?' settle':''),'<div class="pl">'+l+sm+'</div>'+bar(r,s.label)+'<div class="pv">'+esc(r.shown)+'</div>');
}

/* ---------- home ---------- */
/* The front page (Adam, Dec 29, 2026: the live one's top teams, RAPM leaders and first team, with our own numbers in them). Each card
   is a taste of the page it opens, and says in a line what its number is. */
function homeCard(title,href,all,rows,none,sub){return '<section class="lst"><div class="lens" aria-hidden="true"><i></i></div>'+homeTop(title,href,all,sub)+(rows.length?'<ol class="prk">'+rows.join('')+'</ol>':empty(none))+'</section>';}
function homeTop(title,href,all,sub){return '<div class="lh"><div><h2>'+title+'</h2>'+(sub?'<p>'+sub+'</p>':'')+'</div><a class="cap" href="'+href+'">'+all+'</a></div>';}
function vHome(){
  var sn=S.season,now=sn===IDX.current;
  return Promise.all([load('s/'+sn+'.json'),load('teams/'+sn+'.json'),now?load('predictions/now.json').catch(function(){return null;}):null]).then(function(a){
    var d=a[0],tb=a[1],P=d.players,c=d.values.prtg&&d.values.prtg.r,st=statOf('prtg'),T=M.topSeasons(d,6),AA=aaOf(d),over=seasonOver(sn),best=[],far=over?'':' so far';
    document.body.dataset.list=0;PLACES[sn]=null;   // a row here opens the player's page
    if(c){P.forEach(function(p,i){if(M.rated(d,i,'prtg'))best.push(i);});best.sort(function(x,y){return c[y]-c[x]||(String(P[x][C.id])<String(P[y][C.id])?-1:1);});}
    var man=function(i,k,w,v,un){var p=P[i];return listRow({id:p[C.id],rk:k,pic:photo(p),name:p[C.name],meta:whoMeta(p),w:w,un:un===undefined?M.unsettled(d,st,i):un,v:v},sn);};
    var t1=tb.teams[0],m1=T&&T.rows[0],lead=(t1?'<b>'+esc(t1.name)+'</b> '+(over?'finished':'is')+' No. 1 in our ratings'+(m1?', and ':'.'):'')+(m1?'<b>'+esc(P[m1.i][C.name])+'</b> '+(over?'had':'is having')+' the best season.':'');
    var h='<div class="ap wide"><header class="lhd gls"><h1>Men’s college basketball</h1><p>'+lead+' '+(over?esc(sn)+', the full season.':'Through '+esc(dateShort(d.through))+'.')+'</p><div class="lhb">'+seasonPick('hseason',allSeasons(),sn)+'</div></header>';
    if(earlyNote(sn))h+='<p class="pool-n keep">'+esc(earlyNote(sn))+'</p>';
    /* the teams, by our own rating */
    var cols=['net','adjo','adjd','sos'],at={};cols.forEach(function(k){at[k]=teamPlaces(tb,k);});
    h+='<div class="hg"><section class="lst"><div class="lens" aria-hidden="true"><i></i></div>'+homeTop('Top teams','#teams','Every team','Per 100 possessions, opponent adjusted. Schedule: their opponents’ average net')+(tb.teams.length?teamTable(tb,sn,tb.teams.slice(0,8),cols,{at:at,k:'net'}):empty('No teams yet.'))+'</section>'
      +homeCard('Savant value'+far,'#savant-value','Full list',T?T.rows.map(function(x){return man(x.i,x.rank,100*x.total/T.rows[0].total,num(x.total));}):[],'Savant value comes with this season’s next update.','Points added over an average D1 player')+'</div>';
    if(AA&&AA.national[0].length)h+='<section class="lst five"><div class="lens" aria-hidden="true"><i></i></div>'+homeTop('All-Savant 1st team'+far,'#all-savant','All the teams','Savant value over an average player at the same position. No votes')+'<div class="ast-row">'+AA.national[0].map(function(r){return aaCard(d,r,sn,M.playerOfYear(d));}).join('')+'</div></section>';
    /* RAPM where a season tracks it, or the box score's own estimate of it */
    var rk=(d.values.rapm&&d.values.rapm.r||[]).some(M.ok)?'rapm':'bi',rs=statOf(rk),R=leaderIds(d,rs,leaderMin(sn)),rv=M.column(d,rk,{adj:S.adj,gt:S.gt})||[];
    h+='<div class="hg">'+homeCard('Player ratings (predictive)','#ratings','Full list',best.slice(0,5).map(function(i,k){return man(i,k+1,100*c[i]/c[best[0]],sg(c[i]));}),'Player ratings come with this season’s next update.','Per 100 possessions, opponent adjusted. Our best guess at '+(over?'what came next':'what’s next'))
      +homeCard(rk==='rapm'?'RAPM leaders':'Box impact leaders','#leaders/'+rk,'Full list',R.slice(0,5).map(function(i,k){return man(i,k+1,100*rv[i]/rv[R[0]],esc(M.display(rs,rv[i],S.per)),null);}),'Nobody has played enough yet.',rk==='rapm'?'What his team gains per 100 possessions with him on, the other nine accounted for':'The box score’s read of his impact. RAPM starts in 2024-25')
      +(now?homeNext(a[2]):'')+'</div></div>';
    return {html:h,cur:'home'};
  });
}

/* a man's game log, by name (ix: his row in the team's file) */
function logOf(T,ix){return (T.log[String(ix)]||[]).map(function(g){return {gid:g[0],date:dateShort(g[1]),opp:g[2],home:g[3],neutral:g[4],pf:g[5],pa:g[6],min:g[7],pts:g[8],fgm:g[9],fga:g[10],m3:g[11],a3:g[12],ftm:g[13],fta:g[14],reb:g[15],ast:g[16],tov:g[17],stl:g[18],blk:g[19],pfl:g[20],start:g[21],nd:g[22],post:g[23]};});}
/* ---------- player ---------- */
/* over: the title game is on file, or a newer season is */
function seasonOver(sn){var e=(IDX&&IDX.seasons.filter(function(x){return x.season===sn;})[0])||{};return e.final!=null?!!e.final:!!IDX&&sn!==IDX.current;}
function statRows(d,i,o){var R={};REG.stats.forEach(function(s){R[s.key]=M.row(d,REG,s,i,o);R[s.key].early=s.key.indexOf('rapm')===0&&!seasonOver(d.season);});return R;}
var ZONES=[['rim','At the rim','n_rim','rim_fg',250,64],['pnt','In the paint','n_pnt','pnt_fg',250,176],['mid','Mid-range','n_mid','mid_fg',392,176],['c3','Corner three','n_c3','c3_fg',46,64],['ab3','Above the break','n_ab3','ab3_fg',250,336]];
function court(zs,season,label){
  var old=season<'2019-20',R=old?207.5:221,sv='<svg class="court" viewBox="0 0 500 470" role="img" aria-label="'+esc(label)+'"><rect class="cbg" x="0" y="0" width="500" height="470"/><g class="ln"><rect x="1" y="1" width="498" height="468"/><rect x="190" y="1" width="120" height="189"/><circle cx="250" cy="190" r="60"/><path d="M'+(250-R+5)+' 1 L'+(250-R+5)+' 98.7 A'+R+' '+R+' 0 0 0 '+(250+R-5)+' 98.7 L'+(250+R-5)+' 1"/><path d="M210 52 A40 40 0 0 0 290 52"/><line x1="220" y1="40" x2="280" y2="40"/><circle cx="250" cy="52" r="7.5"/><path d="M190 469 A60 60 0 0 1 310 469"/></g>';
  zs.forEach(function(z){if(z.pct==null)return;var c=col(z.pct),r=Math.sqrt(z.freq)*7+9;sv+='<circle class="zb" cx="'+z.x+'" cy="'+z.y+'" r="'+r.toFixed(1)+'" fill="'+c+'"/><text class="zt" x="'+z.x+'" y="'+(z.y+5)+'" text-anchor="middle" fill="'+inkOn(c)+'">'+z.pct+'</text>';});
  return sv+'</svg>';
}
function chartPts(rows,W){
  var sm=W<520,H=sm?190:230,l=30,rp=sm?60:66,tp=30,bp=26,n=rows.length,mx=Math.max.apply(null,rows.map(function(r){return r.pts;}).concat([9])),top=Math.max(10,Math.ceil((mx+1)/10)*10),ih=H-tp-bp,iw=W-l-rp,bw=iw/n;
  function y(v){return tp+ih-(v/top)*ih;}
  var avg=rows.reduce(function(a,r){return a+r.pts;},0)/n;
  var s='<svg class="gl" width="'+W+'" height="'+H+'" viewBox="0 0 '+W+' '+H+'" role="img" aria-label="Points in each of '+n+' games; average '+avg.toFixed(1)+'">';
  for(var v=10;v<=top;v+=10)s+='<line class="gr" x1="'+l+'" x2="'+(W-rp)+'" y1="'+y(v)+'" y2="'+y(v)+'"/>';
  for(v=0;v<=top;v+=10)s+='<text class="tk" x="'+(l-8)+'" y="'+(y(v)+4)+'" text-anchor="end">'+v+'</text>';
  rows.forEach(function(r,i){var x=l+i*bw+bw*0.18,w=bw*0.64,hh=(r.pts/top)*ih;s+='<rect class="b'+(i>=n-5?' now':'')+'" x="'+x.toFixed(1)+'" y="'+(tp+ih-hh).toFixed(1)+'" width="'+w.toFixed(1)+'" height="'+hh.toFixed(1)+'"><title>'+esc(r.date+': '+r.pts+' points vs '+tname(r.opp))+'</title></rect>';});
  var ln=rows.map(function(r,i){var a=rows.slice(Math.max(0,i-4),i+1),m=a.reduce(function(x,q){return x+q.pts;},0)/a.length;return (l+i*bw+bw/2).toFixed(1)+','+y(m).toFixed(1);}).join(' ');
  if(n>=5)s+='<polyline class="roll" points="'+ln+'"/>';
  s+='<line class="base" x1="'+l+'" x2="'+(W-rp)+'" y1="'+y(0)+'" y2="'+y(0)+'"/>';
  var lm='';rows.forEach(function(r,i){var m=r.date.split(' ')[0];if(m!==lm){lm=m;s+='<text class="tk" x="'+(l+i*bw+bw*0.18).toFixed(1)+'" y="'+(H-6)+'">'+m+'</text>';}});
  var ya=y(avg);s+='<line class="ref" x1="'+l+'" x2="'+(W-rp)+'" y1="'+ya.toFixed(1)+'" y2="'+ya.toFixed(1)+'"/><text class="tk" x="'+(W-rp+6)+'" y="'+(ya+4).toFixed(1)+'">Avg '+avg.toFixed(1)+'</text>';
  var hi=rows.reduce(function(a,b){return b.pts>a.pts?b:a;}),hiI=rows.indexOf(hi),hx=l+hiI*bw+bw/2,anc=hiI>n*0.7?'end':hiI<n*0.3?'start':'middle';
  s+='<line class="lead" x1="'+hx.toFixed(1)+'" x2="'+hx.toFixed(1)+'" y1="17" y2="'+(y(hi.pts)-3).toFixed(1)+'"/><text class="ann" x="'+hx.toFixed(1)+'" y="12" text-anchor="'+anc+'">'+(sm?'High: '+hi.pts:'Season high: '+hi.pts+', '+hi.date)+'</text>';
  /* the whole column is the target, so a two-point night can be tapped too */
  rows.forEach(function(r,i){s+='<rect class="hit" data-gc="'+esc(r.gid)+'" x="'+(l+i*bw).toFixed(1)+'" y="'+tp+'" width="'+bw.toFixed(1)+'" height="'+ih+'"><title>'+esc(r.date+': '+r.pts+' points vs '+tname(r.opp))+'</title></rect>';});
  return s+'</svg>';
}

/* ---------- play context (from 2025-26) and rotation maps (from 2023-24) ----------
   Files: ctx/<season>/<team>.json and ctx/<season>/league.json, computed by WCE from ESPN
   play-by-play. Garbage time is out of all of it. Bins are 2 ft squares: col = floor(x/2), x
   0-50 ft sideline to sideline with the basket at 25; row = floor((y+2)/2), y = feet from the
   basket toward half court. */
var CTX_FROM='2025-26',ROT_FROM='2023-24',SRC='ESPN play-by-play, computed by WCE';
var ARC3=22+1.75/12,CRN3=21+7.75/12,BRK3=Math.sqrt(ARC3*ARC3-CRN3*CRN3);   // men's line since 2019-20; the arc meets the corner line 4.7 ft up
var AREAS=[['rim','At the rim','within 4 ft'],['pnt','Rest of the paint','in the lane'],['smid','Short mid-range','under 16 ft'],['lmid','Long two','16 ft and out'],['lc3','Left corner three','as drawn'],['rc3','Right corner three','as drawn'],['ab3','Above-the-break three','']];
var CLOCK=[['early','Early','0-10 s'],['mid','Middle','10-20 s'],['late','Late','20+ s']];
var STARTS=[['made','After a made basket'],['dreb','After a defensive rebound'],['steal','After a steal'],['tov','After a dead-ball turnover'],['ft','After a made last free throw'],['period','Start of a period']];
function ctxOf(sn){var s=IDX.seasons.filter(function(x){return x.season===sn;})[0];return (s&&s.context)||null;}
function loadCtx(sn,team){
  var k=ctxOf(sn);if(!k||!team)return Promise.resolve(null);
  return Promise.all([load('ctx/'+sn+'/'+team+'.json').catch(function(){return null;}),k==='full'?load('ctx/'+sn+'/league.json').catch(function(){return null;}):null]).then(function(a){return a[0]?{doc:a[0],lg:a[1],kind:k&&a[0].pbp&&a[1]?'full':'rotation'}:null;});
}
function clamp(v,a,b){return Math.max(a,Math.min(b,v));}
function pc0(v){return v==null||!isFinite(v)?'—':Math.round(v*100)+'%';}
function pc1(v){return v==null||!isFinite(v)?'—':(v*100).toFixed(1)+'%';}
function ppp(a){return a&&a[0]?a[1]/a[0]:null;}
function n0(v){return v==null?'—':Number(v).toLocaleString('en-US');}
function areaOf(c,r){
  var dx=2*c+1-25,y=2*r-1,d=Math.sqrt(dx*dx+y*y),three=y<=BRK3?Math.abs(dx)>CRN3:d>ARC3;
  if(three)return y<8?(dx<0?'lc3':'rc3'):'ab3';
  if(d<=4)return 'rim';
  if(Math.abs(dx)<6&&y<13.75)return 'pnt';
  return d<16?'smid':'lmid';
}
function areaAgg(bins){var o={};AREAS.forEach(function(a){o[a[0]]=[0,0];});(bins||[]).forEach(function(b){var a=o[areaOf(b[0],b[1])];a[0]+=b[2];a[1]+=b[3];});o._n=(bins||[]).reduce(function(s,b){return s+b[2];},0);return o;}
function lgIx(lg){if(!lg._ix){var m={};(lg.bins||[]).forEach(function(b){m[b[0]+','+b[1]]=b;});lg._ix=m;lg._ar=areaAgg(lg.bins);}return lg;}
/* a diverging cell: the difference from D1, coloured from n >= min, labelled always */
function vsCell(diff,n,min,flip,unit){
  if(diff==null||!isFinite(diff))return '<td class="r">—</td>';
  var t=sg(diff,1)+(unit||'');
  if(n<min)return '<td class="r">'+t+'<small class="d1">small sample</small></td>';
  var c=col(clamp(50+(flip?-diff:diff)*50/12,1,99));
  return '<td class="r vs" style="background:'+c+';color:'+inkOn(c)+'">'+t+'</td>';
}
function courtLines(){
  var xl=((25-CRN3)*10).toFixed(1),xr=((25+CRN3)*10).toFixed(1),yb=((BRK3+5.25)*10).toFixed(1),R=(ARC3*10).toFixed(1);
  return '<g class="ln"><rect x="1" y="1" width="498" height="468"/><rect x="190" y="1" width="120" height="189"/><circle cx="250" cy="190" r="60"/><line x1="220" y1="40" x2="280" y2="40"/><circle cx="250" cy="52.5" r="7.5"/><path d="M210 52.5 A40 40 0 0 0 290 52.5"/><path d="M'+xl+' 1 L'+xl+' '+yb+' A'+R+' '+R+' 0 0 0 '+xr+' '+yb+' L'+xr+' 1"/><path d="M190 469 A60 60 0 0 1 310 469"/></g>';
}
/* the shot chart: the half court seen from above, basket at the top, 10 px a foot. Each bin is a
   square sized by attempts and coloured by FG% against D1 from the same square. */
function shotSvg(bins,lg,label,flip){
  lgIx(lg);var mx=sizeCap(bins),s='<svg class="shot" viewBox="0 0 500 470" role="img" aria-label="'+esc(label)+'"><rect class="cbg" x="0" y="0" width="500" height="470"/>';
  (bins||[]).slice().sort(function(a,b){return a[2]-b[2];}).forEach(function(b){
    var c=b[0],r=b[1],n=b[2],m=b[3];if(!n||r>20)return;
    var cx=(2*c+1)*10,cy=(2*r-1+5.25)*10,sz=Math.max(5,19*Math.sqrt(Math.min(1,n/mx))),fg=m/n,L=lg._ix[c+','+r],ar=lg._ar[areaOf(c,r)],base=L&&L[2]>=30?L[3]/L[2]:(ar[0]?ar[1]/ar[0]:null);
    var t=n+' attempt'+(n===1?'':'s')+', '+m+' made ('+pc0(fg)+')'+(base!=null?'. D1 from here: '+pc0(base):'')+(n<3?'. Fewer than 3 attempts: greyed out':'');
    var fill=n<3||base==null?' class="sq mu"':' class="sq" fill="'+col(clamp(50+(flip?-1:1)*(fg-base)*100*50/15,1,99))+'"';
    s+='<rect'+fill+' x="'+(cx-sz/2).toFixed(1)+'" y="'+(cy-sz/2).toFixed(1)+'" width="'+sz.toFixed(1)+'" height="'+sz.toFixed(1)+'" rx="1.5"><title>'+esc(t)+'</title></rect>';
  });
  return s+courtLines()+'</svg>';
}
/* square size: sqrt of attempts, full size from the 90th-percentile square up, so one busy rim square doesn't shrink the rest */
function sizeCap(bins){var a=(bins||[]).map(function(b){return b[2];}).sort(function(x,y){return x-y;});return a.length?Math.max(3,a[Math.floor(0.9*(a.length-1))]):1;}
function shotLegend(bins,flip){
  var mx=sizeCap(bins);
  return '<div class="legend shot-leg"><span>'+(flip?'Opponents above D1':'Below D1')+'<i class="grad"></i>'+(flip?'Opponents below D1':'Above D1')+'</span><span><i class="lgsz"><i style="width:4px;height:4px"></i><i style="width:7px;height:7px"></i><i style="width:10px;height:10px"></i></i>Size: attempts (full size from '+mx+')</span><span><i class="lgm"></i>Fewer than 3 attempts</span></div><p class="ctxnote" style="margin-top:4px">Colour: FG% in each 2 ft square minus D1’s FG% from the same square, ±15 points at the ends of the scale'+(flip?'; flipped for defense, so red is good for the defense':'')+'. Hover or tap a square for its numbers.</p>';
}
function areasTable(bins,lg,flip,whose){
  lgIx(lg);var A=areaAgg(bins),L=lg._ar,n=A._n||1,N=L._n||1;
  return '<div class="twrap"><table class="tbl"><thead><tr><th>Area</th><th class="r hide-s">FGA</th><th class="r">Share</th><th class="r">FG%</th><th class="r">vs D1</th></tr></thead><tbody>'+AREAS.map(function(a){var x=A[a[0]],y=L[a[0]],fg=x[0]?x[1]/x[0]:null,d1=y[0]?y[1]/y[0]:null;
    return '<tr><td class="who">'+esc(a[1])+'<small>'+(a[2]?esc(a[2]):'')+'<span class="show-s">'+(a[2]?' · ':'')+n0(x[0])+' FGA</span></small></td><td class="r hide-s">'+n0(x[0])+'</td><td class="r">'+pc0(x[0]/n)+'<small class="d1">D1 '+pc0(y[0]/N)+'</small></td><td class="r">'+(x[0]?pc1(fg):'—')+'<small class="d1">D1 '+pc1(d1)+'</small></td>'+(x[0]?vsCell((fg-d1)*100,x[0],20,flip):'<td class="r">—</td>')+'</tr>';}).join('')+
    '<tr class="tot"><td class="who">All field goals<small class="show-s">'+n0(A._n)+' FGA</small></td><td class="r hide-s">'+n0(A._n)+'</td><td class="r">100%</td><td class="r">'+pc1(sumMade(A)/n)+'<small class="d1">D1 '+pc1(sumMade(L)/N)+'</small></td>'+vsCell((sumMade(A)/n-sumMade(L)/N)*100,A._n,20,flip)+'</tr></tbody></table></div><p class="ctxnote">Share: '+esc(whose||'his')+' share of attempts from each area, D1’s below. vs D1: FG% minus D1’s FG% from the same area, in points'+(flip?', colour flipped for defense':'')+'; coloured from 20 attempts.</p>';
}
function sumMade(A){return AREAS.reduce(function(s,a){return s+A[a[0]][1];},0);}
function clockTable(mine,lgc,flip,whose){
  var n=CLOCK.reduce(function(s,k){return s+((mine[k[0]]||[0])[0]);},0)||1,N=CLOCK.reduce(function(s,k){return s+lgc[k[0]][0];},0)||1;
  return '<div class="twrap"><table class="tbl"><thead><tr><th>Into the possession</th><th class="r hide-s">FGA</th><th class="r">Share</th><th class="r">eFG%</th><th class="r">vs D1</th></tr></thead><tbody>'+CLOCK.map(function(k){var x=mine[k[0]]||[0,0,0],y=lgc[k[0]],e=x[0]?x[2]/2/x[0]:null,e1=y[0]?y[2]/2/y[0]:null;
    return '<tr><td class="who">'+k[1]+'<small>'+k[2]+', estimated<span class="show-s"> · '+n0(x[0])+' FGA</span></small></td><td class="r hide-s">'+n0(x[0])+'</td><td class="r">'+pc0(x[0]/n)+'<small class="d1">D1 '+pc0(y[0]/N)+'</small></td><td class="r">'+(x[0]?pc1(e):'—')+'<small class="d1">D1 '+pc1(e1)+'</small></td>'+(x[0]?vsCell((e-e1)*100,x[0],20,flip):'<td class="r">—</td>')+'</tr>';}).join('')+'</tbody></table></div><p class="ctxnote">'+esc(whose)+' The feed has no shot clock, so seconds are counted from when the possession began, or from the last offensive rebound. eFG% counts a three as 1.5 makes. vs D1 is in points, coloured from 20 attempts.</p>';
}
/* percentile bar for a D1 rank: 1st = 99. CONTEXT rows (how often, not how good) are drawn in the neutral tone */
function rankBar(v,label,ctx){
  if(!v||v[1]==null||!v[2])return '';
  var p=clamp(Math.round(100*(v[2]-v[1])/Math.max(1,v[2]-1)),1,99),c=ctx?cssv('--tend'):col(p);
  var h='<span class="bar sm" role="img" aria-label="'+esc(label+': '+ord(p)+' percentile among '+v[2]+' D1 teams'+(ctx?', context, how often, not how good':''))+'"><i class="g" style="left:25%"></i><i class="g" style="left:50%"></i><i class="g" style="left:75%"></i><i class="f" style="width:'+p+'%;background-color:'+c+'"></i>';
  h+=p>=80?'<i class="n" style="right:calc('+(100-p)+'% + 6px);color:'+(ctx?'#FFFFFF':inkOn(c))+'">'+p+'</i>':'<i class="n" style="left:calc('+p+'% + 7px)">'+p+'</i>';
  return h+'</span>';
}
function rankTxt(v,most){return v&&v[1]!=null?ord(v[1])+(most?' most':'')+' of '+v[2]:'—';}
function ssTag(on){return on?'<span class="tag ss">small sample</span>':'';}

/* how the four positions are decided: pipeline/college/positions.py. pipeline/college/test_positions.py holds the numbers here to it */
function posNote(){return '<details class="posn"><summary>How positions work</summary><p>ESPN lists nearly every college player only as a guard, a forward or a center. We start from that listing and use height to split it into four groups. Where height alone is often wrong, one more fact decides.</p><ul><li><b>Guard:</b> a listed guard 6′6″ or shorter, or a taller one who runs the offense (over his career he assists on 18% or more of his teammates’ baskets while he’s on the floor).</li><li><b>Wing:</b> any other tall listed guard, or a listed forward from 6′5″ to 6′7″. A 6′8″ forward under 215 pounds is a Wing too.</li><li><b>Forward:</b> a listed forward 6′8″ or 6′9″, a 6′7″ one of 230 pounds or more, or a 6′10″ or 6′11″ one who shoots threes (20% or more of his career shots) or runs the offense.</li><li><b>Center:</b> a listed center, or any other listed forward 6′10″ or taller.</li></ul><p>Career numbers are pulled toward average until he has played a lot, so one hot week can’t move him. A few players ESPN lists out of line with their height go by height, and a few are set by hand where at least two published sources agree against the rule. Players between two spots are a judgment call: scouts, award lists and draft boards agree with each other only about three times in four.</p></details>';}
/* which groups a season's table holds, in order */
function posIn(d){return ['Guard','Wing','Forward','Center','Big'].filter(function(k){return d.players.some(function(p){return p[C.pos]===k;});});}
/* where he ranked out of high school. Adam, Dec 30, 2026: "Why do we have no rankings on file?" Most men were never ranked, so say that when it is true, and
   say when it is our list that falls short. R: next/ranks.json (next_ranks.py). Our own lists start with the class of 2010; ESPN's is checked from 2021.
   His class counts back to the year he enrolled, or a year later if he sat one out, so "never" starts a year after the list does */
function rankLine(p,sn,R){
  var x=R&&R.men[p[C.id]],no=p[C.rrank]||x&&x[0],st=p[C.rrank]?p[C.stars]:x&&x[1],yr=+sn.slice(0,4)-{Fr:0,So:1,Jr:2,Sr:3,Gr:4}[p[C.cls]];
  if(no)return (st?st+'-star, ':'')+'No. '+no+' in class'+(!p[C.rrank]&&x[4]==='espn'?', by ESPN':'');
  if(x)return 'Not ranked. ESPN graded him '+x[2]+' of 100';
  if(yr<2010)return 'We don’t have rankings for his class';
  if(p[C.home]&&!/, (?!VIC$|NSW$|QLD$)[A-Z]{2}$/.test(p[C.home]))return 'Not ranked. The lists are mostly U.S. high school players';
  return R&&yr>R.first?'Never ranked out of high school':'Not ranked in the list we have';
}
/* the positions he really plays, estimated (savant-cbb.js spots) */
var SPOT=['PG','SG','SF','PF','C'];
function spotCard(d,T,id,sn){
  var h='<section class="card" id="spots"><div class="hd"><h2>Lineup spots</h2><span class="meta">Estimate, share of minutes</span></div>',s=sn>='2024-25'&&M.spots(d,T,id);
  if(!s)return h+empty(sn>='2024-25'?'No lineup on file has him yet.':'Lineups start in 2024-25, so this is not tracked for this season.')+'</section>';
  return h+'<div class="spots" role="list">'+s.shares.map(function(v,k){var n=Math.round(100*v),t=v>0&&n<1?'<1%':n+'%';return '<div class="spot" role="listitem"><b>'+(k+1)+' <small>'+SPOT[k]+'</small></b><span class="bar md" aria-hidden="true"><i class="f" style="width:'+(100*v).toFixed(1)+'%"></i></span><span class="num">'+t+'</span></div>';}).join('')+'</div>'+
    (s.minutes<100?'<p class="ctxnote keep">Small sample.</p>':'')+'<p class="flw"><b>How do we know?</b> Nobody records who played where, so we work it out. Each time he is on the floor, we line up all five men by listed position and size, guards first and the biggest man last, and count where he lands.</p><p class="ctxnote">From '+num(s.minutes,0)+' minutes in lineups on file, garbage time out. Checked on 275 players from the award watch lists: the position he played most was the experts’ position 70% of the time, and within one position 99% of the time. It plays no part in his position or his percentiles.</p></section>';
}

/* explainers: what, how, source, sample, start year, in the page's own pattern */
var CTX_EX=[
  ['Shot chart','Where he (or the team) shoots from, and how well, against D1 from the same spot.','field-goal attempts counted in 2 ft by 2 ft squares of the half court from the feed’s shot locations; square size is attempts, colour is FG% in the square minus D1’s FG% in that square (D1’s area rate where a square has fewer than 30 D1 attempts)','a single square is a small sample, so squares under 3 attempts are greyed out; read the areas table for the pattern',CTX_FROM],
  ['Shot areas','The same attempts grouped into seven areas.','each square goes to the area its centre falls in: at the rim (within 4 ft of the basket), the rest of the lane, short mid-range (twos under 16 ft), long twos, corner threes (under 8 ft up the floor; left and right as drawn) and threes above the break. The men’s line is 22 ft 1¾ in, 21 ft 7¾ in in the corners. Edges are approximate to about a foot','vs D1 is coloured from 20 attempts in an area',CTX_FROM],
  ['Shot clock (estimated)','How far into a possession the shot comes: early (0-10 s), middle (10-20 s) or late (20+ s).','seconds from the start of the possession, or from the last offensive rebound, to the shot. The feed carries no shot clock, so this is an estimate; eFG% = (FGM + 0.5 × 3PM) ÷ FGA, against all D1 attempts in the same bucket','read with care under 20 attempts in a bucket',CTX_FROM],
  ['Clutch','The last five minutes of the second half or overtime, with the score within five points.','his FG and eFG% on his own clutch shots; on-floor net = (team points per possession − opponents’ points per possession) × 100 over clutch possessions with him in the five, where the five is known','small under 20 attempts or 60 possessions each way, and noisy well past that',CTX_FROM],
  ['After own timeouts','Possessions run out of the team’s own timeout (not a media timeout, not the opponent’s) whose first action is a shot or a turnover. Games where ESPN did not log the media timeouts on their own are left out, since there the TV breaks read as team timeouts. CBB Coaching Savant’s After own timeouts is the same number.','points ÷ possessions; for a player, his attempts on those possessions','teams average under three a game, so a season is still a small sample',CTX_FROM],
  ['Possession starts','How each possession began: after a made basket, a defensive rebound, a steal, a dead-ball turnover, a made last free throw, or at the start of a period.','points ÷ possessions for each kind, own and allowed, against D1. About 1% of possessions follow an ending the feed missed; they count in the totals only','a kind with under 50 possessions moves a lot from game to game',CTX_FROM],
  ['Transition','Live-ball possessions (after a defensive rebound or a steal) whose first shot, free throw or turnover comes within 8 seconds.','share = transition possessions ÷ live-ball possessions; points per possession for and against. “How often” is CONTEXT, not quality','settles over a few hundred possessions',CTX_FROM],
  ['D1 ranks','Where the team ranks among D1 teams with at least five games or 300 possessions.','1st is best: most points per possession on offense, fewest allowed on defense, best clutch net. For the share rows (how often they run, how often they shoot early) 1st is most, which is style, not quality. The bar is the rank as a percentile of the same pool','clutch net needs 20 possessions each way',CTX_FROM],
  ['Rotation map','When each player is on the floor: the share of games he was in the game during each minute of regulation.','from the lineup on the floor at every moment of each game with clean lineups; minutes a game = the sum of the 40 shares, regulation only, so it can read a little under his box-score minutes. Players under half a minute a game are left out','one game moves a cell by 1 ÷ games',ROT_FROM]
];
function ctxExplain(keys){return CTX_EX.filter(function(x){return !keys||keys.indexOf(x[0])>=0;}).map(function(x){return '<div class="ex"><strong>'+esc(x[0])+'.</strong> '+esc(x[1])+'<div class="meta">How: '+esc(x[2])+'. Source: '+esc(SRC)+'. Sample: '+esc(x[3])+'. From '+esc(x[4])+'. '+(x[0]==='Rotation map'?'Every regulation minute counts, garbage time included.':'Garbage time out.')+'</div></div>';}).join('');}

/* player card: shot chart, shot clock, clutch and after timeouts */
function playerCtx(X,id,name,sn){
  var last=M.surname(name);
  if(!X||X.kind!=='full')return '<section class="card full"><div class="hd"><h2>Shot chart, shot clock and clutch</h2><span class="meta">From '+CTX_FROM+'</span></div>'+empty('Not tracked this season. Shot charts, the estimated shot clock and clutch numbers start in '+CTX_FROM+', from ESPN play-by-play.')+'</section>';
  var me=(X.doc.players||{})[id],lg=X.lg,pool='vs D1 from the same spot, '+sn+', garbage time out';
  if(!me)return '<section class="card full"><div class="hd"><h2>Shot chart, shot clock and clutch</h2><span class="meta">From '+CTX_FROM+'</span></div>'+empty('No play-by-play attempts or clutch possessions for him this season, garbage time out.')+'</section>';
  var h='';
  if(me.fga){
    var A=areaAgg(me.shots);
    h+='<section class="card full"><div class="hd"><h2>Shot chart: where '+esc(last)+' shoots, and how well</h2><span class="meta">From '+CTX_FROM+' · '+n0(me.fga)+' attempts · '+esc(pool)+'</span></div><div class="ctxg"><div>'+shotSvg(me.shots,lg,name+' shot chart, '+sn+': '+AREAS.map(function(a){return a[1]+' '+A[a[0]][0]+' attempts';}).join(', '))+shotLegend(me.shots)+'</div><div>'+areasTable(me.shots,lg)+'</div></div></section>';
  }
  h+='<div class="cols even">';
  h+='<section class="card"><div class="hd"><h2>Shot clock (estimated)</h2><span class="meta">From '+CTX_FROM+' · eFG% vs D1 in each bucket, '+esc(sn)+'</span></div>'+(me.fga&&me.clock?clockTable(me.clock,lg.clock,false,'His attempts by seconds into the possession.'):empty('No attempts this season.'))+'</section>';
  var cf=me.clutch_fg||[0,0,0],on=me.clutch_on,at=me.ato_fg||[0,0],tc=X.doc.clutch,tnet=tc&&tc.own[0]&&tc.opp[0]?100*(ppp(tc.own)-ppp(tc.opp)):null;
  var net=on&&on[0]&&on[2]?100*(on[1]/on[0]-on[3]/on[2]):null,small=!on||Math.min(on[0],on[2])<60;
  h+='<section class="card"><div class="hd"><h2>Clutch and after own timeouts</h2><span class="meta">From '+CTX_FROM+' · '+esc(sn)+' · clutch: last 5 min within 5</span></div><dl class="kv">'+
    '<dt>Clutch shooting</dt><dd class="num">'+(cf[0]?cf[1]+' of '+cf[0]+', '+pc0(cf[1]/cf[0])+' FG'+ssTag(cf[0]<20)+'<small>eFG% '+pc1(cf[2]/2/cf[0])+'</small>':'No clutch attempts')+'</dd>'+
    '<dt>Team net with him on</dt><dd class="num">'+(net!=null?sg(net)+' per 100'+ssTag(small)+'<small>'+on[1]+' pts on '+on[0]+' poss, '+on[3]+' allowed on '+on[2]+'</small>':'No clutch possessions with a known five')+'</dd>'+
    (tnet!=null?'<dt>Team, all clutch</dt><dd class="num">'+sg(tnet)+' per 100<small>'+tc.games+' game'+(tc.games===1?'':'s')+', '+tc.own[0]+' own and '+tc.opp[0]+' opponents’ poss</small></dd>':'')+
    '<dt>Shots out of own timeouts</dt><dd class="num">'+(at[0]?at[0]+' FGA, '+at[1]+' made ('+pc0(at[1]/at[0])+')'+ssTag(at[0]<20):'None')+'<small>His team’s own timeouts, not media timeouts or the opponent’s</small></dd></dl><p class="ctxnote">Small sample under 20 attempts or 60 possessions each way. Clutch possessions count only where the five on the floor is known.</p></section></div>';
  return h;
}

/* team page: play context card, team shot chart, rotation map */
function teamCtx(X,sn){
  var D=X.doc,lg=X.lg,st=D.starts,rk=D.ranks||{},nT=(lg.ranks?Object.keys(lg.ranks).length:0);
  var h='<section class="card full"><div class="hd"><h2>Play context: how their possessions start and end</h2><span class="meta">From '+CTX_FROM+' · D1 games in '+esc(sn)+', garbage time out · '+esc(SRC)+'</span></div>';
  // possession starts
  var own=D.poss[0]||1;
  h+='<h3 class="ctxh">Possession starts<small>points per possession (PPP) by how the possession began</small></h3><div class="twrap"><table class="tbl"><thead><tr><th>How it began</th><th class="r">Poss</th><th class="r hide-s">Share</th><th class="r">PPP</th><th class="r">Allowed</th><th class="r">D1</th></tr></thead><tbody>'+
    STARTS.map(function(k){var o=st.own[k[0]]||[0,0],d=st.opp[k[0]]||[0,0],l=lg.starts[k[0]]||[0,0];return '<tr><td>'+esc(k[1])+'</td><td class="r">'+n0(o[0])+'</td><td class="r hide-s">'+pc0(o[0]/own)+'</td><td class="r">'+num(ppp(o),2)+'</td><td class="r">'+num(ppp(d),2)+'</td><td class="r">'+num(ppp(l),2)+'</td></tr>';}).join('')+
    '<tr class="tot"><td>All possessions</td><td class="r">'+n0(D.poss[0])+'</td><td class="r hide-s">100%</td><td class="r">'+num(D.poss[1]/own,2)+'</td><td class="r">'+num(D.poss[2]?D.poss[3]/D.poss[2]:null,2)+'</td><td class="r">'+num(ppp(lg.poss),2)+'</td></tr></tbody></table></div>'+
    '<p class="ctxnote">Allowed: opponents’ PPP after the same kind of start. D1: every D1 possession of that kind. All possessions includes '+((st.own.other||[0])[0])+' of theirs and '+((st.opp.other||[0])[0])+' of opponents’ where the feed missed how the previous possession ended.</p>';
  // situations with D1 ranks
  var tro=D.transition.own,trd=D.transition.opp,lgLive=(lg.starts.dreb||[0])[0]+(lg.starts.steal||[0])[0],ck=D.clock.own,ckN=CLOCK.reduce(function(s,k){return s+ck[k[0]][0];},0)||1,lgN=CLOCK.reduce(function(s,k){return s+lg.clock[k[0]][0];},0)||1;
  var cl=D.clutch,cnet=cl.own[0]&&cl.opp[0]?100*(ppp(cl.own)-ppp(cl.opp)):null;
  var rows=[
    ['Transition offense','PPP · '+n0(tro[0])+' of '+n0(tro[2])+' live-ball possessions',num(ppp(tro),2),num(ppp(lg.transition),2),'transition_ppp',0],
    ['How often they run','share of '+n0(tro[2])+' live-ball possessions · CONTEXT',pc1(tro[2]?tro[0]/tro[2]:null),pc1(lgLive?lg.transition[0]/lgLive:null),'transition_share',1],
    ['Transition defense','PPP allowed · '+n0(trd[0])+' of '+n0(trd[2])+' opponents’ live-ball possessions',num(ppp(trd),2),num(ppp(lg.transition),2),'transition_ppp_allowed',0],
    ['After own timeouts','PPP · '+n0(D.ato[0])+' possessions out of their own timeouts',num(ppp(D.ato),2),num(ppp(lg.ato),2),'ato_ppp',0],
    ['Clutch net','per 100 · '+cl.games+' game'+(cl.games===1?'':'s')+', '+n0(cl.own[0])+' own and '+n0(cl.opp[0])+' opponents’ possessions',(cnet!=null?sg(cnet):'—')+ssTag(Math.min(cl.own[0],cl.opp[0])<60),'0.0','clutch_net',0],
    ['Early shots (estimated)','share of '+n0(ckN)+' attempts in the first 10 s · CONTEXT',pc1(ck.early[0]/ckN),pc1(lg.clock.early[0]/lgN),'early_share',1],
    ['Late-clock eFG% (estimated)','eFG% on '+n0(ck.late[0])+' attempts after 20 s',pc1(ck.late[0]?ck.late[2]/2/ck.late[0]:null),pc1(lg.clock.late[2]/2/lg.clock.late[0]),'late_efg',0]
  ];
  h+='<h3 class="ctxh">Situations<small>D1 rank among '+(nT||'all')+' D1 teams, '+esc(sn)+'; 1st is best, or most for CONTEXT rows; ranked from 5 games</small></h3><div class="twrap"><table class="tbl"><thead><tr><th>Situation</th><th class="r">Team</th><th class="r">D1</th><th class="r hide-s">D1 rank</th><th class="tw hide-s">Percentile</th></tr></thead><tbody>'+
    rows.map(function(x){var v=rk[x[4]];return '<tr><td class="who">'+esc(x[0])+'<small>'+esc(x[1])+'</small></td><td class="r">'+x[2]+'<small class="d1 show-s">'+rankTxt(v,x[5])+'</small></td><td class="r">'+x[3]+'</td><td class="r hide-s">'+rankTxt(v,x[5])+'</td><td class="tw hide-s">'+rankBar(v,x[0],x[5])+'</td></tr>';}).join('')+'</tbody></table></div>'+
    '<p class="ctxnote">Transition: a live-ball possession (after a defensive rebound or steal) whose first shot, free throw or turnover comes within 8 s. Clutch: last 5 minutes, overtime included, within 5 points. The shot clock is estimated from when the possession began. Transition defense ranks fewest allowed 1st.</p>';
  h+='<h3 class="ctxh">Shot clock (estimated)<small>own attempts by seconds into the possession</small></h3>'+clockTable(D.clock.own,lg.clock,false,'');
  h+='</section>';
  // team shot chart
  var opp=S.tshot==='opp',bins=D.shots[opp?'opp':'own'],A=areaAgg(bins);
  h+='<section class="card full"><div class="hd"><h2>'+(opp?'Shot chart allowed: where opponents shoot, and how well':'Team shot chart: where they shoot, and how well')+'</h2><span class="meta">From '+CTX_FROM+' · '+n0(A._n)+' attempts · vs D1 from the same spot, '+esc(sn)+', garbage time out</span></div><div class="ctrls" style="margin-bottom:12px"><span class="ctl">'+seg('tshot',[['own','Own shots'],['opp','Allowed']],opp?'opp':'own','Whose shots')+'</span></div><div class="ctxg"><div>'+shotSvg(bins,lg,(opp?'Opponents’':'Team')+' shot chart, '+sn+': '+AREAS.map(function(a){return a[1]+' '+A[a[0]][0]+' attempts';}).join(', '),opp)+shotLegend(bins,opp)+'</div><div>'+areasTable(bins,lg,opp,opp?'opponents’':'their')+'</div></div></section>';
  return h;
}
function mixC(a,b,t){var x=hex(a),y=hex(b);return 'rgb('+x.map(function(c,i){return Math.round(c+(y[i]-c)*t);}).join(',')+')';}
function spans(a,th){var out=[],s=null;a.forEach(function(v,i){if(v>=th){if(s==null)s=i;}else if(s!=null){out.push([s,i-1]);s=null;}});if(s!=null)out.push([s,a.length-1]);return out.map(function(p){return p[0]===p[1]?String(p[0]+1):(p[0]+1)+'-'+(p[1]+1);}).join(', ');}
// The usual minutes ("3 games in 4") are named from this many games: before it about two in five would not hold
// to the season's end (CBB Coaching Savant's measurement of its usual windows, Nov 6 2026).
var ROT_WIN_FROM=8;
// The head coach's previous map (Nov 6 2026), to scout a team in November: the latest earlier season with a
// map for this team-season's head coach of record (CBB Coaching Savant's links.json), at
// whatever school he coached then.
function prevRot(LK,id,sn){
  var hc=LK&&LK.ts?LK.ts[id+'|'+sn]:null;if(!hc||!hc.length)return null;
  var c=hc.filter(function(x){return !x[2];})[0]||hc[hc.length-1];
  var qs=IDX.seasons.map(function(x){return x.season;}).filter(function(q){return q<sn&&q>=ROT_FROM&&ctxOf(q);}).sort().reverse();
  for(var i=0;i<qs.length;i++){for(var k in LK.ts){if(k.slice(-qs[i].length-1)==='|'+qs[i]&&LK.ts[k].some(function(x){return x[0]===c[0]&&!x[2];}))return {season:qs[i],team:k.split('|')[0],coach:c};}}
  return null;
}
// The games a team's map leaves out and why (context.py left_out, from the lineup gate per side):
// "Nov 5 vs Coastal Carolina left out: lineup data incomplete (minutes do not match the box score)."
function leftOut(L){
  if(!L||!L.length)return '';
  var one=function(x){var r=String(x.reason||'lineup data incomplete'),k=r.indexOf(': ');return esc(dateShort(x.date))+' vs '+esc(x.opp_name||tname(x.opp))+' left out: '+esc(k>0?r.slice(0,k)+' ('+r.slice(k+2)+')':r);};
  var shown=L.slice(-3).reverse();
  return ' '+shown.map(one).join('; ')+(L.length>3?'; and '+(L.length-3)+' more':'')+'.';
}
function rotMap(X,T,sn,PV){
  var back=!!(S.rotPrev&&PV&&PV.X),D=back?PV.X.doc:X.doc,TT=back?PV.T||{roster:[]}:T,q=back?PV.season:sn;
  var R=D.rotation||{},by={},now={};(TT.roster||[]).forEach(function(r){by[r[0]]=r;});(T.roster||[]).forEach(function(r){now[r[0]]=1;});
  var rows=Object.keys(R).map(function(k){var a=R[k];return {id:k,a:a,m:a.reduce(function(x,y){return x+y;},0),n:(by[k]||[])[1]||'Unlisted player'};}).sort(function(x,y){return y.m-x.m;});
  var g=D.games||0,gt=back?g:(D.games_total!=null?D.games_total:(T.results||[]).length),trk=cssv('--track'),hue=cssv('--hue'),live=!back&&IDX.current===sn,early=g<ROT_WIN_FROM;
  var nb=0,mb=0,mt=0;if(back)rows.forEach(function(r){mt+=r.m;if(now[r.id]){nb++;mb+=r.m;}});
  var h='<section class="card full"><div class="hd"><h2>Rotation map: who plays when</h2><span class="meta">From '+ROT_FROM+' · '+esc(q)+(back?', '+esc(tname(PV.team)):'')+': '+g+(gt&&gt!==g?' of '+gt:'')+' game'+((gt||g)===1?'':'s')+' with clean lineups, regulation · includes non-D1 games</span></div>';
  if(PV)h+='<div class="tabs" role="tablist" aria-label="Which season’s map"><button type="button" role="tab" data-rprev="0" aria-selected="'+!back+'">'+esc(sn)+(IDX.current===sn?' so far':'')+'</button><button type="button" role="tab" data-rprev="1" aria-selected="'+back+'" title="'+esc(PV.coach[1])+'’s last season with a map">Last season: '+esc(PV.season)+'</button></div>';
  if(!rows.length)return h+empty(back?'No players on that map.':'No games with clean lineups for this team this season.')+'</section>';
  h+=back?'<p class="pool-n"><strong>'+esc(PV.coach[1])+'’s last season with a map: '+esc(q)+', '+esc(tname(PV.team))+', '+g+' games.</strong> <b class="bk" aria-hidden="true"></b> marks the '+nb+' of these '+rows.length+' players on '+esc(own(tname(T.team)))+' '+esc(sn)+' roster, '+Math.round(100*mb/Math.max(1e-9,mt))+'% of last season’s minutes on this map.</p>'
    :'<p class="pool-n"><strong>Based on '+g+(gt>g?' of '+gt:'')+' game'+((gt>g?gt:g)===1?'':'s')+(gt>g?'':' with clean lineups')+(live&&D.through?', through '+esc(dateShort(D.through)):'')+'.</strong>'+leftOut(D.left_out)+(live?' It updates after every game.':'')+(early?' With under '+ROT_WIN_FROM+' games, read who plays when, not a pattern.':'')+'</p>';
  h+='<div class="legend"><span>0%<i class="lgrot"></i>100% of games on the floor in that minute</span><span>Sorted by minutes a game</span><span class="show-s">Swipe the map sideways for the second half</span></div>'+(!back&&gt&&g<0.7*gt?'<p class="pool-n keep">Partial season: only '+g+' of '+gt+' games had clean lineups in the feed, so read the shares as a sample of the season.</p>':'');
  var cells=function(fn){var s='';for(var m=0;m<40;m++){if(m===20)s+='<i class="ht" aria-hidden="true"></i>';s+=fn(m);}return s;};
  h+='<div class="rmw" tabindex="0" aria-label="Rotation map, scrolls sideways"><div class="rm" role="list">';
  h+='<div class="rmr rmh2" aria-hidden="true"><span class="nm"></span><span style="grid-column:2/span 20">First half</span><span style="grid-column:23/span 20">Second half</span></div>';
  h+='<div class="rmr rmh" aria-hidden="true"><span class="nm">Minute</span>'+cells(function(m){var k=m+1;return '<span>'+(k===1||k%5===0||k===21?k:'')+'</span>';})+'<span class="mp">Min/G</span></div>';
  rows.forEach(function(r){
    var on=early?'':spans(r.a,0.75),bk=back&&now[r.id],lab=r.n+(back?(bk?' (back this season)':' (not on this season’s roster)'):'')+': '+r.m.toFixed(1)+' minutes a game in regulation'+(on?'; on the floor in at least 3 games in 4 during minutes '+on:'');
    h+='<div class="rmr'+(back&&!bk?' gone':'')+'" role="listitem" aria-label="'+esc(lab)+'"><span class="nm">'+(bk?'<b class="bk" aria-hidden="true"></b>':'')+(by[r.id]?'<a href="#player-'+esc(r.id)+'/'+esc(q)+'">'+esc(r.n)+'</a>':'<span>'+esc(r.n)+'</span>')+'</span>'+cells(function(m){var v=r.a[m]||0;return '<i aria-hidden="true" data-rn="'+esc(r.n)+'" data-m="'+(m+1)+'" data-v="'+v+'" style="background:'+mixC(trk,hue,clamp(v,0,1))+'"></i>';})+'<span class="mp">'+r.m.toFixed(1)+'</span></div>';
  });
  h+='</div></div><p class="rm-read" id="rmread" aria-live="polite">Hover or tap a square for the share of games he was on the floor in that minute.</p><p class="ctxnote">Minutes a game here are regulation only (the sum of the 40 shares), so they can read a little under box-score minutes. Players under half a minute a game are left out, so from the first game every player who plays is on the map. Overtime is not drawn; garbage time is included. A player’s usual minutes (on the floor in 3 games in 4) are named from '+ROT_WIN_FROM+' games. Source: '+esc(SRC)+'.</p></section>';
  return h;
}
var pending=[];
/* A player's page: who he is and his headline numbers on every tab, then one tab for each thing a reader comes for. */
var PTABS=[['','Overview'],['shooting','Shooting'],['games','Games'],['career','Career'],['next','What’s next']];
function vPlayer(id,season,tab){
  if(!PTABS.some(function(t){return t[0]===tab;}))tab='';
  var shard=String(id).slice(-2);
  return load('p/'+shard+'.json').then(function(cs){
    var car=cs[id];if(!car)return {html:empty('No player with that id. Try the search above.'),cur:'leaders'};
    var rows=car.r,have=rows.map(function(r){return r.s;}),sn=season&&have.indexOf(season)>=0?season:have[have.length-1];
    var cr=rows.filter(function(r){return r.s===sn;})[0];
    return Promise.all([load('s/'+sn+'.json'),load('t/'+sn+'/'+cr.t+'.json'),loadCtx(sn,cr.t),loadCB('player-fits.json').catch(function(){return null;}),tab==='next'&&sn===IDX.current?NX('players').catch(function(){return null;}):null,tab==='next'&&sn===IDX.current?NX('translate').catch(function(){return null;}):null,tab==='shooting'&&sn===IDX.current?NX('shooters').catch(function(){return null;}):null,tab==='career'?careerLines(id,rows,sn):null,tab==='games'?load('teams/'+sn+'.json').catch(function(){return null;}):null,tab?null:load('accolades.json').catch(function(){return null;}),tab?null:NX('ranks').catch(function(){return null;}),tab?null:load('awards.json').catch(function(){return null;}),tab?null:load('titles.json').catch(function(){return null;}),tab==='games'?roundsOf(sn):null]).then(function(a){
      var d=a[0],T=a[1],X=a[2],i=d.players.findIndex(function(p){return p[C.id]===id;}),p=d.players[i];S.lastP=id;S.lastT=p[C.team];
      var o={poolName:S.pool,adj:S.adj,gt:S.gt,per:S.per},R=statRows(d,i,o),pl=R.pts.pool,label=M.poolLabel(pl,p,{adj:S.adj,season:sn,conf:confName(p[C.conf],sn)});
      /* the ends of his percentiles, among stats with enough behind them to count */
      var skill=REG.stats.filter(function(s){return s.kind==='skill'&&s.group!=='Impact'&&R[s.key].tracked&&!R[s.key].low&&R[s.key].pct!=null&&!R[s.key].settling;}).sort(function(x,y){return R[y.key].pct-R[x.key].pct;}),top=skill[0],low=skill.length>1?skill[skill.length-1]:null;
      var endOf=function(s){return '<a href="#pcts" data-to="'+s.key+'"><strong>'+esc(s.label)+'</strong></a>, '+ord(R[s.key].pct)+' percentile <small>'+esc(M.poolLabel(pl,p,{adj:S.adj&&M.hasAdj(d,s.key),season:sn,conf:confName(p[C.conf],sn)}))+'</small>';},findA=top?'<span><small>Best at</small>'+endOf(top)+'</span>'+(low?'<span><small>Worst at</small>'+endOf(low)+'</span>':''):'Not enough minutes for a pool yet.';
      var sos=R.sos;
      var ix=T.roster.findIndex(function(r){return r[0]===id;});
      /* every school he has played for, in order */
      var schools=rows.reduce(function(o,r){var l=o[o.length-1];if(l&&l[0]===r.t)l[2]=r.s;else o.push([r.t,r.s,r.s]);return o;},[]);
      var ht=p[C.ht]?Math.floor(p[C.ht]/12)+'′'+(p[C.ht]%12)+'″':null;
      var aa=aaTeam(d,i),PY=(M.playerOfYear(d)||{}).shared||[],poy=PY.some(function(w){return w.i===i;}),sub=[tname(p[C.team]),p[C.pos],clsOf(p),ht].filter(Boolean).join(' · ');
      var h='<div class="ap wide">'+backPill('#ratings','Player ratings')+'<header class="lhd gls ent">'+head(p)+'<div><h1>'+esc(p[C.name])+'</h1><p>'+esc(sub)+'</p>'+(aa?'<a class="aat" href="#all-savant">All-Savant '+AAN[aa-1]+(poy?' and '+(PY.length>1?'Co-':'')+'Player of the Year':'')+(seasonOver(sn)?'':', so far')+'</a>':'')+'</div><div class="lhb">'+seasonPick('pseason',have.slice().reverse(),sn)+'<a class="cap" href="#team-'+esc(p[C.team])+'/'+esc(sn)+'">'+esc(tname(p[C.team]))+'</a><a class="cap" href="#compare/'+esc(id)+'/'+esc(sn)+'">Compare</a></div></header>';
      var sc=M.schedule(d,i),cfc=M.confidence(d,i),rr=ratingRank(d,i,'prtg'),at=M.places(d)(i),bs=at.top,kp=[['prtg','Player rating'],['value','Savant value'],['pts','Points / '+S.per],['ts','True shooting'],['usg','Usage'],['rapm','RAPM']];
      var kps={prtg:rr&&'<a href="#ratings">'+'No. '+n0(rr.rank)+' of '+n0(rr.of)+' in D1</a>',value:bs&&'<a href="#savant-value">'+'No. '+n0(bs.rank)+' in D1'+(seasonOver(sn)?'':' so far')+'</a>'+(at.pos?'<a href="#savant-value/position">'+ord(at.pos.posRank)+' among '+at.pos.pos.toLowerCase()+'s</a>':'')};
      h+=subTabs('player-'+id,sn,PTABS,tab,p[C.name]);
      if(d.tier==='box')h+='<p class="pool-n keep">'+esc(sn)+' is a box-score season: shot zones, lineups, on/off and RAPM are not tracked, and garbage time can’t be taken out.</p>';
      var L=logOf(T,ix);
      if(tab==='games')logMore(L,T,a[8],d.tier==='box');GL={L:L,T:T};if(GAMES.id!==id+sn){GAMES=[];GAMES.id=id+sn;}
      var recentCard=function(){return '<section class="card"><div class="hd"><h2>Recent games</h2><a class="meta" href="#player-'+esc(id)+'/'+esc(sn)+'/games">All games</a></div><div class="twrap"><table class="tbl"><thead><tr><th>Date</th><th>Opponent</th><th>Result</th><th class="r">Pts</th></tr></thead><tbody>'+L.slice(-6).reverse().map(function(g){var w=g.pf>g.pa;return '<tr><td class="num">'+g.date+'</td><td><span class="gop">'+(g.neutral||g.home?'vs ':'at ')+teamLink(g.opp)+'</span>'+'</td><td class="num '+(w?'res-w':'res-l')+'">'+(g.nd?(w?'W ':'L ')+g.pf+'–'+g.pa:gameLink(sn,g.gid,(w?'W ':'L ')+g.pf+'–'+g.pa))+'</td><td class="r">'+g.pts+'</td></tr>';}).join('')+'</tbody></table></div></section>';};
      var O={over:'',shoot:'',games:'',career:''};
      O.over='<div class="kpis">'+kp.map(function(k,n){var r=R[k[0]],v=r.tracked?r.shown:'—',s=r.tracked?(r.low?'low sample':kps[k[0]]?kps[k[0]]:r.pct!=null?ord(r.pct)+' percentile':''):esc(r.reason);return '<div class="kpi">'+kpiName(k[0],esc(k[1]),'<wce-why k="cbb.'+k[0]+'"></wce-why>')+'<div class="v'+(n<2?' lead':'')+'">'+esc(v)+'</div><div class="s">'+s+'</div></div>';}).join('')+'</div>'+kpiMore()+'<p class="finding'+(top?' ends':'')+'">'+findA+'</p>';
      // percentile card
      var opts=[['pos','D1 at position'],['all','All D1'],['hm','High-major'],['conf','Same conference'],['cls','Same class']];
      O.over+='<div class="cols"><section class="card" id="pcts"><div class="hd"><h2>Percentiles</h2><span class="meta keep">'+esc(label)+'. Tap any stat to see what it is</span></div>';
      O.over+='<div class="ctrls">'+pick('pool','Compare against',opts.map(function(x){return [x[0],'vs '+x[1]];}),S.pool)+seg('adj',[[1,'Adjusted'],[0,'Raw']],S.adj?1:0,'Opponent adjustment')+seg('per',[[70,'Per 70'],[100,'Per 100']],S.per,'Rates per')+(d.tier==='box'?'':seg('gt',[[0,'No garbage time'],[1,'All minutes']],S.gt?1:0,'Garbage time'))+'</div>';
      O.over+=adjSay(d,i,o)+'<p class="pool-n">'+(sc?esc(sc.text)+', '+esc(sn)+'. ':'')+(cfc&&cfc.label!=='Firm'?'How sure the opponent adjustment is: '+esc(cfc.text)+'. ':'')+'Pool: '+esc(label.replace(/^vs /,''))+', '+esc(pl.ids.length)+' qualified players (30% of team minutes).'+(cfc&&cfc.label==='Firm'?' Adjustment confidence: '+esc(cfc.text)+'.':'')+'</p>'+(pl.widened?'<p class="pool-n keep">'+esc(pl.widened)+'.</p>':'')+posNote()+legend();
      REG.groups.forEach(function(g){
        var ss=REG.stats.filter(function(s){return s.group===g&&!shaky(s);});
        O.over+='<div class="grp"><h3>'+esc(g==='Context'?'Context':g)+(g==='Context'?'<small>CONTEXT: how much, not how good</small>':g==='Impact'?'<small>'+esc(rapmNote(sn))+'</small>':'')+'</h3>'+ss.map(function(s){return prow(R[s.key]);}).join('')+'</div>';
      });
      O.over+='</section><div class="stack">'+madeCard(d,i,sn)+floorCard(d,T,i,ix,R,sn)+recentCard();
      O.over+='<section class="card"><div class="hd"><h2>Profile</h2><span class="meta">Age on Feb 1</span></div><dl class="kv"><dt>Team</dt><dd>'+teamLink(p[C.team])+'</dd><dt>Conference</dt><dd>'+esc(confName(p[C.conf],sn))+'</dd><dt>Position</dt><dd>'+esc(p[C.pos]||'—')+'</dd>'+(ht?'<dt>Size</dt><dd class="num">'+ht+(p[C.wt]?', '+n0(p[C.wt])+' lb':'')+'</dd>':'')+(schools.length>1?'<dt>Schools</dt><dd>'+schools.map(function(x){return '<span class="nw">'+teamLink(x[0])+' <small class="inl">'+esc(x[1]===x[2]?x[1]:x[1].slice(0,4)+' to 20'+x[2].slice(5))+'</small></span>';}).join('<br>')+'</dd>':'')+'<dt>Class</dt><dd>'+esc(clsOf(p)||'—')+'</dd><dt>Age</dt><dd class="num">'+ageLine(p,sn,rows)+'</dd><dt>Hometown</dt><dd>'+esc(p[C.home]||'—')+'</dd><dt>Recruiting</dt><dd>'+esc(rankLine(p,sn,a[10]))+'</dd><dt>Games</dt><dd class="num">'+p[C.gp]+' ('+p[C.gs]+' starts)</dd><dt>Minutes</dt><dd class="num">'+num(p[C.min]/Math.max(1,p[C.gp]))+' a game</dd>'+(LINKS.draft&&LINKS.draft[id]?'<dt>NBA Draft Savant</dt><dd><a href="/nba-draft-savant">Draft profile</a></dd>':'')+(LINKS.nba&&LINKS.nba[id]?'<dt>NBA Savant</dt><dd><a href="/nba-savant">NBA card</a></dd>':'')+'</dl></section>'+wonCard(d,i,sn,a[9],a[11],a[12])+spotCard(d,T,id,sn)+'</div></div>';
      // zones
      var tr=IDX.seasons.filter(function(x){return x.season===sn;})[0]||{};
      var zs=ZONES.map(function(z){var zsm=function(k){return (S.gt&&d.samples[k+'_g'])||d.samples[k];},n=zsm(z[2])[i]||0,all=zsm('n_fg')[i]||0,r=R[z[3]];var fgv=M.column(d,z[3],{adj:false,gt:S.gt})||[],zn=zsm(z[2])||[],at=0,mk=0;(r.pool?r.pool.ids:[]).forEach(function(j){if(M.ok(fgv[j])&&zn[j]){at+=zn[j];mk+=zn[j]*fgv[j];}});var m=at?mk/at:null;/* all their shots together, not a mean of men: 1-for-1 is no 40-for-100 */return {name:z[1],x:z[4],y:z[5],freq:all?Math.round(100*n/all):0,fg:r.tracked?r.value:null,pct:r.tracked&&r.pct!=null?r.pct:null,avg:m,n:n};});
      if(tr.shots){
        O.shoot+='<section class="card full"><div class="hd"><h2>Shot zones</h2><span class="meta keep">Size: share of shots · colour: FG% percentile</span></div><div class="ctxg"><div>'+court(zs,sn,'Shot zones: '+zs.map(function(z){return z.name+', '+z.freq+'% of shots'+(z.pct!=null?', '+ord(z.pct)+' percentile':'');}).join('; '))+
        '</div><div class="twrap"><table class="tbl"><thead><tr><th>Zone</th><th class="r">Share</th><th class="r">FG%</th><th class="r">D1 '+esc((p[C.pos]||'').toLowerCase())+'s</th><th class="r">Pctl</th></tr></thead><tbody>'+zs.map(function(z){return '<tr><td>'+z.name+'</td><td class="r">'+z.freq+'%</td><td class="r">'+(M.ok(z.fg)?num(z.fg)+'%':'—')+'</td><td class="r">'+(M.ok(z.avg)?num(z.avg)+'%':'—')+'</td><td class="r">'+(z.pct==null?'—':z.pct)+'</td></tr>';}).join('')+'</tbody></table></div></div></section>';
      } else O.shoot+='<section class="card full"><div class="hd"><h2>Shot zones</h2></div>'+empty('Shot locations are not tracked this season.')+'</section>';
      O.games+='<section class="card full"><div class="hd"><h2>Points by game</h2><div class="legend"><span>Tap a bar for that game</span><span><i class="lgb"></i>Last five games</span><span><i class="lgl"></i>Five-game average</span><span>Dashed: season average</span></div></div><div class="glh" id="ptschart"></div></section>';
      // play context: shot chart, shot clock, clutch (from 2025-26)
      var ctx=playerCtx(X,id,p[C.name],sn);O.shoot=X&&X.kind==='full'?ctx+O.shoot:O.shoot+ctx;
      // splits
      if(tab==='games')O.games+=splitCard(T.splits[String(ix)]||{},M.logSplits(L),sn);
      // game log
      O.games+='<section class="card full"><div class="hd"><h2>Game log</h2><span class="meta">'+esc(sn)+', '+L.length+' games. Non-D1 games are flagged and count in no rate.'+(L.some(function(g){return g.min==null;})?' A dash for minutes: ESPN lists none for his team that night, so they are not tracked and the game counts in no rate.':'')+(L.some(function(g){return oneBox(T,g);})?' A game tagged One box: ESPN has no player lines for the opponent, so it counts in no rate.':'')+short(T)+'</span></div><p class="spw">Tap a game to see that night against his usual.</p><div class="twrap"><table class="tbl glog"><thead><tr><th>Date</th><th>Opponent</th><th>Result</th><th class="r hide-s">Min</th><th class="r">Pts</th><th class="r hide-s">FG</th><th class="r hide-s">3P</th><th class="r hide-s">FT</th><th class="r hide-s">Reb</th><th class="r hide-s">Ast</th><th class="r hide-s">TO</th><th class="r hide-s">Stl</th><th class="r hide-s">Blk</th></tr></thead><tbody>'+L.slice().reverse().map(function(g){var w=g.pf>g.pa;return '<tr data-g="'+esc(g.gid)+'"><td class="num"><button type="button" class="gb" aria-expanded="false"><span class="xn">'+g.date+'</span></button></td><td><span class="gop">'+(g.neutral||g.home?'vs ':'at ')+teamLink(g.opp)+'</span>'+roundTag(a[13],g.gid,sn,g.post)+(oneBox(T,g)?'<span class="tag">One box</span>':'')+'<small class="show-s">'+(g.min==null?'':num(g.min,0)+' min, ')+g.fgm+'–'+g.fga+' FG, '+g.m3+'–'+g.a3+' 3P<br>'+g.reb+' reb, '+g.ast+' ast</small></td><td class="num '+(w?'res-w':'res-l')+'">'+(g.nd?(w?'W ':'L ')+g.pf+'–'+g.pa:gameLink(sn,g.gid,(w?'W ':'L ')+g.pf+'–'+g.pa))+'</td><td class="r hide-s">'+num(g.min,0)+'</td><td class="r">'+g.pts+'</td><td class="r hide-s">'+g.fgm+'–'+g.fga+'</td><td class="r hide-s">'+g.m3+'–'+g.a3+'</td><td class="r hide-s">'+g.ftm+'–'+g.fta+'</td><td class="r hide-s">'+g.reb+'</td><td class="r hide-s">'+g.ast+'</td><td class="r hide-s">'+g.tov+'</td><td class="r hide-s">'+g.stl+'</td><td class="r hide-s">'+g.blk+'</td></tr>';}).join('')+'</tbody></table></div></section>';
      // career
      if(a[7]){
        var K=careerOf(id,rows,a[7]),CK=['pts','ts','bi','fg3','ast_pct','usg'],few=function(k){return CK.indexOf(k)>0?' hide-s':'';};
        O.career+=careerCharts(id,K,sn,p);
        O.career+='<section class="card full"><div class="hd"><h2>Season by season</h2><span class="meta">From 2009-10. The small number is his percentile vs D1 at his position, adjusted where the stat has it; under the player rating and Savant value it is his place in the country</span></div><div class="twrap"><table class="tbl"><thead><tr><th>Season</th><th>Team</th><th class="r hide-s">G</th><th class="r hide-s">Min</th><th class="r">Player rating</th><th class="r">Savant value</th>'+CK.map(function(k){return '<th class="r'+few(k)+'">'+esc(statOf(k).label)+'</th>';}).join('')+'</tr></thead><tbody>'+K.map(function(x,k){var r=x.r,no=function(q){return q?' <small class="pct">No. '+n0(q.rank)+'</small>':'';};return '<tr'+(r.s===sn?' class="me"':'')+'><td class="num"><a href="#player-'+esc(id)+'/'+r.s+'/career">'+esc(r.s)+'</a></td><td>'+teamLink(r.t)+(k&&r.t!==rows[k-1].t?'<small class="sub2">Transferred</small>':'')+'</td><td class="r hide-s">'+r.g+'</td><td class="r hide-s">'+num(r.m,0)+'</td><td class="r">'+(M.ok(x.rating)?sg(x.rating)+no(x.rr):'—')+'</td><td class="r">'+(M.ok(x.value)?num(x.value)+no(x.vr):'—')+'</td>'+CK.map(function(k){var v=(r.v[k]||[]);return '<td class="r'+few(k)+'">'+(M.ok(v[0])?esc(M.display(statOf(k),v[0],S.per)):'—')+(v[1]!=null?' <small class="pct">'+v[1]+'</small>':'')+'</td>';}).join('')+'</tr>';}).reverse().join('')+'</tbody></table></div></section>';
      }
      // comps
      var cm=cr.cmp||[];O.career+='<section class="card full"><div class="hd"><h2>Nearest players</h2><span class="meta">Same position, about the same age, finished seasons. The model’s view, not a verdict.</span></div>'+(cm.length?'<div class="twrap"><table class="tbl"><thead><tr><th>Player</th><th class="hide-s">Season</th><th>Team</th><th class="r">Match</th></tr></thead><tbody>'+cm.map(function(c){return '<tr><td><a href="#player-'+esc(c[0])+'/'+c[2]+'">'+esc(c[1])+'</a><small class="show-s">'+esc(c[2])+'</small></td><td class="num hide-s">'+esc(c[2])+'</td><td>'+teamLink(c[3])+'</td><td class="r">'+Math.round(c[4]*100)+'</td></tr>';}).join('')+'</tbody></table></div>':empty('Needs a qualified season and an age on file.'))+'</section>';
      // CBB Coaching Savant: the coaches whose systems used players most like him
      var PF=a[3],pf=PF&&PF.rows?PF.rows[id]:null;
      if(pf&&pf.length)O.career+='<section class="card full"><div class="hd"><h2>Coaches who used players like him</h2><span class="meta">CBB Coaching Savant · similarity, not a prediction</span></div><div class="twrap"><table class="tbl"><thead><tr><th>Coach</th><th class="r">Match</th></tr></thead><tbody>'+pf.map(function(c){return '<tr><td><a href="'+CBCS+encodeURIComponent(c[0])+'">'+esc(PF.names[c[0]]||c[0])+'</a></td><td class="r">'+(c[1]==null?'—':c[1])+'</td></tr>';}).join('')+'</tbody></table></div><p class="pool-n">'+esc(PF.label)+'</p></section>';
      var defs=function(inner){return '<section class="card full"><div class="hd"><h2>What these numbers mean</h2></div><div class="exp">'+inner+'</div></section>';};
      if(ctx.indexOf('ctxg')>=0||ctx.indexOf('Shot clock')>=0)O.shoot+=defs('<details><summary>Shot charts, shot clock and clutch</summary>'+ctxExplain(['Shot chart','Shot areas','Shot clock (estimated)','Clutch','After own timeouts'])+'</details>');
      h+=(tab==='next'?nextTab(a[4],a[5],p,d,i,sn):({'':O.over,shooting:shotCard(a[6],id)+O.shoot,games:O.games,career:O.career})[tab])+'</div>';
      pending.push(function(){GAMES.slice().forEach(function(x){gameToggle(x,true);});});
      pending.push(function(){var el=$('#ptschart');if(el&&L.length)el.innerHTML=chartPts(L.filter(function(g){return g.min>0;}),Math.max(300,el.clientWidth));});
      return {html:h,cur:'leaders',name:p[C.name],more:playerFiles(id,sn,rows)};
    });
  });
}

/* ---------- team ---------- */
/* A team's page, the same way: how good, then who plays together, then how they play. */
var TTABS=[['','Overview'],['lineups','Lineups'],['style','How they play'],['build','Next season']];
function vTeam(id,season,tab){
  if(!TTABS.some(function(t){return t[0]===tab;}))tab='';
  var sn=season||S.season;
  return loadCB('links.json').catch(function(){return null;}).then(function(LK){var PV=prevRot(LK,id,sn);
  return Promise.all([load('teams/'+sn+'.json'),load('t/'+sn+'/'+id+'.json').catch(function(){return null;}),load('s/'+sn+'.json'),loadCtx(sn,id),LK,PV&&S.rotPrev?loadCtx(PV.season,PV.team):null,PV&&S.rotPrev?load('t/'+PV.season+'/'+PV.team+'.json').catch(function(){return null;}):null].concat(tab?(tab==='style'&&sn===IDX.current?[NX('matchups').catch(function(){return null;})]:[]):[NX('made-'+sn).catch(function(){return null;}),NX('home').catch(function(){return null;}),sn===IDX.current?NX('twins').catch(function(){return null;}):null].concat(sn===IDX.current?['wins','big-games','portal'].map(function(f){return NX(f).catch(function(){return null;});}):[null,null,null],!tab&&seasonOver(sn)?pastFiles(sn):null,tab?null:roundsOf(sn)))).then(function(a){
    if(PV&&a[5]){PV.X=a[5];PV.T=a[6];}
    var tb=a[0],T=a[1],d=a[2],X=a[3],r=tb.teams.filter(function(x){return x.id===id;})[0];
    if(!r||!T)return {html:empty('No file for that team this season.'),cur:'teams'};
    S.lastT=id;var names=T.roster,byId={};d.players.forEach(function(p,i){byId[p[C.id]]=i;});
    var tr=IDX.seasons.filter(function(x){return x.season===sn;})[0]||{};
    var hc=a[4]&&a[4].ts?a[4].ts[id+'|'+sn]:null,hcl=hc&&hc.length?' · Coach: '+hc.map(function(c){return '<a href="'+CBCS+encodeURIComponent(c[0])+'&season='+sn+'">'+esc(c[1])+'</a>'+(c[2]?' (interim)':'');}).join(', '):'';
    var h='<div class="ap wide">'+backPill('#teams','Team ratings')+'<header class="lhd gls ent">'+teamMark(id)+'<div><h1>'+esc(r.full||r.name)+'</h1><p>'+(sn===IDX.current?'<a class="cfl" href="#predictions/march/'+raceOf(r.conf)+'">'+esc(confName(r.conf,sn))+'</a>':esc(confName(r.conf,sn)))+' · '+r.w+'–'+r.l+' vs D1'+(r.cw==null?'':', <span class="nw">'+r.cw+'–'+r.cl+'</span> in conference')+hcl+'</p></div><div class="lhb">'+seasonPick('tseason',allSeasons(),sn)+'</div></header>'+subTabs('team-'+id,sn,TTABS,tab,r.name),O={over:'',units:'',style:''};
    /* 1.5.0: a D1 rank on every team stat, from the shared rule (savant-cbb.js teamRanks), the pool named */
    var RK=M.teamRanks(tb,r),nD=tb.teams.length;
    /* where they stand, in bold (Adam, Dec 29, 2026: "what position they are in like bold") */
    var rb=function(k,nm){var x=RK[k];return '<div class="rkb">'+(x&&x.rank?(nm?nm+' ':'')+'<b>'+ord(x.rank)+(x.word?' '+x.word:'')+'</b> of '+x.of+' D1':'Not ranked')+'</div>';},tl=function(k,name,v,lead,say){return '<div class="kpi">'+kpiName('t:'+k,name)+'<div class="v'+(lead?' lead':'')+'">'+v+'</div>'+rb(k)+'<div class="s">'+say+'</div></div>';};
    O.over+='<div class="kpis k8">'+tl('net','Net rating',sg(r.net),1,'opponent adjusted')+tl('adjo','Offense',num(r.adjo),0,'opponent adjusted')+tl('adjd','Defense',num(r.adjd),0,'opponent adjusted')+tl('sos','Schedule',sg(r.sos),0,'its opponents’ average net')
      +(r.market!=null?tl('market','Market',sg(r.market),0,'points, from '+mktSrc(tb,sn)+(r.gap==null?'':'<b class="gapw">'+(r.gap?'We have them '+Math.abs(r.gap)+(Math.abs(r.gap)===1?' place ':' places ')+(r.gap>0?'higher':'lower'):'We have them in the same place')+'</b>')):'<div class="kpi"><div class="k">Market</div><div class="v">No line</div><div class="s">no closing lines on file</div></div>')
      +tl('bpi','ESPN’s BPI',sg(r.bpi),0,'Basketball Power Index, ESPN’s own rating'+(r.netrank?'<b class="gapw">'+ord(r.netrank)+' in the NCAA’s NET</b>':''))+tl('tempo','Pace',num(r.tempo),0,'possessions per 40 minutes')+tl('luck','Luck',sg(r.luck),0,'wins above expected')+'</div>'+kpiMore();
    /* a season that is over: how it ended and what they won come first */
    if(!tab)O.over=finishCard(a[13]&&a[13].fin,id,sn)+O.over+teamHonors(a[13],r,tb,names,sn);
    /* the page's own red and blue percentile bars (Adam, Dec 31, 2026: "Usual red and blue horizontal bars"), against every qualified man
       in D1, whatever his position: the same number as the rating's bar on his own page. A small sample is hatched, as there */
    var PL=M.places(d),rbar=function(i,k,who){var x=M.row(d,REG,statOf(k),i,{adj:true,gt:false,per:S.per,poolName:'all'});x.likelyPct=null;return M.ok(x.pct)?bar(x,k==='prtg'?'Player rating':'Savant value','sm rob',who):'';},few0='<span class="pos">—</span><small>'+(d.values.prtg?'Hardly played':'Not yet')+'</small>';
    O.over+='@@MADE@@';
    O.over+='<div class="cols"><section class="card"><div class="hd"><h2>Roster</h2><span class="meta">By minutes. Player rating (predictive): how good he is per 100 possessions, opponent adjusted. Savant value: the points he added over an average D1 player, '+esc(sn)+'. No. is his place in the country. A national place takes half his team’s minutes for the rating and 30% for Savant value, so men who play less show their share of the minutes instead. The bars are percentiles among all D1 players who qualify, at any position: red is good, blue is not.</span></div><div class="twrap"><table class="tbl ros"><thead><tr><th>Player</th><th class="hide-s">Pos</th><th class="r hide-s">Min</th><th class="r">Player rating</th><th class="r">Savant value</th></tr></thead><tbody>'+names.filter(function(n,k){var i=byId[n[0]];return k<13||(i!=null&&d.values.prtg&&M.ok(d.values.prtg.r[i]));}).map(function(n){var i=byId[n[0]],rr=i==null?null:ratingRank(d,i,'prtg'),q=i==null?null:PL(i).top,V=i==null?null:M.valueRank(d,i),pr=i==null||!d.values.prtg?null:d.values.prtg.r[i],ms=i==null||!d.values.min_share?null:d.values.min_share.r[i],no=function(x){return x?'<small>No. '+n0(x.rank)+'</small>':M.ok(ms)?'<small>'+Math.round(ms)+'% of min</small>':'';};return '<tr><td class="who">'+playerLink(n[0],n[1])+'<small>'+esc(n[3]||'')+'<span class="show-s">'+(n[2]?(n[3]?' · ':'')+esc(n[2]):'')+'</span></small></td><td class="pos hide-s">'+esc(n[2]||'')+'</td><td class="r hide-s">'+num(n[4],0)+'</td><td class="r val">'+(M.ok(pr)?'<b'+(rr?'':' class="lt"')+'>'+esc(M.display(statOf('prtg'),pr,S.per))+'</b>'+rbar(i,'prtg',n[1])+no(rr):few0)+'</td><td class="r val">'+(V&&M.ok(pr)?'<b'+(q?'':' class="lt"')+'>'+esc(M.display(statOf('value'),V.value,S.per))+'</b>'+rbar(i,'value',n[1])+no(q):few0)+'</td></tr>';}).join('')+'</tbody></table></div></section>';
    var res=T.results.slice(-10).reverse(),madeH=needOf(a[10],a[11],r,sn)+(!tab&&a[7]?madeOf(a[7],r,names,sn):'')+portalOf(a[12],r,sn,d,byId),likeH=likeOf(a[9],a[8],r);
    O.over+='<section class="card"><div class="hd"><h2>Results</h2><span class="meta">Last '+res.length+' of '+T.results.length+' games'+short(T)+'</span></div><div class="twrap"><table class="tbl rsl"><thead><tr><th>Date</th><th>Opponent</th><th class="r">Result</th></tr></thead><tbody>'+res.map(function(g){var w=g[5]>g[6];return '<tr><td class="num">'+dateShort(g[1])+'</td><td>'+(g[4]?'vs ':g[3]?'vs ':'at ')+teamLink(g[2])+roundTag(a[14],g[0],sn,g[8])+'</td><td class="r '+(w?'res-w':'res-l')+'">'+(TEAMS[g[2]]?gameLink(sn,g[0],(w?'W ':'L ')+g[5]+'–'+g[6]):(w?'W ':'L ')+g[5]+'–'+g[6])+'</td></tr>';}).join('')+'</tbody></table></div></section></div>';
    // team tables
    var ff=function(k){var x=RK[k];return x&&x.rank?'<small class="rk">'+ord(x.rank)+'</small>':'';};
    if(tab==='style')O.style+=slowCard(a[7],id,r,tb.tempo)+beatCard(a[7],id,r.name,sn,d,byId);
    O.style+='<section class="card full"><div class="hd"><h2>Four factors and shot diet</h2><span class="meta keep">Small number: rank of '+nD+' D1 teams, '+esc(sn)+pbpOf(r,'shot diet')+'</span></div><table class="tbl ffs"><thead><tr><th></th><th class="r">Offense</th><th class="r">Defense</th></tr></thead><tbody>'
      +[['Effective FG%',num(r.efg)+ff('efg'),num(r.oefg)+ff('oefg')],['Turnover %',num(r.tov)+ff('tov'),num(r.otov)+ff('otov')],['Offensive rebound %',num(r.orb)+ff('orb'),num(r.drb==null?null:100-r.drb)+ff('oorb')],['Free-throw rate',num(r.ftr)+ff('ftr'),num(r.oftr)+ff('oftr')],
        ['Shots at the rim, %',num(r.rim)+ff('rim'),num(r.orim)+ff('orim')],['Paint and mid-range, %',num(r.mid)+ff('mid'),num(r.omid)+ff('omid')],['Threes, %',num(r.three)+ff('three'),num(r.othree)+ff('othree')]].map(function(x){return '<tr><td>'+x[0]+'</td><td class="r">'+x[1]+'</td><td class="r">'+x[2]+'</td></tr>';}).join('')+'</tbody></table><p class="meta" style="margin-top:10px">The Defense column is what opponents did against them: their eFG%, turnover rate, offensive rebound rate (100 minus this team’s defensive rebound rate) and free-throw rate. The last three rows are shares of field-goal attempts: at the rim, every other two, and threes. Each rank is among the '+nD+' D1 teams: 1st is best for the four factors (the highest eFG%, the lowest eFG% allowed, and so on); for the shot shares, which are style rather than quality, 1st is the most.</p></section>';
    if(tr.court){
      var n=S.tab5,u=(T.units[n]||[]).slice(0,10);
      // B57: say how much of the season the lineups cover (D1 games whose play-by-play places all ten, garbage time out)
      var cv=M.coverage&&M.coverage(T),covTxt=!cv?'From 2024-25 · D1 games, as on/off, garbage time out':'From '+cv.games+' of '+cv.d1_games+' D1 games, the ones whose play-by-play places all ten · '+Math.round(cv.minutes).toLocaleString('en-US')+' of '+cv.d1_minutes.toLocaleString('en-US')+' minutes'+(cv.share!=null?' ('+num(100*cv.share,0)+'%)':'')+', garbage time out';
      var nm=function(ids){var full=ids.map(function(x){var y=names[x];return y?y[1]:null;});var u=M.unitNames(full.map(function(x){return x||'';}));return full.map(function(x,k){return x?u[k]:'—';}).join(', ');};
      O.units+='<section class="card full"><div class="hd"><h2>Most-used lineups</h2><span class="meta">'+covTxt+' · net per 100 · shrunk pulls small samples to the team and takes out opponents’ shooting luck</span></div><div class="tabs" role="tablist">'+[['5','5-man'],['4','4-man'],['3','3-man'],['2','2-man']].map(function(t){return '<button type="button" role="tab" data-units="'+t[0]+'" aria-selected="'+(t[0]===n)+'">'+t[1]+'</button>';}).join('')+'</div><div class="twrap"><table class="tbl"><thead><tr><th>Unit</th><th class="r">Poss</th><th class="r hide-s">Off</th><th class="r hide-s">Def</th><th class="r">Net</th><th class="r">Shrunk</th></tr></thead><tbody>'+(u.length?u.map(function(x){return '<tr><td class="who">'+esc(nm(x.ids))+'</td><td class="r">'+x.poss+'</td><td class="r hide-s">'+num(x.ortg)+'</td><td class="r hide-s">'+num(x.drtg)+'</td><td class="r">'+sg(x.net)+'</td><td class="r">'+sg(x.est)+'</td></tr>';}).join(''):'<tr><td colspan="6" class="pos">No units with enough possessions yet.</td></tr>')+'</tbody></table></div></section>';
      // pair matrix: ranked list on phones, a matrix on wide screens
      var top8=names.slice(0,8).map(function(x,i){return i;}),pairs={};(T.units['2']||[]).forEach(function(u2){pairs[u2.ids[0]+'-'+u2.ids[1]]=u2;pairs[u2.ids[1]+'-'+u2.ids[0]]=u2;});
      var cell=function(x,y){var q=pairs[x+'-'+y];if(!q)return '<td class="r pos">—</td>';var c=col(Math.max(1,Math.min(99,50+q.est*2)));return '<td class="r pc" style="background:'+c+';color:'+inkOn(c)+'" title="'+q.poss+' possessions">'+sg(q.est)+'</td>';};
      var top8n=M.unitNames(top8.map(function(x){return names[x][1];})),ln=function(x){return esc(top8n[top8.indexOf(x)]);};
      var rank=(T.units['2']||[]).slice().sort(function(a,b){return b.est-a.est;}).slice(0,8);
      O.units+='<section class="card full"><div class="hd"><h2>Pairs</h2><span class="meta">Shrunk net per 100 with both on the floor</span></div><div class="twrap matrix"><table class="tbl mx"><thead><tr><th></th>'+top8.map(function(y){return '<th class="r">'+ln(y)+'</th>';}).join('')+'</tr></thead><tbody>'+top8.map(function(x){return '<tr><td>'+ln(x)+'</td>'+top8.map(function(y){return x===y?'<td class="r pos">·</td>':cell(x,y);}).join('')+'</tr>';}).join('')+'</tbody></table></div><ol class="plist">'+rank.map(function(q){return '<li><span>'+esc(nm(q.ids))+'</span><span class="fig">'+sg(q.est)+'</span></li>';}).join('')+'</ol></section>';
      // with / without
      var a0=S.wwA!=null&&names[S.wwA]?S.wwA:0,on=S.wwOn.filter(function(x){return names[x];}),off=S.wwOff.filter(function(x){return names[x];});
      var w=M.withWithout(T.fives,on,off),base=M.withWithout(T.fives,[],[]);
      O.units+='<section class="card full"><div class="hd"><h2>With / Without</h2><span class="meta">'+covTxt+'</span></div><p class="wwh">How does the team do with some players and without others? Tap a name once for <b>with him</b>, again for <b>without him</b>, and once more to clear it.</p><div class="ww">'+names.slice(0,10).map(function(x,i){var st=on.indexOf(i)>=0?'on':off.indexOf(i)>=0?'off':'any';return '<button type="button" class="wwb '+st+'" data-ww="'+i+'" aria-pressed="'+(st!=='any')+'">'+esc(x[1])+' <small>'+(st==='on'?'with':st==='off'?'without':'not picked')+'</small></button>';}).join('')+'</div><div class="twrap"><table class="tbl"><thead><tr><th></th><th class="r">Min</th><th class="r">Poss</th><th class="r">Off</th><th class="r">Def</th><th class="r">Net</th></tr></thead><tbody><tr><td>'+wwSay(on,off,names)+'</td><td class="r">'+num(w.min,0)+'</td><td class="r">'+w.poss+'</td><td class="r">'+num(w.ortg)+'</td><td class="r">'+num(w.drtg)+'</td><td class="r">'+sg(w.net)+'</td></tr><tr><td>Whole team</td><td class="r">'+num(base.min,0)+'</td><td class="r">'+base.poss+'</td><td class="r">'+num(base.ortg)+'</td><td class="r">'+num(base.drtg)+'</td><td class="r">'+sg(base.net)+'</td></tr></tbody></table></div></section>';
    } else O.units+='<section class="card full"><div class="hd"><h2>Lineups, pairs and With / Without</h2></div>'+empty('Not tracked this season. They start in 2024-25.')+'</section>';
    // who assists whom (1.7.0, from 2022-23): passer to scorer, D1 games with play-by-play, garbage time out
    if(T.assists&&T.assists.length){
      O.units+='<section class="card full"><div class="hd"><h2>Who assists whom</h2><span class="meta">From 2022-23 · D1 games with play-by-play'+pbpOf(r)+', garbage time out · points: 2 for an assisted two, 3 for an assisted three</span></div><div class="twrap"><table class="tbl aw"><thead><tr><th>Passer</th><th>Scorer</th><th class="r">Assists</th><th class="r">Points</th></tr></thead><tbody>'+T.assists.slice(0,12).map(function(q){return '<tr><td class="who">'+playerLink(names[q[0]][0],names[q[0]][1])+'</td><td class="who">'+playerLink(names[q[1]][0],names[q[1]][1])+'</td><td class="r">'+q[2]+'</td><td class="r">'+q[3]+'</td></tr>';}).join('')+'</tbody></table></div></section>';}
    else if(T.assists===undefined&&sn>='2022-23')O.units+='<section class="card full"><div class="hd"><h2>Who assists whom</h2><span class="meta">From 2022-23</span></div>'+empty('It comes with this season\'s next update.')+'</section>';
    else if(T.assists===null||T.assists===undefined)O.units+='<section class="card full"><div class="hd"><h2>Who assists whom</h2><span class="meta">From 2022-23</span></div>'+empty('Not tracked this season. It starts in 2022-23, with play-by-play.')+'</section>';
    // play context (from 2025-26) and the rotation map (from 2023-24)
    if(X&&X.kind==='full')O.style+=teamCtx(X,sn);
    else O.style+='<section class="card full"><div class="hd"><h2>Play context</h2><span class="meta">From '+CTX_FROM+'</span></div>'+empty('Not tracked this season. Possession starts, transition, after-timeout and clutch numbers, the estimated shot clock and the team shot chart start in '+CTX_FROM+'.')+'</section>';
    if(X)O.units+=rotMap(X,T,sn,PV);
    else O.units+='<section class="card full"><div class="hd"><h2>Rotation map</h2><span class="meta">From '+ROT_FROM+'</span></div>'+empty('Not tracked this season. Rotation maps start in '+ROT_FROM+'.')+'</section>';
    var bestV=null;names.slice(0,13).forEach(function(n){var i=byId[n[0]],V=i==null?null:M.valueRank(d,i);if(V&&(!bestV||V.value>bestV.V.value))bestV={n:n,V:V};});
    var VS=statOf('value'),tex=function(t,w,f,so,sa){return '<div class="ex"><strong>'+esc(t)+'.</strong> '+esc(w)+'<div class="meta">Formula: '+esc(f)+'. Source: '+esc(so)+'. '+esc(sa)+'</div></div>';};
    O.over+=likeH+'<section class="card full"><div class="hd"><h2>What the team numbers mean</h2></div><div class="exp"><details><summary>Team ranks and schedule</summary>'
      +tex('D1 rank','Where the team stands on each number among the '+nD+' D1 teams in '+sn+'. 1st is best, except where the rank says hardest (schedule), fastest (pace) or luckiest (luck), and for the shot shares, where 1st is the most.','Rank = 1 + the number of D1 teams with a better value that season, so equal values share a place','WCE’s adjusted ratings and team stats from ESPN box scores and play-by-play, D1 games only','From 2009-10. Early in a season a rank rests on a few games.')
      +tex('Schedule','How good the D1 opponents were: the average adjusted net rating of the D1 teams played, per 100 possessions on a neutral floor.','The mean of each D1 opponent’s net rating, one per game; ranked so 1st is the hardest schedule','WCE’s adjusted ratings from ESPN box scores','From 2009-10. Non-D1 games are left out.')
      +tex('Luck','Wins above or below what the team’s game-by-game ratings expected.','Wins minus the sum of each game’s win chance from the ratings','WCE’s adjusted ratings','From 2009-10. It barely repeats from season to season.')
      +'</details><details><summary>The two numbers on the roster</summary>'
      +tex('Savant value','Points: how many points he added to his team this season over an average D1 player. '+(bestV?bestV.n[1]+'’s '+M.display(VS,bestV.V.value,S.per)+' means about '+Math.abs(Math.round(bestV.V.value))+' points '+(bestV.V.value>=0?'more':'fewer')+' than an average D1 player would have added in the same possessions. ':'')+'0 is average, so a negative number is below it. '+VS.what,VS.formula,VS.source,'From '+VS.start+'. A total: it grows as he plays. The rating in it is unsettled until he has played 10 games.')
      +tex('No.','His place in the country in '+sn+', on the same two lists the Leaders tab shows: Player ratings and Savant value.','Rank = 1 + the number of listed D1 players with a higher number','Same as the lists','A player with too few minutes to be listed has no place: the roster shows his share of the team’s minutes instead, and his number rests on a small sample.')
      +'</details></div></section>';
    if(X){
      var defs=function(name,keys){return '<section class="card full"><div class="hd"><h2>What these numbers mean</h2></div><div class="exp"><details><summary>'+name+'</summary>'+ctxExplain(keys)+'</details></div></section>';};
      if(X.kind==='full')O.style+=defs('Play context',['Possession starts','Transition','After own timeouts','Clutch','Shot clock (estimated)','D1 ranks','Shot chart','Shot areas']);
      O.units+=defs('Rotation map',['Rotation map']);
    }
    O.over=O.over.replace('@@MADE@@',function(){return madeH;});
    if(tab==='build')return vBuild(r,sn,d,byId).then(function(b){return {html:h+b+'</div>',cur:'teams',more:teamFiles(id,sn)};});
    h+=({'':O.over,lineups:O.units,style:O.style})[tab]+'</div>';
    return {html:h,cur:'teams',name:r.name,more:teamFiles(id,sn)};
  });});
}

/* ---------- every stat ---------- */
var POSW={Guard:'guard',Wing:'wing',Forward:'forward',Center:'center',Big:'big'};
/* Any stat but the two the other lists are ranked on: those have rules of their own for who is ranked, and one man can't be 3rd here and 5th
   there on the same number. */
var OWNLIST=['prtg','prtg_o','prtg_d','value'];
/* who a stat ranks: enough possessions, and whatever sample the stat itself asks for. The front page's RAPM card reads it too. */
function leaderMin(sn){return earlyNote(sn)?25:300;}
function leaderIds(d,st,lmin){
  var c=M.column(d,st.key,{adj:S.adj,gt:S.gt})||[],ns=st.sample?M.samples(d,st,st.sample,S.gt):null,pa=(S.gt&&d.samples.poss_g)||d.samples.poss,P=d.players,all=[];
  for(var i=0;i<P.length;i++){if(!M.ok(c[i]))continue;if((pa[i]||0)<lmin)continue;if(ns&&!((ns[i]||0)>0))continue;if(st.key.indexOf('rapm')===0&&(d.samples.rapm_n[i]||0)<REG.rapm_min)continue;if(st.floor&&((ns&&ns[i])||0)<st.floor)continue;all.push(i);}
  return all.sort(function(a,b){return (st.lower?c[a]-c[b]:c[b]-c[a])||(String(P[a][C.id])<String(P[b][C.id])?-1:1);});
}
function vLeaders(stat){
  return withRoles(S.season,load('s/'+S.season+'.json')).then(function(d){
    if(BYK[stat])S.lstat=stat;if(OWNLIST.indexOf(S.lstat)>=0)S.lstat='pts';
    var sn=S.season,over=seasonOver(sn),st=statOf(S.lstat),c=M.column(d,st.key,{adj:S.adj,gt:S.gt})||[],pa=(S.gt&&d.samples.poss_g)||d.samples.poss,P=d.players;
    placesOf(sn,d);
    /* A season a few games old has nobody at 100 possessions, so its minimums start lower. */
    var mins=earlyNote(sn)?[25,50,100,300]:[100,300,500,800],lmin=S.lmin!=null&&mins.indexOf(S.lmin)>=0?S.lmin:leaderMin(sn);
    var menus=whoMenus(d)+pick('lmin','Fewest possessions',mins.map(function(v){return [String(v),v+'+ poss.'];}),String(lmin)),onePos=S.rpos!=='all';
    var all=leaderIds(d,st,lmin);
    var rk={},last=0;all.forEach(function(i,k){if(!k||c[all[k-1]]!==c[i])last=k+1;rk[i]=last;});
    var ids=all.filter(function(i){return inWho(P[i]);}),n=Math.min(S.rmore||50,ids.length),best=c[all[0]];
    var label=(st.pool==='all'&&onePos?S.rpos+'s only, percentiles vs all D1 players':'vs D1'+(onePos?' '+S.rpos.toLowerCase()+'s':' players'))+(S.adj&&M.hasAdj(d,st.key)?', opponent-adjusted':', not adjusted for opponents');
    var h='<div class="ap">'+pageTop('leaders','leaders'),any=c.some(M.ok);
    var top='<div class="lh"><div>'+statPick(st)+'<p>'+whoLine(ids.length,all.length,d,over)+'</p></div><div class="lhm">'+seasonPick('hseason',allSeasons(),sn)+'</div></div><div class="flt">'+menus+'</div>';
    h+=listPanel(top+(shaky(st)?'<p class="pool-n keep">Mostly luck over one season: good college players hardly sit, so there is little to compare them with. <a href="#leaders/rapm">RAPM</a> is the better list.</p>':'')+(ids.length?'':empty(any?'Nobody meets these filters yet. Try a lower minimum or another season.':(st.start&&sn<st.start?'Not tracked in '+sn+'. It starts in '+st.start+'.':'No values for this stat in '+sn+' yet.'))),ids.slice(0,n).map(function(i){
      var p=P[i],r=M.row(d,REG,st,i,{poolName:onePos?'pos':'all',adj:S.adj,gt:S.gt,per:S.per});
      return listRow({i:i,id:p[C.id],rk:n0(rk[i]),pic:photo(p),name:p[C.name],meta:whoMeta(p)+roleTag(p[C.id]),w:100*(st.lower?best/c[i]:c[i]/best),small:r.settling?'Small sample':null,v:esc(M.display(st,c[i],S.per)),od:[r.pct!=null?ord(r.pct)+' percentile':p[C.gp]+' games',n0(pa[i])+' poss.']},sn);
    }))+moreButton(n,ids.length);
    h+='<details class="posn"><summary>What this stat is</summary><p><b>'+esc(st.label)+'.</b> '+esc(st.what)+'</p><p>Formula: '+esc(st.formula)+'. Source: '+esc(st.source)+'. From '+esc(st.start)+'.</p><p>Percentiles are '+esc(label)+', '+esc(sn)+'. Striped bars are small samples.</p></details>'+posNote()+'</div>';
    return {html:h,cur:'leaders'};
  });
}
/* Where a season's market rating comes from (B51, Dec 2026). ESPN's closing lines (cbb.games) unless most of
   them came from collegebasketballdata.com (pipeline/college/lines.py), which the Data Room does not serve:
   teams/<season>.json says so (market_lines) once a season is rebuilt; 2023-24 and 2024-25 were measured (no
   ESPN line in any of their games) before that field existed. */
var MKT_OTHER={'2023-24':1,'2024-25':1};
function mktSrc(tb,sn){var L=tb&&tb.market_lines,other=L?L.cbbd>L.espn:!!MKT_OTHER[sn];return other?'closing lines from collegebasketballdata.com (not in the Data Room)':'spreads';}
/* ---------- shell ---------- */
var lastHash='',rid=0;
/* The page opens on the current season. Until it has settled (the index's default_season is
   still last season), say so and point at the last full one. */
/* B59 (Dec 2026): the RAPM note for the season shown. A finished season said it "firms up as the season goes"
   (Cameron Boozer, 2025-26). index.json says which seasons are over (final); an index from before it did counts every
   season but the newest as over, and a registry without the finished text keeps the early one. */
function rapmNote(sn){
  var done=seasonOver(sn);
  return (done&&REG.rapm_final)||REG.rapm_early;
}
function earlyNote(sn){
  if(!IDX||sn!==IDX.current||IDX.default_season===IDX.current)return '';
  return sn+' has barely started, so most numbers are still settling (a stat marked low sample has not settled yet). Pick '+IDX.default_season+' in the season menu for the last full season.';
}
/* On a phone, focus on a menu that was just redrawn opens it again, so there a pick leaves it closed (Adam, Dec 30, 2026). A keyboard keeps its place. */
var TOUCH=matchMedia('(pointer:coarse)').matches;
/* A control redrawn in place: find it again in the new view by its data attributes. */
function ctlKey(el){
  if(!el||el===document.body||!$('#view').contains(el))return null;
  if(el.id)return '#'+CSS.escape(el.id);
  var k=Object.keys(el.dataset||{});if(!k.length)return null;
  return k.map(function(x){return '[data-'+x.replace(/[A-Z]/g,function(c){return '-'+c.toLowerCase();})+'="'+CSS.escape(el.dataset[x])+'"]';}).join('');
}
/* the skeleton for the page being opened (public/wce-load.js) */
function waiting(h){var k=/^player-/.test(h)?['head bars*2','Loading the player']:/^team-/.test(h)?['head tiles rows','Loading the team']:/^ratings/.test(h)?['title rows*2','Loading the player ratings']:/^savant-value/.test(h)?['title rows*2','Loading Savant value']:h==='all-savant'?['title rows cards','Loading the All-Savant teams']:/^night-/.test(h)?['head bars*2','Loading his night']:/^compare/.test(h)?['title head bars*2','Loading both players']:/^predictions/.test(h)?['title tabs cards','Loading the predictions']:['title rows*2','Loading '+(/^teams/.test(h)?'every team':/^leaders/.test(h)?'the leaders':'the latest season')];return '<wce-loading kind="'+k[0]+'" label="'+k[1]+'">Loading…</wce-loading>';}
function navMark(k){document.querySelectorAll('.nav a').forEach(function(x){x.setAttribute('aria-current',x.dataset.k===k?'page':'false');});}
function render(){
  var h=(location.hash||'#home').slice(1),my=++rid,p,y=window.scrollY,fk=ctlKey(document.activeElement),home=false,back=null;pending=[];
  /* a link that opens a list on the bench or the starters: #leaders/bench, #ratings/starters, #savant-value/bench */
  var rl=/^(leaders|ratings|savant-value|top-20|all-savant|best-games|nba-chances|risers)(\/.+)?\/(bench|starters)$/.exec(h);
  if(rl){S.rrole=rl[3]==='bench'?'bench':'start';S.rmore=null;h=rl[1]+(rl[2]||'');history.replaceState(history.state,'','#'+h);}
  if(MOVED[h]){h=MOVED[h];history.replaceState(history.state,'','#'+h);}
  if(h!==lastHash){back=turnTo(h);if(h.split('/')[0]!==lastHash.split('/')[0]){OPEN={};KX=back&&back.kx||null;}}
  if(h.indexOf('team-')===0){var a=h.slice(5).split('/');S.rbh=a[3]||'';p=vTeam(a[0],a[1],a[2]);}
  else if(TV[h])p=vTeams(h);
  else if(/^leaders(\/|$)/.test(h))p=vLeaders(h.split('/')[1]);
  else if(h==='ratings')p=vRatings();
  else if(/^savant-value(\/|$)/.test(h))p=vSeasons(h.split('/')[1]);
  else if(h==='all-savant')p=vAllSavant();
  else if(h==='ratings/why')p=vWhy();
  else if(h==='best-games')p=vGames();
  else if(h==='nba-chances')p=vPros();
  else if(h==='risers')p=vRisers();
  else if(h==='predictions/march'||h.indexOf('predictions/march/')===0)p=vMarch(h.split('/')[2]);
  else if(h==='predictions/big-games'||h.indexOf('predictions/big-games/')===0){var bv=h.split('/')[2];S.bview=BW[bv]?bv:S.bview==='league'?'league':'field';p=vBig();}
  else if(h.indexOf('night-')===0){var nt=h.slice(6).split('/');p=vNight(nt[0],nt[1],nt[2]);}
  else if(h.indexOf('game-')===0){var gm=h.slice(5).split('/');p=vGame(gm[0],gm[1]);}
  else if(/^compare(\/|$)/.test(h)){var e=h.split('/').map(decodeURIComponent);p=vCompare(e[1],e[2],e[3],e[4]);}
  else if(/^predictions(\/|$)/.test(h))p=vPredictions(h.split('/')[1]);
  else if(h.indexOf('player-')===0){var b=h.slice(7).split('/');p=vPlayer(b[0],b[1],b[2]);}
  else{home=true;p=vHome();}
  if(!home)document.body.classList.remove('view-home');   // the "What is CBB Savant?" panel is for the Players screen
  if(home)navMark('home');   // lit from the first moment, not once the lists are in
  if(h!==lastHash&&!rowWait(h))$('#view').innerHTML=waiting(h);
  p.then(function(r){
    if(my!==rid)return;
    document.body.classList.toggle('view-home',home);
    if(TRAIL[stop])TRAIL[stop].name=stopName(h,r);
    $('#view').innerHTML=r.html;if(r.cur!=='predictions')tuck($('#view'));pending.forEach(function(f){f();});if(back)reopen(back);if(window.wceLoad)wceLoad.ready();
    navMark(r.cur);ahead(h,r);
    var si=IDX.seasons.filter(function(x){return x.season===S.season;})[0]||{};
    $('#scope').textContent='Men’s Division I · '+S.season+(si.through?' · through '+dateShort(si.through):'');
    /* seasons whose blank box scores came from somewhere else: every page that shows one says so (pipeline/college/ncaa_box.py) */
    var cr=$('#src'),at=($('#pseason')||$('#tseason')||{value:/^(player|team)-/.test(h)?h.split('/')[1]:S.season}).value,said=r.html.replace(/<select[\s\S]*?<\/select>/g,''),from=IDX.seasons.filter(function(x){return x.box_from&&(x.season===at||said.indexOf(x.season)>=0);});
    cr.hidden=!from.length;cr.innerHTML=from.length?'<span>ESPN has no player stats for about one game in seven of '+from.map(function(x){return esc(x.season);}).join(' and ')+'. Those box scores are the NCAA’s, from <a href="https://sportsdataverse.org" target="_blank" rel="noopener">'+esc(from[0].box_from)+'</a> (<a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noopener">CC BY 4.0</a>), matched to ESPN’s games by WCE.</span>':'';
    /* A new page starts at the top, and one the reader is back on where he left it. A redraw of the same page (a toggle, a with/without pick,
       a sort) keeps the reader exactly where they were, on every browser. */
    /* From one of a player's or a team's tabs to the next, the tabs stay where they are on the screen. */
    if(h!==lastHash){
      var same=/^(player|team)-/.test(h)&&h.split('/').slice(0,2).join('/')===lastHash.split('/').slice(0,2).join('/'),sw=same&&$('#view .lsw'),two=/^compare\//.test(h)&&/^compare/.test(lastHash);lastHash=h;
      window.scrollTo(0,back?back.y:two?y:sw?Math.min(y,Math.max(0,sw.previousElementSibling.getBoundingClientRect().bottom+window.scrollY-60)):0);
    }
    else{window.scrollTo(0,y);var f=fk&&$('#view').querySelector(fk);if(f&&!(f.tagName==='SELECT'&&TOUCH))try{f.focus({preventScroll:true});}catch(e){}}
  }).catch(function(e){if(my!==rid)return;console.error(e);$('#view').innerHTML='<p class="empty">That page could not load. '+esc(e.message)+'. Refresh to try again.</p>';});
}
document.addEventListener('click',function(e){
  var rc=e.target.closest('.rmr i[data-m]');if(rc){rmShow(rc);return;}
  var t=e.target.closest('[data-per],[data-adj],[data-gt],[data-split],[data-units],[data-tsort],[data-ww],[data-tshot],[data-rprev],[data-rmore],[data-tmore]');if(!t)return;var d=t.dataset;
  if(d.tshot)S.tshot=d.tshot;
  if(d.tmore)S.tmore=true;
  if(d.rmore)S.rmore=+d.rmore;
  if(d.per)S.per=+d.per;if(d.adj!=null)S.adj=d.adj==='1';if(d.gt!=null)S.gt=d.gt==='1';if(d.split)S.splitTab=d.split;if(d.units)S.tab5=d.units;if(d.tsort)S.tsort=d.tsort;if(d.rprev!=null)S.rotPrev=d.rprev==='1';
  if(d.ww!=null){var i=+d.ww,on=S.wwOn.indexOf(i),off=S.wwOff.indexOf(i);if(on>=0){S.wwOn.splice(on,1);S.wwOff.push(i);}else if(off>=0){S.wwOff.splice(off,1);}else S.wwOn.push(i);}
  render();
});
function rmShow(t){var el=$('#rmread');if(!el)return;document.querySelectorAll('.rmr i.rmon').forEach(function(x){x.classList.remove('rmon');});t.classList.add('rmon');var m=+t.dataset.m;el.textContent=t.dataset.rn+', minute '+m+' ('+(m<=20?'first half':'second half')+'): on the floor in '+Math.round(100*t.dataset.v)+'% of games.';}
document.addEventListener('pointerover',function(e){var t=e.target.closest&&e.target.closest('.rmr i[data-m]');if(t)rmShow(t);});
document.addEventListener('change',function(e){
  var id=e.target.id,v=e.target.value;
  if(id==='pool'){S.pool=v;render();}
  if(id==='hseason'){S.season=v;render();}
  if(id==='mview'){S.tmore=false;sameStop('predictions/march'+(v==='odds'?'':'/'+v));render();}
  if(id==='mconf')location.hash='predictions/march/'+(v==='all'?'league':raceOf(v));
  if(id==='rbto'&&v){var who=location.hash.slice(8).split('/')[0],B=S.rbs&&S.rbs[v];if(B&&B.add.indexOf(who)<0&&B.add.length<8)B.add.push(who);location.hash='team-'+v+'/'+IDX.current+'/build/'+(B?rbWrite(RBD.D,B):who);}
  if(id==='gyear'){S.gyear=v;S.rmore=null;render();}
  if(id==='rclass'){S.rclass=v;S.rmore=null;render();}
  if(id==='mwho'||id==='trl'){S[id]=v;S.tmore=false;if(id==='mwho'&&v==='bubble')S.msort='in';render();}
  if(id==='pseason'||id==='tseason'){var at=location.hash.split('/');location.hash=at[0]+'/'+v+(at[2]?'/'+at[2]:'');}   // the same tab, another season
  if(id==='rkey'||id==='rpos'||id==='rconf'||id==='rrole'){S[id]=v;S.rmore=null;render();}
  if(id==='tview'){S.tview[location.hash.slice(1)]=+v;S.tsort=null;render();}
  if(id==='tconf'){S.tconf=v;S.tmore=false;render();}
  if(id==='vby')location.hash='#savant-value'+(v?'/'+v:'');
  if(id==='splitsel'){S.splitTab=v;render();}
  if(id==='lmin'){S.lmin=+v;render();}
  if((id==='cs0'||id==='cs1')&&S.cmp){S.cmp[+id.slice(2)].s=v;location.hash=cmpHref(S.cmp[0],S.cmp[1]);}
});
var q=$('#q'),res=$('#res');
/* players whose name holds the letters typed, latest season first */
function findPlayers(v,n){return SEARCH.players.filter(function(p){return fold(p[1]).indexOf(v)>=0||aka(p[1],v);}).sort(function(a,b){return b[3].localeCompare(a[3])||b[5]-a[5];}).slice(0,n);}
function fold(x){return String(x).toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'');}
// Names a player goes by that ESPN does not carry (B112): [the name people type, ESPN's name]. Each has a source in
// api/_core.js ALIASES, which the connector reads; tools/savant-cbb/check.mjs holds the two lists together.
var ALIASES=[['budd clark','adam clark']];
function aka(name,v){var n=fold(name);return ALIASES.some(function(a){return a[1]===n&&a[0].indexOf(v)>=0&&v.indexOf(' ')>0;});}   // accent-blind: "andres" finds Andrés
q.addEventListener('input',function(){
  var v=fold(q.value.trim());if(!v||!SEARCH){res.hidden=true;return;}
  var hits=SEARCH.teams.filter(function(t){return fold(t[1]).indexOf(v)>=0;}).slice(0,3).map(function(t){return '<li><a href="#team-'+esc(t[0])+'">'+esc(t[1])+'<small>Team · '+esc(confName(t[3]))+'</small></a></li>';})
    .concat(findPlayers(v,7).map(function(p){return '<li><a href="#player-'+esc(p[0])+'">'+esc(p[1])+'<small>'+esc(tname(p[2])+' · '+(p[4]||'')+' · '+p[3])+'</small></a></li>';}));
  res.innerHTML=hits.length?hits.join(''):'<li class="none">No players or teams match.</li>';res.hidden=false;
});
q.addEventListener('keydown',function(e){if(e.key==='Escape'){res.hidden=true;q.blur();}if(e.key==='Enter'){var a=res.querySelector('a');if(a){location.hash=a.getAttribute('href');res.hidden=true;q.value='';}}});
res.addEventListener('click',function(){res.hidden=true;q.value='';});
document.addEventListener('click',function(e){if(!e.target.closest('.search'))res.hidden=true;});
window.addEventListener('hashchange',render);
