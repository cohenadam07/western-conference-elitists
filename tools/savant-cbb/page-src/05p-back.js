/* ---------- back to where you were ---------- */
/* Adam, Dec 29, 2026: "go back to the page you were just on without having to like redo everything. It's like a back button that is
   dynamic". Every page opened is a stop on a trail: how far down it was, the menus that cut its list, the rows that were open. The pill at
   the top of a page goes to the last stop that was somewhere else, and the browser's own Back and Forward restore a stop the same way.
   The trail lives in this tab, so a reload or a trip to another page of the site does not lose it. */
var TRAIL=[],stop=-1,CUTS=['season','rkey','rpos','rcls','rconf','rrole','lstat','lmin','rmore','tsort','tconf','tmore','mview','mwho','msort','gview','gyear','pkind','bview','wsn','kview','shv','rfresh','rclass','trl'];
try{TRAIL=JSON.parse(sessionStorage.getItem('cbb-trail'))||[];}catch(e){TRAIL=[];}
if('scrollRestoration' in history)history.scrollRestoration='manual';
/* what the page being left looked like */
function leaveStop(){
  var s=TRAIL[stop];if(!s)return;
  s.cut={};CUTS.forEach(function(k){s.cut[k]=S[k];});s.tview=Object.assign({},S.tview);s.kx=KX;s.open=[];
  document.querySelectorAll('#view details').forEach(function(x,i){if(x.open)s.open.push(i);});
}
window.addEventListener('scroll',function(){var s=TRAIL[stop];if(s&&(location.hash||'#home').slice(1)===lastHash)s.y=Math.round(window.scrollY);},{passive:true});
window.addEventListener('pagehide',function(){leaveStop();try{sessionStorage.setItem('cbb-trail',JSON.stringify(TRAIL));}catch(e){}});
/* a page is being opened: a new stop, or one the reader is coming back to, which it returns */
function turnTo(h){
  leaveStop();
  var st=history.state,was=st&&st.stop!=null&&TRAIL[st.stop]&&TRAIL[st.stop].id===st.id?TRAIL[st.stop]:null;
  if(was)stop=st.stop;
  else{
    if(st&&st.stop!=null||stop<0){TRAIL=[];stop=0;}else{stop++;TRAIL.length=stop;}   // a stop this tab has no record of starts a new trail
    TRAIL[stop]={id:Math.random(),y:0};history.replaceState({stop:stop,id:TRAIL[stop].id},'');
  }
  TRAIL[stop].h=h;
  if(was&&was.cut){CUTS.forEach(function(k){S[k]=was.cut[k];});S.tview=Object.assign({},was.tview);}
  else{S.rmore=null;S.tmore=false;}
  return was;
}
/* the address changed without a page being opened (another stat on the same list) */
function sameStop(h){history.replaceState(history.state,'','#'+h);lastHash=h;if(TRAIL[stop])TRAIL[stop].h=h;}
/* rows that were open are open again before the page is put back where it was, with nothing sliding */
function reopen(was){
  var v=$('#view'),all=v.querySelectorAll('details');v.classList.add('still');
  (was.open||[]).forEach(function(i){var x=all[i];if(!x||x.open)return;if(x.dataset.place)fillPlace(x);if(x.dataset.ex)fillEx(x);x.open=true;});
  setTimeout(function(){v.classList.remove('still');},60);
}
/* one place can be many stops: a player's tabs, a table's views */
function placeOf(h){return h==='ratings/why'?h:h.split('/')[0];}
function stopName(h,r){
  if(r.name)return r.name;
  if(h.indexOf('leaders/')===0)return statOf(S.lstat).label+' leaders';
  var n=h==='ratings/why'?'Why the rating matters':h==='home'?'Home':h.split('/')[0]==='compare'?'Compare':'';
  /* the longest address that fits: predictions/march is March odds, not Games */
  var hit='';if(!n)Object.keys(TABS).forEach(function(k){TABS[k].forEach(function(t){if((h===t[0]||h.indexOf(t[0]+'/')===0)&&t[0].length>hit.length){hit=t[0];n=t[1].replace(/<[^>]+>/g,'').replace('&nbsp;',' ');}});});
  return n||'Back';
}
function lastStop(){var here=placeOf(TRAIL[stop]?TRAIL[stop].h:''),k=stop-1;while(k>=0&&TRAIL[k]&&placeOf(TRAIL[k].h)===here)k--;return k>=0&&TRAIL[k]&&TRAIL[k].name?{go:k-stop,h:TRAIL[k].h,name:TRAIL[k].name}:null;}
/* The pill. A page opened from outside has no stop behind it, so it points at the list the page belongs to. */
function backPill(href,name){
  var b=lastStop();
  return b?'<a class="back" href="#'+esc(b.h)+'" data-back="'+b.go+'"><span class="vh">Back to </span>'+esc(b.name)+'</a>':href?'<a class="back" href="'+href+'">'+name+'</a>':'';
}
/* a list has its row of tabs on top, so it needs the pill only after a player, a team or Compare */
function backFromCard(){var b=lastStop();return b&&/^(player-|team-|game|night|compare)/.test(b.h)?backPill():'';}
document.addEventListener('click',function(e){
  var a=e.target.closest('[data-back]');if(!a||e.metaKey||e.ctrlKey||e.shiftKey||e.altKey||e.button)return;
  e.preventDefault();history.go(+a.dataset.back);
});
/* Adam, Dec 30, 2026: "when I click our new back button it puts me on the correct page but zoomed in randomly". An iPhone zooms the page in
   when a box with letters under 16px is tapped, and never zooms back out, so a search left every page after it zoomed. Safari is told the
   page's largest scale is 1: it stops doing that, and still lets the reader pinch. Browsers inside other apps (X, Instagram) could take the
   pinch away at that, so there only the tapped box grows to 16px until it is left. Android doesn't zoom by itself. The same function as the
   whole site's, in public/wce-nav.js; once that one is live here, this copy can go. Running both does no harm. */
function noTapZoom(nav, doc) {
  var ua = nav.userAgent || ''
  var ios = /iPhone|iPad|iPod/.test(ua) || (/Macintosh/.test(ua) && nav.maxTouchPoints > 1) // an iPad says it is a Mac
  if (!ios) return 'none'
  if (/Version\/[\d.]+.* Safari\//.test(ua) && !/Twitter|Instagram|FBA[NV]|LinkedIn|Snapchat|Pinterest|TikTok|musical_ly/.test(ua)) {
    var meta = doc.querySelector('meta[name="viewport"]')
    if (meta && !/maximum-scale/.test(meta.content)) meta.content += ', maximum-scale=1'
    return 'page'
  }
  var BOX = 'input,textarea,select,[contenteditable]'
  var grow = function (e) {
    var t = (e.composedPath ? e.composedPath()[0] : e.target)
    if (!t || !t.closest) return
    var label = t.closest('label')
    var box = t.closest(BOX) || (label && label.control)
    if (!box || box._wceSize !== undefined || !(parseFloat(getComputedStyle(box).fontSize) < 16)) return
    box._wceSize = box.style.fontSize
    box.style.setProperty('font-size', '16px', 'important')
    box.addEventListener('blur', function () { box.style.fontSize = box._wceSize; box._wceSize = undefined }, { once: true })
  }
  doc.addEventListener('mousedown', grow, true) // a tap sends this just before the box is focused; a scroll never does
  doc.addEventListener('focusin', grow, true)
  return 'box'
}
noTapZoom(navigator,document);
