import { useEffect, useState } from 'react'
import { PROMPTS } from '../data/connector.js'
import { ARTICLES } from '../data/content.js'
import TILE from 'virtual:tile-data'

// The homepage landing gateway: one card per destination, each rendered in that
// page's own visual identity. Styles live in index.css under the `.gw` scope;
// keyframes are `gw-` prefixed. A skeleton shows on mount and reveals once fonts
// are ready, so the section opens clean with no font-swap flash or layout jump.
function Skeleton() {
  return (
    <div className="sk" aria-hidden="true">
      <span className="sk-v" />
      <span className="sk-b sk-b1" />
      <span className="sk-b sk-b2" />
    </div>
  )
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
// "2026-11-23" reads "Nov 23". A plain date is a day, not an instant, so it is read as written
// and no time zone can move it.
function shortDay(iso) {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso || '')
  return m ? `${MONTHS[+m[2] - 1]} ${+m[3]}` : null
}

// What is true today on a tile: a real, current fact from the tool the tile opens, gathered at
// build time by scripts/lib/tile-data.mjs from the files the tool itself reads. A fact that
// could not be read is simply absent, and the tile shows its drawing alone.
function Live({ k }) {
  const latest = ARTICLES[0]
  const f = k === 'analysis' ? latest && { label: 'Latest', text: latest.title, sub: latest.date } : TILE.tiles[k]
  if (!f) return null
  const label = String(f.label)
  const bits = [
    f.season && !label.includes(String(f.season)) ? String(f.season) : null,
    f.through ? `through ${shortDay(f.through)}` : null,
    f.rows && f.sub ? f.sub : null,
  ].filter(Boolean)
  // bars only where every row has a positive number to compare
  const top = f.rows && f.rows.every((r) => r.value > 0) ? Math.max(...f.rows.map((r) => r.value)) : 0
  const under = [f.sub, f.date && k !== 'analysis' ? shortDay(f.date) : null].filter(Boolean).join(' · ')
  return (
    <div className="fact" title={f.pool || undefined}>
      <div className="f-h">
        <i className="f-dot" aria-hidden="true" />
        <span>{[label, ...bits].join(' · ')}</span>
      </div>
      {f.rows ? (
        <ol>
          {f.rows.map((r, i) => (
            <li key={r.name}>
              <span className="f-rk">{i + 1}</span>
              <span className="f-nm">{r.name}{r.note && r.note !== r.show ? <em>{r.note}</em> : null}</span>
              {top ? <span className="f-bar"><i style={{ width: `${Math.max(6, Math.round((100 * r.value) / top))}%` }} /></span> : null}
              <b>{r.show}</b>
            </li>
          ))}
        </ol>
      ) : (
        <>
          <div className="f-t">{f.text}</div>
          {under ? <div className="f-s">{under}</div> : null}
        </>
      )}
    </div>
  )
}

export default function Gateway() {
  const [booting, setBooting] = useState(true)

  useEffect(() => {
    let done = false
    const reveal = () => {
      if (done) return
      done = true
      setBooting(false)
    }
    if (typeof document !== 'undefined' && document.fonts && document.fonts.ready) {
      document.fonts.ready.then(() => setTimeout(reveal, 260))
    } else {
      setTimeout(reveal, 260)
    }
    const safety = setTimeout(reveal, 1600) // never stay on the skeleton
    return () => clearTimeout(safety)
  }, [])

  return (
    <section className="border-b border-line">
      <div className="mx-auto max-w-7xl px-6 py-12 lg:px-10 lg:py-16">
        <div className={`gw${booting ? ' booting' : ''}`}>
          <header className="hero">
            <div className="hero-main">
              <div className="hero-top">
                <span className="badge">WCE</span>
                <span className="hero-eyebrow">
                  Western Conference Elitists<span className="sep"> · </span><span className="lg">NBA · NFL · UFC</span>
                </span>
              </div>
              <h1 className="hero-title">
                Watch the film.<br />
                <em>Trust the model.</em>
              </h1>
              <p className="hero-tag">
                Analysis, scouting, and the tools behind them — built for people who actually watch the
                games. Pick your entry point.
              </p>
            </div>

            {/* The newest thing on the site, said once at the top: the AI connector. It takes
                you down to the section that explains it (AiConnector.jsx). The questions
                rolling through the box are ones it answers. */}
            <a className="hero-new" href="#ai">
              <span className="hn-top"><span className="hn-badge">New</span> The AI connector</span>
              <span className="hn-title">Ask Claude about any player.</span>
              <span className="hn-prompt" aria-hidden="true">
                <span className="hn-roll">
                  {[...PROMPTS, PROMPTS[0]].map((q, i) => <span key={i}>{q}</span>)}
                </span>
                <span className="hn-send">↑</span>
              </span>
              <span className="hn-foot">It looks the answer up here. <b>How to add it ↓</b></span>
            </a>

          </header>

          <div className="grid">
            {/* ── NBA ── */}
            <h2 className="gh g-nba"><span>NBA</span><i aria-hidden="true" /></h2>
            {/* NBA Savant */}
            <a className="card c-savant span2" href="/nba-savant">
              <Skeleton />
              <div className="viz">
                <div className="bars">
                  <div className="bar"><i /></div>
                  <div className="bar"><i /></div>
                  <div className="bar"><i /></div>
                  <div className="bar"><i /></div>
                </div>
              </div>
              <div className="meta">
                <span className="ck">Tool · Analytics</span>
                <h3>NBA Savant</h3>
                <p>Every player, every season back to 1979-80 — percentile sliders, shot charts, and comps.</p>
                <Live k="nba" />
                <span className="go">Open ↗</span>
              </div>
            </a>

            {/* NBA Coaching Savant — the Rotation Map is the thing worth showing on the card */}
            <a className="card c-coach c-nbac span2" href="/nba-coaching-savant">
              <Skeleton />
              <div className="viz">
                <svg className="board" viewBox="0 0 600 150" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
                  <rect width="600" height="150" fill="#22395A" />
                  {[0, 1, 2, 3, 4, 5].map((row) => (
                    <g key={row}>
                      {Array.from({ length: 48 }, (_, m) => {
                        const q = Math.floor(m / 12), inQ = m % 12
                        const on = row < 2 ? (inQ < 7 || (q % 2 === 1 && inQ > 4)) : row < 4 ? (inQ >= 5 || (q === 3 && inQ > 8)) : (q % 2 === 0 ? inQ >= 7 : inQ < 4)
                        const a = on ? 0.9 : 0.12 + 0.08 * ((m * 7 + row * 3) % 5)
                        return <rect key={m} x={24 + m * 11.5} y={14 + row * 21} width="10.5" height="19" fill="#C2A263" opacity={a} />
                      })}
                    </g>
                  ))}
                  {[1, 2, 3].map((q) => <line key={q} x1={24 + q * 12 * 11.5} y1="10" x2={24 + q * 12 * 11.5} y2="142" stroke="rgba(255,255,255,.35)" />)}
                  <rect x="24" y="14" width={7 * 11.5} height="19" fill="none" stroke="#fff" strokeWidth="1.5" />
                  <rect x={24 + 17 * 11.5} y="35" width={7 * 11.5} height="19" fill="none" stroke="#fff" strokeWidth="1.5" />
                </svg>
              </div>
              <div className="meta">
                <span className="ck">Tool · NBA coaching</span>
                <h3>NBA Coaching Savant</h3>
                <p>Every NBA head coach: when each player plays and how often the coach goes off-script, lineups judged from their parts, timeouts that stop runs, and wins against two expectations.</p>
                <Live k="nbac" />
                <span className="go">Open ↗</span>
              </div>
            </a>

            {/* NBA GM Savant — the portfolio chart its card opens with: one front office's value season by season,
                its biggest moves marked, on the page's own cream, navy and gold */}
            <a className="card c-coach c-gm span4 wide" href="/nba-gm-savant">
              <Skeleton />
              <div className="viz">
                <svg className="board" viewBox="0 0 600 150" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
                  <rect width="600" height="150" fill="#ECEBE8" />
                  {[40, 72, 104].map((y) => <line key={y} x1="30" x2="570" y1={y} y2={y} stroke="#E1E0DC" />)}
                  <path className="area" d="M30,112 L80,106 L130,110 L180,96 L230,99 L280,82 L330,86 L380,64 L430,70 L480,48 L530,52 L570,34 L570,132 L30,132 Z" />
                  <path className="port" d="M30,112 L80,106 L130,110 L180,96 L230,99 L280,82 L330,86 L380,64 L430,70 L480,48 L530,52 L570,34" />
                  {[[180, 96], [380, 64], [480, 48]].map(([x, y], i) => <circle key={i} className={`mv m${i}`} cx={x} cy={y} r="5.5" />)}
                  <line className="rule" x1="30" x2="570" y1="132" y2="132" />
                </svg>
              </div>
              <div className="meta">
                <span className="ck">Tool · NBA front offices</span>
                <h3>NBA GM Savant</h3>
                <p>Every NBA front office since 1979-80, judged like a fund manager: what each GM's teams produced, what he left and inherited, expected titles added, and every move graded at the time and as it turned out.</p>
                <Live k="gm" />
                <span className="go">Open ↗</span>
              </div>
            </a>

            {/* NBA Draft Savant */}
            <a className="card c-draft span2" href="/nba-draft-savant">
              <Skeleton />
              <div className="viz">
                <div className="rows">
                  <div className="drow"><span className="pb">1</span><span className="nm" /></div>
                  <div className="drow"><span className="pb">2</span><span className="nm" /></div>
                  <div className="drow"><span className="pb">3</span><span className="nm" /></div>
                </div>
              </div>
              <div className="meta">
                <span className="ck">Tool · Draft</span>
                <h3>NBA Draft Savant</h3>
                <p>Prospect models and the full board, every class back to 2010.</p>
                <Live k="draft" />
                <span className="go">Open ↗</span>
              </div>
            </a>

            {/* Big Board */}
            <a className="card c-board span2" href="/rankings">
              <Skeleton />
              <div className="viz">
                <div className="wall" />
                <div className="plates">
                  <div className="plate"><span className="pk">1</span><span className="nm"><i style={{width:'62%'}} /><i className="s" style={{width:'34%'}} /></span><span className="tm" style={{background:'#c2a263'}} /></div>
                  <div className="plate"><span className="pk">2</span><span className="nm"><i style={{width:'54%'}} /><i className="s" style={{width:'40%'}} /></span><span className="tm" style={{background:'#22395a'}} /></div>
                  <div className="plate"><span className="pk">3</span><span className="nm"><i style={{width:'70%'}} /><i className="s" style={{width:'28%'}} /></span><span className="tm" style={{background:'#bc3a2c'}} /></div>
                  <div className="plate slide"><span className="pk">4</span><span className="nm"><i style={{width:'48%'}} /><i className="s" style={{width:'36%'}} /></span><span className="tm" style={{background:'#1c4e86'}} /></div>
                </div>
              </div>
              <div className="meta">
                <span className="ck">Rankings</span>
                <h3>Big Board</h3>
                <p>Every draft prospect ranked and tiered. A personal board, not a consensus mock.</p>
                <span className="go">View ↗</span>
              </div>
            </a>

            {/* Dynasty Exchange — the only live, crowd-driven thing here, so it leads */}
            <a className="card c-dyn span4" href="/dynasty">
              <Skeleton />
              <div className="viz">
                <div className="grid-bg" />
                <svg viewBox="0 0 640 150" preserveAspectRatio="none" aria-hidden="true">
                  <defs>
                    <linearGradient id="gwDynFill" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0" stopColor="#16c784" stopOpacity="0.16" />
                      <stop offset="1" stopColor="#16c784" stopOpacity="0" />
                    </linearGradient>
                  </defs>
                  <path className="dfill" d="M0 118 L80 104 L160 112 L240 76 L320 88 L400 52 L480 62 L560 30 L640 38 L640 150 L0 150 Z" />
                  <g className="candles">
                    <g className="c u"><line x1="40" y1="96" x2="40" y2="126" /><rect x="34" y="104" width="12" height="16" /></g>
                    <g className="c d"><line x1="80" y1="98" x2="80" y2="122" /><rect x="74" y="102" width="12" height="14" /></g>
                    <g className="c u"><line x1="120" y1="88" x2="120" y2="118" /><rect x="114" y="94" width="12" height="18" /></g>
                    <g className="c u"><line x1="160" y1="74" x2="160" y2="104" /><rect x="154" y="80" width="12" height="20" /></g>
                    <g className="c d"><line x1="200" y1="76" x2="200" y2="100" /><rect x="194" y="80" width="12" height="12" /></g>
                    <g className="c u"><line x1="240" y1="58" x2="240" y2="92" /><rect x="234" y="64" width="12" height="22" /></g>
                    <g className="c u"><line x1="280" y1="50" x2="280" y2="76" /><rect x="274" y="56" width="12" height="14" /></g>
                    <g className="c d"><line x1="320" y1="52" x2="320" y2="84" /><rect x="314" y="58" width="12" height="20" /></g>
                    <g className="c u"><line x1="360" y1="44" x2="360" y2="78" /><rect x="354" y="50" width="12" height="20" /></g>
                    <g className="c d"><line x1="400" y1="46" x2="400" y2="70" /><rect x="394" y="50" width="12" height="12" /></g>
                    <g className="c u"><line x1="440" y1="30" x2="440" y2="66" /><rect x="434" y="36" width="12" height="24" /></g>
                    <g className="c u"><line x1="480" y1="22" x2="480" y2="50" /><rect x="474" y="28" width="12" height="16" /></g>
                    <g className="c d"><line x1="520" y1="26" x2="520" y2="58" /><rect x="514" y="32" width="12" height="18" /></g>
                    <g className="c u"><line x1="560" y1="14" x2="560" y2="46" /><rect x="554" y="20" width="12" height="20" /></g>
                    <g className="c u"><line x1="600" y1="8" x2="600" y2="34" /><rect x="594" y="12" width="12" height="16" /></g>
                  </g>
                  <circle className="dtip" cx="600" cy="12" r="4" />
                </svg>
                <div className="dtape">
                  <span>VWEMB <b>1850</b></span>
                  <span className="u">DBANE <b>1407</b> ▲</span>
                  <span className="d">SBARN <b>1716</b> ▼</span>
                  <span className="u">WKESS <b>1362</b> ▲</span>
                </div>
              </div>
              <div className="meta">
                <span className="ck">Live · Crowd-priced</span>
                <h3>Dynasty Exchange</h3>
                <p>A dynasty board priced by the people who argue about it. Rank four players and move the market — or paste your roster and see what it is worth.</p>
                <span className="go">Enter ↗</span>
              </div>
            </a>
            {/* International Savant — the first league in its registry; a flag-panelled ball, original, no logos */}
            <a className="card c-coach c-intl span4 wide" href="/international-savant">
              <Skeleton />
              <div className="viz">
                <svg className="board" viewBox="0 0 600 150" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
                  <rect width="600" height="150" fill="#070F17" />
                  {[[96, '#E0533F'], [81, '#B86B5E'], [52, '#6B7079'], [33, '#4F6E98'], [88, '#D2604C']].map(([p, c], i) => (
                    <g key={i}>
                      <rect x="40" y={17 + i * 25} width="520" height="17" fill="rgba(245,243,238,.12)" />
                      <rect x="40" y={17 + i * 25} width={5.2 * p} height="17" fill={c} />
                    </g>
                  ))}
                </svg>
              </div>
              <div className="meta">
                <span className="ck">Tool · International basketball</span>
                <h3>International Savant</h3>
                <p>EuroLeague, EuroCup, Adriatic (ABA) League and Next Gen players on percentile bars: adjusted for schedule, ranked at their position, with RAPM, shot zones, lineups and team ratings, back to 2000-01. More leagues to come.</p>
                <Live k="intl" />
                <span className="go">Open ↗</span>
              </div>
            </a>
            {/* ── NFL ── */}
            <h2 className="gh g-nfl"><span>NFL</span><i aria-hidden="true" /></h2>

            {/* NFL Savant — the NFL sibling of the tool above. Its own palette on
                purpose: this card is the one place on a paper-white site that shows the
                film-room ground the tool actually lives on. */}
            <a className="card c-fball span2" href="/nfl-savant">
              <Skeleton />
              <div className="viz">
                <svg className="field" viewBox="0 0 600 150" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
                  <defs>
                    <pattern id="gwMow" width="100" height="150" patternUnits="userSpaceOnUse">
                      <rect width="50" height="150" fill="rgba(255,255,255,0.035)" />
                    </pattern>
                  </defs>
                  <rect width="600" height="150" fill="url(#gwMow)" />
                  <g className="yard">
                    <path d="M25 0V150M75 0V150M125 0V150M175 0V150M225 0V150M275 0V150M325 0V150M375 0V150M425 0V150M475 0V150M525 0V150M575 0V150" />
                    <path className="hash" d="M25 46h8M75 46h8M125 46h8M175 46h8M225 46h8M275 46h8M325 46h8M375 46h8M425 46h8M475 46h8M525 46h8M575 46h8M25 104h8M75 104h8M125 104h8M175 104h8M225 104h8M275 104h8M325 104h8M375 104h8M425 104h8M475 104h8M525 104h8M575 104h8" />
                  </g>
                  <g className="nums">
                    <text x="100" y="140">1 0</text><text x="200" y="140">3 0</text><text x="300" y="140" className="fifty">5 0</text><text x="400" y="140">3 0</text><text x="500" y="140">1 0</text>
                  </g>
                  <g className="lattice">
                    <rect x="300" y="14" width="88" height="28" /><rect x="390" y="14" width="88" height="28" /><rect x="480" y="14" width="88" height="28" />
                    <rect x="300" y="44" width="88" height="28" /><rect x="390" y="44" width="88" height="28" className="lit" /><rect x="480" y="44" width="88" height="28" />
                    <rect x="300" y="74" width="88" height="28" className="warm" /><rect x="390" y="74" width="88" height="28" /><rect x="480" y="74" width="88" height="28" />
                    <rect x="300" y="104" width="88" height="28" /><rect x="390" y="104" width="88" height="28" /><rect x="480" y="104" width="88" height="28" className="cool" />
                  </g>
                  <path className="throw" d="M60 122 Q240 6 434 58" />
                  <circle className="ball" cx="434" cy="58" r="3.4" />
                </svg>
              </div>
              <div className="meta">
                <span className="ck">Tool · Analytics</span>
                <h3>NFL Savant</h3>
                <p>Every NFL player back to 1999, ranked against the men who play his position — with throw maps, run-gap maps and comps.</p>
                <Live k="nfl" />
                <span className="go">Open ↗</span>
              </div>
            </a>

            {/* NFL Coaching Savant — the tree is the thing worth showing on the card */}
            <a className="card c-coach c-nflc span2" href="/nfl-coaching-savant">
              <Skeleton />
              <div className="viz">
                <svg className="board" viewBox="0 0 600 150" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
                  <defs>
                    <pattern id="gwGridW" width="20" height="20" patternUnits="userSpaceOnUse">
                      <path d="M20 0H0V20" fill="none" stroke="rgba(14,42,23,0.07)" strokeWidth="1" />
                    </pattern>
                    <marker id="gwArrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
                      <path d="M0 0L10 5L0 10z" fill="#1D6B3A" />
                    </marker>
                  </defs>
                  <rect width="600" height="150" fill="url(#gwGridW)" />
                  <line className="los" x1="0" y1="92" x2="600" y2="92" />
                  <g className="os">
                    <circle cx="120" cy="108" r="7" /><circle cx="144" cy="108" r="7" /><circle cx="168" cy="108" r="7" /><circle cx="192" cy="108" r="7" /><circle cx="216" cy="108" r="7" />
                    <circle cx="168" cy="132" r="7" className="qb" /><circle cx="264" cy="108" r="7" /><circle cx="54" cy="108" r="7" />
                  </g>
                  <g className="xs">
                    <path d="M112 68l12 12M124 68l-12 12M136 68l12 12M148 68l-12 12M160 68l12 12M172 68l-12 12M184 68l12 12M196 68l-12 12M254 62l12 12M266 62l-12 12M60 54l12 12M72 54l-12 12M158 26l12 12M170 26l-12 12M222 34l12 12M234 34l-12 12" />
                  </g>
                  <path className="route r1" d="M264 100 V58 Q264 40 282 36 L350 14" markerEnd="url(#gwArrow)" />
                  <path className="route r2" d="M54 100 V76 L90 26" markerEnd="url(#gwArrow)" />
                  <path className="route r3" d="M168 124 Q154 124 150 114" />
                  <g className="tree">
                    <rect x="440" y="70" width="60" height="14" rx="2" className="root" />
                    <path className="branch" d="M500 77h12v-30h12M512 77h12M512 77v30h12" />
                    <rect x="524" y="40" width="50" height="13" rx="2" className="leaf a" />
                    <rect x="524" y="70" width="50" height="13" rx="2" className="leaf b" />
                    <rect x="524" y="100" width="50" height="13" rx="2" className="leaf c" />
                  </g>
                </svg>
              </div>
              <div className="meta">
                <span className="ck">Tool · Coaching</span>
                <h3>NFL Coaching Savant</h3>
                <p>Every head coach since 1999 — records, playoff history, what they called, and a coaching tree drawn back to Paul Brown.</p>
                <Live k="nflc" />
                <span className="go">Open ↗</span>
              </div>
            </a>
            {/* ── College ── */}
            <h2 className="gh g-college"><span>College</span><i aria-hidden="true" /></h2>

            {/* CBB Savant — the percentile bar is the thing worth showing on the card */}
            <a className="card c-coach c-cbb span2" href="/cbb-savant">
              <Skeleton />
              <div className="viz">
                <svg className="board" viewBox="0 0 600 150" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
                  <rect width="600" height="150" fill="#22395A" />
                  {[[92, '#BC3A2C'], [74, '#C4806F'], [51, '#C2C0B6'], [28, '#6F8BAB'], [83, '#BF5D4D']].map(([p, c], i) => (
                    <g key={i}>
                      <rect x="40" y={17 + i * 25} width="520" height="17" rx="4" fill="rgba(255,255,255,.14)" />
                      <rect x="40" y={17 + i * 25} width={5.2 * p} height="17" rx="4" fill={c} />
                    </g>
                  ))}
                </svg>
              </div>
              <div className="meta">
                <span className="ck">Tool · College basketball</span>
                <h3>CBB Savant</h3>
                <p>Every men's Division I player on percentile bars: adjusted for opponents, ranked at their position, with RAPM, shot zones, lineups and team ratings, refreshed after every night of games.</p>
                <Live k="cbb" />
                <span className="go">Open ↗</span>
              </div>
            </a>

            {/* CBB Coaching Savant — half of a tournament region, one coach's run to the Final Four in gold */}
            <a className="card c-coach c-cbbc span2" href="/cbb-coaching-savant">
              <Skeleton />
              <div className="viz">
                <svg className="board" viewBox="0 0 600 150" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
                  <rect width="600" height="150" fill="#22395A" />
                  {(() => {
                    // the top half of a region: eight seeds, 15 apart; rounds join at these x; the region's other half
                    // comes in at y 140; the 5 seed (slot 4) runs to the Final Four. Kept inside x 65-530 so a phone's
                    // crop of the tile (preserveAspectRatio slice) still shows all of it.
                    const seeds = [1, 16, 8, 9, 5, 12, 4, 13], y = (i) => 14 + i * 15, X = [92, 182, 268, 352, 430, 492]
                    const mid = (r, k) => (r === 0 ? y(k) : (mid(r - 1, 2 * k) + mid(r - 1, 2 * k + 1)) / 2)
                    const mute = { stroke: '#6F8BAB', strokeWidth: 2, opacity: 0.55, fill: 'none' }
                    const lines = []
                    for (let r = 0; r < 4; r++) {
                      const n = 8 >> r
                      for (let k = 0; k < n; k++) {
                        const yy = mid(r, k)
                        lines.push(<line key={`h${r}${k}`} x1={X[r]} y1={yy} x2={X[r + 1]} y2={yy} {...mute} />)
                        if (k % 2 === 0 && n > 1) lines.push(<line key={`v${r}${k}`} x1={X[r + 1]} y1={yy} x2={X[r + 1]} y2={mid(r, k + 1)} {...mute} />)
                      }
                    }
                    const ee = (mid(3, 0) + 140) / 2
                    const run = [[X[0], y(4)], [X[1], y(4)], [X[1], mid(1, 2)], [X[2], mid(1, 2)], [X[2], mid(2, 1)], [X[3], mid(2, 1)], [X[3], mid(3, 0)], [X[4], mid(3, 0)], [X[4], ee], [X[5], ee]]
                    return (
                      <g>
                        {lines}
                        <line x1={X[3]} y1="140" x2={X[4]} y2="140" {...mute} />
                        <line x1={X[4]} y1={ee} x2={X[4]} y2="140" {...mute} />
                        {seeds.map((sd, i) => <text key={sd} x={X[0] - 9} y={y(i) + 4.5} textAnchor="end" fontSize="12.5" fontWeight="600" fill={i === 4 ? '#C2A263' : '#8FA4BE'} style={{ fontVariantNumeric: 'tabular-nums' }}>{sd}</text>)}
                        <polyline points={run.map((q) => q.join(',')).join(' ')} fill="none" stroke="#C2A263" strokeWidth="3.5" strokeLinejoin="round" strokeLinecap="round" />
                        <rect x={X[5]} y={ee - 11} width="34" height="22" rx="4" fill="#C2A263" />
                        <text x={X[5] + 17} y={ee + 4.5} textAnchor="middle" fontSize="12.5" fontWeight="700" fill="#22395A">F4</text>
                      </g>
                    )
                  })()}
                </svg>
              </div>
              <div className="meta">
                <span className="ck">Tool · College coaching</span>
                <h3>CBB Coaching Savant</h3>
                <p>Every men's D1 head coach: wins against the roster he was given, whether players get better under him, how he builds through the portal, the Rotation Map, March against the seed, and who won without money.</p>
                <Live k="cbbc" />
                <span className="go">Open ↗</span>
              </div>
            </a>

            {/* CFB Savant — the sticker look: a navy field, a white card with a hard shadow, three bars */}
            <a className="card c-coach c-cfb span4 wide" href="/cfb-savant">
              <Skeleton />
              <div className="viz">
                <svg className="board" viewBox="0 0 600 150" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
                  <rect width="600" height="150" fill="#0B1730" />
                  <rect x="58" y="22" width="490" height="112" fill="#030914" />
                  <g transform="rotate(-1.2 300 75)">
                    <rect x="48" y="14" width="490" height="112" fill="#FFFFFF" />
                    {[[94, '#BC3A2C'], [62, '#C4A99F'], [31, '#6F8BAB']].map(([p, c], i) => (
                      <g key={i}>
                        <rect x="70" y={32 + i * 30} width="446" height="18" fill="#E9E8E4" />
                        <rect x="70" y={32 + i * 30} width={4.46 * p} height="18" fill={c} />
                      </g>
                    ))}
                  </g>
                </svg>
              </div>
              <div className="meta">
                <span className="ck">Tool · College football</span>
                <h3>CFB Savant</h3>
                <p>Every FBS player and team since 2009: opponent-adjusted percentiles by position, an All-Savant team lined up at the snap, and an objective 12-team playoff field with odds.</p>
                <Live k="cfb" />
                <span className="go">Open ↗</span>
              </div>
            </a>
            {/* ── UFC ── */}
            <h2 className="gh g-ufc"><span>UFC</span><i aria-hidden="true" /></h2>

            {/* UFC Savant — the arena at fight time: near-black, one red, one gold. The card
                shows the red-to-gold bar the tool is built on. */}
            <a className="card c-ufc span4 wide" href="/ufc-savant">
              <Skeleton />
              <div className="viz">
                <svg className="cage" viewBox="0 0 600 150" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
                  <defs>
                    <pattern id="gwMesh" width="14" height="14" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
                      <path d="M0 7H14M7 0V14" stroke="rgba(245,243,236,0.16)" strokeWidth="0.8" />
                    </pattern>
                    <radialGradient id="gwLight" cx="0.4" cy="0" r="0.8">
                      <stop offset="0" stopColor="#D20A11" stopOpacity="0.5" />
                      <stop offset="0.55" stopColor="#D20A11" stopOpacity="0.08" />
                      <stop offset="1" stopColor="#D20A11" stopOpacity="0" />
                    </radialGradient>
                    <clipPath id="gwOct"><polygon points="299,117 235,167 145,167 81,117 81,47 145,-3 235,-3 299,47" /></clipPath>
                  </defs>
                  <rect width="600" height="150" fill="url(#gwLight)" />
                  <polygon className="mat" points="299,117 235,167 145,167 81,117 81,47 145,-3 235,-3 299,47" />
                  <rect x="60" y="-20" width="260" height="200" fill="url(#gwMesh)" clipPath="url(#gwOct)" />
                  <polygon className="rim" points="299,117 235,167 145,167 81,117 81,47 145,-3 235,-3 299,47" />
                  <polygon className="rim inner" points="286,113 230,156 150,156 94,113 94,51 150,8 230,8 286,51" />
                  <g className="body" transform="translate(392 6) scale(0.58)">
                    <circle cx="70" cy="34" r="26" className="head" />
                    <path d="M36 66h68l9 86H27z" className="torso" />
                    <path d="M30 156h34l-3 84H31z M76 156h34l-1 84H79z" className="legs" />
                  </g>
                  <g className="pcts">
                    <text x="492" y="30">62%</text><text x="492" y="78">18%</text><text x="492" y="126">20%</text>
                  </g>
                </svg>
              </div>
              <div className="meta">
                <span className="ck">Tool · Analytics</span>
                <h3>UFC Savant</h3>
                <p>Every UFC fighter since 1993, ranked against his weight class — strike maps, round curves, head-to-heads and comps.</p>
                <Live k="ufc" />
                <span className="go">Open ↗</span>
              </div>
            </a>
            {/* ── Games ── */}
            <h2 className="gh g-games"><span>Games</span><i aria-hidden="true" /></h2>

            {/* Comp Chain */}
            <a className="card c-comp span2" href="/comp-chain">
              <Skeleton />
              <div className="viz">
                <div className="grid-bg" />
                <div className="scan" />
                <svg viewBox="0 0 400 200" preserveAspectRatio="none" aria-hidden="true">
                  <defs>
                    <linearGradient id="gwLaser" x1="0" y1="0" x2="1" y2="0">
                      <stop offset="0" stopColor="#5b7cab" />
                      <stop offset="0.5" stopColor="#c2a263" />
                      <stop offset="1" stopColor="#ffe9bd" />
                    </linearGradient>
                  </defs>
                  <g className="sky">
                    <path className="web" d="M40 150L22 60M22 60L120 96M120 96L88 30M88 30L170 44M170 44L210 128M210 128L262 176M262 176L300 70M300 70L250 22M250 22L338 36M338 36L360 104M360 104L386 160M22 60L60 18M170 44L250 22M120 96L170 44" />
                    <circle className="star" cx="22" cy="60" r="1.6" /><circle className="star" cx="88" cy="30" r="2.1" /><circle className="star" cx="170" cy="44" r="1.5" />
                    <circle className="star" cx="262" cy="176" r="1.8" /><circle className="star" cx="250" cy="22" r="2.3" /><circle className="star" cx="338" cy="36" r="1.5" />
                    <circle className="star" cx="386" cy="160" r="1.7" /><circle className="star" cx="60" cy="18" r="1.3" /><circle className="star" cx="150" cy="170" r="1.4" />
                    <circle className="star" cx="320" cy="150" r="1.2" /><circle className="star" cx="200" cy="12" r="1.1" /><circle className="star" cx="14" cy="120" r="1.2" />
                  </g>
                  <path className="laser" d="M40 150 L120 96 L210 128 L300 70 L360 104" />
                  <circle className="node p" cx="40" cy="150" r="4" />
                  <circle className="node p" cx="120" cy="96" r="4" />
                  <circle className="node p" cx="210" cy="128" r="4" />
                  <circle className="node p" cx="300" cy="70" r="4" />
                  <circle className="node p" cx="360" cy="104" r="4" />
                </svg>
              </div>
              <div className="meta">
                <span className="ck">Play · Daily puzzle</span>
                <h3>Comp Chain</h3>
                <p>Hop player to player through their statistical comps in as few moves as you can. A new puzzle every day.</p>
                <span className="go">Enter ↗</span>
              </div>
            </a>

            {/* Flappy Hoops — the game's own daylight: a sky, the blacktop with its court line,
                and the ball flapping its way over to drop through the rim. The dotted line is
                the ball's exact flight (three flaps), so it never leaves it. */}
            <a className="card c-hoops span2" href="/hoops">
              <Skeleton />
              <div className="viz">
                <svg className="court" viewBox="0 0 600 150" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
                  <defs>
                    <linearGradient id="gwSky" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0" stopColor="#4a93e0" />
                      <stop offset="1" stopColor="#d3e9fb" />
                    </linearGradient>
                    <radialGradient id="gwBall" cx="0.36" cy="0.3" r="0.85">
                      <stop offset="0" stopColor="#ffb057" />
                      <stop offset="1" stopColor="#ee7712" />
                    </radialGradient>
                  </defs>
                  <rect width="600" height="150" fill="url(#gwSky)" />
                  <g className="clouds">
                    <path d="M62 40a11 11 0 0 1 20-7a15 15 0 0 1 28 4a9 9 0 0 1 4 16H60a8 8 0 0 1 2-13z" />
                    <path d="M300 22a8 8 0 0 1 15-5a11 11 0 0 1 20 3a7 7 0 0 1 3 12h-40a6 6 0 0 1 2-10z" />
                    <path d="M520 46a8 8 0 0 1 15-5a11 11 0 0 1 20 3a7 7 0 0 1 3 12h-40a6 6 0 0 1 2-10z" />
                  </g>
                  <g className="town">
                    <rect x="34" y="74" width="50" height="50" rx="3" /><rect x="92" y="58" width="38" height="66" rx="3" />
                    <rect x="212" y="82" width="56" height="42" rx="3" /><rect x="276" y="66" width="34" height="58" rx="3" />
                    <rect x="352" y="88" width="48" height="36" rx="3" /><rect x="516" y="70" width="44" height="54" rx="3" />
                  </g>
                  <g className="trees">
                    <circle cx="20" cy="112" r="17" /><circle cx="186" cy="114" r="15" /><circle cx="330" cy="116" r="13" /><circle cx="578" cy="112" r="18" />
                  </g>
                  <rect className="top" x="-10" y="116" width="620" height="44" />
                  <path className="paint" d="M-10 121H610" />
                  <path className="edge" d="M-10 117H610" />
                  <path className="trail" d="M150 106 L157 95 L164 85 L170 77 L177 70 L184 65 L190 61 L197 59 L204 58 L209 58 L214 60 L219 62 L224 64 L229 68 L234 73 L239 78 L244 84 L251 74 L258 65 L265 57 L272 51 L278 46 L285 43 L292 41 L298 40 L304 40 L309 42 L314 44 L319 46 L324 50 L329 55 L334 60 L339 66 L346 56 L352 47 L359 39 L366 33 L373 28 L380 25 L386 23 L393 22 L399 23 L404 24 L410 27 L416 32 L421 37 L427 43 L432 51 L438 60" />
                  <g className="hud">
                    <rect x="84" y="12" width="64" height="22" rx="11" />
                    <path className="on" d="M100 16.5l1.9 3.9 4.3.6-3.1 3 .7 4.3-3.8-2-3.8 2 .7-4.3-3.1-3 4.3-.6z" />
                    <path className="on" d="M116 16.5l1.9 3.9 4.3.6-3.1 3 .7 4.3-3.8-2-3.8 2 .7-4.3-3.1-3 4.3-.6z" />
                    <path className="off" d="M132 16.5l1.9 3.9 4.3.6-3.1 3 .7 4.3-3.8-2-3.8 2 .7-4.3-3.1-3 4.3-.6z" />
                  </g>
                  <g className="hoop">
                    <rect className="pole" x="484" y="50" width="10" height="68" rx="4" />
                    <path className="arm" d="M488 62H462" />
                    <path className="board" d="M466 26l12-5v52l-12 5z" />
                    <path className="square" d="M469 50l6-2.4v15l-6 2.4z" />
                    <path className="rim back" d="M416 62a22 6 0 0 1 44 0" />
                  </g>
                  <g className="fx">
                    <g className="fy">
                      <g className="flaps">
                        <path d="M-15 -5q-6 5 0 11M-20 -8q-9 8 0 17" />
                        <path d="M15 -5q6 5 0 11M20 -8q9 8 0 17" />
                      </g>
                      <g className="spin">
                        <circle r="10" fill="url(#gwBall)" />
                        <path className="seam" d="M-10 0H10M0 -10V10M-7.2 -7q5.4 7 0 14M7.2 -7q-5.4 7 0 14" />
                        <circle className="skin" r="10" />
                      </g>
                    </g>
                  </g>
                  <g className="hoop">
                    <g className="net">
                      <path d="M417 63l7 30M426 66l4 28M438 67v27M450 66l-4 28M459 63l-7 30M420 74h36M422 84h32M424 93h28" />
                    </g>
                    <path className="rim" d="M416 62a22 6 0 0 0 44 0" />
                  </g>
                </svg>
              </div>
              <div className="meta">
                <span className="ck">Play · Arcade</span>
                <h3>Flappy Hoops</h3>
                <p>Flap the ball through the rim in as few taps as you can. Thirty NBA cities, nine holes in each, and online races with up to eight friends.</p>
                <span className="go">Play ↗</span>
              </div>
            </a>
            {/* ── Read ── */}
            <h2 className="gh g-read"><span>Read</span><i aria-hidden="true" /></h2>

            {/* Analysis */}
            <a className="card c-analysis span2" href="/articles">
              <Skeleton />
              <div className="viz">
                <div className="np">
                  <div className="hl">Film-first, always</div>
                  <div className="cols">
                    <div><span className="dc">W</span><div className="ln" /><div className="ln" /><div className="ln s" /></div>
                    <div><div className="ln" /><div className="ln" /><div className="ln s" /></div>
                  </div>
                </div>
              </div>
              <div className="meta">
                <span className="ck">Reading</span>
                <h3>Analysis</h3>
                <p>Breakdowns and data that earns its place.</p>
                <Live k="analysis" />
                <span className="go">Read ↗</span>
              </div>
            </a>

            {/* News */}
            <a className="card c-news" href="/news">
              <Skeleton />
              <div className="viz">
                <div className="wire">
                  <span className="live"><span className="dot" />On the wire</span>
                  <div className="feed">
                    <ul>
                      {/* what the News page carries, not events: these lines never go stale.
                          The last repeats the first so the roll loops without a jump. */}
                      <li><b>HEADLINES</b> the biggest NBA stories</li>
                      <li><b>ANALYTICS</b> research worth reading</li>
                      <li><b>SOURCED</b> every item links out</li>
                      <li><b>HEADLINES</b> the biggest NBA stories</li>
                    </ul>
                  </div>
                </div>
              </div>
              <div className="meta">
                <span className="ck">Wire</span>
                <h3>News</h3>
                <p>The latest from around the league.</p>
                <Live k="news" />
                <span className="go">Catch up ↗</span>
              </div>
            </a>

            {/* About */}
            <a className="card c-about" href="/about">
              <Skeleton />
              <div className="viz">
                <div className="mono">◆</div>
                <div className="man">
                  <div className="gr" />
                  <div className="st">We publish our misses next to our hits.</div>
                </div>
              </div>
              <div className="meta">
                <span className="ck">The masthead</span>
                <h3>About</h3>
                <p>Who we are and how we grade.</p>
                <span className="go">Meet us ↗</span>
              </div>
            </a>
          
          </div>
        </div>
      </div>
    </section>
  )
}
