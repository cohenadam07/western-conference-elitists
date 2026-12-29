/* ---------- teams ---------- */
/* Every team, in tables that fit a phone: each question on the Teams tab has its own few columns, where one table of 17 used to run off
   the side. A column: [its key in teams/<season>.json, its heading, how it prints, shaded?, what it is]. Shading is the D1 rank, on the
   percentile scale, and only where more or less is better: how a team plays and who it has played are not grades. */
var TC={
  net:['net','Net','sg',1,'points per 100 possessions better than an average D1 team, adjusted for opponents'],
  adjo:['adjo','Off','num',1,'points scored per 100 possessions, adjusted for opponents'],
  adjd:['adjd','Def','num',1,'points allowed per 100 possessions, adjusted for opponents. Lower is better'],
  ours:['net','Ours','sg',1,'our net rating'],
  market:['market','Market','sg',1,'how good the betting lines say they are, in points. The model’s view of the spreads, not a verdict'],
  bpi:['bpi','BPI','sg',1,'ESPN’s Basketball Power Index, in points'],
  netrank:['netrank','NET','rank',1,'the NCAA’s own ranking, which the tournament committee reads'],
  efg:['efg','eFG%','num',1,'field goal percentage with a three counted as one and a half'],
  tov:['tov','TOV%','num',1,'share of possessions that end in a turnover. Lower is better'],
  orb:['orb','OReb%','num',1,'share of their own misses they get back'],
  ftr:['ftr','FT rate','num',1,'free throws tried per 100 field goals tried'],
  oefg:['oefg','eFG%','num',1,'what opponents shoot, a three counted as one and a half. Lower is better'],
  otov:['otov','TOV%','num',1,'share of opponents’ possessions that end in a turnover'],
  oorb:['oorb','OReb%','num',1,'share of their misses opponents get back. Lower is better'],
  oftr:['oftr','FT rate','num',1,'free throws opponents try per 100 field goals tried. Lower is better'],
  tempo:['tempo','Pace','num',0,'possessions per 40 minutes'],
  rim:['rim','Rim','num',0,'share of shots at the rim'],
  mid:['mid','Mid','num',0,'share of shots from the paint and mid-range'],
  three:['three','Three','num',0,'share of shots from three'],
  sos:['sos','Schedule','sg',0,'the average net rating of the D1 teams they have played. Higher is harder'],
  luck:['luck','Luck','sg',0,'wins above what their game-by-game play should have earned. It barely carries over to the next season']
};
/* the views of each question: [name, columns, the one it opens sorted by] */
var TV={
  'teams':[['Our ratings',['net','adjo','adjd']],['Beside other ratings',['ours','market','bpi','netrank']]],
  'teams/style':[['Offense',['efg','tov','orb','ftr']],['Defense',['oefg','otov','oorb','oftr']],['Shots and pace',['tempo','rim','mid','three']]],
  'teams/schedule':[['Schedule and luck',['sos','luck']]]
};
function teamVal(r,k){return k==='oorb'?(r.drb==null?null:Math.round(10*(100-r.drb))/10):r[k];}
/* every team's place on one column, by the page's own rule (savant-cbb.js, teamRank): 1 + the teams with a better value */
function teamPlaces(tb,k){
  var low=k==='netrank'||M.TEAM_RANKS[k]==='low',V=tb.teams.map(function(r){return teamVal(r,k);}).filter(M.ok).sort(function(a,b){return low?a-b:b-a;}),first={};
  V.forEach(function(v,i){if(first[v]==null)first[v]=i+1;});
  return function(r){var v=teamVal(r,k);return M.ok(v)?{v:v,rank:first[v],of:V.length}:null;};
}
function vTeams(h){
  var sn=S.season;
  return load('teams/'+sn+'.json').then(function(tb){
    var views=TV[h],vi=Math.min(S.tview[h]||0,views.length-1),cols=views[vi][1].map(function(k){return TC[k];}),k=cols.some(function(c){return c[0]===S.tsort;})?S.tsort:cols[0][0];
    var at={},cf={};cols.forEach(function(c){at[c[0]]=teamPlaces(tb,c[0]);});tb.teams.forEach(function(r){cf[r.conf]=1;});
    if(!cf[S.tconf])S.tconf='all';
    var L=Object.keys(cf).sort(function(a,b){return confName(a,sn).localeCompare(confName(b,sn));});
    var rows=tb.teams.filter(function(r){return S.tconf==='all'||String(r.conf)===S.tconf;}).map(function(r){return {r:r,x:at[k](r)};})
      .sort(function(a,b){return (a.x?a.x.rank:1e4)-(b.x?b.x.rank:1e4)||a.r.rank-b.r.rank;}),n=S.tmore?rows.length:Math.min(50,rows.length);
    var cell=function(c,r){var x=at[c[0]](r);if(!x)return '<td class="r">'+(c[0]==='market'?'no line':'—')+'</td>';
      var t=c[2]==='rank'?x.v:c[2]==='sg'?sg(x.v):num(x.v),b=c[3]?col(Math.max(1,Math.min(99,Math.round(100*(1-(x.rank-1)/Math.max(1,x.of-1)))))):null;
      return '<td class="r'+(c[0]===k?' by':'')+'" title="'+ord(x.rank)+' of '+x.of+'">'+(b?'<span class="hc" style="background:'+b+';color:'+inkOn(b)+'">'+t+'</span>':t)+'</td>';};
    var body='<div class="ap">'+pageTop('teams',h),shaded=cols.some(function(c){return c[3];});
    var sub=n0(rows.length)+' '+(S.tconf==='all'?'D1 teams':esc(confName(S.tconf,sn))+' teams, ranked nationally')+'. Tap a column to sort.';
    body+='<section class="lst"><div class="lens" aria-hidden="true"><i></i></div>'+listHead(views.length>1?views.map(function(v,i){return [String(i),v[0]];}):views[0][0],sub,sn,pick('tconf','Conference',[['all','All of D1']].concat(L.map(function(c){return [c,confName(c,sn)];})),S.tconf),['tview','Numbers',String(vi)])
      +'<table class="tt c'+cols.length+'"><thead><tr><th class="r"><span class="vh">Rank</span></th><th>Team</th>'+cols.map(function(c){return '<th class="r"'+(c[0]===k?' aria-sort="'+(M.TEAM_RANKS[k]==='low'||k==='netrank'?'ascending':'descending')+'"':'')+'><button type="button" class="th" data-tsort="'+c[0]+'">'+c[1]+'</button></th>';}).join('')+'</tr></thead><tbody>'
      +rows.slice(0,n).map(function(o){var r=o.r;return '<tr><td class="r rn">'+(o.x?o.x.rank:'—')+'</td><td class="tm"><a href="#team-'+esc(r.id)+'/'+esc(sn)+'">'+tinyLogo(r.id)+'<span><b>'+esc(r.name)+'</b><small><span class="hide-s">'+esc(confName(r.conf,sn))+' · </span>'+r.w+'–'+r.l+'</small></span></a></td>'+cols.map(function(c){return cell(c,r);}).join('')+'</tr>';}).join('')+'</tbody></table></section>';
    if(n<rows.length)body+='<button type="button" class="btn more gls" data-tmore="1">Show all '+rows.length+'</button>';
    body+='<details class="posn"><summary>What the columns mean</summary><ul>'+cols.map(function(c){return '<li><b>'+c[1]+':</b> '+c[4]+'.</li>';}).join('')+'</ul>'+(shaded?'<p>Color is the national rank: red is good, blue is not.</p>':'')+'<p>Games between D1 teams only.'+(h==='teams'&&vi===0?' Our ratings follow T-Rank’s published method.'+(sn===IDX.current?' Early on, part of a rating is still last season’s. It fades with every game.':''):'')+' All of it is the model’s view, not a verdict.</p></details></div>';
    return {html:body,cur:'teams'};
  });
}
function tinyLogo(t){return '<span class="tl" aria-hidden="true">'+(/^\d+$/.test(t)?'<img alt="" width="28" height="28" loading="lazy" src="https://a.espncdn.com/i/teamlogos/ncaa/500/'+t+'.png" onerror="this.remove()">':'')+'</span>';}
