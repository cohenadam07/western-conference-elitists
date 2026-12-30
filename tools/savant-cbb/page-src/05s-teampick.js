/* ---------- pick a team by typing it ---------- */
/* Adam, Dec 30, 2026, on "Is my lead safe?": "you have to be able to search teams here. You can't just be a drop-down because there's too
   many teams to scroll through." A button that opens a search box over the teams, like the stat menu's (05q-statpick.js), for any page.
   first: what the button says with no team picked, and the list's first row, which clears it. */
var TPK={};   // id -> {list, first, at, go}
function teamPick(id,label,first,list,at,go){
  TPK[id]={list:list,first:first,at:at||'',go:go};
  return '<div class="cbx tpk"><button type="button" class="cbxb" id="'+id+'" data-tpk="'+id+'" aria-haspopup="listbox" aria-expanded="false" aria-controls="'+id+'-p"><span class="vh">'+esc(label)+': </span>'+(at?tinyLogo(at)+esc(tname(at)):esc(first))+'</button><div class="cbxp" id="'+id+'-p" hidden><div class="cbxf"><svg viewBox="0 0 14 14" aria-hidden="true"><circle cx="6" cy="6" r="4.5"/><path d="m9.5 9.5 3.5 3.5"/></svg><input type="text" inputmode="search" enterkeyhint="go" role="combobox" data-tpq="'+id+'" aria-label="Type a team" aria-expanded="true" aria-controls="'+id+'-l" aria-autocomplete="list" placeholder="Type a team" autocomplete="off" autocapitalize="off" spellcheck="false"></div><ul id="'+id+'-l" role="listbox" aria-label="Teams"></ul></div></div>';
}
/* the name itself, then names that start with what was typed, then names with a word that does, then the nickname or conference */
var plain=function(x){return fold(x).replace(/['’.]/g,'').replace(/[-()&]/g,' ').replace(/\bsaint\b/g,'st').replace(/\s+/g,' ').trim();};   // "st johns", "saint john's" and "St. John's" are one school
function findTeams(q,list){
  var w=plain(q);if(!w)return list;
  return list.map(function(t,k){var n=plain(tname(t)),T=TEAMS[t]||{},m=' '+plain([T.nick,T.abbr,T.mascot,T.full].filter(Boolean).join(' ')),r=n===w?0:n.indexOf(w)===0?1:(' '+n).indexOf(' '+w)>=0?2:m.indexOf(' '+w)>=0?3:-1;return r<0?null:{t:t,k:k,r:r};}).filter(Boolean).sort(function(a,b){return a.r-b.r||a.k-b.k;}).map(function(x){return x.t;});
}
function tpFill(id,q){
  var x=TPK[id],L=findTeams(q,x.list),rows=(q?[]:['']).concat(L);
  $('#'+id+'-l').innerHTML=rows.length?rows.map(function(t,n){return '<li role="option" id="'+id+'-o'+n+'" data-tpo="'+esc(t)+'" aria-selected="'+(t===x.at)+'"><span>'+(t?esc(tname(t)):esc(x.first))+'</span></li>';}).join(''):'<li class="cbn" role="presentation">No team by that name.</li>';
  $('#'+id+'-l').scrollTop=0;tpMark(id,0);
}
function tpMark(id,k){
  var l=$('#'+id+'-l'),o=[].slice.call(l.querySelectorAll('[role=option]')),i=document.querySelector('[data-tpq="'+id+'"]');if(!o.length){i.removeAttribute('aria-activedescendant');return;}
  k=(k+o.length)%o.length;o.forEach(function(x,j){x.classList.toggle('at',j===k);});i.setAttribute('aria-activedescendant',o[k].id);
  var t=o[k].offsetTop,b=t+o[k].offsetHeight;if(t<l.scrollTop)l.scrollTop=t;else if(b>l.scrollTop+l.clientHeight)l.scrollTop=b-l.clientHeight;
}
function tpOpen(id,on,q){
  Object.keys(TPK).forEach(function(k){var p=$('#'+k+'-p');if(p&&(k!==id||!on)){p.hidden=true;$('#'+k).setAttribute('aria-expanded',false);}});
  var p=id&&$('#'+id+'-p');if(!on||!p)return;
  p.hidden=false;$('#'+id).setAttribute('aria-expanded',true);var i=document.querySelector('[data-tpq="'+id+'"]');i.value=q||'';tpFill(id,q||'');i.focus({preventScroll:true});   // typing is the point here, on a phone too
}
function tpTake(id,t){tpOpen(id,false);$('#'+id).focus({preventScroll:true});if(t!==TPK[id].at)TPK[id].go(t);}
document.addEventListener('click',function(e){
  var b=e.target.closest('[data-tpk]');if(b){tpOpen(b.dataset.tpk,$('#'+b.dataset.tpk+'-p').hidden);return;}
  var o=e.target.closest('[data-tpo]');if(o){tpTake(o.closest('.cbx').querySelector('[data-tpk]').dataset.tpk,o.dataset.tpo);return;}
  if(!e.target.closest('.tpk'))tpOpen(null,false);
});
document.addEventListener('input',function(e){var k=e.target.dataset&&e.target.dataset.tpq;if(k)tpFill(k,e.target.value);});
document.addEventListener('focusout',function(e){if(e.target.dataset&&e.target.dataset.tpq&&e.relatedTarget&&!e.relatedTarget.closest('.tpk'))tpOpen(null,false);});
document.addEventListener('keydown',function(e){
  var b=e.target.dataset&&e.target.dataset.tpk,id=e.target.dataset&&e.target.dataset.tpq;
  if(b){if(e.key==='ArrowDown'){e.preventDefault();tpOpen(b,true);}else if(e.key.length===1&&/\S/.test(e.key)&&!e.metaKey&&!e.ctrlKey&&!e.altKey){e.preventDefault();tpOpen(b,true,e.key);}return;}
  if(!id)return;
  var o=[].slice.call($('#'+id+'-l').querySelectorAll('[role=option]')),k=o.findIndex(function(x){return x.classList.contains('at');});
  if(e.key==='ArrowDown'||e.key==='ArrowUp'){e.preventDefault();tpMark(id,k+(e.key==='ArrowDown'?1:-1));}
  else if(e.key==='Enter'){e.preventDefault();if(o[k])tpTake(id,o[k].dataset.tpo);}
  else if(e.key==='Escape'){e.preventDefault();tpOpen(id,false);$('#'+id).focus();}
});
