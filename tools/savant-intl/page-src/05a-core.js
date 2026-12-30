(function(){
'use strict';
/* International Savant. Every league, season and country comes from /intl/index.json: no league name,
   key or season is written in this script, so a new registry entry shows up in the picker with no
   page change (spec §2). Data: /intl/<path>.json (gzip, see vercel.json). */
var $=function(s,r){return (r||document).querySelector(s);};
var $$=function(s,r){return Array.prototype.slice.call((r||document).querySelectorAll(s));};
var BASE='/intl/',cache={};
var IDX=null,REG=null,BYK={},PEOPLE=[],PBY={},MOVED={},LG={},CN={};
var S={};
var MIN_POOL=20;              // spec §11 step 8: no pool under 20 (the pipeline's C.MIN_POOL)
var STATE_KEYS=['view','league','season','p','team','country','stat','pool','per','adj','gt','lpos','lmin','sort','lsz','ww'];
var KEEP=['league','season','pool','per','adj','gt'];
var DEF={pool:'pos',per:'75',adj:'1',gt:'0'};

function esc(s){return String(s==null?'':s).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c];});}
function load(p){if(!cache[p])cache[p]=(window.wceLoad?wceLoad.fetch:fetch)(BASE+p+'.json').then(function(r){if(!r.ok)throw new Error(p+': '+r.status);return r.json();}).then(p.indexOf('/team/')>0?realPM:function(d){return d;}).catch(function(e){delete cache[p];throw e;});return cache[p];}
/* A team file's games with no plus-minus. The feed sends 0 for every man before 2012-13, and a real one is never all
   zeros (a team's add up to five times its margin), so those become null and read as a dash, not as zero (B617). */
function realPM(d){var i=(d.log_cols||[]).indexOf('pm'),has={},k;if(i<0)return d;
  for(k in d.logs)d.logs[k].forEach(function(r){if(r[i])has[r[0]]=1;});
  for(k in d.logs)d.logs[k].forEach(function(r){if(!has[r[0]])r[i]=null;});return d;}
function ok(v){return typeof v==='number'&&isFinite(v);}

/* ---------- numbers ---------- */
// Python's round (half to even), so a percentile computed here matches the pipeline's int(round(x)).
function rhe(x){var f=Math.floor(x),r=x-f;if(Math.abs(r-0.5)<1e-9)return f%2===0?f:f+1;return Math.round(x);}
/* THE percentile function: share of the pool below, plus half the ties, x100, rounded; flipped for a
   lower-is-better stat. The pool is whatever list of values the caller passes (qualified players). */
function pctile(v,vals,lower){
  if(!ok(v))return null;var below=0,ties=0,n=0;
  for(var i=0;i<vals.length;i++){var x=vals[i];if(!ok(x))continue;n++;if(x<v)below++;else if(x===v)ties++;}
  if(!n)return null;var p=100*(below+0.5*ties)/n;return rhe(lower?100-p:p);
}
function ord(n){var s=['th','st','nd','rd'],v=n%100;return n+(s[(v-20)%10]||s[v]||s[0]);}
function fx(v,d){return ok(v)?(+v).toFixed(d==null?1:d):'—';}
function sgn(v,d){d=d==null?1:d;if(!ok(v))return '—';if(Math.abs(v)<0.5*Math.pow(10,-d))return (0).toFixed(d);return (v>0?'+':'−')+Math.abs(v).toFixed(d);}
function perF(per,poss,min){return per==='100'?100:per==='40'?(ok(poss)&&ok(min)&&min>0?poss/min*40:null):75;}
// minutes played, garbage time and all (min_all); min goes with poss, garbage time out, and only sets the per 40 rates
function minsOf(x){return ok(x.min_all)?x.min_all:x.min;}
// gp_min: the games whose minutes the box or the play-by-play has, sent only when that is not every game
function mpgNote(p){var g=ok(p.gp_min)?p.gp_min:p.gp;
  if(!g||!ok(minsOf(p)))return 'not listed in the box score';
  return fx(minsOf(p)/g,1)+' a game'+(g<p.gp?' in the '+g+' with minutes listed':'');}
function wl(x){return x.w+'–'+x.l+(x.d?'–'+x.d:'');}
function perLabel(per){return per==='40'?'per 40 min':'per '+per;}
function suffix(s){return /in metres/.test(s.what||'')?' m':'';}
function fmtV(s,v,c){
  if(!ok(v))return '—';
  switch(s.unit){
    case 'per':var f=perF(c.per,c.poss,c.min);return f==null?'—':(v*f).toFixed(1);
    case 'pct1':return (+v).toFixed(1)+'%';
    case 'sgn1':return sgn(v,1);
    case 'num2':return (+v).toFixed(2);
    default:return (+v).toFixed(1)+suffix(s);
  }
}
function dshort(d){if(!d)return '';var m=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'],p=String(d).split('-');return m[+p[1]-1]+' '+(+p[2])+(p[0]?', '+p[0]:'');}
function dmon(d){var m=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'],p=String(d).split('-');return m[+p[1]-1]+' '+(+p[2]);}
function cmToFt(cm){if(!ok(cm))return '';var t=Math.round(cm/2.54),f=Math.floor(t/12);return f+'′'+(t-f*12)+'″';}

/* ---------- colour: the blue, grey, red scale read from the theme tokens ---------- */
var SC={};
function cssv(n){return getComputedStyle(document.documentElement).getPropertyValue(n).trim();}
function hex(h){h=h.replace('#','');return [parseInt(h.slice(0,2),16),parseInt(h.slice(2,4),16),parseInt(h.slice(4,6),16)];}
function readScale(){SC={lo:hex(cssv('--lo')),mid:hex(cssv('--mid')),hi:hex(cssv('--hi')),tend:hex(cssv('--tend')),ink:hex(cssv('--text')),dark:hex(cssv('--on-primary'))};}
function mixc(a,b,t){return a.map(function(c,i){return Math.round(c+(b[i]-c)*t);});}
function rgbOf(p){p=Math.max(0,Math.min(100,p));return p<=50?mixc(SC.lo,SC.mid,p/50):mixc(SC.mid,SC.hi,(p-50)/50);}
function rgb(a){return 'rgb('+a.join(',')+')';}
function col(p){return rgb(rgbOf(p));}
function lum(a){var c=a.map(function(x){x/=255;return x<=0.04045?x/12.92:Math.pow((x+0.055)/1.055,2.4);});return 0.2126*c[0]+0.7152*c[1]+0.0722*c[2];}
function contrast(a,b){var x=lum(a),y=lum(b);return (Math.max(x,y)+0.05)/(Math.min(x,y)+0.05);}
// the on-bar number takes whichever ink reads better on that fill (measured: dark ink, 4.9:1 or more)
function inkOn(a){return contrast(a,SC.ink)>=contrast(a,SC.dark)?rgb(SC.ink):rgb(SC.dark);}
/* A stable colour per team code (no club colours are in the data): a hue from the code, darkened
   until light ink on it measures at least 4.5:1. */
function teamRGB(code){
  var h=0,s=String(code||'?');for(var i=0;i<s.length;i++)h=(h*31+s.charCodeAt(i))>>>0;
  var hue=h%360,sat=.46,l=.34,c=(1-Math.abs(2*l-1))*sat,x=c*(1-Math.abs((hue/60)%2-1)),m=l-c/2,r,g,b;
  if(hue<60){r=c;g=x;b=0;}else if(hue<120){r=x;g=c;b=0;}else if(hue<180){r=0;g=c;b=x;}else if(hue<240){r=0;g=x;b=c;}else if(hue<300){r=x;g=0;b=c;}else{r=c;g=0;b=x;}
  var a=[r,g,b].map(function(v){return Math.round((v+m)*255);});
  while(contrast(a,SC.ink)<4.6)a=a.map(function(v){return Math.round(v*.92);});
  return a;
}
function ini(n){return String(n||'').split(/[\s-]+/).filter(Boolean).map(function(w){return w.charAt(0);}).join('').toUpperCase().slice(0,2)||'?';}
function badgeSpan(name,team,cls){var a=teamRGB(team);return '<span class="ib '+cls+'" style="background:'+rgb(a)+';color:'+rgb(SC.ink)+'" aria-hidden="true">'+esc(ini(name))+'</span>';}
// never a broken image: a headshot that fails becomes the initials badge in the team's colour;
// a player under 18 never gets a headshot at all (ground rule 7)
function face(p,cls){
  cls=cls||'mini';
  if(p.img&&!p.minor)return '<img class="hs-i '+cls+'" src="'+esc(p.img)+'" alt="" loading="lazy" referrerpolicy="no-referrer" data-n="'+esc(p.name)+'" data-t="'+esc(p.team)+'" data-c="'+esc(cls)+'">';
  return badgeSpan(p.name,p.team,cls);
}
document.addEventListener('error',function(e){var t=e.target;if(t&&t.classList&&t.classList.contains('hs-i')){var w=document.createElement('span');w.innerHTML=badgeSpan(t.dataset.n,t.dataset.t,t.dataset.c);t.replaceWith(w.firstChild);}},true);
function flag(iso,cls){if(!iso)return '';return '<img'+(cls?' class="'+cls+'"':'')+' src="'+BASE+'flags/'+esc(iso)+'.svg" alt="" width="20" height="15" loading="lazy" onerror="this.style.visibility=\'hidden\'">';}
var DN=null;try{DN=new Intl.DisplayNames(['en'],{type:'region'});}catch(e){}
function cname(iso,fallback){var n=null;try{n=DN&&iso?DN.of(String(iso).toUpperCase()):null;}catch(e){}return n||fallback||String(iso||'').toUpperCase();}

/* ---------- md5 (RFC 1321), for the careers shard: int(md5(id)[:4], 16) % shards ---------- */
function md5(str){
  function add(x,y){var l=(x&0xFFFF)+(y&0xFFFF);return (((x>>16)+(y>>16)+(l>>16))<<16)|(l&0xFFFF);}
  function rol(n,c){return (n<<c)|(n>>>(32-c));}
  function cmn(q,a,b,x,s,t){return add(rol(add(add(a,q),add(x,t)),s),b);}
  function ff(a,b,c,d,x,s,t){return cmn((b&c)|(~b&d),a,b,x,s,t);}
  function gg(a,b,c,d,x,s,t){return cmn((b&d)|(c&~d),a,b,x,s,t);}
  function hh(a,b,c,d,x,s,t){return cmn(b^c^d,a,b,x,s,t);}
  function ii(a,b,c,d,x,s,t){return cmn(c^(b|~d),a,b,x,s,t);}
  var s=unescape(encodeURIComponent(str)),n=s.length,x=[],i;
  for(i=0;i<n;i++)x[i>>2]|=s.charCodeAt(i)<<((i%4)*8);
  x[n>>2]|=0x80<<((n%4)*8);x[(((n+8)>>6)<<4)+14]=n*8;
  var a=1732584193,b=-271733879,c=-1732584194,d=271733878;
  for(i=0;i<x.length;i+=16){
    var oa=a,ob=b,oc=c,od=d,k=function(j){return x[i+j]|0;};
    a=ff(a,b,c,d,k(0),7,-680876936);d=ff(d,a,b,c,k(1),12,-389564586);c=ff(c,d,a,b,k(2),17,606105819);b=ff(b,c,d,a,k(3),22,-1044525330);
    a=ff(a,b,c,d,k(4),7,-176418897);d=ff(d,a,b,c,k(5),12,1200080426);c=ff(c,d,a,b,k(6),17,-1473231341);b=ff(b,c,d,a,k(7),22,-45705983);
    a=ff(a,b,c,d,k(8),7,1770035416);d=ff(d,a,b,c,k(9),12,-1958414417);c=ff(c,d,a,b,k(10),17,-42063);b=ff(b,c,d,a,k(11),22,-1990404162);
    a=ff(a,b,c,d,k(12),7,1804603682);d=ff(d,a,b,c,k(13),12,-40341101);c=ff(c,d,a,b,k(14),17,-1502002290);b=ff(b,c,d,a,k(15),22,1236535329);
    a=gg(a,b,c,d,k(1),5,-165796510);d=gg(d,a,b,c,k(6),9,-1069501632);c=gg(c,d,a,b,k(11),14,643717713);b=gg(b,c,d,a,k(0),20,-373897302);
    a=gg(a,b,c,d,k(5),5,-701558691);d=gg(d,a,b,c,k(10),9,38016083);c=gg(c,d,a,b,k(15),14,-660478335);b=gg(b,c,d,a,k(4),20,-405537848);
    a=gg(a,b,c,d,k(9),5,568446438);d=gg(d,a,b,c,k(14),9,-1019803690);c=gg(c,d,a,b,k(3),14,-187363961);b=gg(b,c,d,a,k(8),20,1163531501);
    a=gg(a,b,c,d,k(13),5,-1444681467);d=gg(d,a,b,c,k(2),9,-51403784);c=gg(c,d,a,b,k(7),14,1735328473);b=gg(b,c,d,a,k(12),20,-1926607734);
    a=hh(a,b,c,d,k(5),4,-378558);d=hh(d,a,b,c,k(8),11,-2022574463);c=hh(c,d,a,b,k(11),16,1839030562);b=hh(b,c,d,a,k(14),23,-35309556);
    a=hh(a,b,c,d,k(1),4,-1530992060);d=hh(d,a,b,c,k(4),11,1272893353);c=hh(c,d,a,b,k(7),16,-155497632);b=hh(b,c,d,a,k(10),23,-1094730640);
    a=hh(a,b,c,d,k(13),4,681279174);d=hh(d,a,b,c,k(0),11,-358537222);c=hh(c,d,a,b,k(3),16,-722521979);b=hh(b,c,d,a,k(6),23,76029189);
    a=hh(a,b,c,d,k(9),4,-640364487);d=hh(d,a,b,c,k(12),11,-421815835);c=hh(c,d,a,b,k(15),16,530742520);b=hh(b,c,d,a,k(2),23,-995338651);
    a=ii(a,b,c,d,k(0),6,-198630844);d=ii(d,a,b,c,k(7),10,1126891415);c=ii(c,d,a,b,k(14),15,-1416354905);b=ii(b,c,d,a,k(5),21,-57434055);
    a=ii(a,b,c,d,k(12),6,1700485571);d=ii(d,a,b,c,k(3),10,-1894986606);c=ii(c,d,a,b,k(10),15,-1051523);b=ii(b,c,d,a,k(1),21,-2054922799);
    a=ii(a,b,c,d,k(8),6,1873313359);d=ii(d,a,b,c,k(15),10,-30611744);c=ii(c,d,a,b,k(6),15,-1560198380);b=ii(b,c,d,a,k(13),21,1309151649);
    a=ii(a,b,c,d,k(4),6,-145523070);d=ii(d,a,b,c,k(11),10,-1120210379);c=ii(c,d,a,b,k(2),15,718787259);b=ii(b,c,d,a,k(9),21,-343485551);
    a=add(a,oa);b=add(b,ob);c=add(c,oc);d=add(d,od);
  }
  return [a,b,c,d].map(function(v){var h='';for(var j=0;j<4;j++)h+=('0'+((v>>(j*8))&255).toString(16)).slice(-2);return h;}).join('');
}
function shardOf(id){var n=(IDX.files&&IDX.files.careers_shards)||64,i=parseInt(md5(id).slice(0,4),16)%n;var w=String(n-1).length;return 'careers/'+('000'+i).slice(-Math.max(2,w));}

/* ---------- leagues and seasons, all from index.json ---------- */
function seasonsOf(k){var l=LG[k];return l?l.seasons.map(function(s){return s.season;}).sort().reverse():[];}
function seasonInfo(k,sn){var l=LG[k];return l?(l.seasons.filter(function(s){return s.season===sn;})[0]||null):null;}
function defLeague(){var l=IDX.leagues.filter(function(x){return x.seasons&&x.seasons.length;})[0];return l?l.key:null;}
function curLeague(){return S.league&&LG[S.league]&&LG[S.league].seasons.length?S.league:defLeague();}
function curSeason(k){var ss=seasonsOf(k);return ss.indexOf(S.season)>=0?S.season:ss[0];}
function yr(sn){return parseInt(String(sn).slice(0,4),10);}
/* a season's position buckets: the ABA League's smallest men first, the others in the file's order as they have always been */
function bucketsOf(l,info){var o=['Guard','Wing','Big'],k=Object.keys((info||{}).pool_n||{});return noShots(l)?k.sort(function(a,b){return o.indexOf(a)-o.indexOf(b);}):k;}
function familyStart(l,fam){return fam==='box'?l.box_from:l.pbp_from;}
/* a league whose shot locations are never ours to show (index.json shots_from null): the sentence that says so */
function noShots(l){return l&&l.shots_from===null?'The '+l.name+' does not open its shot locations, so there is no shot chart and no zone stat for it.':'';}
function teamName(tm,code,short){var t=tm&&tm[code];return t?(short?(t.short||t.name):t.name):code;}
function teamsMap(k,sn){return load(k+'/'+sn+'/teams').then(function(t){var m={};(t.teams||[]).forEach(function(x){m[x.team]=x;});return {file:t,by:m};}).catch(function(){return {file:null,by:{}};});}

/* ---------- URL state (deep-linkable: ?league=&season=&p=) ---------- */
function readURL(){S={};var q=new URLSearchParams(location.search);STATE_KEYS.forEach(function(k){var v=q.get(k);if(v!=null&&v!=='')S[k]=v;});}
function href(o,keep){
  var n={};if(keep!==false)KEEP.forEach(function(k){if(S[k]!=null)n[k]=S[k];});
  Object.keys(o||{}).forEach(function(k){n[k]=o[k];});
  var q=new URLSearchParams();STATE_KEYS.forEach(function(k){var v=n[k];if(v==null||v===''||DEF[k]===String(v))return;q.set(k,v);});
  var s=q.toString();return s?'?'+s:location.pathname;
}
function opt(k){return S[k]!=null?S[k]:DEF[k];}
function mode(){var pool=opt('pool'),gt=opt('gt')==='1',adj=opt('adj')!=='0'&&pool!=='raw'&&!gt;return {pool:pool,adj:adj,gt:gt,per:opt('per')};}

/* ---------- search over people.json ---------- */
function norm(s){return String(s||'').normalize('NFD').replace(/[̀-ͯ]/g,'').replace(/[^a-zA-Z0-9 ]/g,' ').toLowerCase().replace(/\s+/g,' ').trim();}
function search(q){
  q=norm(q);if(!q)return [];var out=[];
  for(var i=0;i<PEOPLE.length;i++){var p=PEOPLE[i],n=p._n,sc=-1;if(n.indexOf(q)===0)sc=0;else if(n.indexOf(' '+q)>=0)sc=1;else if(n.indexOf(q)>=0)sc=2;else{var ws=q.split(' ');if(ws.length>1&&ws.every(function(w){return n.indexOf(w)>=0;}))sc=3;}if(sc>=0)out.push([sc,p]);}
  out.sort(function(a,b){return a[0]-b[0]||a[1].name.localeCompare(b[1].name);});
  return out.slice(0,12).map(function(x){return x[1];});
}
function wireSearch(inp,list){
  var act=-1;
  function draw(){
    var r=search(inp.value);act=-1;
    if(!inp.value.trim()){list.hidden=true;list.innerHTML='';return;}
    list.innerHTML=r.length?r.map(function(p){var l=LG[p.league];return '<li><a href="'+esc(href({p:p.id,league:p.league,season:p.season,view:null,team:null,country:null}))+'">'+flag(p.iso)+'<span>'+esc(p.name)+'</span><small>'+esc((l?l.short:p.league)+' · '+(p.team||'')+' · '+p.season)+'</small></a></li>';}).join(''):'<li class="none">No player by that name in the seasons on file.</li>';
    list.hidden=false;
  }
  inp.addEventListener('input',draw);
  inp.addEventListener('keydown',function(e){var a=$$('a',list);if(!a.length)return;
    if(e.key==='ArrowDown'||e.key==='ArrowUp'){e.preventDefault();act=(act+(e.key==='ArrowDown'?1:-1)+a.length)%a.length;a.forEach(function(x,i){x.classList.toggle('on',i===act);});}
    else if(e.key==='Enter'){e.preventDefault();(a[act]||a[0]).click();}
    else if(e.key==='Escape'){list.hidden=true;}});
}

/* ---------- shared bits of markup ---------- */
function sh(title,meta,tag){return '<div class="sh"><'+(tag||'h2')+'>'+esc(title)+'</'+(tag||'h2')+'>'+(meta?'<span class="meta">'+esc(meta)+'</span>':'')+'</div>';}
function seg(name,opts,v,label,dis){return '<span class="seg" role="group" aria-label="'+esc(label)+'">'+opts.map(function(o){return '<button type="button" data-set="'+name+'" data-v="'+esc(o[0])+'" aria-pressed="'+(String(o[0])===String(v))+'"'+(dis&&dis(o[0])?' disabled':'')+'>'+esc(o[1])+'</button>';}).join('')+'</span>';}
function selCtl(name,label,opts,v){return '<label class="ctl"><span>'+esc(label)+'</span><select class="sel" data-set="'+name+'">'+opts.map(function(o){return o.group?'<optgroup label="'+esc(o.group)+'">'+o.items.map(function(x){return '<option value="'+esc(x[0])+'"'+(String(x[0])===String(v)?' selected':'')+'>'+esc(x[1])+'</option>';}).join('')+'</optgroup>':'<option value="'+esc(o[0])+'"'+(String(o[0])===String(v)?' selected':'')+'>'+esc(o[1])+'</option>';}).join('')+'</select></label>';}
function ctlWrap(label,inner){return '<div class="ctl"><span>'+esc(label)+'</span>'+inner+'</div>';}
function leagueCtl(k,sn){
  var ls=IDX.leagues.filter(function(l){return l.seasons.length;}).map(function(l){return [l.key,l.name];});
  return selCtl('league','Competition',ls,k)+selCtl('season','Season',seasonsOf(k).map(function(s){return [s,s];}),sn);
}
function perCtl(){return ctlWrap('Unit',seg('per',[['75','Per 75'],['100','Per 100'],['40','Per 40 min']],opt('per'),'Unit'));}
function errBlock(msg){return '<p class="err">'+esc(msg)+' <button type="button" data-retry>Try again</button></p>';}
function pcChip(p,lower){if(!ok(p))return '';return '<span class="pc" style="background:'+col(p)+';color:'+inkOn(rgbOf(p))+'" title="'+esc(ord(p))+' percentile">'+p+'</span>';}
