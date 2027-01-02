/* ---------- teams ---------- */
/* Every team. On a computer the ratings are one table with every column in named groups (Adam, Dec 29, 2026: "I'm missing a lot of
   columns"); on a phone the same table shows one group at a time, picked from its title, so nothing runs off the side. A column: [its
   key in teams/<season>.json, its heading, how it prints, shaded?, what it is]. Shading is the D1 rank, on the percentile scale, and
   only where more or less is better: how a team plays is not a grade. Schedule is shaded too, red for tough and blue for easy (Adam, Dec 30, 2026). */
var TC={
  net:['net','Net','sg',1,'points better than an average D1 team per 100 possessions, opponent adjusted'],
  adjo:['adjo','Off','num',1,'points scored per 100 possessions, opponent adjusted'],
  adjd:['adjd','Def','num',1,'points allowed per 100 possessions, opponent adjusted. Lower is better'],
  sos:['sos','Schedule','sg',1,'strength of schedule: the average net rating of the D1 teams they have played. Higher is harder'],
  luck:['luck','Luck','sg',0,'wins above what their game-by-game play should have earned. It barely carries over to the next season'],
  tempo:['tempo','Pace','num',0,'possessions per 40 minutes, adjusted for how fast their opponents play'],
  market:['market','Market','sg',1,'how good the betting lines say they are, in points against an average D1 team'],
  gap:['gap','Gap','places',0,'how many places higher we rank them than the betting market does. +10 means we have them ten spots higher'],
  bpi:['bpi','ESPN','sg',1,'ESPN’s own team rating, the Basketball Power Index (BPI): points better or worse than an average D1 team'],
  netrank:['netrank','NET','rank',1,'the NCAA’s own ranking, which the committee that picks the tournament reads'],
  efg:['efg','eFG%','num',1,'field goal percentage with a three counted as one and a half'],
  tov:['tov','TOV%','num',1,'share of possessions that end in a turnover. Lower is better'],
  orb:['orb','OReb%','num',1,'share of their own misses they get back'],
  ftr:['ftr','FT rate','num',1,'free throws tried per 100 field goals tried'],
  oefg:['oefg','eFG%','num',1,'what opponents shoot, a three counted as one and a half. Lower is better'],
  otov:['otov','TOV%','num',1,'share of opponents’ possessions that end in a turnover'],
  oorb:['oorb','OReb%','num',1,'share of their misses opponents get back. Lower is better'],
  oftr:['oftr','FT rate','num',1,'free throws opponents try per 100 field goals tried. Lower is better'],
  rim:['rim','Rim','num',0,'share of shots at the rim'],
  mid:['mid','Mid','num',0,'share of shots from the paint and mid-range'],
  three:['three','Three','num',0,'share of shots from three']
};
/* the groups of columns on each tab: [name, columns, what is true of the whole group] */
var TV={
  'teams':[['Our ratings',['net','adjo','adjd'],'Opponent adjusted, per 100 possessions'],['Schedule, luck and pace',['sos','luck','tempo'],'Schedule, luck and pace'],['The market',['market','gap','bpi','netrank'],'The betting market, our gap to it, and other ratings']],
  'teams/style':[['Offense',['efg','tov','orb','ftr'],'Offense'],['Defense',['oefg','otov','oorb','oftr'],'Defense: what opponents do'],['Where they shoot',['rim','mid','three'],'Share of their shots, %']]
};
/* a phone also shows Schedule beside our ratings, as Home does (Adam, Dec 31, 2026); on a computer it is already the next column */
var BESIDE={sos:0};
/* a cell as it prints */
function teamShow(f,v){return f==='rank'?v:f==='places'?(v>0?'+'+v:v<0?'−'+-v:'0'):f==='sg'?sg(v):num(v);}
function teamVal(r,k){return k==='oorb'?(r.drb==null?null:Math.round(10*(100-r.drb))/10):r[k];}
/* every team's place on one column, by the page's own rule (savant-cbb.js, teamRank): 1 + the teams with a better value */
function teamPlaces(tb,k){
  var low=k==='netrank'||M.TEAM_RANKS[k]==='low',V=tb.teams.map(function(r){return teamVal(r,k);}).filter(M.ok).sort(function(a,b){return low?a-b:b-a;}),first={};
  V.forEach(function(v,i){if(first[v]==null)first[v]=i+1;});
  return function(r){var v=teamVal(r,k);return M.ok(v)?{v:v,rank:first[v],of:V.length}:null;};
}
/* One team table. cols: keys of TC. o: at (places by column), k (the column it is ranked by), grp (a column's group, for the phone),
   on (the group a phone shows), top (the row that names the groups), sort (headings that sort). */
/* a rank of 100 or more needs a wider column, or it runs into the logo (Adam, Dec 30, 2026) */
function wideRank(L){return L.some(function(k){return k>99;})?' r3':'';}
function teamTable(tb,sn,rows,cols,o){
  var g=function(k){return o.grp?' g'+o.grp[k]+(BESIDE[k]!=null?' b'+BESIDE[k]:''):'';},cell=function(k,r){
    var c=TC[k],x=o.at[k](r),cl='r'+g(k)+(k===o.k?' by':'');if(!x)return '<td class="'+cl+'">'+(c[0]==='market'?'no line':'—')+'</td>';
    var t=teamShow(c[2],x.v),b=c[3]?col(Math.max(1,Math.min(99,Math.round(100*(1-(x.rank-1)/Math.max(1,x.of-1)))))):null;
    return '<td class="'+cl+'" title="'+(k==='gap'?'We have them '+ord(r.us_rank)+', the market '+ord(r.market_rank):ord(x.rank)+' of '+x.of)+'">'+(b?'<span class="hc" style="background:'+b+';color:'+inkOn(b)+'">'+t+'</span>':t)+'</td>';};
  return '<table class="tt'+wideRank(rows.map(function(r){var x=o.at[o.k](r);return x?x.rank:0;}))+(o.grp?' all on'+o.on+(o.four?' four':''):' c'+cols.length)+'">'+(o.top?'<colgroup><col class="crk"><col class="ctm">'+cols.map(function(){return '<col>';}).join('')+'</colgroup>':'')+'<thead>'+(o.top||'')+'<tr><th class="r"><span class="vh">Rank</span></th><th>Team</th>'+cols.map(function(k){var c=TC[k];
      return '<th class="r'+g(k)+'"'+(o.sort&&k===o.k?' aria-sort="'+(M.TEAM_RANKS[k]==='low'||k==='netrank'?'ascending':'descending')+'"':'')+'>'+(o.sort?'<button type="button" class="th" data-tsort="'+k+'">'+c[1]+'</button>':c[1])+'</th>';}).join('')+'</tr></thead><tbody>'
    +rows.map(function(r){var x=o.at[o.k](r);return '<tr><td class="r rn">'+(x?x.rank:'—')+'</td><td class="tm"><a href="#team-'+esc(r.id)+'/'+esc(sn)+'">'+tinyLogo(r.id)+'<span><b>'+esc(r.name)+'</b><small><span class="hide-s">'+esc(confName(r.conf,sn))+' · </span>'+r.w+'–'+r.l+'</small></span></a></td>'+cols.map(function(k){return cell(k,r);}).join('')+'</tr>';}).join('')+'</tbody></table>';
}
function vTeams(h){
  var sn=S.season;
  return load('teams/'+sn+'.json').then(function(tb){
    var views=TV[h],vi=Math.min(S.tview[h]||0,views.length-1),grp={},cols=[],at={},cf={};
    views.forEach(function(v,i){v[1].forEach(function(k){cols.push(k);grp[k]=i;at[k]=teamPlaces(tb,k);});});
    var k=cols.indexOf(S.tsort)>=0?S.tsort:views[vi][1][0];
    tb.teams.forEach(function(r){cf[r.conf]=1;});if(!cf[S.tconf])S.tconf='all';
    var L=Object.keys(cf).sort(function(a,b){return confName(a,sn).localeCompare(confName(b,sn));});
    var rows=tb.teams.filter(function(r){return S.tconf==='all'||String(r.conf)===S.tconf;}).map(function(r){return {r:r,x:at[k](r)};})
      .sort(function(a,b){return (a.x?a.x.rank:1e4)-(b.x?b.x.rank:1e4)||a.r.rank-b.r.rank;}).map(function(o){return o.r;}),n=S.tmore?rows.length:Math.min(50,rows.length);
    var sub=n0(rows.length)+' '+(S.tconf==='all'?'D1 teams':esc(confName(S.tconf,sn))+' teams, ranked nationally')+'. Tap a column to sort.';
    var top='<tr class="tgr"><td colspan="2"></td>'+views.map(function(v){return '<th scope="colgroup" colspan="'+v[1].length+'"><span>'+v[2]+'</span></th>';}).join('')+'</tr>';
    var body='<div class="ap wide">'+pageTop('teams',h)+'<section class="lst"><div class="lens" aria-hidden="true"><i></i></div>'
      +listHead(views.map(function(v,i){return [String(i),v[0]];}),(h==='teams'?'<b class="oadj on'+vi+'">Opponent adjusted. </b><span class="ogap on'+vi+'">Gap: how many places higher we have them than the betting market does. </span>':'')+sub,sn,pick('tconf','Conference',[['all','All of D1']].concat(L.map(function(c){return [c,confName(c,sn)];})),S.tconf),['tview','Numbers',String(vi)])
      +teamTable(tb,sn,rows.slice(0,n),cols,{at:at,k:k,grp:grp,on:vi,four:views[vi][1].concat(cols.filter(function(c){return BESIDE[c]===vi;})).length>3,top:top,sort:1})+'</section>';
    if(n<rows.length)body+='<button type="button" class="btn more gls" data-tmore="1">Show all '+rows.length+'</button>';
    body+='<details class="posn"><summary>What the columns mean</summary>'+views.map(function(v){return '<p><b>'+v[0]+'</b></p><ul>'+v[1].map(function(x){var c=TC[x];return '<li><b>'+c[1]+':</b> '+c[4]+'.</li>';}).join('')+'</ul>';}).join('')+'<p>Color is the national rank: red is good, blue is not.'+(h==='teams'?' For schedule, red is tough and blue is easy.':'')+' A number with no color is not a grade.</p>'+(h==='teams'?'<p>Opponent adjusted means each game is measured against how good the other team is, and where it was played. The market’s number comes from the closing point spreads, adjusted for opponents the same way. We compare places with the market, not points, because its numbers sit closer to the middle than ours do.</p>':'')+'<p>Games between D1 teams only.'+(h==='teams'?' Our ratings follow T-Rank’s published method.'+(sn===IDX.current?' Early on, part of a rating is still last season’s. It fades with every game.':''):'')+' All of it is the model’s view, not a verdict.</p></details></div>';
    return {html:body,cur:'teams'};
  });
}
function tinyLogo(t){return '<span class="tl" aria-hidden="true">'+(/^\d+$/.test(t)?'<img alt="" width="28" height="28" loading="lazy" src="https://a.espncdn.com/i/teamlogos/ncaa/500/'+t+'.png" onerror="this.remove()">':'')+'</span>';}
