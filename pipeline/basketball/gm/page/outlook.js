// ---------------------------------------------------------------- how draft classes have played, and what is known of the next (class_outlook.py has the numbers)
const longDay = (d) => new Date(`${d}T12:00:00`).toLocaleDateString('en-US', { month: 'long', day: 'numeric' });
function classOutlook() {
  const box = $('classOut');
  if (box.dataset.on || $('picksPanel').hidden) return;
  box.dataset.on = 1;
  load('class-outlook.json').then((D) => {
    const top = Math.max(...D.classes.map((c) => Math.abs(c.play)), 1), names = (a) => (a.length > 1 ? `${a.slice(0, -1).join(', ')} and ${a[a.length - 1]}` : a[0]);
    const say = (v) => (v ? `${v > 0 ? '+' : '−'}${Math.abs(v)}%` : 'average');
    const early = (c) => { const b = c.before; return [b && b.rank ? `Before the draft: ${ord(b.rank)} of ${b.of}` : b ? `Before the draft: not ranked, ${b.rated} of the top 10 played college ball` : '', c.wce ? `WCE board: ${c.wce.map(([g, n]) => `${n.map(esc).join(', ')} ${g.replace('-', '−')}`).join('; ')}` : ''].filter(Boolean).map((t) => `<span class="ts">${t}</span>`).join(''); };
    const row = (c) => `<div class="cy"><b class="sy">${c.year}</b><div class="pw">${esc(c.best.join(', '))}${early(c)}</div><b class="rv">${say(c.play)}</b><div class="cz"><i class="${c.play < 0 ? 'dn' : 'up'}${c.final ? '' : ' sofar'}" style="width:${Math.abs(c.play) / top * 50}%"></i></div></div>`;
    const [a, b] = D.classes, N = D.next, so = (c) => (c.final ? '' : ' so far');
    const past = `<details class="fold"><summary>How past classes have played</summary><p class="sub">What each class gave in its first five seasons, against the average class since ${D.first}. Striped bars are classes still inside those five seasons. Before the draft: its top 10 picks’ college play, adjusted for age.</p>${D.classes.map(row).join('')}${D.waiting.map((c) => `<div class="cy"><b class="sy">${c.year}</b><div class="pw">Rated on play once its rookie season is over${early(c)}</div></div>`).join('')}</details>`;
    const man = (p) => `<div class="cm"><div class="pw"><b>${esc(p.name)}</b> <span class="ts">${esc(p.where)}</span><span class="ts">Boards ${ord(p.board)} · Our numbers ${p.ours || 'not enough to go on'}</span></div><div class="track"><div class="fill" style="width:${p.lottery}%;background:var(--navy)"></div></div><b class="rv">${p.lottery >= 90 ? '90%+' : `${p.lottery}%`}</b></div>`;
    const diff = (t, x, w) => `<p><b>${t}</b> ${esc(names(x.names))}. Players like this ${w} ${x.went} times in ${x.of}.</p>`;
    const men = !N || !N.players ? '' : `<details class="fold"><summary>${N.year}: who could go in the lottery</summary><p class="sub">Chance of a top-14 pick. Boards is the place on ${N.boards.length} public big boards, averaged. Our numbers is what CBB Savant says of their play through ${longDay(N.through)}.</p>${N.players.map(man).join('')}<div class="cd">${diff('We are higher on', N.higher, 'went in the lottery')}${diff('We are lower on', N.lower, 'still went')}</div><p class="cap">Boards: ${N.boards.map(esc).join(', ')}.</p></details>`;
    box.innerHTML = `<h3 class="sh">${N ? `The ${N.year} class: too early to call` : 'How draft classes have played'}</h3> ${info('classes')}<p class="cl">${N ? `${esc(N.line)} ` : ''}Since ${D.first} the ${a.year} class has given the most${so(a)}, then ${b.year}${so(b)}.</p>${men}${past}`;
    box.hidden = false;
  }).catch(() => { delete box.dataset.on; });                // the picks stand without it
}
