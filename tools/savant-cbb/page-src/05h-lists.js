/* ---------- three lists, three questions ---------- */
/* The Player ratings, the Top 20 and the All-Savant Teams each rank players and answer different questions. Every one of the three
   pages opens the same way: a switch between the lists, the page's own question as the headline (the wording is Adam's pick,
   Dec 27, 2026), and one man's place on all three (savant-cbb.js, threeLists). How each number is built and what it is better at
   telling you is in the sheet; the claims are tested in tools/savant-cbb/lists.mjs. */
function astOf(sn){return load('allsavant/'+sn+'.json').catch(function(){return null;});}
var LISTS=[['ratings','Player ratings'],['top-20','Top 20'],['all-savant','All-Savant']];
function listWords(over){
  return over?[['Who was the best?','How good he was that season, and our best guess at what came next.'],['Who had the best season?','How good he was, times how much he played.'],['Who earned it?','What he produced that season, against everyone at his position. No votes, no hype.']]
    :[['Who’s the best?','How good he is right now, and our best guess at what’s next.'],['Who’s having the best season?','How good he is, times how much he’s played.'],['Who’s earned it?','What he’s produced this season, against everyone at his position. No votes, no hype.']];
}
/* more: a link of the page's own, after its line */
function threeWays(cur,d,ast,more){
  var sn=S.season,x=d&&ast?M.threeLists(d,ast):null,p=x&&d.players[x.i],W=listWords(seasonOver(sn)),k=LISTS.map(function(l){return l[0];}).indexOf(cur),at=x&&[ord(x.rating),ord(x.top),'1st team'];
  var here=function(i){return i===k?' aria-current="page"':'';};
  var h='<nav class="lsw" aria-label="Player lists">'+LISTS.map(function(l,i){return '<a href="#'+l[0]+'"'+here(i)+'>'+l[1]+'</a>';}).join('')+'</nav>';
  h+='<header class="lhd"><div class="lq"><h1><span class="vh">'+LISTS[k][1]+': </span>'+W[k][0]+'</h1><p>'+W[k][1]+(more?' '+more:'')+'</p></div>';
  h+='<section class="ways" aria-label="How the three lists differ"><div class="wayh">'+(x?'<a href="#player-'+esc(p[C.id])+'/'+esc(sn)+'">'+photo(p)+'<span><small>One player, three answers</small><b>'+esc(p[C.name])+'</b></span></a>':'<b>Three lists, three questions</b>')+'<button type="button" class="cap" data-sheet="how" aria-haspopup="dialog" aria-label="Why the three lists differ">Why?</button></div>';
  h+='<div class="wayg">'+LISTS.map(function(l,i){return '<a href="#'+l[0]+'"'+here(i)+'><small>'+l[1]+'</small>'+(x?'<b>'+at[i]+'</b>':'')+'<span>'+W[i][0]+'</span></a>';}).join('')+'</div></section></header>';
  return h+howSheet(sn,W);
}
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
/* the line over a list: what the number is, who is in it, and the season */
function listHead(title,sub,sn){
  return '<div class="lh"><div><h2>'+title+'</h2>'+(sub?'<p>'+sub+'</p>':'')+'</div>'+seasonSel('hseason',IDX.seasons.map(function(x){return x.season;}).reverse(),sn)+'</div>';
}
