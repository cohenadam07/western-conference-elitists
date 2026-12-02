
/* ---------- router ---------- */
var busy=0;
function navCurrent(v){$$('.tnav a').forEach(function(a){if(a.dataset.go===v)a.setAttribute('aria-current','page');else a.removeAttribute('aria-current');});}
function render(){
  var my=++busy,v=S.p?'player':S.team?'team':S.country?'country':(S.view||'front'),fn={player:vPlayer,team:vTeam,country:vCountry,players:vPlayers,teams:vTeams,leaders:vLeaders,front:vFront}[v]||vFront;
  navCurrent(v==='player'||v==='country'?'players':v==='team'?'teams':v);
  if(v!=='player')setRobots(false);
  if(v==='front')document.title='International Savant: international basketball on percentile bars | Western Conference Elitists';
  if(v!=='front')$('#view').innerHTML='<div class="wrap"><p class="empty">Loading…</p></div>';
  var r;try{r=fn();}catch(e){r=Promise.reject(e);}
  return Promise.resolve(r).catch(function(e){console.error(e);if(my!==busy)return;$('#view').innerHTML='<div class="wrap">'+errBlock(v==='player'?'That player could not load: he may not be in the seasons on file.':v==='team'?'That team could not load.':'This view could not load.')+'</div>';});
}
function go(url,noScroll){history.pushState(null,'',url);readURL();render();if(!noScroll)window.scrollTo(0,0);closeSearch();}
function closeSearch(){var p=$('#spanel');if(p&&!p.hidden){p.hidden=true;$('#sbtn').setAttribute('aria-expanded','false');}}
document.addEventListener('click',function(e){
  var t=e.target,a=t.closest&&t.closest('a[href]');
  if(a&&!e.defaultPrevented&&e.button===0&&!e.metaKey&&!e.ctrlKey&&!e.shiftKey&&!e.altKey){var u=a.getAttribute('href');if(u.charAt(0)==='?'||u===location.pathname){e.preventDefault();go(u);return;}}
  var b=t.closest&&t.closest('button[data-set]');
  if(b&&!b.disabled){var o={};o[b.dataset.set]=b.dataset.v;if(b.dataset.set!=='sort'&&!S.p)o.sort=null;go(href(o),true);return;}
  var so=t.closest&&t.closest('button[data-sort]');
  if(so){var asc=so.dataset.sort==='name'||so.dataset.sort==='team';go(href({sort:nextSort(S.sort,so.dataset.sort,asc)}),true);return;}
  var ex=t.closest&&t.closest('button[data-ex]');
  if(ex){var el=document.getElementById(ex.getAttribute('aria-controls')),open=ex.getAttribute('aria-expanded')==='true';ex.setAttribute('aria-expanded',String(!open));if(el)el.hidden=open;return;}
  if(t.closest&&t.closest('[data-retry]')){render();return;}
});
document.addEventListener('change',function(e){
  var t=e.target;if(!t.dataset||!t.dataset.set)return;var k=t.dataset.set,o={};
  if(k==='league'){o.league=t.value;o.season=seasonsOf(t.value)[0];o.team=null;o.sort=null;}
  else if(k==='pleague'){o.league=t.value;o.season=seasonsOf(t.value)[0];}
  else if(k==='pseason'){o.season=t.value;}
  else{o[k]=t.value;if(k!=='sort'&&!S.p)o.sort=null;}
  go(href(o),true);
});
window.addEventListener('popstate',function(){readURL();render();});

/* ---------- boot ---------- */
readScale();
var sb=$('#sbtn');
sb.addEventListener('click',function(){var p=$('#spanel'),open=p.hidden;p.hidden=!open;sb.setAttribute('aria-expanded',String(open));if(open)$('#tq').focus();});
document.addEventListener('keydown',function(e){if(e.key==='Escape')closeSearch();});
readURL();
Promise.all([load('index'),load('registry'),load('people')]).then(function(a){
  IDX=a[0];REG=a[1];
  IDX.leagues.forEach(function(l){LG[l.key]=l;});
  REG.stats.forEach(function(s){BYK[s.key]=s;});
  var C={};(a[2].cols||[]).forEach(function(k,i){C[k]=i;});
  PEOPLE=a[2].people.map(function(r){var o={id:r[C.id],name:r[C.name],iso:r[C.iso],league:r[C.league],season:r[C.season],team:r[C.team],minor:!!r[C.minor],pos:r[C.pos],_n:norm(r[C.name])};PBY[o.id]=o;return o;});
  $('#ver').textContent='International Savant '+IDX.version+' · built '+dshort(IDX.built)+', games through '+dshort(IDX.through)+'.';
  if(IDX.credit)$('#credit').textContent=IDX.credit;
  wireSearch($('#tq'),$('#tres'));
  render();
}).catch(function(e){console.error(e);$('#view').innerHTML='<div class="wrap">'+errBlock('The data could not load.')+'</div>';});
})();
