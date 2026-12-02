
/* ---------- the ball: an original SVG basketball, each panel clipped to a flag ----------
   Eight panels between the classic seams (two side arcs, the cross), each filled with the flag of
   one of the nationalities with the most players in the seasons on file (index.json countries).
   Seams are stitched in cream (dashed); a feTurbulence filter gives a faint pebbled texture. */
function ballSVG(isos){
  var R=96,E=140,a=+(R*Math.SQRT1_2).toFixed(1),cx=-17.3,hx=+((a+(-cx))/2).toFixed(2),hy=+(a/2).toFixed(2),mx=+(0.5*a+0.5*(-cx)).toFixed(2);
  // one quadrant's two panels (outer: beyond the side arc; inner: between the arc and the cross)
  function q(sx,sy){
    var P=function(x,y){return (sx*x).toFixed(1)+' '+(sy*y).toFixed(1);};
    return [
      'M'+P(E,E)+' L'+P(a,a)+' Q'+P(hx,hy)+' '+P(mx,0)+' L'+P(E,0)+' Z',
      'M'+P(0,E)+' L'+P(E,E)+' L'+P(a,a)+' Q'+P(hx,hy)+' '+P(mx,0)+' L0 0 Z'
    ];
  }
  var panels=[].concat(q(-1,-1),q(-1,1),q(1,-1),q(1,1));
  // the bounding box of each panel inside the ball, for the flag image
  var boxes=[[-R,-R,R-mx,R],[-a,-R,a,R],[-R,0,R-mx,R],[-a,0,a,R],[mx,-R,R-mx,R],[0,-R,a,R],[mx,0,R-mx,R],[0,0,a,R]];
  var defs='<clipPath id="bb"><circle r="'+R+'"/></clipPath>'+panels.map(function(d,i){return '<clipPath id="bp'+i+'"><path d="'+d+'"/></clipPath>';}).join('')+
    '<filter id="btx" x="-10%" y="-10%" width="120%" height="120%"><feTurbulence type="fractalNoise" baseFrequency="1.7" numOctaves="2" seed="7" result="n"/><feColorMatrix in="n" type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 -1.4 1.05"/></filter>'+
    '<radialGradient id="bsh" cx="36%" cy="30%" r="78%"><stop offset="0" stop-color="#fff" stop-opacity=".16"/><stop offset=".55" stop-color="#000" stop-opacity="0"/><stop offset="1" stop-color="#000" stop-opacity=".42"/></radialGradient>';
  var imgs=panels.map(function(d,i){var b=boxes[i],iso=isos[i%Math.max(1,isos.length)];
    return '<g clip-path="url(#bp'+i+')"><rect x="'+b[0]+'" y="'+b[1]+'" width="'+b[2]+'" height="'+b[3]+'" fill="#26333F"/>'+(iso?'<image href="'+BASE+'flags/'+esc(iso)+'.svg" x="'+b[0]+'" y="'+b[1]+'" width="'+b[2]+'" height="'+b[3]+'" preserveAspectRatio="none"/>':'')+'</g>';}).join('');
  var seams='M0 '+(-R)+' L0 '+R+' M'+(-R)+' 0 L'+R+' 0 M'+(-a)+' '+(-a)+' Q'+cx+' 0 '+(-a)+' '+a+' M'+a+' '+(-a)+' Q'+(-cx)+' 0 '+a+' '+a;
  return '<svg viewBox="-104 -104 208 208" aria-hidden="true" focusable="false"><defs>'+defs+'</defs>'+
    '<g clip-path="url(#bb)">'+imgs+'<rect x="-100" y="-100" width="200" height="200" fill="#070F17" opacity=".1"/><rect x="-100" y="-100" width="200" height="200" filter="url(#btx)" opacity=".22"/><circle r="'+R+'" fill="url(#bsh)"/></g>'+
    '<path d="'+seams+'" fill="none" stroke="#070F17" stroke-width="4.2" stroke-linecap="round"/>'+
    '<path d="'+seams+'" fill="none" stroke="#F4EEE2" stroke-width="1.3" stroke-dasharray="3.2 2.6" stroke-linecap="round"/>'+
    '<circle r="'+R+'" fill="none" stroke="#070F17" stroke-width="3"/><circle r="'+(R-0.2)+'" fill="none" stroke="#F4EEE2" stroke-opacity=".55" stroke-width=".8"/></svg>';
}

function countryGroups(){
  // countries by ISO (two codes can share a flag, e.g. a federation's old and new code)
  var by={},out=[];
  (IDX.countries||[]).forEach(function(c){var k=c.iso||c.code;if(!by[k]){by[k]={iso:c.iso,codes:[],n:0};out.push(by[k]);}by[k].codes.push(c.code);by[k].n+=c.n;});
  out.sort(function(a,b){return b.n-a.n;});
  return out;
}
function countryChip(c,pressed){return '<a class="chip" href="'+esc(href({country:c.iso||c.codes[0],view:null,p:null,team:null}))+'"'+(pressed?' aria-pressed="true"':'')+'>'+flag(c.iso)+'<span>'+esc(cname(c.iso,c.codes[0]))+'</span><small>'+c.n+'</small></a>';}

function vFront(){
  var leagues=IDX.leagues,live=leagues.filter(function(l){return l.seasons.length;});
  var names=live.map(function(l){return l.name;});
  var nameList=names.length>1?names.slice(0,-1).join(', ')+' and '+names[names.length-1]:names[0]||'';
  var cg=countryGroups();
  var isos=cg.filter(function(c){return c.iso;}).slice(0,8).map(function(c){return c.iso;});
  var h='<section class="hero"><div class="wrap"><div><h1><span>International</span><span>Savant</span></h1>'+
    '<p class="lede">'+esc(nameList)+' players and teams on NBA Savant\'s percentile bars: per 75 possessions, against their own position, adjusted for the schedule they played.</p>'+
    '<div class="acts"><a class="btn" href="'+esc(href({view:'players'}))+'">Explore players <span aria-hidden="true">↗</span></a><a class="btn q" href="'+esc(href({view:'teams'}))+'">Teams <span aria-hidden="true">↗</span></a></div>'+
    '<p class="stamp">Version '+esc(IDX.version)+' · games through '+esc(dshort(IDX.through))+'</p></div>'+
    '<div class="ball" role="img" aria-label="'+esc('A basketball whose panels are the flags of '+isos.map(function(i){return cname(i);}).join(', '))+'">'+ballSVG(isos)+'</div></div></section>';
  // the league picker: every league in index.json, then the one that is not a league
  h+='<nav class="picker" aria-label="Leagues"><div class="wrap">'+leagues.map(function(l){
    var ss=seasonsOf(l.key),flags=(l.top_nat||[]).slice(0,3).map(function(x){return flag(x[1]);}).join('');
    var latest=ss.length?seasonInfo(l.key,ss[0]):null;
    var sub=latest?ss[0]+' · '+latest.games+' games · from '+(ss[ss.length-1]):'No season on file yet';
    var inner='<span class="code" aria-hidden="true">'+esc(l.short)+'</span><span><span class="nm">'+esc(l.name)+'</span><span class="sub">'+esc(sub)+'</span>'+(flags?'<span class="flags" aria-hidden="true">'+flags+'</span>':'')+'</span>';
    if(!ss.length)return '<div class="lg soon"><div class="lgb">'+inner+'</div></div>';
    return '<div class="lg"><button type="button" class="lgb" aria-expanded="false" aria-controls="ss-'+esc(l.key)+'">'+inner+'<svg class="chev" viewBox="0 0 16 16" aria-hidden="true"><path d="m3 6 5 5 5-5"/></svg><span class="vh">: seasons</span></button>'+
      '<div class="seasons" id="ss-'+esc(l.key)+'" hidden>'+ss.map(function(s){var si=seasonInfo(l.key,s);return '<a href="'+esc(href({view:'players',league:l.key,season:s,p:null,team:null,country:null}))+'">'+esc(s)+'<small>'+esc(si.games+' games · through '+dmon(si.through))+'</small></a>';}).join('')+'</div></div>';
  }).join('')+'<div class="lg soon"><div class="lgb" aria-disabled="true"><span class="code" aria-hidden="true">+</span><span><span class="nm">More leagues coming</span><span class="sub">Each one is a registry entry</span></span></div></div></div></nav>';
  // browse by country
  var top=cg.slice(0,14),rest=cg.slice(14);
  h+='<section class="ctry"><div class="wrap">'+sh('Browse by country','Players per nationality, every league on file')+'<div class="chips" id="chips">'+top.map(function(c){return countryChip(c);}).join('')+
    (rest.length?'<button type="button" class="chip" id="allc" aria-expanded="false">All '+cg.length+' countries</button>':'')+'</div></div></section>';
  h+='<div class="wrap"><section class="sec">'+sh('Find a player',PEOPLE.length+' players, '+live.map(function(l){var ss=seasonsOf(l.key);return l.short+' '+(ss.length>1?ss[ss.length-1]+' to '+ss[0]:ss[0]);}).join(' · '))+
    '<div class="sbox" role="search"><svg viewBox="0 0 20 20" aria-hidden="true"><circle cx="8.5" cy="8.5" r="6"/><path d="m13 13 5 5"/></svg><label class="vh" for="fq">Search players</label><input id="fq" type="search" placeholder="Search by name, e.g. a player you saw last night" autocomplete="off"><ul class="sres" id="fres" hidden></ul></div></section><div id="weeks"></div></div>';
  $('#view').innerHTML=h;
  wireSearch($('#fq'),$('#fres'));
  $$('.lg .lgb[aria-controls]').forEach(function(b){b.addEventListener('click',function(){
    var open=b.getAttribute('aria-expanded')==='true';
    $$('.lg .lgb[aria-controls]').forEach(function(o){o.setAttribute('aria-expanded','false');document.getElementById(o.getAttribute('aria-controls')).hidden=true;});
    if(!open){b.setAttribute('aria-expanded','true');var ss=document.getElementById(b.getAttribute('aria-controls'));ss.hidden=false;var f=ss.querySelector('a');if(f)f.focus();}
  });});
  var allc=$('#allc');if(allc)allc.addEventListener('click',function(){allc.insertAdjacentHTML('beforebegin',rest.map(function(c){return countryChip(c);}).join(''));allc.remove();});
  // this week's leaders and the top teams, per league with a front.json block
  return load('front').then(function(fr){
    var ks=leagues.filter(function(l){return fr.leagues&&fr.leagues[l.key];});
    return Promise.all(ks.map(function(l){return teamsMap(l.key,fr.leagues[l.key].season);})).then(function(tms){
      $('#weeks').innerHTML=ks.map(function(l,i){
        var f=fr.leagues[l.key],tm=tms[i].by,L=f.leaders||{};
        var lab={pts:'Points',reb:'Rebounds',ast:'Assists',pir:l.pir_label};
        var lists=Object.keys(L).map(function(k){
          return '<div><h3>'+esc((lab[k]||(BYK[k]&&BYK[k].label)||k)+' per game')+'</h3><ol>'+L[k].map(function(r,j){var pp=PBY[r[0]]||{name:r[0]};
            return '<li><span class="rk">'+(j+1)+'</span><a href="'+esc(href({p:r[0],league:l.key,season:f.season,view:null,team:null,country:null}))+'"><span>'+esc(pp.name)+'</span></a><b>'+fx(r[1],1)+'</b><small>'+r[2]+' g</small></li>';}).join('')+'</ol></div>';}).join('');
        var teams='<div><h3>Top teams, adjusted net per 100</h3><ol>'+(f.top_teams||[]).map(function(t,j){
          return '<li><span class="rk">'+(j+1)+'</span><a href="'+esc(href({team:t[0],league:l.key,season:f.season,view:null,p:null,country:null}))+'"><span>'+esc(teamName(tm,t[0],true))+'</span></a><b>'+sgn(t[1],1)+'</b><small>'+t[2]+'–'+t[3]+'</small></li>';}).join('')+'</ol></div>';
        return '<section class="sec">'+sh(l.name+' this week',f.season+' · games '+dmon(f.week[0])+' to '+dmon(f.week[1]))+'<div class="wk">'+lists+teams+'</div></section>';
      }).join('');
    });
  }).catch(function(e){console.error(e);$('#weeks').innerHTML='<section class="sec">'+errBlock('This week\'s leaders could not load.')+'</section>';});
}
