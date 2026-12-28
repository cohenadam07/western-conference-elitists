/* ---------- three lists, three questions ---------- */
/* The Player ratings, the Top 20 and the All-Savant Teams each rank players and answer different questions. Each opens with its own
   question as the headline (the wording is Adam's pick, Dec 27, 2026). The first two and Every stat are the Leaders tab, with a switch
   between them; All-Savant is a tab of its own (his ask, Dec 28). No player is featured up there; tapping any player in a list opens his place on all three (savant-cbb.js, places).
   How each number is built and what it is better at telling you is in the sheet; the claims are tested in tools/savant-cbb/lists.mjs. */
function astOf(sn){return load('allsavant/'+sn+'.json').catch(function(){return null;});}
var LISTS=[['ratings','Player ratings'],['top-20','Top 20'],['all-savant','All-Savant']];
function listWords(over){
  return over?[['Who was the best?','How good he was that season, and our best guess at what came next.'],['Who had the best season?','How good he was, times how much he played.'],['Who earned it?','What he produced that season, against everyone at his position. No votes, no hype.']]
    :[['Who’s the best?','How good he is right now, and our best guess at what’s next.'],['Who’s having the best season?','How good he is, times how much he’s played.'],['Who’s earned it?','What he’s produced this season, against everyone at his position. No votes, no hype.']];
}
var LEAD=LISTS.slice(0,2).concat([['leaders','Every stat']]);
/* the light bulb beside each question (WHY-CARE.md) */
var WHYK={ratings:'<wce-why k="cbb.prtg"></wce-why>','top-20':'<wce-why k="cbb.top20"></wce-why>','all-savant':'<wce-why k="cbb.value"></wce-why>'};
/* cur: 'ratings', 'top-20', 'all-savant' or 'leaders'. more: a link of the page's own, beside the button */
function listTop(cur,more){
  var sn=S.season,W=listWords(seasonOver(sn)),k=LISTS.map(function(l){return l[0];}).indexOf(cur);
  document.body.dataset.list=k<0?3:k;   // where the two dots behind the glass rest
  var every=k<0?['Every stat','Pick any number and see who leads D1 in it.']:W[k],name=k<0?'Leaders':LISTS[k][1];
  return (cur==='all-savant'?'':'<nav class="lsw gls" aria-label="Leaders">'+LEAD.map(function(l){return '<a href="#'+l[0]+'"'+(l[0]===cur?' aria-current="page"':'')+'>'+l[1]+'</a>';}).join('')+'</nav>')
    +'<header class="lhd gls"><h1><span class="vh">'+name+': </span>'+every[0]+(WHYK[cur]||'')+'</h1><p>'+every[1]+'</p><div class="lhb">'+(k<0?'':'<button type="button" class="cap" data-sheet="how" aria-haspopup="dialog">How the lists differ</button>')+(more||'')+'</div></header>'+(k<0?'':howSheet(sn,W));
}
/* What the glass has behind it: CBB Savant's own mark, two sliders with a blue dot and a red one, drawn across the window. It sits
   outside the view, so the dots can slide when the list changes. Only the three list pages show it (03f-lists.css). */
document.body.insertAdjacentHTML('afterbegin','<div class="gbg" aria-hidden="true"><i></i><b></b><i></i><b></b></div>');
/* One player's row. o: i (his row in the season file, null if it is not there), id, rk, pic, name, meta, w (bar, 0 to 100), un (games,
   when unsettled), od (his numbers, shown where there is room), v. It opens on his place on all three lists. */
var PLACES={};   // season -> function of a row
function listRow(o,sn){
  var h='<span class="rn">'+o.rk+'</span>'+o.pic+'<span class="who2"><b>'+esc(o.name)+'</b><small>'+o.meta+'</small><span class="tk" aria-hidden="true"><i class="'+(o.un!=null?'h':'')+'" style="width:'+Math.max(1,Math.min(100,o.w)).toFixed(1)+'%"></i></span>'+(o.un!=null?'<small class="uns">Unsettled, '+o.un+(o.un===1?' game':' games')+'</small>':'')+'</span><span class="od">'+(o.od||[]).map(function(x){return '<span>'+x+'</span>';}).join('')+'</span><span class="rv">'+o.v+'</span>';
  return '<li>'+(o.i==null||!PLACES[sn]?'<a class="lr" href="#player-'+esc(o.id)+'/'+esc(sn)+'">'+h+'</a>':'<details data-place="'+o.i+'" data-sn="'+esc(sn)+'"><summary class="lr">'+h+'</summary><div class="plc"></div></details>')+'</li>';
}
/* The panel a list is drawn in. Browsers stop blurring behind a sheet taller than a few screens, so the glass is a lens the size of the
   window that stays in view inside the panel (03f-lists.css). */
function listPanel(head,rows,cls){return '<section class="lst"><div class="lens" aria-hidden="true"><i></i></div>'+head+(rows.length?'<ol class="prk'+(cls?' '+cls:'')+'">'+rows.join('')+'</ol>':'')+'</section>';}
function placeCard(sn,i){
  var d=PLACES[sn].doc,x=PLACES[sn](i),p=d.players[i],r=x.rating,t=x.top,v=x.value,V=d.values,cur=+document.body.dataset.list,pos=POSW[p[C.pos]]||'player',ms=V.min_share&&V.min_share.r[i];
  var R=[[r&&r.rank,r&&ord(r.rank),r?sg(V.prtg.r[i])+' per 100 possessions: offense '+sg(V.prtg_o.r[i])+', defense '+sg(V.prtg_d.r[i]):M.ok(ms)&&ms<M.RATED_SHARE?'Under half his team’s minutes':'No rating this season'],
    [t&&t.rank,t&&ord(t.rank),t?num(t.total)+' points over an average D1 player, '+n0(t.poss)+' possessions':'No total this season'],
    [v&&v.rank,v&&ord(v.rank)+' '+pos,v?num(v.value)+' points over a replacement '+pos+(x.team?', '+ord(x.team)+' team':''):'Too few minutes to be ranked']];
  return '<p class="plh">Further right is higher on that list'+(M.ok(ms)?'. He '+(seasonOver(sn)?'played ':'plays ')+Math.round(ms)+'% of his team’s minutes.':'')+'</p><div class="pls">'+LISTS.map(function(l,k){var a=R[k];
    return '<div class="pl1'+(k===cur?' on':'')+'"><span>'+l[1]+'</span><i aria-hidden="true">'+(a[0]?'<u style="left:'+(100*M.slide(a[0])).toFixed(1)+'%"></u>':'')+'</i><b>'+(a[1]||'Not ranked')+'</b><small>'+a[2]+'</small></div>';}).join('')
    +'<div class="plx" aria-hidden="true"><i><span>1,000th</span><span>100th</span><span>10th</span><span>1st</span></i></div></div><a class="cap" href="#player-'+esc(p[C.id])+'/'+esc(sn)+'">'+esc(p[C.name])+'’s full page</a>';
}
function placesOf(sn,d,ast){PLACES[sn]=d?M.places(d,ast):null;if(d)PLACES[sn].doc=d;}
/* filled when it is first opened, before it opens, so it slides to its full height */
function fillPlace(el){var b=el.querySelector('.plc');if(b&&!b.firstChild)b.innerHTML=placeCard(el.dataset.sn,+el.dataset.place);}
document.addEventListener('click',function(e){var s=e.target.closest('details[data-place]>summary');if(s)fillPlace(s.parentNode);});
document.addEventListener('toggle',function(e){if(e.target.matches('details[data-place]'))fillPlace(e.target);},true);
function howSheet(sn,W){
  var floor=sn>='2024-25',R=[['Built from','His box score, adjusted for opponents. Then how strong his team is, his role, recruiting stars and position'+(floor?', and what his lineups did beyond that':'')+'.','His own scoring, passing, rebounding, steals and blocks, adjusted for opponents'+(floor?', and how his team did with him on the floor':'')+'. Recruiting stars and his team’s rating are left out.'],
    ['Measured against','An average D1 player, one scale for every position.','A replacement at his own position.'],
    ['Playing time','Per possession. The Top 20 multiplies it by how much he’s played.','Adds up all season. A game he misses earns nothing.'],
    ['Better at telling you','How good a team will be. Add up its players and it calls next season’s games closer than Savant value does.','What a team loses when he sits. Across more than 6,000 absences of three games or more, it tracked the drop closer than the rating did.']];
  return '<dialog class="sheet" id="how" closedby="any" aria-labelledby="howt"><div class="sheeth"><h2 id="howt">Three lists, three questions</h2><button type="button" class="shx" data-shut aria-label="Close"><svg viewBox="0 0 16 16" aria-hidden="true"><path d="m4 4 8 8M12 4l-8 8"/></svg></button></div>'
    +'<ul class="shq">'+LISTS.map(function(l,i){return '<li><small>'+l[1]+'</small><b>'+W[i][0]+'</b><span>'+W[i][1]+'</span></li>';}).join('')+'</ul>'
    +'<h3>Two numbers behind them</h3><table class="wayt"><thead><tr><td></td><th scope="col">Player rating<small>ranks Player ratings and the Top 20</small></th><th scope="col">Savant value<small>picks All-Savant</small></th></tr></thead><tbody>'+R.map(function(r){return '<tr><th scope="row">'+r[0]+'</th><td>'+r[1]+'</td><td>'+r[2]+'</td></tr>';}).join('')+'</tbody></table>'
    +'<p class="shn">Both are the model’s view, not a verdict. The absences are 2009-10 to 2025-26, and they say something about players as a group: one man’s absence is mostly noise.</p></dialog>';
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
/* the line over a list: what the number is, who is in it, and the menus (the season last) */
function pick(id,label,opts,v){return '<label class="ctl" for="'+id+'"><span class="vh">'+label+'</span><select class="sel" id="'+id+'">'+opts.map(function(o){return '<option value="'+esc(o[0])+'"'+(o[0]===v?' selected':'')+'>'+esc(o[1])+'</option>';}).join('')+'</select></label>';}
function listHead(title,sub,sn,menus){
  return '<div class="lh"><div><h2>'+title+'</h2>'+(sub?'<p>'+sub+'</p>':'')+'</div><div class="lhm">'+(menus||'')+pick('hseason','Season',IDX.seasons.map(function(x){return [x.season,x.season];}).reverse(),sn)+'</div></div>';
}
/* ---------- small print ---------- */
/* How a number was counted, where it comes from and what it takes to settle are worth having and not worth reading twice, so a card
   keeps them behind the i beside its title. What a reader must not miss stays out (class keep): a small sample, a stat not tracked,
   the pool the percentiles are ranked in. The Predictions pages do their own. */
var NOTES={};   // the cards a reader has opened, by title
function tuck(root){
  root.querySelectorAll('section.card').forEach(function(c){
    var h=c.querySelector('.hd>h2'),n=0;if(!h)return;
    c.querySelectorAll('.ctxnote,.pool-n,.hd>span.meta,p.meta,.pl>small,h3>small,.tbl td:first-child small').forEach(function(x){
      if(x.classList.contains('keep')||x.closest('details,.exp')||(x.tagName==='SMALL'&&!x.closest('.pl')&&x.textContent.length<15)||/^CONTEXT/.test(x.textContent))return;
      x.classList.add('fine');n++;
    });
    if(!n)return;
    var k=h.textContent,on=!!NOTES[k];c.classList.toggle('notes',on);
    h.insertAdjacentHTML('afterend','<button type="button" class="ib" data-notes="'+esc(k)+'" aria-expanded="'+on+'" aria-label="About these numbers: '+esc(k)+'">i</button>');
  });
}
document.addEventListener('click',function(e){
  var b=e.target.closest('[data-notes]');if(!b)return;
  var on=NOTES[b.dataset.notes]=!NOTES[b.dataset.notes];b.setAttribute('aria-expanded',on);b.closest('.card').classList.toggle('notes',on);
});
