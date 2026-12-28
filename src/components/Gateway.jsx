import { useState } from 'react'
import TILE from 'virtual:tile-data'
import CompChainBoard from './CompChainBoard.jsx'

// The homepage's front: the headline, the five men on the All-Savant 1st Team right now, and the
// way in to every tool. Each sport is told in its own shape (a team photo, a list, a football
// field, a pair of standings, a fight poster, the game itself) because a wall of matching cards
// hid what is behind them. Styles are in src/home.css.
//
// Every name and number here is a real, current fact from the tool it links to, gathered at build
// time by scripts/lib/tile-data.mjs. A fact that could not be read is simply absent.

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
// "2026-11-23" reads "Nov 23". A plain date is a day, not an instant, so it is read as written
// and no time zone can move it.
function shortDay(iso) {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso || '')
  return m ? `${MONTHS[+m[2] - 1]} ${+m[3]}` : null
}

// What a set of numbers is, in one line: "Beat the roster, 2026-27, through Dec 27".
function caption(f) {
  const label = String(f.label)
  return [
    label,
    f.season && !label.includes(String(f.season)) ? String(f.season) : null,
    f.through ? `through ${shortDay(f.through)}` : null,
    f.rows && f.sub ? f.sub : null,
  ].filter(Boolean).join(', ')
}

// The top of one of the tool's own boards.
function Live({ k }) {
  const f = TILE.tiles[k]
  if (!f?.rows) return null
  return (
    <div className="home-live" title={f.pool || undefined}>
      <p>{caption(f)}</p>
      <ol>
        {f.rows.map((r) => (
          <li key={r.name}>
            <span>{r.name}{r.note && r.note !== r.show ? <small> {r.note}</small> : null}</span>
            <b>{r.show}</b>
          </li>
        ))}
      </ol>
    </div>
  )
}

const HEAD = 'https://cdn.nba.com/headshots/nba/latest'
const initials = (name) => name.split(' ').map((w) => w[0]).slice(0, 2).join('')

function Player({ p }) {
  const [missing, setMissing] = useState(false)
  return (
    <a className="home-man" href={`/nba-savant?p=${p.id}`}>
      <span className="home-face">
        {missing ? (
          <span className="home-initials" aria-hidden="true">{initials(p.name)}</span>
        ) : (
          <img
            src={`${HEAD}/1040x760/${p.id}.png`}
            srcSet={`${HEAD}/260x190/${p.id}.png 260w, ${HEAD}/1040x760/${p.id}.png 1040w`}
            sizes="(max-width: 700px) 34vw, 340px"
            width="1040"
            height="760"
            alt=""
            onError={() => setMissing(true)}
          />
        )}
      </span>
      <span className="home-name">{p.name}</span>
      <b>{p.show}</b>
    </a>
  )
}

function FirstTeam() {
  const f = TILE.tiles.nba
  return (
    <div className="home-team">
      {f && (
        <ol className="home-men" aria-label={caption(f)}>
          {f.rows.map((p, i) => <li key={p.id} style={{ '--i': i }}><Player p={p} /></li>)}
        </ol>
      )}
      <div className="home-team-foot">
        <div className="home-wrap">
          <div>
            <h2>NBA Savant</h2>
            {f && (
              <p>
                That is the {f.label.replace(' so far', '')} as of {shortDay(f.through)}. The number is
                Savant value, a season total above a replacement at his position.
              </p>
            )}
          </div>
          <p>
            Every player and every season back to 1979-80, with percentile sliders, shot charts, on/off
            splits and side-by-side comparisons.
          </p>
          <a className="home-btn home-btn-light" href="/nba-savant">Open NBA Savant</a>
        </div>
      </div>
    </div>
  )
}

function Row({ href, name, children, k }) {
  return (
    <li>
      <a className="home-row" href={href}>
        <h3>{name}</h3>
        <p>{children}</p>
        {k && <Live k={k} />}
      </a>
    </li>
  )
}

function Basketball() {
  return (
    <section className="home-wrap home-shelf" aria-labelledby="home-basketball">
      <h2 id="home-basketball">The rest of the basketball shelf</h2>
      <ul>
        <Row href="/nba-coaching-savant" name="NBA Coaching Savant" k="nbac">
          Every NBA head coach: when each player plays, how often the coach goes off-script, the
          timeouts that stop runs, and wins against two expectations.
        </Row>
        <Row href="/nba-gm-savant" name="NBA GM Savant" k="gm">
          Every front office since 1979-80, judged like a fund manager, with each move graded at the
          time and as it turned out.
        </Row>
        <Row href="/nba-draft-savant" name="NBA Draft Savant" k="draft">
          Prospect models and the full board, every class back to 2010.
        </Row>
        <Row href="/international-savant" name="International Savant" k="intl">
          EuroLeague, EuroCup and Next Gen players, adjusted for schedule and ranked at their
          position, back to 2000-01.
        </Row>
        <Row href="/dynasty" name="Dynasty Exchange">
          A dynasty board priced by the people who argue about it. Rank four players and move the
          market, or paste your roster and see what it is worth.
        </Row>
      </ul>
    </section>
  )
}

// The three leaders as drives down a field. The yard lines are the scale: ten points above
// replacement apiece, from the goal line, and the field is as long as the leader needs.
function Field() {
  const f = TILE.tiles.nfl
  if (!f?.rows) return null
  const end = Math.ceil((Math.max(...f.rows.map((r) => r.value)) + 0.01) / 10) * 10
  const lines = Array.from({ length: end / 10 + 1 }, (_, i) => i * 10)
  return (
    <figure className="home-field">
      <figcaption>Savant value, in {f.unit}, {f.season} through {shortDay(f.through)}</figcaption>
      <div className="home-turf">
        {lines.map((n) => (
          <span key={n} className="home-yard" style={{ left: `${(100 * n) / end}%` }} aria-hidden="true"><i>{n}</i></span>
        ))}
        <ol>
          {f.rows.map((r) => (
            <li key={r.name} style={{ '--w': `${(100 * Math.max(0, r.value)) / end}%` }}>
              <span className="home-drive" aria-hidden="true" />
              <span className="home-drive-name">{r.name}, {r.note} <b>{r.show}</b></span>
            </li>
          ))}
        </ol>
      </div>
    </figure>
  )
}

function Football() {
  return (
    <section className="home-nfl">
      <div className="home-wrap">
        <div className="home-nfl-top">
          <h2><a href="/nfl-savant">NFL Savant</a></h2>
          <p>
            Every NFL player back to 1999, ranked against the men who play his position, with throw
            maps, run-gap maps and comps.
          </p>
        </div>
        <Field />
        <a className="home-coach" href="/nfl-coaching-savant">
          <h3>NFL Coaching Savant</h3>
          <p>
            Every head coach since 1999: records, playoff history, what they called, and a coaching
            tree drawn back to Paul Brown.
          </p>
          <Live k="nflc" />
        </a>
      </div>
    </section>
  )
}

function Standings({ k }) {
  const f = TILE.tiles[k]
  if (!f?.rows) return null
  return (
    <table className="home-standings">
      <caption>{caption(f)}</caption>
      <tbody>
        {f.rows.map((r, i) => (
          <tr key={r.name}>
            <td>{i + 1}</td>
            <th scope="row">{r.name}</th>
            <td>{r.show}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

function College() {
  return (
    <section className="home-college" aria-label="College">
      <div className="home-wrap">
        <div>
          <h2><a href="/cbb-savant">CBB Savant</a></h2>
          <p>
            Every men’s Division I player, adjusted for opponents and ranked at his position, with
            team ratings and game predictions refreshed after every night of games.
          </p>
          <Standings k="cbb" />
        </div>
        <div>
          <h2><a href="/cfb-savant">CFB Savant</a></h2>
          <p>
            Every FBS player and team since 2009, and an objective 12-team playoff field with odds.
          </p>
          <Standings k="cfb" />
        </div>
        <a className="home-coach" href="/cbb-coaching-savant">
          <h3>CBB Coaching Savant</h3>
          <p>
            Every men’s D1 head coach: wins against the roster he was given, whether players get better
            under him, March against the seed, and who won without money.
          </p>
          <Live k="cbbc" />
        </a>
      </div>
    </section>
  )
}

function Fight() {
  const f = TILE.tiles.ufc
  const [a, b] = f?.text ? f.text.split(' vs. ') : []
  return (
    <section className="home-ufc">
      <div className="home-wrap">
        {b && (
          <p className="home-bout">
            <span>{a}</span> <i>vs.</i> <span>{b}</span>
          </p>
        )}
        <div>
          <h2><a href="/ufc-savant">UFC Savant</a></h2>
          <p>
            {b && <>The next card is {shortDay(f.date)}{f.sub ? ` in ${f.sub}` : ''}. Look both fighters up first. </>}
            Every UFC fighter since 1993 is here, ranked against his weight class, with strike maps,
            round curves and head-to-heads.
          </p>
        </div>
      </div>
    </section>
  )
}

// The game's own daylight: the blacktop, the hoop, and the ball flapping its way over to drop
// through the rim. The dotted line is the ball's exact flight (three flaps).
function Court() {
  return (
    <svg className="home-court" viewBox="0 0 600 150" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
        <defs>
          <linearGradient id="homeSky" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor="#4a93e0" />
            <stop offset="1" stopColor="#d3e9fb" />
          </linearGradient>
          <radialGradient id="homeBall" cx="0.36" cy="0.3" r="0.85">
            <stop offset="0" stopColor="#ffb057" />
            <stop offset="1" stopColor="#ee7712" />
          </radialGradient>
        </defs>
        <rect width="600" height="150" fill="url(#homeSky)" />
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
              <circle r="10" fill="url(#homeBall)" />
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
  )
}

export function Games() {
  return (
    <section aria-label="Games">
      <a className="home-hoops" href="/hoops">
        <Court />
        <div className="home-wrap">
          <h2>Flappy Hoops</h2>
          <p>
            Flap the ball through the rim in as few taps as you can. Thirty NBA cities, nine holes in each,
            and online races with up to eight friends.
          </p>
          <span className="home-btn home-btn-light">Play</span>
        </div>
      </a>
      <CompChainBoard />
    </section>
  )
}

export default function Gateway() {
  return (
    <>
      <section className="home-hero">
        <div className="home-wrap">
          <h1>Watch the film. <span>Trust the model.</span></h1>
          <div>
            <p>
              Analysis, scouting, and the tools behind them, built for people who actually watch the
              games.
            </p>
            <a className="home-link" href="#ai">Ask Claude about any player</a>
          </div>
        </div>
        <FirstTeam />
      </section>
      <Basketball />
      <Football />
      <College />
      <Fight />
    </>
  )
}
