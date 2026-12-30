/* ---------- tap a number, read what it is ---------- */
/* Adam, Dec 29, 2026: "click every stat for it to have a small pop down that explains what the stat is ... not just the why it matters
   icon". A stat row opens under itself; a headline tile opens under its block of tiles. Both read the registry, so a definition is
   written once (pipeline/college/registry). What is open stays open when a switch redraws the page. */
var OPEN={},KX=null;
/* is the number on screen adjusted for opponents? Said in every explainer, because half of college's gaps are schedules */
var ADJD={prtg:1,prtg_o:1,prtg_d:1,value:1};
function adjWord(s){
  if(ADJD[s.key])return 'Opponent adjusted: a good night against a good team counts for more.';
  if(s.key.indexOf('rapm')===0)return 'Accounts for every opponent and teammate on the floor.';
  if((REG.adjusted||[]).indexOf(s.key)>=0)return S.adj?'Opponent adjusted: a good night against a good defense counts for more, and one against a bad defense for less.':'Raw: opponents not adjusted for. Switch to Adjusted to take them out.';
  return s.kind==='context'?'':'Not opponent adjusted.';
}
/* named: say the stat's name first (a tile's line stands apart from the tile) */
function exBody(k,named){
  if(k.indexOf('t:')===0){var t=TC[k.slice(2)],m=TXM[k.slice(2)]||'';return '<p><b>'+esc(TXN[k.slice(2)]||t[1])+'.</b> '+t[4].charAt(0).toUpperCase()+t[4].slice(1)+'.</p>'+(m?'<p class="exm">'+m+'</p>':'');}
  if(k.indexOf('m:')===0)return '<p>'+MADE.filter(function(x){return x[0]===k.slice(2);})[0][2]+'</p>';
  var s=statOf(k);if(!s)return '';
  return '<p>'+(named?'<b>'+esc(s.label)+'.</b> ':'')+esc(s.what)+'</p><p class="exm">'+(adjWord(s)?'<b>'+adjWord(s)+'</b> ':'')+'Formula: '+esc(s.formula)+'. From '+esc(s.start)+', '+esc(s.source)+'.'+(s.k?' Settles around '+n0(Math.round(s.k))+' '+esc(s.sample_unit||'')+'.':'')+(s.note?' '+esc(s.note):'')+'</p>';
}
/* a row that opens. The row itself is the button, so the whole width can be tapped */
function exRow(k,cls,inner){var on=!!OPEN[k];return '<details class="prx" data-ex="'+esc(k)+'"'+(on?' open':'')+'><summary class="'+cls+'">'+inner+'</summary><div class="exb">'+(on?exBody(k):'')+'</div></details>';}
function fillEx(el){var b=el.querySelector('.exb');if(b&&!b.firstChild)b.innerHTML=exBody(el.dataset.ex);}
document.addEventListener('click',function(e){var s=e.target.closest('details[data-ex]>summary');if(s)fillEx(s.parentNode);});
document.addEventListener('toggle',function(e){if(e.target.matches('details[data-ex]')){OPEN[e.target.dataset.ex]=e.target.open;fillEx(e.target);}},true);
/* a headline tile's name, which opens the line under the tiles */
function kpiName(k,label,why){return '<div class="k"><button type="button" class="kb" data-kx="'+esc(k)+'" aria-expanded="'+(KX===k)+'" aria-controls="kx"><span class="xn">'+label+'</span></button>'+(why||'')+'</div>';}
function kpiMore(){return '<div class="kx" id="kx"'+(KX?'':' hidden')+' role="status">'+(KX?exBody(KX,1):'')+'</div>';}
document.addEventListener('click',function(e){
  var b=e.target.closest('[data-kx]');if(!b)return;
  var el=$('#kx');KX=KX===b.dataset.kx?null:b.dataset.kx;
  document.querySelectorAll('[data-kx]').forEach(function(x){x.setAttribute('aria-expanded',x.dataset.kx===KX);});
  el.hidden=!KX;el.innerHTML=KX?exBody(KX,1):'';
});
/* his age, or a rough one with a tiny icon that says how it was guessed (Adam, Dec 30, 2026: "put like a tiny icon that says how we guess
   that in an automated fashion"). A real age has no icon. The words are made from his own record. */
function ageLine(p,sn,rows){
  if(M.ageOf(p,sn)!=null)return M.ageOf(p,sn).toFixed(1);
  var a=M.roughAge(p,sn,rows);if(a==null)return 'Not on file';
  return 'About '+a+'<button type="button" class="agei" aria-expanded="false" aria-controls="agex" aria-label="How we guessed his age"><wce-i>i</wce-i></button><small id="agex" hidden><b class="in1">It’s a guess: 19 as a freshman, and a year older each season after.</b>This looks like his '+ord(a-18)+' year. On players whose birthday we know, it’s within a year 94% of the time.</small>';
}
document.addEventListener('click',function(e){var b=e.target.closest('.agei');if(!b)return;var x=$('#agex');x.hidden=!x.hidden;b.setAttribute('aria-expanded',!x.hidden);});
/* what a team tile adds to the column's own definition (05i-teams.js, TC) */
var TXN={net:'Net rating',adjo:'Offense',adjd:'Defense',bpi:'ESPN’s BPI'};
var TXM={
  net:'Offense less defense. Each game is measured against how good the other team is and where it was played. An average D1 team is 0. Follows T-Rank’s published method.',
  adjo:'Per possession, so a fast team gets no credit for more trips. Ranked so 1st scores the most.',
  adjd:'Per possession, so a slow team gets no credit for fewer trips. Ranked so 1st allows the fewest.',
  tempo:'How fast, not how good.',
  market:'Worked out from the closing point spread of every game with a line, adjusted for who was playing. The places under it say how much higher or lower we rank the team than the market does.',
  bpi:'It is here to check ours against, and so is the NET, the NCAA’s own ranking, which the committee that picks the tournament reads.',
  sos:'One entry per D1 game, on a neutral floor. Non-D1 games are left out.',
  luck:'Wins less the sum of each game’s win chance from the ratings. It barely repeats from one season to the next.'
};
