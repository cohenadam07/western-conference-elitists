/* ---------- pick a stat by typing it ---------- */
/* Adam, Dec 29, 2026, on the menu of stats: "can we make it so you can just type in a stat?" The list's title is a button that opens a
   search box over the same grouped list. Arrows and Enter work, and so does typing straight onto the button. */
/* what people call a stat when it is not in its name */
var SAID={pts:'scoring points per game ppg',ts:'ts% efficiency true shooting percentage',efg:'efg% effective field goal percentage',fg2:'2p% two point twos percentage',fg3:'3p% 3pt three point threes percentage shooting',ft:'ft% free throws foul shots percentage',
  rim_fg:'layups finishing fg%',c3_fg:'corner threes three',ab3_fg:'above the break threes three',ast:'apg passing dimes',ast_pct:'ast% percentage passing',ast_to:'ast/to turnover ratio',tov_pct:'tov% turnovers percentage giveaways',
  orb_pct:'orb% oreb% offensive boards percentage',drb_pct:'drb% dreb% defensive boards percentage',reb:'rpg boards',stl_pct:'stl% steals percentage',blk_pct:'blk% blocks percentage shot blocking',pf:'personal fouls foul rate',usg:'usg% usage rate percentage',
  min_share:'minutes percentage playing time',sos:'strength of schedule sos',tpar:'3pa three point attempt rate threes',ftr:'ftr free throws attempts getting to the line',bi:'bpm box plus minus',onoff:'plus minus on off',rimp_fg:'rim defense',dunk70:'dunk',height:'tall size',weight:'heavy size'};
/* on/off and its parts go last, under a name that says what they are worth (05r-games.js, shaky) */
function statList(){var L=REG.stats.filter(function(s){return OWNLIST.indexOf(s.key)<0;});return L.filter(function(s){return !shaky(s);}).concat(L.filter(shaky));}
function statGroup(s){return shaky(s)?'On/off, mostly luck':s.group;}
/* every word typed has to start a word of the name, or of what people call it; a name that starts with what was typed comes first */
function findStats(q){
  var w=fold(q).trim().split(/\s+/).filter(Boolean),all=statList();if(!w.length)return all;
  return all.map(function(s,k){
    var n=fold(s.label),t=' '+n+' '+fold(s.group)+' '+(SAID[s.key]||'')+' ',hit=w.every(function(x){return t.replace(/[-\/:]/g,' ').indexOf(' '+x)>=0||t.indexOf(' '+x)>=0;});
    return hit?{s:s,k:k,r:n===w.join(' ')?0:n.indexOf(w.join(' '))===0?1:w.every(function(x){return (' '+n).indexOf(' '+x)>=0;})?2:3}:null;
  }).filter(Boolean).sort(function(a,b){return a.r-b.r||a.k-b.k;}).map(function(x){return x.s;});
}
function statRowsFor(q){
  var L=findStats(q),g='',n=0;
  if(!L.length)return '<li class="cbn" role="presentation">No stat by that name. Try “three” or “rebound”.</li>';
  return L.map(function(s){var head=!q&&statGroup(s)!==g?'<li class="cbg" role="presentation">'+esc(g=statGroup(s))+'</li>':'';return head+'<li role="option" id="lso'+(n++)+'" data-lstat="'+s.key+'" aria-selected="'+(s.key===S.lstat)+'"><span>'+esc(s.label)+'</span>'+(q?'<small>'+esc(statGroup(s))+'</small>':'')+'</li>';}).join('');
}
function statPick(st){
  return '<div class="cbx"><button type="button" class="cbxb" id="lstat" aria-haspopup="listbox" aria-expanded="false" aria-controls="lsp"><span class="vh">Stat: </span>'+esc(st.label)+'<span class="vh">. Change it</span></button><div class="cbxp" id="lsp" hidden><div class="cbxf"><svg viewBox="0 0 14 14" aria-hidden="true"><circle cx="6" cy="6" r="4.5"/><path d="m9.5 9.5 3.5 3.5"/></svg><input id="lsq" type="text" inputmode="search" enterkeyhint="go" role="combobox" aria-label="Type a stat" aria-expanded="true" aria-controls="lsl" aria-autocomplete="list" placeholder="Type a stat" autocomplete="off" autocapitalize="off" spellcheck="false"></div><ul id="lsl" role="listbox" aria-label="Stats"></ul></div></div>';
}
function statMark(k){
  var o=[].slice.call(document.querySelectorAll('#lsl [role=option]')),i=$('#lsq');if(!o.length){i.removeAttribute('aria-activedescendant');return;}
  k=(k+o.length)%o.length;o.forEach(function(x,j){x.classList.toggle('at',j===k);});i.setAttribute('aria-activedescendant',o[k].id);
  var l=$('#lsl'),t=o[k].offsetTop,b=t+o[k].offsetHeight;if(t<l.scrollTop+34)l.scrollTop=t-34;else if(b>l.scrollTop+l.clientHeight)l.scrollTop=b-l.clientHeight;
}
function statFill(q){$('#lsl').innerHTML=statRowsFor(q);$('#lsl').scrollTop=0;var o=[].slice.call(document.querySelectorAll('#lsl [role=option]')),k=q?0:o.findIndex(function(x){return x.dataset.lstat===S.lstat;});statMark(Math.max(0,k));if(!q&&o[k])$('#lsl').scrollTop=Math.max(0,o[k].offsetTop-34);}
function statOpen(on,q){
  var p=$('#lsp'),b=$('#lstat');if(!p||p.hidden===!on)return;
  p.hidden=!on;b.setAttribute('aria-expanded',on);if(!on)return;
  $('#lsq').value=q||'';statFill(q||'');
  if(q||!matchMedia('(pointer:coarse)').matches)$('#lsq').focus({preventScroll:true});   // on a phone the list comes first: focus would put the keyboard over it
}
function statTake(k){statOpen(false);$('#lstat').focus({preventScroll:true});if(!k||k===S.lstat)return;S.lstat=k;S.rmore=null;sameStop('leaders/'+k);render();}
document.addEventListener('click',function(e){
  if(e.target.closest('#lstat')){statOpen($('#lsp').hidden);return;}
  var o=e.target.closest('[data-lstat]');if(o){statTake(o.dataset.lstat);return;}
  if(!e.target.closest('.cbx'))statOpen(false);
});
document.addEventListener('input',function(e){if(e.target.id==='lsq')statFill(e.target.value);});
document.addEventListener('focusout',function(e){if(e.target.id==='lsq'&&e.relatedTarget&&!e.relatedTarget.closest('.cbx'))statOpen(false);});
document.addEventListener('keydown',function(e){
  if(e.target.id==='lstat'){
    if(e.key==='ArrowDown'){e.preventDefault();statOpen(true);$('#lsq').focus();}
    else if(e.key.length===1&&/\S/.test(e.key)&&!e.metaKey&&!e.ctrlKey&&!e.altKey){e.preventDefault();statOpen(true,e.key);}
    return;
  }
  if(e.target.id!=='lsq')return;
  var o=[].slice.call(document.querySelectorAll('#lsl [role=option]')),k=o.findIndex(function(x){return x.classList.contains('at');});
  if(e.key==='ArrowDown'||e.key==='ArrowUp'){e.preventDefault();statMark(k+(e.key==='ArrowDown'?1:-1));}
  else if(e.key==='Enter'){e.preventDefault();if(o[k])statTake(o[k].dataset.lstat);}
  else if(e.key==='Escape'){e.preventDefault();statOpen(false);$('#lstat').focus();}
});
