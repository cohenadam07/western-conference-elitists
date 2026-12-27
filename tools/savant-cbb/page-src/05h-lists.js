
/* ---------- three lists, three questions ---------- */
/* The Player ratings, the Top 20 and the All-Savant Teams each rank players and answer different questions, so each page opens
   with all three side by side (the wording is Adam's pick, Dec 27, 2026). One man's place on each shows it (savant-cbb.js,
   threeLists). What each number is better at telling you is tested in tools/savant-cbb/lists.mjs. */
function astOf(sn){return load('allsavant/'+sn+'.json').catch(function(){return null;});}
function threeWays(cur,d,ast){
  var sn=S.season,over=seasonOver(sn),x=d&&ast?M.threeLists(d,ast):null,p=x&&d.players[x.i];
  var L=[['ratings','Player ratings',over?'Who was the best?':'Who’s the best?','How good he is right now, and our best guess at what’s next.',x&&ord(x.rating)],
    ['top-20','Top 20',over?'Who had the best season?':'Who’s having the best season?','How good he is, times how much he’s played.',x&&ord(x.top)],
    ['all-savant','All-Savant',over?'Who earned it?':'Who’s earned it?','What he’s produced this season, against everyone at his position. No votes, no hype.',x&&'1st team']];
  if(over)L[0][3]='How good he was that season, and our best guess at what came next.',L[1][3]='How good he was, times how much he played.',L[2][3]='What he produced that season, against everyone at his position. No votes, no hype.';
  var h='<section class="ways" aria-label="How the three lists differ">'+(x?'<p class="wayx"><span>One player, three answers</span><a href="#player-'+esc(p[C.id])+'/'+esc(sn)+'">'+photo(p)+'<b>'+esc(p[C.name])+'</b></a></p>':'');
  h+='<nav aria-label="Player lists">'+L.map(function(l){return '<a href="#'+l[0]+'"'+(l[0]===cur?' aria-current="page"':'')+'><span class="wl">'+l[1]+'</span>'+(x?'<span class="wr"><span class="vh">'+esc(p[C.name])+': </span>'+l[4]+'</span>':'')+'<b>'+l[2]+'</b><small>'+l[3]+'</small></a>';}).join('')+'</nav>';
  var floor=sn>='2024-25',R=[['Built from','His box score, adjusted for opponents. Then how strong his team is, his role, recruiting stars and position'+(floor?', and what his lineups did beyond that':'')+'.','His own scoring, passing, rebounding, steals and blocks, adjusted for opponents'+(floor?', and how his team did with him on the floor':'')+'. Recruiting stars and his team’s rating are left out.'],
    ['Measured against','An average D1 player, one scale for every position.','A replacement at his own position.'],
    ['Playing time','Per possession. The Top 20 multiplies it by how much he’s played.','Adds up all season. A game he misses earns nothing.'],
    ['Better at telling you','How good a team will be. Add up its players and it calls next season’s games closer than Savant value does.','What a team loses when he sits. Across more than 6,000 absences of three games or more, it tracked the drop closer than the rating did.']];
  return h+'<details class="posn"><summary>How the two numbers are built, and what each one predicts</summary><table class="wayt"><thead><tr><td></td><th scope="col">Player rating</th><th scope="col">Savant value<small>picks All-Savant</small></th></tr></thead><tbody>'+R.map(function(r){return '<tr><th scope="row">'+r[0]+'</th><td>'+r[1]+'</td><td>'+r[2]+'</td></tr>';}).join('')+'</tbody></table><p>Both are the model’s view. The absences are 2009-10 to 2025-26, and they say something about players as a group: one man’s absence is mostly noise.</p></details></section>';
}
