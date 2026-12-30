
/* ---------- sortable tables ---------- */
function thS(key,label,cur,r,title){var on=cur&&cur.replace(/^-/,'')===key;return '<th'+(r?' class="r"':'')+(title?' title="'+esc(title)+'"':'')+'><button type="button" data-sort="'+esc(key)+'"'+(on?' aria-sort="'+(cur.charAt(0)==='-'?'ascending':'descending')+'"':'')+'>'+esc(label)+(on?(cur.charAt(0)==='-'?' ↑':' ↓'):'')+'</button></th>';}
function sortBy(rows,key,get){var asc=key.charAt(0)==='-',k=key.replace(/^-/,'');return rows.slice().sort(function(a,b){var x=get(a,k),y=get(b,k),ox=ok(x)||typeof x==='string',oy=ok(y)||typeof y==='string';if(!ox&&!oy)return 0;if(!ox)return 1;if(!oy)return -1;var c=typeof x==='string'?x.localeCompare(y):x-y;return asc?c:-c;});}
function nextSort(cur,key,ascFirst){var k=(cur||'').replace(/^-/,'');if(k===key)return cur.charAt(0)==='-'?key:'-'+key;return ascFirst?'-'+key:key;}

/* ---------- players directory ---------- */
function vPlayers(){
  var lk=curLeague(),sn=curSeason(lk),l=LG[lk];
  return Promise.all([load(lk+'/'+sn+'/players'),teamsMap(lk,sn)]).then(function(a){
    var d=a[0],tm=a[1].by,m=mode(),ix=function(k){return d.stats.indexOf(k);};
    document.title='Players · '+l.name+' '+sn+' | International Savant';
    var pos=S.lpos||'all',srt=S.sort||'min';
    var rows=d.players.filter(function(p){return pos==='all'||p.pos===pos;});
    var get=function(p,k){if(k==='name')return p.name;if(k==='team')return teamName(tm,p.team,true);if(k==='min')return minsOf(p);if(k==='gp'||k==='age'||k==='poss')return p[k];var i=ix(k);return i<0?null:valOf(p,i,m);};
    rows=sortBy(rows,srt,get);
    var buckets=bucketsOf(l,l.seasons.filter(function(x){return x.season===sn;})[0]);
    var cols=['pts','ts','ast','reb','usg','pir'].filter(function(k){return ix(k)>=0;});
    var h='<div class="wrap"><h1 class="vtitle">Players</h1><p class="vsub">'+esc(l.name+' '+sn+': '+d.players.length+' players, through '+dshort((seasonInfo(lk,sn)||{}).through))+'. Select a name for his card.</p>'+
      '<div class="ctls">'+leagueCtl(lk,sn)+(buckets.length?ctlWrap('Position',seg('lpos',[['all','All']].concat(buckets.map(function(b){return [b,b];})),pos,'Position')):'')+perCtl()+
      '<label class="ctl"><span>Filter</span><input class="sel" style="background-image:none;padding-right:10px" id="pf" type="search" placeholder="Name or team" autocomplete="off"></label></div>';
    h+='<section class="sec">'+sh('Every player',sn+' · values '+(m.adj?'schedule-adjusted where the stat has it':'raw'))+'<div class="tw"><table class="tbl" id="ptbl"><thead><tr>'+
      '<th class="pin"><button type="button" data-sort="name"'+(srt.replace(/^-/,'')==='name'?' aria-sort="ascending"':'')+'>Player</button></th>'+thS('team','Team',srt)+'<th>Pos</th>'+thS('age','Age',srt,1,'Age on Feb 1')+thS('gp','G',srt,1)+thS('min','Min',srt,1)+
      cols.map(function(k){var s=BYK[k];return thS(k,k==='pir'?l.pir_label:s.label,srt,1,s.unit==='per'?perLabel(m.per):'');}).join('')+'</tr></thead><tbody>'+
      rows.map(function(p){var c={per:m.per,poss:p.poss,min:p.min};return '<tr data-f="'+esc(norm(p.name+' '+teamName(tm,p.team)+' '+p.team))+'"><td class="pin"><span class="who">'+face(p)+'<a class="nm" href="'+esc(href({p:p.id,league:lk,season:sn,view:null}))+'">'+esc(p.name)+'</a></span></td><td>'+esc(teamName(tm,p.team,true))+'</td><td>'+esc(p.pos||'—')+'</td><td class="r">'+fx(p.age,1)+'</td><td class="r">'+p.gp+'</td><td class="r">'+fx(minsOf(p),0)+'</td>'+
        cols.map(function(k){var i=ix(k);return '<td class="r">'+esc(fmtV(BYK[k],valOf(p,i,m),c))+'</td>';}).join('')+'</tr>';}).join('')+'</tbody></table></div></section></div>';
    $('#view').innerHTML=h;
    var pf=$('#pf');pf.addEventListener('input',function(){var q=norm(pf.value);$$('#ptbl tbody tr').forEach(function(tr){tr.hidden=q&&tr.dataset.f.indexOf(q)<0;});});
  });
}

/* ---------- teams ---------- */
function vTeams(){
  var lk=curLeague(),sn=curSeason(lk),l=LG[lk];
  return load(lk+'/'+sn+'/teams').then(function(t){
    document.title='Teams · '+l.name+' '+sn+' | International Savant';
    var srt=S.sort||'net',lower={adjd:1,drtg:1,tov:1,oefg:1,oftr:1};
    var get=function(x,k){if(k==='team')return x.short||x.name;if(k==='wl')return x.w-x.l;if(x.four&&k in x.four)return x.four[k];if(x.diet&&k in x.diet)return x.diet[k];return x[k];};
    var rows=sortBy(t.teams,srt,get);
    var rk={};sortBy(t.teams,'net',get).forEach(function(x,i){rk[x.team]=i+1;});
    var F=[['efg','eFG%'],['tov','TOV%'],['orb','ORB%'],['ftr','FT rate'],['oefg','Opp eFG%'],['otov','Opp TOV%'],['drb','DRB%'],['oftr','Opp FT rate']];
    var ZS={rim:'Rim',smid:'Short mid',lmid:'Long 2',c3:'Corner 3',ab3:'Above-break 3'};
    var D=zoneKeys({stats:REG.stats.map(function(s){return s.key;})}).map(function(z){var s=BYK[z+'_fg'];return [z,s?s.label:z];});
    var h='<div class="wrap"><h1 class="vtitle">Teams<wce-why k="intl.team"></wce-why></h1><p class="vsub">'+esc(l.name+' '+sn+': '+t.teams.length+' teams. Ratings are points per 100 possessions, adjusted for opponents and home court (home court is worth '+sgn(t.home_per100,2)+' per 100 this season, fitted).')+'</p>'+
      '<div class="ctls">'+leagueCtl(lk,sn)+'</div>';
    h+='<section class="sec">'+sh('All teams',sn+' · adjusted ratings, four factors, shot diet')+'<div class="tw"><table class="tbl"><thead><tr><th class="r">#</th>'+
      '<th class="pin"><button type="button" data-sort="team">Team</button></th>'+thS('wl','W–L',srt,1,'From the final scores; a third number is draws (a EuroCup two-leg tie can end a leg level)')+thS('net','Net',srt,1,'Adjusted net per 100')+thS('adjo','Adj O',srt,1)+thS('adjd','Adj D',srt,1,'Lower is better')+thS('ortg','ORtg',srt,1)+thS('drtg','DRtg',srt,1)+thS('tempo','Pace',srt,1,'Possessions per 40 minutes')+thS('sos','SOS',srt,1,'Schedule strength: average adjusted net of opponents')+thS('luck','Luck',srt,1,'Wins above what the point margins say')+
      F.map(function(f){return thS(f[0],f[1],srt,1);}).join('')+D.map(function(z){return thS(z[0],(ZS[z[0]]||z[1])+' %',srt,1,z[1]+': share of the team’s shots');}).join('')+'</tr></thead><tbody>'+
      rows.map(function(x){return '<tr><td class="r mut">'+rk[x.team]+'</td><td class="pin"><a class="nm" href="'+esc(href({team:x.team,league:lk,season:sn,view:null}))+'">'+esc(x.short||x.name)+'</a></td><td class="r">'+wl(x)+'</td><td class="r">'+sgn(x.net,1)+'</td><td class="r">'+fx(x.adjo,1)+'</td><td class="r">'+fx(x.adjd,1)+'</td><td class="r">'+fx(x.ortg,1)+'</td><td class="r">'+fx(x.drtg,1)+'</td><td class="r">'+fx(x.tempo,1)+'</td><td class="r">'+sgn(x.sos,1)+'</td><td class="r">'+sgn(x.luck,1)+'</td>'+
        F.map(function(f){return '<td class="r">'+fx(x.four&&x.four[f[0]],1)+'</td>';}).join('')+D.map(function(z){return '<td class="r">'+fx(x.diet&&x.diet[z[0]],1)+'</td>';}).join('')+'</tr>';}).join('')+
      '</tbody></table></div><p class="note">'+(t.test?esc('Held-out check: the adjusted ratings predicted '+t.test.n+' game margins with a mean absolute error of '+t.test.mae_adj+' points, against '+t.test.mae_net+' for plain net rating. '):'')+'Select a column to sort.</p></section></div>';
    $('#view').innerHTML=h;
  });
}
function vTeam(){
  var lk=curLeague(),sn=curSeason(lk),l=LG[lk],code=S.team;
  return Promise.all([load(lk+'/'+sn+'/teams'),load(lk+'/'+sn+'/players'),load(lk+'/'+sn+'/team/'+code),load(lk+'/'+sn+'/games').catch(function(){return null;})]).then(function(a){
    var t=a[0],d=a[1],tf=a[2],g=a[3],m=mode(),tm={};t.teams.forEach(function(x){tm[x.team]=x;});
    var x=tm[code];if(!x)throw new Error('team not found');
    document.title=x.name+' · '+l.name+' '+sn+' | International Savant';
    var rank=function(k,lower){var s=t.teams.slice().sort(function(a,b){return lower?a[k]-b[k]:b[k]-a[k];});return s.indexOf(x)+1;};
    var by={};d.players.forEach(function(p){by[p.id]=p;});
    var h='<div class="wrap"><h1 class="vtitle">'+esc(x.name)+'</h1><p class="vsub">'+esc(l.name+' '+sn+' · '+wl(x)+' · through '+dshort((seasonInfo(lk,sn)||{}).through))+'</p>';
    h+='<div class="kpis">'+[['Adjusted net',sgn(x.net,1),ord(rank('net'))+' of '+t.teams.length],['Adjusted offense',fx(x.adjo,1),ord(rank('adjo'))],['Adjusted defense',fx(x.adjd,1),ord(rank('adjd',1))+', lower is better'],['Pace',fx(x.tempo,1),'possessions per 40'],['Schedule',sgn(x.sos,1),'opponents’ net'],['Luck',sgn(x.luck,1),'wins vs margins']].map(function(k){return '<div><span>'+esc(k[0])+(k[0]==='Adjusted net'?'<wce-why k="intl.team"></wce-why>':'')+'</span><b>'+esc(k[1])+'</b><small>'+esc(k[2])+'</small></div>';}).join('')+'</div>';
    // roster strip
    var pir=d.stats.indexOf('pir');
    h+='<section class="sec">'+sh('Roster',sn+' · by minutes')+'<div class="strip">'+(x.roster||[]).map(function(r){var p=by[r[0]]||{id:r[0],name:(PBY[r[0]]||{}).name||r[0],team:code};
      return '<a href="'+esc(href({p:p.id,team:null,league:lk,season:sn}))+'">'+face(p)+'<span><span class="t">'+esc(p.name)+'</span><small>'+esc((p.pos||'—')+' · '+fx(r[1],0)+' min'+(pir>=0&&p.raw&&ok(p.raw[pir])?' · '+l.pir_label.replace(/^.*'s /,'')+' '+fx(p.raw[pir],1):''))+'</small></span></a>';}).join('')+'</div></section>';
    // team shot chart: every player's located shots summed
    var bins={},zs={},grid=tf.grid_cm||75;
    Object.keys(tf.charts||{}).forEach(function(pid){var c=tf.charts[pid];c.bins.forEach(function(b){var k=b[0]+','+b[1],o=bins[k]||(bins[k]=[b[0],b[1],0,0]);o[2]+=b[2];o[3]+=b[3];});Object.keys(c.z).forEach(function(z){var o=zs[z]||(zs[z]=[0,0]);o[0]+=c.z[z][0];o[1]+=c.z[z][1];});});
    var bl=Object.keys(bins).map(function(k){return bins[k];}),zav=zonePool(d,d.players.filter(function(p){return p.q;})),zk=zoneKeys(d),tot=0;zk.forEach(function(z){tot+=(zs[z]||[0])[0];});
    h+='<section class="sec">'+sh('Shot chart',d.families&&d.families.shots?sn+' · zones from '+l.pbp_from:noShots(l)?'Not tracked':'Shot charts start '+l.pbp_from);
    if(bl.length)h+='<div class="two"><div>'+courtSVG(bl,grid,sn,zav,x.name+' shot chart, '+tot+' located shots')+'<p class="note">Colour: FG% in each square against the whole league’s FG% in that zone. Size: attempts.</p></div><div><div class="tw"><table class="tbl"><thead><tr><th>Zone</th><th class="r">FGM–FGA</th><th class="r">FG%</th><th class="r">Share</th><th class="r">League FG%</th></tr></thead><tbody>'+zk.map(function(z){var a=zs[z]||[0,0],s=BYK[z+'_fg'];return '<tr><td>'+esc(s?s.label:z)+'</td><td class="r">'+a[1]+'–'+a[0]+'</td><td class="r">'+(a[0]?(a[1]/a[0]*100).toFixed(1):'—')+'</td><td class="r">'+(tot?(a[0]/tot*100).toFixed(0)+'%':'—')+'</td><td class="r">'+fx(zav[z],1)+'</td></tr>';}).join('')+'</tbody></table></div></div></div>';
    else h+='<p class="empty">'+(noShots(l)?esc(noShots(l)):'No located shots on file for '+esc(sn)+'.')+'</p>';
    h+='</section>';
    // lineups, pair matrix, With/Without
    h+='<section class="sec">'+sh('Lineups, pairs and With/Without','Rebuilt from substitutions · from '+l.pbp_from);
    h+=tf.lineups?lineupsBlock(tf.lineups,by,lk,sn):'<p class="empty">'+(noShots(l)&&sn<l.pbp_from?'Not tracked in '+esc(sn)+': the play-by-play starts '+esc(l.pbp_from)+'.':'Not published for '+esc(sn)+' yet. Lineups of two to five, the pair matrix and With/Without arrive with the lineup build.')+'</p>';
    h+='</section>';
    // results
    if(g&&g.games){var gc={};(g.cols||[]).forEach(function(k,i){gc[k]=i;});
      var mine=g.games.filter(function(r){return r[gc.home]===code||r[gc.away]===code;});
      h+='<section class="sec">'+sh('Results',sn+' · '+mine.length+' games')+'<div class="tw"><table class="tbl"><thead><tr><th class="pin">Date</th><th>Opponent</th><th>Phase</th><th class="r">Score</th><th class="r">Result</th></tr></thead><tbody>'+mine.slice().reverse().map(function(r){var home=r[gc.home]===code,opp=home?r[gc.away]:r[gc.home],us=home?r[gc.hs]:r[gc.as],them=home?r[gc.as]:r[gc.hs];
        return '<tr><td class="pin num">'+esc(dmon(r[gc.date]))+'</td><td>'+(home?'':'@ ')+'<a href="'+esc(href({team:opp,league:lk,season:sn}))+'">'+esc(tm[opp]?tm[opp].short||tm[opp].name:opp)+'</a></td><td>'+esc((l.phases&&l.phases[r[gc.phase]])||r[gc.phase]||'')+'</td><td class="r">'+us+'–'+them+'</td><td class="r">'+(us>them?'W':us<them?'L':'T')+'</td></tr>';}).join('')+'</tbody></table></div></section>';}
    h+='</div>';
    $('#view').innerHTML=h;
  });
}
/* Lineups (pipeline/intl/lineups.py, schema 1): the published file carries WCE ids (build.py _wce_ids), an older one
   the league's bare person codes, so both are looked up; numbers are per 100 possessions. net = raw, adj = luck-adjusted (opponents' threes and
   free throws at the league rate), est = shrunk toward the team by NBA Savant's k for that size. */
function lineupMan(e,by,team){
  if(by[e])return by[e];
  var id=Object.keys(by).filter(function(k){return k.replace(/^[a-z]+/,'')===e;})[0];
  return id?by[id]:{id:null,name:(PBY[e]||{}).name||e,team:team};
}
function lineupsBlock(lu,by,lk,sn){
  if(!lu||lu.schema==null||!lu.lineups)return '<p class="empty">The lineup file for '+esc(sn)+' is not in the expected shape yet.</p>';
  var men0={},P=function(e){return men0[e]||(men0[e]=lineupMan(e,by,lu.team));};
  var nm=function(e){var p=P(e);return p.id?'<a href="'+esc(href({p:p.id,team:null,league:lk,season:sn}))+'">'+esc(p.name)+'</a>':esc(p.name);};
  var short=function(e){var n=P(e).name||e,w=String(n).split(' ');return w.length>1?w.slice(1).join(' '):n;};
  var C={};(lu.cols||[]).forEach(function(k,i){C[k]=i;});
  var sizes=Object.keys(lu.lineups).sort().reverse(),sz=sizes.indexOf(S.lsz)>=0?S.lsz:sizes[0],rows=lu.lineups[sz]||[];
  var h='<p class="note" style="margin-top:0">'+esc(lu.games+' games rebuilt. Net is points per 100 possessions; luck-adjusted sets opponents’ threes and free throws to the league rate ('+(lu.lg.fg3*100).toFixed(1)+'% and '+(lu.lg.ft*100).toFixed(1)+'%); the estimate shrinks small samples toward the team (k = '+(lu.k[sz]||'—')+' possessions for '+sz+'-man units).')+'</p>';
  h+='<div class="ctls" style="margin-top:14px">'+ctlWrap('Unit size',seg('lsz',sizes.map(function(n){return [n,n+'-man'];}),sz,'Unit size'))+'</div>';
  h+=rows.length?'<div class="tw"><table class="tbl"><thead><tr><th class="pin">Players</th><th class="r">Poss</th><th class="r">Min</th><th class="r">ORtg</th><th class="r">DRtg</th><th class="r">Net</th><th class="r">Luck-adj</th><th class="r">Estimate</th></tr></thead><tbody>'+rows.map(function(r){
    return '<tr><td class="pin lu">'+r[C.ids].map(nm).join(', ')+'</td><td class="r">'+r[C.poss]+'</td><td class="r">'+fx(r[C.min],0)+'</td><td class="r">'+fx(r[C.ortg],1)+'</td><td class="r">'+fx(r[C.drtg],1)+'</td><td class="r">'+sgn(r[C.net],1)+'</td><td class="r">'+sgn(r[C.adj],1)+'</td><td class="r">'+sgn(r[C.est],1)+'</td></tr>';}).join('')+'</tbody></table></div>':'<p class="empty">No '+esc(sz)+'-man unit reached the possession floor.</p>';
  // on/off
  if(lu.onoff&&lu.onoff.length)h+='<h3 class="subh">On and off the floor</h3><p class="note" style="margin-top:0">On/off does not settle inside a season: a player’s last ten games predict his earlier games’ on/off at a correlation near 0.05. Read it as what happened, not as how good he is; RAPM accounts for who else was on the floor.</p><div class="tw"><table class="tbl"><thead><tr><th class="pin">Player</th><th class="r">On poss</th><th class="r">Net on</th><th class="r">Off poss</th><th class="r">Net off</th><th class="r">On/off</th><th class="r">Luck-adj on/off</th></tr></thead><tbody>'+lu.onoff.map(function(r){var raw=ok(r[2])&&ok(r[5])?r[2]-r[5]:null;return '<tr><td class="pin">'+nm(r[0])+'</td><td class="r">'+r[1]+'</td><td class="r">'+sgn(r[2],1)+'</td><td class="r">'+r[4]+'</td><td class="r">'+sgn(r[5],1)+'</td><td class="r">'+sgn(raw,1)+'</td><td class="r">'+sgn(r[7],1)+'</td></tr>';}).join('')+'</tbody></table></div>';
  // pair matrix: shrunk net together, colour on the value and the value printed; a ranked list on phones
  var men=lu.men||[],mx={};(lu.matrix||[]).forEach(function(r){mx[r[0]+'|'+r[1]]=r;mx[r[1]+'|'+r[0]]=r;});
  if(men.length>1){
    var ctr=lu.team_line&&ok(lu.team_line[6])?lu.team_line[6]:0;
    var cell=function(r){if(!r)return '<td class="r mut">—</td>';var v=r[3],p=Math.max(0,Math.min(100,50+(v-ctr)*8)),c=rgbOf(p);return '<td class="r mxc" style="background:'+rgb(c)+';color:'+inkOn(c)+'" title="'+esc(fx(r[2],0)+' minutes together, '+r[5]+' possessions; raw luck-adjusted '+sgn(r[4],1))+'">'+sgn(v,1)+'</td>';};
    h+='<h3 class="subh">Pairs: net per 100 together, estimated</h3><div class="mxw"><div class="tw"><table class="tbl mx"><thead><tr><th class="pin"></th>'+men.map(function(e){return '<th class="r">'+esc(short(e))+'</th>';}).join('')+'</tr></thead><tbody>'+men.map(function(a){return '<tr><td class="pin">'+nm(a)+'</td>'+men.map(function(b){return a===b?'<td class="r mut">·</td>':cell(mx[a+'|'+b]);}).join('')+'</tr>';}).join('')+'</tbody></table></div></div>';
    var pairs=(lu.matrix||[]).slice().sort(function(a,b){return b[3]-a[3];});
    h+='<ol class="mxl">'+pairs.map(function(r){return '<li><span>'+esc(short(r[0])+' + '+short(r[1]))+'</span><b>'+sgn(r[3],1)+'</b><small>'+r[5]+' poss</small></li>';}).join('')+'</ol>';
    h+='<p class="note">'+esc('Colour on the estimate against the team’s own net ('+sgn(ctr,1)+' per 100): blue below it, red above, grey level with it; the number is always printed. The estimates are shrunk hard toward the team, so small gaps matter.')+' Hover a cell for minutes, possessions and the luck-adjusted rate.</p>';
  }
  // With/Without: the four cells for a pair
  if(lu.ww&&lu.ww.length){
    var W={};(lu.ww_cols||[]).forEach(function(k,i){W[k]=i;});
    var key=S.ww||'',row=lu.ww.filter(function(r){return r[W.a]+'-'+r[W.b]===key;})[0]||lu.ww[0];
    var opts=lu.ww.map(function(r){return [r[W.a]+'-'+r[W.b],(P(r[W.a]).name||r[W.a])+' and '+(P(r[W.b]).name||r[W.b])];});
    var c4=[['both','Both on'],['a',(P(row[W.a]).name)+' without '+short(row[W.b])],['b',(P(row[W.b]).name)+' without '+short(row[W.a])],['none','Neither']];
    h+='<h3 class="subh">With and without</h3><div class="ctls" style="margin-top:8px">'+selCtl('ww','Pair',opts,row[W.a]+'-'+row[W.b])+'</div>'+
      '<div class="kpis">'+c4.map(function(c){var ps=row[W[c[0]+'_poss']];return '<div><span>'+esc(c[1])+'</span><b>'+(ps?sgn(row[W[c[0]+'_net']],1):'—')+'</b><small>'+esc(ps+' poss · luck-adj '+sgn(row[W[c[0]+'_adj']],1))+'</small></div>';}).join('')+'</div>';
  }
  return h;
}

/* ---------- leaderboards ---------- */
function vLeaders(){
  var lk=curLeague(),sn=curSeason(lk),l=LG[lk];
  return load(lk+'/'+sn+'/players').then(function(d){
    var m=mode();
    document.title='Leaders · '+l.name+' '+sn+' | International Savant';
    var avail=d.stats.filter(function(k){return BYK[k]&&!(d.tracked&&d.tracked[k]===false);});
    var key=avail.indexOf(S.stat)>=0?S.stat:(avail.indexOf('pts')>=0?'pts':avail[0]),i=d.stats.indexOf(key),s=BYK[key];
    var pos=S.lpos||'all',lmin=S.lmin||'q';
    var buckets=bucketsOf(l,seasonInfo(lk,sn));
    var rows=d.players.filter(function(p){if(pos!=='all'&&p.pos!==pos)return false;if(lmin==='q')return p.q;return ok(p.n[i])&&p.n[i]>=+lmin;}).filter(function(p){return ok(valOf(p,i,m));});
    rows.sort(function(a,b){var x=valOf(a,i,m),y=valOf(b,i,m);return s.lower?x-y:y-x;});
    var all=rows.length,show=S.sort==='all'?rows:rows.slice(0,50);
    var statOpts=REG.groups.map(function(g){return {group:g==='Context'?'Context':g,items:avail.filter(function(k){return BYK[k].group===g;}).map(function(k){return [k,k==='pir'?l.pir_label:BYK[k].label];})};}).filter(function(o){return o.items.length;});
    var ns=d.players.map(function(p){return p.n[i];}).filter(ok).sort(function(a,b){return a-b;}),med=ns.length?ns[Math.floor(ns.length/2)]:0;
    var mins=[0,0.25,0.5,1,2].map(function(f){return Math.round(med*f/5)*5;}).filter(function(v,j,a){return a.indexOf(v)===j;});
    var pl=poolLabel(d,{pos:pos==='all'?null:pos},{pool:pos==='all'||m.pool==='all'?'all':'pos',adj:m.adj,gt:m.gt},sn);
    var h='<div class="wrap"><h1 class="vtitle">Leaders</h1><p class="vsub">'+esc((s.key==='pir'?l.pir_label:s.label)+', '+l.name+' '+sn+'. '+s.what)+'</p>'+
      '<div class="ctls">'+leagueCtl(lk,sn)+selCtl('stat','Stat',statOpts,key)+(buckets.length?ctlWrap('Position',seg('lpos',[['all','All']].concat(buckets.map(function(b){return [b,b];})),pos,'Position')):'')+
      selCtl('lmin','Minimum sample',[['q','Qualified players']].concat(mins.map(function(v){return [String(v),v?'n ≥ '+v:'Everyone'];})),lmin)+
      (s.unit==='per'?perCtl():'')+ctlWrap('Values',seg('adj',[['1','Adjusted'],['0','Raw']],m.adj?'1':'0','Adjusted or raw',function(){return m.gt;}))+ctlWrap('Garbage time',seg('gt',[['0','Out'],['1','In']],m.gt?'1':'0','Garbage time',function(v){return v==='1'&&!(d.families&&d.families.pbp);}))+'</div>'+
      '<p class="poolline">Percentiles <b>'+esc(pl)+'</b>'+(s.lower?'; lower is better, so the percentile is flipped':'')+'. n is the stat’s own sample ('+esc(s.n==='poss'||s.unit==='per'?'possessions':String(s.n).replace(/^n_/,''))+').</p>';
    var poolFor=function(p){return pos==='all'?'all':'pos';};
    h+='<section class="sec">'+sh('Top '+(show.length<all?show.length+' of ':'')+all,sn+' · '+(s.unit==='per'?perLabel(m.per)+' · ':'')+(m.gt?'garbage time in':m.adj?'adjusted where the stat has it':'raw'))+'<div class="tw"><table class="tbl"><thead><tr><th class="r">#</th><th class="pin">Player</th><th>Team</th><th>Pos</th><th class="r">'+esc(s.key==='pir'?l.pir_label:s.label)+'</th><th class="r">Pct</th><th class="r">n</th><th class="r">G</th><th class="r">Min</th></tr></thead><tbody>'+
      show.map(function(p,j){var mm={pool:poolFor(p),adj:m.adj,gt:m.gt,per:m.per},pc=p.q?pctFor(d,p,i,mm):null;return '<tr><td class="r mut">'+(j+1)+'</td><td class="pin"><span class="who">'+face(p)+'<a class="nm" href="'+esc(href({p:p.id,league:lk,season:sn,view:null,stat:null,lpos:null,lmin:null,sort:null}))+'">'+esc(p.name)+'</a></span></td><td>'+esc(p.team)+'</td><td>'+esc(p.pos||'—')+'</td><td class="r">'+esc(fmtV(s,valOf(p,i,m),{per:m.per,poss:p.poss,min:p.min}))+'</td><td class="r">'+(ok(pc)?pcChip(pc):'<span class="mut" title="'+(p.q?'no pool value':'not qualified')+'">—</span>')+'</td><td class="r">'+fx(p.n[i],0)+'</td><td class="r">'+p.gp+'</td><td class="r">'+fx(minsOf(p),0)+'</td></tr>';}).join('')+
      '</tbody></table></div>'+(show.length<all?'<button type="button" class="more" data-set="sort" data-v="all">Show all '+all+'</button>':'')+(rows.length?'':'<p class="empty">No player meets that minimum.</p>')+'</section></div>';
    $('#view').innerHTML=h;
  });
}

/* ---------- country view ---------- */
function vCountry(){
  var key=String(S.country),cg=countryGroups(),grp=cg.filter(function(c){return c.iso===key||c.codes.indexOf(key)>=0;})[0];
  return load('countries').then(function(cs){
    var codes=grp?grp.codes:[key],list=[];codes.forEach(function(c){((cs[c]||{}).players||[]).forEach(function(r){list.push(r);});});
    var pairs={};list.forEach(function(r){pairs[r[1]+'/'+r[2]]=1;});
    var ks=Object.keys(pairs).filter(function(k){return LG[k.split('/')[0]];});
    return Promise.all(ks.map(function(k){return Promise.all([load(k+'/players'),teamsMap(k.split('/')[0],k.split('/')[1])]);})).then(function(fs){
      var iso=grp?grp.iso:null,nm=cname(iso,key),m=mode();
      document.title=nm+' · International Savant';
      var by={};ks.forEach(function(k,j){var d=fs[j][0];d.players.forEach(function(p){by[k+'/'+p.id]=p;});});
      ks.sort(function(a,b){var A=a.split('/'),B=b.split('/');return B[1].localeCompare(A[1])||(LG[A[0]].tier-LG[B[0]].tier);});
      var people=Object.keys(list.reduce(function(o,r){o[r[0]]=1;return o;},{})).length;
      var h='<div class="wrap"><h1 class="vtitle" style="display:flex;align-items:center;gap:16px">'+(iso?'<img src="'+BASE+'flags/'+esc(iso)+'.svg" alt="" width="64" height="48" style="width:64px;height:48px;object-fit:cover">':'')+esc(nm)+'</h1><p class="vsub">'+esc(people+' players across '+ks.length+' league-season'+(ks.length===1?'':'s')+' on file.')+'</p>'+
        '<div class="ctls">'+perCtl()+'</div>';
      ks.forEach(function(k,j){var lk=k.split('/')[0],sn=k.split('/')[1],l=LG[lk],d=fs[j][0],tm=fs[j][1].by,ix=function(s){return d.stats.indexOf(s);};
        var rows=list.filter(function(r){return r[1]===lk&&r[2]===sn;}).map(function(r){return by[k+'/'+r[0]];}).filter(Boolean).filter(function(p,i2,a){return a.indexOf(p)===i2;}).sort(function(a,b){return minsOf(b)-minsOf(a);});
        var cols=['pts','ts','ast','reb','pir'].filter(function(s){return ix(s)>=0;});
        h+='<section class="sec">'+sh(l.name+' '+sn,rows.length+' players · '+perLabel(m.per))+'<div class="tw"><table class="tbl"><thead><tr><th class="pin">Player</th><th>Team</th><th>Pos</th><th class="r">Age</th><th class="r">G</th><th class="r">Min</th>'+cols.map(function(s){return '<th class="r">'+esc(s==='pir'?l.pir_label:BYK[s].label)+'</th>';}).join('')+'</tr></thead><tbody>'+
          rows.map(function(p){var c={per:m.per,poss:p.poss,min:p.min};return '<tr><td class="pin"><span class="who">'+face(p)+'<a class="nm" href="'+esc(href({p:p.id,league:lk,season:sn,country:null}))+'">'+esc(p.name)+'</a></span></td><td>'+esc(teamName(tm,p.team,true))+'</td><td>'+esc(p.pos||'—')+'</td><td class="r">'+fx(p.age,1)+'</td><td class="r">'+p.gp+'</td><td class="r">'+fx(minsOf(p),0)+'</td>'+
            cols.map(function(s){var i=ix(s),pc=p.pc&&p.pc.pos?p.pc.pos[i]:null;return '<td class="r">'+esc(fmtV(BYK[s],valOf(p,i,m),c))+(s!=='pir'&&ok(pc)?pcChip(pc):'')+'</td>';}).join('')+'</tr>';}).join('')+'</tbody></table></div><p class="note">Small numbers: each player’s percentile in his default pool (same competition, season and position, schedule-adjusted; all positions where no position bucket exists yet).</p></section>';});
      if(!ks.length)h+='<p class="empty">No players from '+esc(nm)+' in the seasons on file.</p>';
      h+='<section class="sec">'+sh('Other countries','Every league on file')+'<div class="chips">'+cg.slice(0,24).map(function(c){return countryChip(c,c===grp);}).join('')+'</div></section></div>';
      $('#view').innerHTML=h;
    });
  });
}
