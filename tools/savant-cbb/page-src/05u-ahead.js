/* ---------- the other tabs of the row on screen, loaded ahead ---------- */
/* Adam, Dec 30, 2026: "is there any way we can make it not have to load as much? So you can see the clean animation when switching tabs
   within each broader tab without reloading". The tab the reader opened loads first and alone. Once it is up, the files the rest of its row
   needs are fetched quietly into the same cache the tabs read, so a tap finds them in memory and nothing has to load.
   Every file a tab asks for has to be in its row's list here: tools/savant-cbb/ahead.mjs opens each tab and fails if one is missing.
   A player's and a team's page say what theirs are (r.more), because it depends on the season and on who it is. */
function nx(l){return l.map(function(f){return 'next/'+f+'.json';});}
function rowFiles(h,r){
  if(r.more)return r.more;
  var in_=function(k){return TABS[k].some(function(t){return t[0]===h||h.indexOf(t[0]+'/')===0&&t[0]!=='predictions'&&t[0]!=='teams';});},cur=IDX.current;
  if(in_('leaders')&&h!=='ratings/why')return ['s/'+S.season+'.json','roles/'+S.season+'.json','rating-proof.json','s/'+cur+'.json','roles/'+cur+'.json'].concat(nx(['best-games','players','risers','freshmen-past','recruits','ranks']),h==='risers'?nx(['shooters']):[]);
  if(in_('teams'))return ['teams/'+S.season+'.json'];
  if(in_('predictions'))return ['predictions/now.json','predictions/accuracy.json'].concat(nx(['march','wins','big-games']),/big-games/.test(h)?nx(['wild-'+cur,'lead']):[]);
  return [];
}
function teamFiles(id,sn){return ['teams/'+sn+'.json'].concat(seasonOver(sn)?['finish/'+sn+'.json'].concat(PASTF):[]).concat(nx(['made-'+sn,'home']),sn===IDX.current?nx(['twins','wins','big-games','portal','matchups','roster','roster-past']):[]);}
function playerFiles(id,sn,rows){return ['teams/'+sn+'.json','accolades.json','awards.json','titles.json'].concat(nx(['ranks']),sn===IDX.current?nx(['players','translate','shooters']):[],careerFiles(id,rows,sn));}
/* A reader who asked his phone to save data gets only what he opens. */
function ahead(h,r){
  var my=rid,c=navigator.connection;if(c&&c.saveData)return;
  var L=rowFiles(h,r);if(!L.length)return;
  setTimeout(function(){
    if(my!==rid)return;
    L.forEach(function(f){load(f,true).catch(function(){});});
    /* How accurate? also adds up every graded game: done now, so the tab opens at once */
    if(/^predictions/.test(h))load('predictions/accuracy.json').then(function(A){if(!AI)AI=A;return acLoad();}).catch(function(){});
  },300);
}
/* A tap on another tab of the row that isn't in yet: the row stays where it is and moves to the tab, and only what is under it waits. */
function rowWait(h){
  var row=$('#view .lsw'),links=row?[].slice.call(row.children):[],k=links.map(function(a){return a.getAttribute('href');}).indexOf('#'+h);
  if(k<0)return false;
  links.forEach(function(a,i){if(i===k)a.setAttribute('aria-current','page');else a.removeAttribute('aria-current');});
  document.body.dataset.list=k;
  while(row.nextSibling)row.nextSibling.remove();
  row.insertAdjacentHTML('afterend',waiting(h).replace('kind="head ','kind="'));
  return true;
}
