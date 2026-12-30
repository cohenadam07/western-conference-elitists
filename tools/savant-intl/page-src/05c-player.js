
/* ---------- percentiles: stored where the file has them, computed here (pctile) where it does not ---------- */
function valOf(x,i,m){return m.gt?x.gt[i]:(m.adj&&ok(x.adj[i])?x.adj[i]:x.raw[i]);}
function widened(d,pos){var w=d.pools&&d.pools.pos&&d.pools.pos.widened;return !pos||!!(w&&Object.prototype.hasOwnProperty.call(w,pos));}
function poolMembers(d,p,pool){
  var q=d._q||(d._q=d.players.filter(function(x){return x.q;}));
  if(pool==='all')return q;
  if(pool==='age'){if(!ok(p.age))return null;var a=q.filter(function(x){return ok(x.age)&&Math.abs(x.age-p.age)<=0.5;});return a.length>=MIN_POOL?a:null;}
  return widened(d,p.pos)?q:q.filter(function(x){return x.pos===p.pos;});
}
function storedKey(m){if(m.gt)return null;if(m.pool==='raw'||(m.pool==='pos'&&!m.adj))return 'raw';if(m.pool==='pos')return 'pos';if(m.adj&&(m.pool==='all'||m.pool==='age'))return m.pool;return null;}
function pctFor(d,p,i,m){
  var s=BYK[d.stats[i]],k=storedKey(m);
  if(k){var v=p.pc[k]?p.pc[k][i]:null;return v;}               // a number, null, or 'later' (age pool under 20)
  var mem=poolMembers(d,p,m.pool==='raw'?'pos':m.pool);
  if(!mem)return 'later';
  return pctile(valOf(p,i,m),mem.map(function(x){return valOf(x,i,m);}),s.lower);
}
function poolLabel(d,p,m,sn){
  var P=d.pools||{},lb;
  if(m.pool==='all'||((m.pool==='pos'||m.pool==='raw')&&!p.pos))lb=(P.all||{}).label;
  else if(m.pool==='age')lb=(P.age||{}).label+', '+sn;
  else if(widened(d,p.pos))lb=(P.pos||{}).widened_label;
  else lb=(P[m.adj?'pos':'raw']||{}).label;
  lb=String(lb||'').replace(/\{pos\}/g,String(p.pos||'player').toLowerCase());
  if(!m.adj)lb=lb.replace('schedule-adjusted','raw');
  if(m.gt)lb=lb.replace(', raw',', raw with garbage time');
  return lb;
}
function colAllNull(d,i,m){d._nn=d._nn||{};var k=i+(m.gt?'g':m.adj?'a':'r');if(d._nn[k]==null)d._nn[k]=!d.players.some(function(x){return ok(valOf(x,i,m));});return d._nn[k];}
/* why a family is off in a season it would normally cover: the season's own drop (it failed a gate), as the
   connector reads it. Null for a season before the family starts, which says "not tracked before". */
function dropWhy(d,fam,k){
  var t=(d.drops||[]).filter(function(x){return (k==='fd'&&/^fouls drawn/i.test(x))||(fam==='pbp'&&/play-by-play stats/i.test(x))||(fam==='court'&&/lineup|on\/off|RAPM/i.test(x))||(fam==='shots'&&/shot/i.test(x));})[0];
  return t?t.slice(t.indexOf(': ')+2):null;
}
function rowOf(d,p,i,m,l,sn){
  var k=d.stats[i],s=BYK[k];if(!s)return null;
  if(s.family==='shots'&&noShots(l))return null;         // said once, under the controls and in the shot chart's place
  var r={i:i,s:s,ctx:s.kind==='context',n:p.n[i]};
  if(d.tracked&&d.tracked[k]===false)return Object.assign(r,{state:'nt',since:familyStart(l,s.family),why:dropWhy(d,s.family,k)});
  if(m.gt&&!(d.families&&d.families.pbp))return Object.assign(r,{state:'nt',since:l.pbp_from,why:dropWhy(d,'pbp')});
  var v=valOf(p,i,m);r.v=v;
  if(!ok(v))return Object.assign(r,{state:colAllNull(d,i,m)?'later':(r.n?'low':'none')});
  var pc=pctFor(d,p,i,m);
  if(pc==='later')return Object.assign(r,{state:'agepool'});
  if(!ok(pc))return Object.assign(r,{state:'unranked'});
  r.state='ok';r.pct=pc;
  var k2=s.settle,st=d.settle?d.settle[k2]:null;
  r.settle=ok(st)?st:null;r.settling=ok(st)&&ok(r.n)&&r.n<st;
  if(r.settling&&ok(p.likely[i])){var mem=poolMembers(d,p,m.pool==='raw'?'pos':m.pool)||[];r.likely=p.likely[i];r.likelyPct=pctile(p.likely[i],mem.map(function(x){return valOf(x,i,m);}),s.lower);}
  if(m.pool==='pos'&&m.adj&&!m.gt&&ok(p.adj[i])&&ok(p.pc.raw[i])&&p.pc.raw[i]!==pc)r.tick=p.pc.raw[i];
  return r;
}
function bar(r,label){
  var a=r.pct,c=r.ctx?SC.tend:rgbOf(a),cs=rgb(c);
  var aria=label+': '+ord(a)+' percentile'+(r.ctx?' (how much, not how good)':'')+(r.tick!=null?', '+ord(r.tick)+' before the schedule adjustment':'')+(r.likelyPct!=null?'; small sample, likely to settle near the '+ord(r.likelyPct):'');
  var h='<span class="bar" role="img" aria-label="'+esc(aria)+'"><i class="g" style="left:25%"></i><i class="g" style="left:50%"></i><i class="g" style="left:75%"></i><i class="f'+(r.settling?' h':'')+'" style="width:'+Math.max(a,1)+'%;background-color:'+cs+'"></i>';
  if(r.tick!=null)h+='<i class="k" style="left:'+r.tick+'%" title="'+esc(ord(r.tick)+' before the schedule adjustment')+'"></i>';
  if(r.likelyPct!=null)h+='<i class="d" style="left:'+r.likelyPct+'%" title="'+esc('Likely to settle near the '+ord(r.likelyPct))+'"></i>';
  if(!r.settling&&a>=14){var e=a;if(r.tick!=null&&r.tick<a&&a-r.tick<10)e=Math.min(e,r.tick-1);h+='<i class="n" style="right:calc('+(100-e)+'% + 6px);color:'+inkOn(c)+'">'+a+'</i>';}
  else{var o=a;[r.tick,r.likelyPct].forEach(function(x){if(x!=null&&x>=a&&x-a<10)o=Math.max(o,x+1);});h+='<i class="n" style="left:calc('+o+'% + 7px)">'+a+'</i>';}
  return h+'</span>';
}
function explainer(r,d,p,l,m,sn,id){
  var s=r.s;
  return '<div class="ex" id="'+id+'" hidden><b>'+esc(s.label)+'.</b> '+esc(s.what)+'<dl>'+
    '<dt>Formula</dt><dd>'+esc(s.formula)+'</dd><dt>Source</dt><dd>'+esc(s.source)+'</dd>'+
    (s.sample?'<dt>Sample</dt><dd>'+esc(s.sample)+'</dd>':'')+
    '<dt>His sample</dt><dd>'+(ok(r.n)?esc(fx(r.n,0)+(s.unit==='per'||s.n==='poss'?' possessions':s.n==='on_poss'?' on-court possessions':' ('+String(s.n||'').replace(/^n_/,'')+')')):'—')+(r.settle!=null?(d.settle_beyond&&d.settle_beyond.indexOf(s.settle)>=0?' · settles beyond '+esc(fx(r.settle,0))+', more than any season holds':' · settles at '+esc(fx(r.settle,0))):' · settle point not measured yet')+'</dd>'+
    '<dt>Tracked from</dt><dd>'+esc(s.family==='shots'&&noShots(l)?'not tracked':familyStart(l,s.family))+'</dd>'+
    (s.lower?'<dt>Direction</dt><dd>Lower is better; the percentile is flipped.</dd>':'')+
    (r.ctx?'<dt>Context</dt><dd>How much, not how good: the bar shows volume, not quality.</dd>':'')+
    '</dl></div>';
}
function prow(r,d,p,l,m,sn){
  var s=r.s,label=(s.key==='pir'?l.pir_label:s.label),xid='ex-'+s.key;
  var btn='<button type="button" aria-expanded="false" aria-controls="'+xid+'" data-ex>'+esc(label)+'</button>';
  var sub='',barH,val='—';
  var c={per:m.per,poss:p.poss,min:p.min};
  if(r.state==='nt'){sub=r.s.key==='fd'&&r.why?'Left out of many '+esc(sn)+' box scores':r.why?'Dropped for '+esc(sn)+' (failed a data check)':'Not tracked before '+r.since;barH='<span class="bar none">not tracked</span>';}
  else if(r.state==='later'){sub='';barH='<span class="bar none">not published for '+esc(sn)+'</span>';}
  else if(r.state==='none'){barH='<span class="bar none">no attempts</span>';}
  else if(r.state==='low'){barH='<span class="bar none">low sample</span>';}
  else{
    val=fmtV(s,r.v,c);
    if(r.state==='agepool')barH='<span class="bar none">age pool under '+MIN_POOL+' this season</span>';
    else if(r.state==='unranked')barH='<span class="bar none">not ranked: '+(p.q?'no pool value':'below the minutes to qualify')+'</span>';
    else{
      barH=bar(r,label);
      if(r.settling)sub=r.likely!=null?'Likely to settle at '+fmtV(s,r.likely,c):'Small sample';
      else if(s.lower)sub='Lower is better';
    }
  }
  var unit=s.unit==='per'&&val!=='—'?'<small>'+esc(perLabel(m.per))+'</small>':'';
  return '<div class="pr'+(r.state!=='ok'?' off':'')+'"><div class="pl">'+btn+'<wce-why k="intl.'+s.key+'"></wce-why>'+(sub?'<small>'+esc(sub)+'</small>':'')+'</div>'+barH+'<div class="pv">'+esc(val)+unit+'</div>'+explainer(r,d,p,l,m,sn,xid)+'</div>';
}

/* ---------- FIBA court (centimetres from the basket's centre, y toward half court) ---------- */
// The three-point line by season. FIBA moved it to 6.75 m (6.60 m in the corners) from 2010-11; 6.25 m
// before (leagues.three_line in the pipeline). index.json carries it per season; the rule below is only
// the fallback for a season entry without it.
function threeLine(sn){
  for(const l of (IDX&&IDX.leagues)||[])for(const x of l.seasons||[])if(x.season===sn&&x.three_line)return x.three_line;
  return yr(sn)>=2010?{arc:675,corner:660}:{arc:625,corner:625};
}
function zoneAt(x,y,sn){
  var t=threeLine(sn),d=Math.hypot(x,y),by=t.corner<t.arc?Math.sqrt(t.arc*t.arc-t.corner*t.corner):0;
  var three=(Math.abs(x)>=t.corner&&y<=by)||(y>by&&d>=t.arc);
  if(three)return (y<=by&&Math.abs(x)>=t.corner-50)?'c3':'ab3';
  return d<125?'rim':d<420?'smid':'lmid';
}
function courtSVG(bins,grid,sn,zavg,title){
  var t=threeLine(sn),by=t.corner<t.arc?Math.sqrt(t.arc*t.arc-t.corner*t.corner):0,BL=-157.5,Y2=880;
  var h='<svg class="court" viewBox="-770 -180 1540 1080" role="img" aria-label="'+esc(title)+'"><rect class="bg" x="-770" y="-180" width="1540" height="1080"/>';
  var mx=0;bins.forEach(function(b){mx=Math.max(mx,b[2]);});
  bins.forEach(function(b){
    var x=b[0]*grid,y=b[1]*grid,cx=x+grid/2,cy=y+grid/2;if(cy>Y2||cy<BL)return;
    var z=zoneAt(cx,cy,sn),fg=b[3]/b[2]*100,av=zavg[z],p=ok(av)?Math.max(0,Math.min(100,50+(fg-av)*1.6)):50;
    var sz=grid*(0.42+0.58*Math.sqrt(b[2]/mx)),o=(grid-sz)/2;
    h+='<rect x="'+(x+o).toFixed(1)+'" y="'+(y+o).toFixed(1)+'" width="'+sz.toFixed(1)+'" height="'+sz.toFixed(1)+'" fill="'+col(p)+'"><title>'+b[2]+' shots, '+b[3]+' made</title></rect>';
  });
  var lane=yr(sn)>=2010?'<rect class="cl" x="-245" y="'+BL+'" width="490" height="580"/>':'<path class="cl" d="M-300 '+BL+' L-180 422.5 L180 422.5 L300 '+BL+'"/>';
  h+='<path class="cl" d="M-750 '+Y2+' L-750 '+BL+' L750 '+BL+' L750 '+Y2+'"/>'+lane+'<circle class="cl" cx="0" cy="422.5" r="180"/>'+
    '<path class="cl" d="M-125 0 A125 125 0 0 0 125 0"/><line class="cl" x1="-90" y1="-37.5" x2="90" y2="-37.5"/><circle class="cl" cx="0" cy="0" r="22.5"/>'+
    '<path class="c3" d="M'+(-t.corner)+' '+BL+' L'+(-t.corner)+' '+by.toFixed(1)+' A'+t.arc+' '+t.arc+' 0 0 0 '+t.corner+' '+by.toFixed(1)+' L'+t.corner+' '+BL+'"/></svg>';
  return h;
}
function zoneKeys(d){return REG.stats.filter(function(s){return s.family==='shots'&&/_fg$/.test(s.key)&&d.stats.indexOf(s.key)>=0;}).map(function(s){return s.key.replace(/_fg$/,'');});}
function zonePool(d,mem){var z={};zoneKeys(d).forEach(function(k){var i=d.stats.indexOf(k+'_fg'),a=0,b=0;mem.forEach(function(x){if(ok(x.raw[i])&&ok(x.n[i])){a+=x.raw[i]*x.n[i];b+=x.n[i];}});z[k]=b?a/b:null;});return z;}

/* ---------- rolling chart ---------- */
function rollSVG(logs,C,per,title,W){
  // R leaves a right margin for the season average's label, so it sits beside its line, not on it
  W=Math.max(300,Math.round(W||720));var H=W<560?200:240,L=44,R=W<560?58:72,T=14,B=28,win=5;
  var rate=function(a){var pts=0,ps=0,mn=0;a.forEach(function(g){pts+=g[C.pts];ps+=g[C.poss];mn+=g[C.min];});return per==='40'?(mn?pts/mn*40:null):(ps?pts/ps*(+per):null);};
  var pts=logs.map(function(g,i){return rate(logs.slice(Math.max(0,i-win+1),i+1));});
  var avg=rate(logs),mx=Math.max.apply(null,pts.concat([avg]).filter(ok))*1.12||10;
  var step=mx>60?20:mx>30?10:5,top=Math.ceil(mx/step)*step;
  var X=function(i){return L+(logs.length<2?0:(W-L-R)*i/(logs.length-1));},Y=function(v){return T+(H-T-B)*(1-v/top);};
  var h='<svg class="roll" viewBox="0 0 '+W+' '+H+'" role="img" aria-label="'+esc(title)+'">';
  for(var v=0;v<=top;v+=step)h+='<line class="ax" x1="'+L+'" x2="'+(W-R)+'" y1="'+Y(v)+'" y2="'+Y(v)+'"/><text x="'+(L-8)+'" y="'+(Y(v)+4)+'" text-anchor="end">'+v+'</text>';
  if(ok(avg))h+='<line class="av" x1="'+L+'" x2="'+(W-R)+'" y1="'+Y(avg)+'" y2="'+Y(avg)+'"/><text class="avl" x="'+(W-R+6)+'" y="'+(Y(avg)-3)+'">season</text><text class="avl" x="'+(W-R+6)+'" y="'+(Y(avg)+11)+'">'+avg.toFixed(1)+'</text>';
  h+='<path class="ln" d="'+pts.map(function(v,i){return (i?'L':'M')+X(i).toFixed(1)+' '+Y(ok(v)?v:0).toFixed(1);}).join(' ')+'"/>';
  pts.forEach(function(v,i){if(ok(v))h+='<circle class="pt" cx="'+X(i).toFixed(1)+'" cy="'+Y(v).toFixed(1)+'" r="3"><title>'+esc(logs[i][C.date]+' vs '+logs[i][C.opp]+': '+v.toFixed(1))+'</title></circle>';});
  [0,Math.floor((logs.length-1)/2),logs.length-1].filter(function(x,i,a){return a.indexOf(x)===i;}).forEach(function(i){h+='<text x="'+X(i)+'" y="'+(H-8)+'" text-anchor="'+(i===0?'start':i===logs.length-1?'end':'middle')+'">'+esc(dmon(logs[i][C.date]))+'</text>';});
  return h+'</svg>';
}

/* ---------- the player card ---------- */
function vPlayer(){
  var id=S.p=MOVED[S.p]||S.p,pe=PBY[id];   // a retired id (one man, two codes) opens the card he keeps
  return load(shardOf(id)).catch(function(){return {};}).then(function(sh0){
    var car=sh0[id]||null,seas=(car&&car.seasons)||[];
    var lk=S.league,sn=S.season;
    var has=function(k,s){return seas.some(function(x){return x.league===k&&x.season===s;})||(pe&&pe.league===k&&pe.season===s);};
    if(!(lk&&sn&&LG[lk]&&has(lk,sn))){
      var best=seas.slice().sort(function(a,b){return b.season.localeCompare(a.season)||(LG[a.league]?LG[a.league].tier:9)-(LG[b.league]?LG[b.league].tier:9);})[0];
      if(best){lk=best.league;sn=best.season;}else if(pe){lk=pe.league;sn=pe.season;}
    }
    if(!lk||!LG[lk])throw new Error('unknown player');
    return load(lk+'/'+sn+'/players').then(function(d){
      var p=null;for(var i=0;i<d.players.length;i++)if(d.players[i].id===id){p=d.players[i];break;}
      if(!p)throw new Error('player not in '+lk+' '+sn);
      var teams=(p.teams&&p.teams.length?p.teams:[p.team]).filter(Boolean);
      return Promise.all([teamsMap(lk,sn)].concat(teams.map(function(t){return load(lk+'/'+sn+'/team/'+t).catch(function(){return null;});}))).then(function(a){
        renderPlayer(d,p,lk,sn,car,a[0].by,a.slice(1).filter(Boolean));
      });
    });
  });
}
function renderPlayer(d,p,lk,sn,car,tm,tfs){
  var l=LG[lk],m=mode(),si=seasonInfo(lk,sn)||{};
  document.title=p.name+' · '+l.name+' '+sn+' | International Savant';
  setRobots(p.minor);
  var c={per:m.per,poss:p.poss,min:p.min};
  // header
  var lnk=p.links||{},chips='';
  if(lnk.nba)chips+='<a class="lk" href="/nba-savant?p='+encodeURIComponent(lnk.nba)+'">NBA Savant card <span aria-hidden="true">↗</span></a>';
  if(lnk.cbb)chips+='<a class="lk" href="/cbb-savant#player-'+encodeURIComponent(lnk.cbb)+'">CBB Savant card <span aria-hidden="true">↗</span></a>';
  if(lnk.draft)chips+='<a class="lk" href="/nba-draft-savant">NBA Draft Savant profile <span aria-hidden="true">↗</span></a>';
  var seas=((car&&car.seasons)||[]).slice().sort(function(a,b){return a.season.localeCompare(b.season)||(LG[a.league]?LG[a.league].tier:9)-(LG[b.league]?LG[b.league].tier:9);});
  var ribbon=seas.length?'<div class="ribbon" role="list" aria-label="Career across competitions">'+seas.map(function(x){var L2=LG[x.league],cur=x.league===lk&&x.season===sn;return '<a role="listitem" href="'+esc(href({p:p.id,league:x.league,season:x.season}))+'"'+(cur?' aria-current="true"':'')+'><b>'+esc((L2?L2.short:x.league)+' '+x.season)+'</b>'+esc((x.team||'')+' · '+x.gp+' g')+'</a>';}).join('')+'</div>':'';
  var age=ok(p.age)?'<span><b>'+fx(p.age,1)+'</b> age on Feb 1</span>':'<span>age not available</span>';
  var h='<div class="wrap"><section class="idc">'+face(p,'hs')+'<div><h1 class="vtitle">'+esc(p.name)+'</h1>'+
    '<div class="idm"><span class="fl">'+flag(p.iso)+'<b>'+esc(p.nat_name||cname(p.iso,p.nat))+'</b></span>'+age+
    (ok(p.ht)?'<span><b>'+p.ht+' cm</b> '+cmToFt(p.ht)+'</span>':'')+(ok(p.wt)?'<span><b>'+p.wt+' kg</b></span>':'')+
    '<span><a href="'+esc(href({team:p.team,p:null,league:lk,season:sn}))+'"><b>'+esc(teamName(tm,p.team))+'</b></a></span>'+
    '<span>'+esc(l.name+' '+sn)+'</span><span><b>'+esc(p.pos||'No position bucket yet')+'</b>'+(p.listed?' (listed '+esc(p.listed.toLowerCase())+')':'')+'</span>'+
    (p.minor?'<span>Under 18: no photo</span>':'')+'</div>'+(chips?'<div class="links">'+chips+'</div>':'')+'</div></section>'+ribbon;
  // KPIs: the season's sample
  h+='<div class="kpis"><div><span>Games</span><b>'+p.gp+'</b><small>'+(p.gs==null?'starts not tracked':p.gs+' started')+'</small></div><div><span>Minutes</span><b>'+fx(minsOf(p),0)+'</b><small>'+mpgNote(p)+'</small></div><div><span>Possessions</span><b>'+fx(p.poss,0)+'</b><small>on the floor, garbage time out</small></div><div><span>Pool</span><b>'+(p.q?'Qualified':'Not yet')+'</b><small>'+(p.q?'in the percentile pools':'shown against qualified players')+'</small></div></div>';
  // controls
  var poolOpts=(l.pools||['position']).map(function(k){var key=k==='position'?'pos':k;return [key,{pos:'Position',raw:'Position, raw',all:'All positions',age:'Same age'}[key]||k];});
  var cl=seas.length?seas.map(function(x){return x.league;}).filter(function(x,i,a){return a.indexOf(x)===i&&LG[x];}):[lk];
  var cs=seas.filter(function(x){return x.league===lk;}).map(function(x){return x.season;}).sort().reverse();if(cs.indexOf(sn)<0)cs.unshift(sn);
  h+='<div class="ctls">'+selCtl('pleague','Competition',cl.map(function(k){return [k,LG[k].name];}),lk)+selCtl('pseason','Season',cs.map(function(s){return [s,s];}),sn)+
    selCtl('pool','Pool',poolOpts,m.pool)+perCtl()+
    ctlWrap('Values',seg('adj',[['1','Adjusted'],['0','Raw']],m.adj?'1':'0','Adjusted or raw',function(){return m.pool==='raw'||m.gt;}))+
    ctlWrap('Garbage time',seg('gt',[['0','Out'],['1','In']],m.gt?'1':'0','Garbage time',function(v){return v==='1'&&!(d.families&&d.families.pbp);}))+'</div>';
  h+='<p class="poolline">Percentiles <b>'+esc(poolLabel(d,p,m,sn))+'</b>. They compare per-possession rates; the unit changes the numbers shown, not the order.'+(m.gt?' With garbage time in, every percentile is computed on this page from the same pool\'s garbage-time-in values.':'')+'</p>';
  (d.drops||[]).filter(function(x){return !/box scores only/i.test(x);}).forEach(function(x){h+='<p class="poolline">'+esc(sn)+': '+esc(x)+'.</p>';});
  // percentile groups
  var rows=d.stats.map(function(k,i){return rowOf(d,p,i,m,l,sn);}).filter(Boolean);
  var groups=REG.groups.map(function(g){
    var rs=rows.filter(function(r){return r.s.group===g;});if(!rs.length)return '';
    var late=rs.some(function(r){return r.s.family!=='box';}),since=late&&!(noShots(l)&&rs.some(function(r){return r.s.family==='box';}))?l.pbp_from:l.box_from;   // the ABA League: the group's first, and a later stat says so on its own row
    var ctx=rs[0].ctx;
    return '<div class="grp"><h3>'+esc(ctx?'CONTEXT':g.toUpperCase())+'<small>'+esc((ctx?'how much, not how good · ':'')+'from '+since)+'</small></h3>'+rs.map(function(r){return prow(r,d,p,l,m,sn);}).join('')+'</div>';
  }).join('');
  h+='<section class="sec">'+sh('Percentiles',l.name+' '+sn+' · through '+dmon(si.through||IDX.through))+'<div class="groups">'+groups+'</div>'+
    '<div class="legend"><span><i class="gr"></i>Low to high percentile</span><span><i class="cx"></i>Context: volume, not quality</span><span><i class="tk"></i>Before the schedule adjustment</span><span><i class="ht"></i>Below the settle point</span><span><i class="dm"></i>Likely to settle<wce-why k="intl.settle"></wce-why></span><span>Select a stat’s name for what it is and how it is built.</span></div></section>';
  // shot chart
  var ch=null,grid=75;tfs.forEach(function(tf){if(tf.charts&&tf.charts[p.id]){grid=tf.grid_cm||grid;var cc=tf.charts[p.id];if(!ch)ch={z:{},bins:[]};Object.keys(cc.z).forEach(function(z){var a=ch.z[z]||[0,0];ch.z[z]=[a[0]+cc.z[z][0],a[1]+cc.z[z][1]];});ch.bins=ch.bins.concat(cc.bins);}});
  var famShots=d.families&&d.families.shots;
  h+='<section class="sec">'+sh('Shot chart',famShots?sn+' · located shots · zones from '+l.pbp_from:noShots(l)?'Not tracked':'Shot charts start '+l.pbp_from);
  if(!famShots)h+='<p class="empty">'+(noShots(l)?esc(noShots(l)):'Not tracked in '+esc(sn)+': the shot file starts '+esc(l.pbp_from)+'.')+'</p>';
  else if(!ch)h+='<p class="empty">No located shots for him in '+esc(sn)+'.</p>';
  else{
    var mem=poolMembers(d,p,'pos')||[],zav=zonePool(d,mem),zk=zoneKeys(d),tot=0;zk.forEach(function(z){tot+=(ch.z[z]||[0])[0];});
    var line=threeLine(sn);
    h+='<div class="two"><div>'+courtSVG(ch.bins,grid,sn,zav,'Shot chart: '+tot+' located shots, coloured by FG% against his pool in each zone')+
      '<div class="shot-leg"><span><i class="legend gr" style="display:inline-block;width:80px;height:9px;background:linear-gradient(90deg,var(--lo),var(--mid),var(--hi));margin-right:6px"></i>FG% in the square vs his pool’s FG% in that zone, colder to hotter</span><span>Bigger squares: more shots ('+grid/100+' m squares)</span><span>Three-point line '+(line.arc/100).toFixed(2)+' m'+(line.corner!==line.arc?', '+(line.corner/100).toFixed(2)+' m in the corners':'')+'</span></div></div>'+
      '<div><div class="tw"><table class="tbl"><thead><tr><th>Zone</th><th class="r">FGM–FGA</th><th class="r">FG%</th><th class="r">Share</th><th class="r">Pool FG%</th><th class="r">Pct</th></tr></thead><tbody>'+
      zk.map(function(z){var a=ch.z[z]||[0,0],i=d.stats.indexOf(z+'_fg'),s=BYK[z+'_fg'],pc=i>=0?p.pc[m.pool==='all'?'all':'pos'][i]:null;
        return '<tr><td>'+esc(s?s.label:z)+'</td><td class="r">'+a[1]+'–'+a[0]+'</td><td class="r">'+(a[0]?(a[1]/a[0]*100).toFixed(1):'—')+'</td><td class="r">'+(tot?(a[0]/tot*100).toFixed(0)+'%':'—')+'</td><td class="r">'+fx(zav[z],1)+'</td><td class="r">'+(ok(pc)?pcChip(pc):'<span class="mut">—</span>')+'</td></tr>';}).join('')+
      '</tbody></table></div><p class="note">Pool FG%: '+esc(poolLabel(d,p,{pool:'pos',adj:false,gt:false},sn).replace(/, raw/,''))+', attempts-weighted. His shots here include garbage time; the pool and his percentile leave it out. The zones are WCE’s, drawn on FIBA geometry from the league’s shot coordinates.</p></div></div>';
  }
  h+='</section>';
  // splits
  var tf0=tfs.filter(function(t){return t.team===p.team;})[0]||tfs[0],sp=tf0&&tf0.splits?tf0.splits[p.id]:null;
  h+='<section class="sec">'+sh('Splits',sn+(tfs.length>1?' · with '+teamName(tm,p.team):'')+' · '+perLabel(m.per));
  if(!sp)h+='<p class="empty">No splits on file for '+esc(sn)+'.</p>';
  else{
    var phase={regular:'RS',playin:'PI',playoffs:'PO',finalfour:'FF'},fixed={home:'Home',away:'Away',second:'Second stage',vs_top_half:'Against top-half teams'};
    var order=['home','away','regular','second','playin','playoffs','finalfour','vs_top_half'].filter(function(k){return sp[k];}).concat(Object.keys(sp).filter(function(k){return /^m\d{4}-\d{2}$/.test(k);}).sort());
    var lab=function(k){if(fixed[k])return fixed[k];if(phase[k])return k==='playoffs'&&noShots(l)?'Playoffs':(l.phases&&l.phases[phase[k]])||k;var mm=k.slice(1).split('-');return ['January','February','March','April','May','June','July','August','September','October','November','December'][+mm[1]-1]+' '+mm[0];};
    var pr=function(v,x){var f=perF(m.per,x.poss,x.min);return ok(v)&&f!=null?(v*f).toFixed(1):'—';};
    h+='<div class="tw"><table class="tbl"><thead><tr><th class="pin">Split</th><th class="r">G</th><th class="r">Min</th><th class="r">Pts</th><th class="r">Ast</th><th class="r">Reb</th><th class="r">TS%</th><th class="r">eFG%</th><th class="r">3P%</th><th class="r">FT%</th><th class="r">TOV%</th><th class="r">USG%</th><th class="r">STL%</th><th class="r">BLK%</th><th class="r">'+esc(l.pir_label)+'</th><th class="r">On/off</th></tr></thead><tbody>'+
      order.map(function(k){var x=sp[k];return '<tr><td class="pin">'+esc(lab(k))+'</td><td class="r">'+x.gp+'</td><td class="r">'+fx(x.min,0)+'</td><td class="r">'+pr(x.pts,x)+'</td><td class="r">'+pr(x.ast,x)+'</td><td class="r">'+pr(x.reb,x)+'</td><td class="r">'+fx(x.ts,1)+'</td><td class="r">'+fx(x.efg,1)+'</td><td class="r">'+fx(x.fg3,1)+'</td><td class="r">'+fx(x.ft,1)+'</td><td class="r">'+fx(x.tov_pct,1)+'</td><td class="r">'+fx(x.usg,1)+'</td><td class="r">'+fx(x.stl_pct,1)+'</td><td class="r">'+fx(x.blk_pct,1)+'</td><td class="r">'+fx(x.pir,1)+'</td><td class="r">'+sgn(x.onoff,1)+'</td></tr>';}).join('')+
      '</tbody></table></div><p class="note">Points, assists and rebounds '+esc(perLabel(m.per))+'; the rest are rates. Garbage time is included. '+esc(l.pir_label)+' per game. On/off is net per 100, raw.</p>';
  }
  h+='</section>';
  // game log and rolling chart
  var logs=[],C={};tfs.forEach(function(tf){if(tf.logs&&tf.logs[p.id]){logs=logs.concat(tf.logs[p.id]);(tf.log_cols||[]).forEach(function(k,i){C[k]=i;});}});
  logs.sort(function(a,b){return String(a[C.date]).localeCompare(String(b[C.date]));});
  h+='<section class="sec">'+sh('Game log',sn+' · '+logs.length+' games');
  if(!logs.length)h+='<p class="empty">No games on file.</p>';
  else{
    if(logs.length>=2)h+='<h3 class="note" style="margin:0 0 6px;color:var(--text);font-size:14px">Is his scoring rising? Points '+esc(perLabel(m.per))+', rolling five games, against his season rate</h3>'+rollSVG(logs,C,m.per,'Points '+perLabel(m.per)+', rolling five games',chartW());
    h+='<div class="tw" style="margin-top:14px"><table class="tbl"><thead><tr><th class="pin">Date</th><th>Opp</th><th class="r">Min</th><th class="r">Pts</th><th class="r">Reb</th><th class="r">Ast</th><th class="r">Stl</th><th class="r">Blk</th><th class="r">Tov</th><th class="r">FG</th><th class="r">3P</th><th class="r">FT</th><th class="r">PF</th><th class="r">+/−</th><th class="r">'+esc(l.pir_label)+'</th></tr></thead><tbody>'+
      logs.slice().reverse().map(function(g){return '<tr><td class="pin num">'+esc(dmon(g[C.date]))+'</td><td>'+(g[C.home]?'':'@ ')+'<a href="'+esc(href({team:g[C.opp],p:null,league:lk,season:sn}))+'">'+esc(teamName(tm,g[C.opp],true))+'</a></td><td class="r">'+fx(g[C.min],1)+'</td><td class="r">'+g[C.pts]+'</td><td class="r">'+g[C.reb]+'</td><td class="r">'+g[C.ast]+'</td><td class="r">'+g[C.stl]+'</td><td class="r">'+g[C.blk]+'</td><td class="r">'+g[C.tov]+'</td><td class="r">'+g[C.fgm]+'–'+g[C.fga]+'</td><td class="r">'+g[C.fg3m]+'–'+g[C.fg3a]+'</td><td class="r">'+g[C.ftm]+'–'+g[C.fta]+'</td><td class="r">'+g[C.pf]+'</td><td class="r">'+sgn(g[C.pm],0)+'</td><td class="r">'+fx(g[C.pir],0)+'</td></tr>';}).join('')+'</tbody></table></div>';
  }
  h+='</section>';
  // career
  var first=IDX.leagues.map(function(x){return x.box_from;}).sort()[0];
  h+='<section class="sec">'+sh('Career','Every competition on file · box scores from '+first+(car?'':' · not built yet'));
  if(!seas.length)h+='<p class="empty">His career file is not built yet.</p>';
  else{
    var ck=['pts','ts','ast','reb','usg','fg3'];
    h+='<div class="tw"><table class="tbl"><thead><tr><th class="pin">Season</th><th>Comp</th><th>Team</th><th>Pos</th><th class="r">Age</th><th class="r">G</th><th class="r">Min</th>'+ck.map(function(k){return '<th class="r">'+esc(BYK[k]?BYK[k].label:k)+'</th>';}).join('')+'<th class="r">PIR</th></tr></thead><tbody>'+
      seas.slice().reverse().map(function(x){var cur=x.league===lk&&x.season===sn,L2=LG[x.league],cc={per:m.per,poss:x.poss,min:x.min};
        return '<tr'+(cur?' class="me"':'')+'><td class="pin num"><a href="'+esc(href({p:p.id,league:x.league,season:x.season}))+'">'+esc(x.season)+'</a></td><td>'+esc(L2?L2.short:x.league)+'</td><td>'+esc(x.team||'')+'</td><td>'+esc(x.pos||'—')+'</td><td class="r">'+fx(x.age,1)+'</td><td class="r">'+x.gp+'</td><td class="r">'+fx(minsOf(x),0)+'</td>'+
        ck.map(function(k){var s=BYK[k];return '<td class="r">'+(s?esc(fmtV(s,x[k],cc)):'—')+(x.pc&&ok(x.pc[k])?pcChip(x.pc[k]):'')+'</td>';}).join('')+'<td class="r">'+fx(x.pir,1)+'</td></tr>';}).join('')+
      '</tbody></table></div><p class="note">Small numbers are percentiles in each season’s default pool (same competition, season and position, schedule-adjusted). Points and assists '+esc(perLabel(m.per))+'. PIR is each league’s own rating, per game.'+(lnk.nba||lnk.cbb?' NBA and D1 seasons live on the linked cards above.':'')+'</p>';
  }
  h+='</section>';
  // comps
  var cm=comps(d,p);
  h+='<section class="sec">'+sh('Nearest players',l.name+' '+sn+' · same position'+(ok(p.age)?', within 1.5 years of age':''));
  h+=cm.length?'<div class="tw"><table class="tbl"><thead><tr><th class="pin">Player</th><th>Team</th><th class="r">Age</th><th class="r">Match</th><th class="r">Shared stats</th></tr></thead><tbody>'+cm.map(function(x){return '<tr><td class="pin"><span class="who">'+face(x[0])+'<a class="nm" href="'+esc(href({p:x[0].id,league:lk,season:sn}))+'">'+esc(x[0].name)+'</a></span></td><td>'+esc(teamName(tm,x[0].team,true))+'</td><td class="r">'+fx(x[0].age,1)+'</td><td class="r">'+x[1]+'</td><td class="r">'+x[2]+'</td></tr>';}).join('')+'</tbody></table></div><p class="note">Match is 100 minus the average gap between the two players’ skill percentiles in the default pool. The model’s view, not a verdict.</p>':'<p class="empty">Needs a position bucket and qualified players near his age in this season.</p>';
  h+='</section>';
  // every stat explained
  h+='<section class="sec">'+sh('Every stat, explained','What it is, the formula, the source, the sample')+'<div class="groups">'+REG.groups.map(function(g){var ss=REG.stats.filter(function(s){return s.group===g&&d.stats.indexOf(s.key)>=0&&!(s.family==='shots'&&noShots(l));});return '<div class="grp"><h3>'+esc(g==='Context'?'CONTEXT':g.toUpperCase())+'</h3>'+ss.map(function(s){return '<details class="pr" style="display:block"><summary style="min-height:40px;display:flex;align-items:center;cursor:pointer">'+esc(s.key==='pir'?l.pir_label:s.label)+'</summary><div class="ex" style="margin-top:4px">'+esc(s.what)+'<dl><dt>Formula</dt><dd>'+esc(s.formula)+'</dd><dt>Source</dt><dd>'+esc(s.source)+'</dd>'+(s.sample?'<dt>Sample</dt><dd>'+esc(s.sample)+'</dd>':'')+'<dt>From</dt><dd>'+esc(familyStart(l,s.family))+'</dd></dl></div></details>';}).join('')+'</div>';}).join('')+'</div></section>';
  h+='</div>';
  $('#view').innerHTML=h;
}
function comps(d,p){
  var q=d.players.filter(function(x){return x.q&&x.id!==p.id&&(!p.pos||x.pos===p.pos)&&(!ok(p.age)||!ok(x.age)||Math.abs(x.age-p.age)<=1.5);});
  var ix=d.stats.map(function(k,i){return BYK[k]&&BYK[k].kind==='skill'?i:-1;}).filter(function(i){return i>=0;});
  if(!p.pos)return [];
  return q.map(function(x){var s=0,n=0;ix.forEach(function(i){var a=p.pc.pos[i],b=x.pc.pos[i];if(ok(a)&&ok(b)){s+=Math.abs(a-b);n++;}});return n>=8?[x,Math.round(100-s/n),n]:null;}).filter(Boolean).sort(function(a,b){return b[1]-a[1];}).slice(0,6);
}
function setRobots(minor){var m=document.querySelector('meta[name="robots"]');if(minor){if(!m){m=document.createElement('meta');m.name='robots';document.head.appendChild(m);}m.content='noindex,nofollow';}else if(m)m.remove();}
// draw charts at the width they are shown, so their figures stay at 11px on a phone and on a desktop
function chartW(){var w=$('#view .wrap')||$('#view');if(!w)return 720;var cs=getComputedStyle(w);return w.clientWidth-parseFloat(cs.paddingLeft)-parseFloat(cs.paddingRight);}
