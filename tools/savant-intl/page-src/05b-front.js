
/* ---------- the ball: an original SVG basketball, each panel clipped to a flag ----------
   Eight panels between the classic seams (two side arcs, the cross), each filled with the flag of
   one of the nationalities with the most players in the seasons on file (index.json countries).
   As Adam's reference (Dec 2): the flags read as draped cloth (feTurbulence displacement and lighting, a
   fine weave on top, sphere shading), and the seams are thick cream bands with a stitched line. */
function ballSVG(isos){
  // Four seams, all curved, the way a tilted ball shows them: the two crossing great circles bow (kv, kh)
  // and the two side seams are deep arcs (cx). Each of the eight panels is the overlap of three sides
  // (of the vertical seam, of the horizontal seam, of its side arc), built as nested clips.
  var R=96,E=140,a=+(R*0.70).toFixed(1),cx=-30,kv=-15,kh=20;
  var half={
    L:'M'+(-E)+' '+(-E)+' L0 '+(-E)+' L0 '+(-R)+' Q'+kv+' 0 0 '+R+' L0 '+E+' L'+(-E)+' '+E+' Z',
    R:'M'+E+' '+(-E)+' L0 '+(-E)+' L0 '+(-R)+' Q'+kv+' 0 0 '+R+' L0 '+E+' L'+E+' '+E+' Z',
    T:'M'+(-E)+' '+(-E)+' L'+E+' '+(-E)+' L'+E+' 0 L'+R+' 0 Q0 '+kh+' '+(-R)+' 0 L'+(-E)+' 0 Z',
    B:'M'+(-E)+' '+E+' L'+E+' '+E+' L'+E+' 0 L'+R+' 0 Q0 '+kh+' '+(-R)+' 0 L'+(-E)+' 0 Z',
    // beyond the left arc (outer) and inside it, and the mirror on the right
    LO:'M'+(-a)+' '+(-E)+' L'+(-a)+' '+(-a)+' Q'+cx+' 0 '+(-a)+' '+a+' L'+(-a)+' '+E+' L'+(-E)+' '+E+' L'+(-E)+' '+(-E)+' Z',
    LI:'M'+(-a)+' '+(-E)+' L'+(-a)+' '+(-a)+' Q'+cx+' 0 '+(-a)+' '+a+' L'+(-a)+' '+E+' L'+E+' '+E+' L'+E+' '+(-E)+' Z',
    RO:'M'+a+' '+(-E)+' L'+a+' '+(-a)+' Q'+(-cx)+' 0 '+a+' '+a+' L'+a+' '+E+' L'+E+' '+E+' L'+E+' '+(-E)+' Z',
    RI:'M'+a+' '+(-E)+' L'+a+' '+(-a)+' Q'+(-cx)+' 0 '+a+' '+a+' L'+a+' '+E+' L'+(-E)+' '+E+' L'+(-E)+' '+(-E)+' Z'
  };
  var panels=[['L','T','LO'],['L','T','LI'],['L','B','LO'],['L','B','LI'],['R','T','RO'],['R','T','RI'],['R','B','RO'],['R','B','RI']];
  var boxes=panels.map(function(p){return [p[0]==='L'?-R:0,p[1]==='T'?-R:0,R,R];});
  var defs='<clipPath id="bb"><circle r="'+R+'"/></clipPath>'+Object.keys(half).map(function(k){return '<clipPath id="bh'+k+'"><path d="'+half[k]+'"/></clipPath>';}).join('')+
    // cloth: low-frequency noise displaces the flags into folds and lights them (the reference's draped fabric)
    '<filter id="bcl" x="-8%" y="-8%" width="116%" height="116%" color-interpolation-filters="sRGB">'+
      '<feTurbulence type="fractalNoise" baseFrequency=".021 .034" numOctaves="2" seed="11" result="w"/>'+
      '<feDisplacementMap in="SourceGraphic" in2="w" scale="7" xChannelSelector="R" yChannelSelector="G" result="d"/>'+
      '<feDiffuseLighting in="w" surfaceScale="5" diffuseConstant="1.08" lighting-color="#fff" result="l"><feDistantLight azimuth="235" elevation="48"/></feDiffuseLighting>'+
      '<feComposite in="d" in2="l" operator="arithmetic" k1="1.18" k2="0" k3="0" k4="-.02" result="lit"/>'+
      '<feComposite in="lit" in2="d" operator="in"/></filter>'+
    // weave: a fine fractal noise, the knit of the fabric
    '<filter id="btx" x="0" y="0" width="100%" height="100%"><feTurbulence type="fractalNoise" baseFrequency="2.1 1.3" numOctaves="2" seed="7" result="n"/><feColorMatrix in="n" type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 -1.6 1.1"/></filter>'+
    '<filter id="bsd" x="-10%" y="-10%" width="120%" height="120%"><feGaussianBlur stdDeviation="1.1"/></filter>'+
    '<radialGradient id="bsh" cx="34%" cy="28%" r="80%"><stop offset="0" stop-color="#fff" stop-opacity=".14"/><stop offset=".5" stop-color="#000" stop-opacity="0"/><stop offset=".82" stop-color="#000" stop-opacity=".34"/><stop offset="1" stop-color="#000" stop-opacity=".62"/></radialGradient>';
  var imgs=panels.map(function(d,i){var b=boxes[i],iso=isos[i%Math.max(1,isos.length)];
    // the flag runs past its panel so the folds never pull a gap open at a seam
    var p=panels[i];
    return '<g clip-path="url(#bh'+p[0]+')"><g clip-path="url(#bh'+p[1]+')"><g clip-path="url(#bh'+p[2]+')"><rect x="'+(b[0]-8)+'" y="'+(b[1]-8)+'" width="'+(b[2]+16)+'" height="'+(b[3]+16)+'" fill="#26333F"/>'+(iso?'<image href="'+BASE+'flags/'+esc(iso)+'.svg" x="'+(b[0]-8)+'" y="'+(b[1]-8)+'" width="'+(b[2]+16)+'" height="'+(b[3]+16)+'" preserveAspectRatio="xMidYMid slice"/>':'')+'</g></g></g>';}).join('');
  var seams='M0 '+(-R)+' Q'+kv+' 0 0 '+R+' M'+(-R)+' 0 Q0 '+kh+' '+R+' 0 M'+(-a)+' '+(-a)+' Q'+cx+' 0 '+(-a)+' '+a+' M'+a+' '+(-a)+' Q'+(-cx)+' 0 '+a+' '+a;
  // seams: a soft shadow, a cream band, a lighter top edge and a stitched line down the middle
  return '<svg viewBox="-104 -104 208 208" aria-hidden="true" focusable="false"><defs>'+defs+'</defs>'+
    '<g transform="rotate(-24)"><g clip-path="url(#bb)"><circle r="'+R+'" fill="#1A2530"/><g filter="url(#bcl)">'+imgs+'</g>'+
    '<rect x="-100" y="-100" width="200" height="200" filter="url(#btx)" opacity=".26"/><circle r="'+R+'" fill="url(#bsh)"/>'+
    '<path d="'+seams+'" fill="none" stroke="#000" stroke-opacity=".5" stroke-width="5" stroke-linecap="round" filter="url(#bsd)" transform="translate(.6 .9)"/>'+
    '<path d="'+seams+'" fill="none" stroke="#E9DFCB" stroke-width="2.9" stroke-linecap="round"/>'+
    '<path d="'+seams+'" fill="none" stroke="#FFF9EE" stroke-opacity=".55" stroke-width=".7" stroke-linecap="round" transform="translate(-.45 -.45)"/>'+
    '<path d="'+seams+'" fill="none" stroke="#8F846F" stroke-width=".42" stroke-dasharray="1.05 .8" stroke-linecap="round"/>'+
    '</g></g><circle r="'+R+'" fill="url(#bsh)" opacity=".55"/>'+
    '<circle r="'+(R+.4)+'" fill="none" stroke="#000" stroke-opacity=".45" stroke-width="1.6"/></svg>';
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
  var h='<section class="hero"><div class="wrap"><div class="copy"><h1><span>International</span><span>Savant</span></h1>'+
    '<div class="acts"><a class="btn big" href="'+esc(href({view:'players'}))+'">Explore players <span aria-hidden="true">↗</span></a><a class="btn link" href="'+esc(href({view:'teams'}))+'">Teams <span aria-hidden="true">↗</span></a></div>'+
    '<p class="stamp">Version '+esc(IDX.version)+' · '+esc(nameList)+' · games through '+esc(dshort(IDX.through))+'</p></div>'+
    '<div class="ball" role="img" aria-label="'+esc('A basketball whose panels are the flags of '+isos.map(function(i){return cname(i);}).join(', '))+'">'+ballSVG(isos)+'</div></div></section>';
  // the league picker: every league in index.json, then the one that is not a league
  h+='<nav class="picker" aria-label="Leagues"><div class="wrap">'+leagues.map(function(l){
    var ss=seasonsOf(l.key),flags=(l.top_nat||[]).slice(0,3).map(function(x){return flag(x[1]);}).join('');
    var latest=ss.length?seasonInfo(l.key,ss[0]):null;
    var sub=!latest?'No season on file yet':ss.length>1?ss[ss.length-1]+' to '+ss[0]:ss[0]+' · '+latest.games+' games';
    var inner='<span class="code" aria-hidden="true">'+esc(l.short)+'</span><span><span class="nm">'+esc(l.name)+'</span><span class="sub">'+esc(sub)+'</span>'+(flags?'<span class="flags" aria-hidden="true">'+flags+'</span>':'')+'</span>';
    if(!ss.length)return '<div class="lg soon"><div class="lgb">'+inner+'</div></div>';
    return '<div class="lg"><button type="button" class="lgb" aria-expanded="false" aria-controls="ss-'+esc(l.key)+'">'+inner+'<svg class="chev" viewBox="0 0 16 16" aria-hidden="true"><path d="m3 6 5 5 5-5"/></svg><span class="vh">: seasons</span></button>'+
      '<div class="seasons" id="ss-'+esc(l.key)+'" hidden>'+ss.map(function(s){var si=seasonInfo(l.key,s);return '<a href="'+esc(href({view:'players',league:l.key,season:s,p:null,team:null,country:null}))+'">'+esc(s)+'<small>'+esc(si.games+' games · through '+dmon(si.through))+'</small></a>';}).join('')+'</div></div>';
  }).join('')+'<div class="lg soon"><div class="lgb" aria-disabled="true"><span class="code" aria-hidden="true">+</span><span><span class="nm">More leagues</span><span class="sub">Coming soon</span></span></div></div></div></nav>';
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
  // the latest round's leaders and the top teams, per league with a front.json block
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
        var r=f.round||{},span=f.week?(f.week[0]===f.week[1]?dmon(f.week[0]):dmon(f.week[0])+' to '+dmon(f.week[1])):'';
        return '<section class="sec">'+sh(l.name+': latest round',f.season+(r.round!=null?' · '+(ok(r.round)?'round '+r.round:r.round):'')+(span?' · '+span:''))+'<div class="wk">'+lists+teams+'</div></section>';
      }).join('');
    });
  }).catch(function(e){console.error(e);$('#weeks').innerHTML='<section class="sec">'+errBlock('The latest round\'s leaders could not load.')+'</section>';});
}
