import { useId, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { CLAUDE_GUIDE, CONNECTOR_URL, EXAMPLE, FOUNDING, PROMPTS } from '../data/connector.js'
import { KEY_SUCCESS, SUBSCRIBE_ERROR, getConnectorKey } from '../lib/forms.js'

// The homepage's section about the AI connector (api/mcp.js): what it is, a real answer it
// gives, and how to add it. It starts with a free key by email (api/_keys.js),
// which gives a fan their own address and makes them a founding member; the public address
// is still there for anyone who would rather not give an email. Styles are in
// src/home.css under the `.aic` scope. The section's id is "ai", so /#ai links straight to it (Home.jsx
// does the scrolling).

// The percentile ramp NBA Savant paints its bars with (colorAt in
// public/basketball-savant.html): blue at the bottom, grey in the middle, red at the top.
function colorAt(p) {
  const LO = [28, 78, 134], MID = [194, 192, 182], HI = [188, 58, 44]
  const t = Math.max(0, Math.min(100, p)) / 100
  const [a, b, k] = t < 0.5 ? [LO, MID, t / 0.5] : [MID, HI, (t - 0.5) / 0.5]
  return `rgb(${a.map((v, i) => Math.round(v + (b[i] - v) * k)).join(',')})`
}

const ordinal = (n) => {
  const t = n % 100
  return t >= 11 && t <= 13 ? `${n}th` : `${n}${{ 1: 'st', 2: 'nd', 3: 'rd' }[n % 10] || 'th'}`
}

function CopyAddress() {
  const field = useRef(null)
  const [state, setState] = useState('idle') // idle | copied | select

  async function copy() {
    let ok = false
    try {
      await navigator.clipboard.writeText(CONNECTOR_URL)
      ok = true
    } catch {
      // No clipboard access (an old browser, or a page that is not allowed it): select the
      // address so it is one keystroke from copied, and say so.
      field.current?.focus()
      field.current?.select()
    }
    setState(ok ? 'copied' : 'select')
    setTimeout(() => setState('idle'), 2600)
  }

  return (
    <div className="aic-copy">
      <input
        ref={field}
        readOnly
        value={CONNECTOR_URL}
        aria-label="The connector's address"
        onFocus={(e) => e.target.select()}
        spellCheck={false}
      />
      <button type="button" onClick={copy}>
        {state === 'copied' ? 'Copied' : 'Copy'}
      </button>
      <span className="sr-only" role="status">
        {state === 'copied' ? 'Address copied.' : state === 'select' ? 'Address selected. Press copy on your keyboard.' : ''}
      </span>
    </div>
  )
}

// Email in, key out. The key itself is only ever emailed, never shown here: the email is
// how a fan gets it back, and how WCE can reach the people who use the connector.
function KeyForm() {
  const id = useId()
  const [email, setEmail] = useState('')
  const [newsletter, setNewsletter] = useState(false)
  const [website, setWebsite] = useState('') // honeypot, as in SubscribeForm
  const [phase, setPhase] = useState('idle') // idle | sending | done
  const [done, setDone] = useState(null)
  const [error, setError] = useState(null)
  const inputRef = useRef(null)

  const submit = async (e) => {
    e.preventDefault()
    if (phase === 'sending') return
    const value = email.trim()
    if (!/^\S+@\S+\.\S+$/.test(value)) {
      setError(value ? 'invalid' : 'empty')
      inputRef.current?.focus()
      return
    }
    setPhase('sending')
    setError(null)
    const r = await getConnectorKey(value, newsletter, website)
    if (r.ok) {
      setDone({ status: KEY_SUCCESS[r.status] ? r.status : 'sent', email: value })
      setPhase('done')
      return
    }
    setError(r.error || 'server')
    setPhase('idle')
    requestAnimationFrame(() => inputRef.current?.focus())
  }

  if (phase === 'done') {
    const copy = KEY_SUCCESS[done.status]
    return (
      <div className="aic-done" role="status">
        <p className="aic-done-title">{copy.title}</p>
        <p>{copy.body(done.email)}</p>
      </div>
    )
  }

  const errId = `${id}-error`
  return (
    <form onSubmit={submit} noValidate className="aic-key" aria-busy={phase === 'sending'}>
      <div className="aic-copy">
        <label htmlFor={`${id}-email`} className="sr-only">Email address</label>
        <input
          ref={inputRef}
          id={`${id}-email`}
          type="email"
          name="email"
          autoComplete="email"
          inputMode="email"
          value={email}
          onChange={(e) => { setEmail(e.target.value); if (error) setError(null) }}
          placeholder="you@email.com"
          aria-invalid={error ? 'true' : undefined}
          aria-describedby={error ? errId : undefined}
        />
        <button type="submit" disabled={phase === 'sending'}>
          {phase === 'sending' ? 'Sending…' : 'Get key'}
        </button>
      </div>
      <label className="aic-tick">
        <input type="checkbox" checked={newsletter} onChange={(e) => setNewsletter(e.target.checked)} />
        <span>Also send me The Weekly Board on Sundays</span>
      </label>
      <div aria-hidden="true" className="absolute -left-[10000px] top-0 h-px w-px overflow-hidden">
        <label htmlFor={`${id}-hp`}>Leave this field empty</label>
        <input id={`${id}-hp`} name="wce_hp_key" type="text" tabIndex={-1} autoComplete="off" value={website} onChange={(e) => setWebsite(e.target.value)} />
      </div>
      {error && (
        <p id={errId} role="alert" className="aic-err">
          {SUBSCRIBE_ERROR[error] || SUBSCRIBE_ERROR.server}
        </p>
      )}
    </form>
  )
}

function Example() {
  const { perGame: g } = EXAMPLE
  return (
    <figure className="aic-chat">
      <figcaption className="sr-only">An example: a question, and the answer the connector gives.</figcaption>
      <div className="aic-you">
        <span className="aic-who">You</span>
        <p>{EXAMPLE.question}</p>
      </div>
      <div className="aic-ai">
        <span className="aic-who">
          Your AI, after looking it up on wcehoops.com
        </span>
        <div className="aic-card">
          <div className="aic-card-head">
            <div>
              <h4>{EXAMPLE.name}</h4>
              <p>
                {g.points.toFixed(1)} points, {g.rebounds.toFixed(1)} rebounds and {g.assists.toFixed(1)} assists
                a game for {EXAMPLE.team} in {EXAMPLE.season}
              </p>
            </div>
          </div>
          <ul>
            {EXAMPLE.stats.map((s) => (
              <li key={s.key}>
                <span className="aic-lab">{s.label}</span>
                <span className="aic-val">{s.display}</span>
                <span className="aic-bar" aria-hidden="true">
                  <i style={{ '--w': `${s.percentile}%`, background: colorAt(s.percentile) }} />
                </span>
                <span className="aic-pct">
                  {ordinal(s.percentile)}
                  <span className="sr-only"> percentile</span>
                </span>
              </li>
            ))}
          </ul>
          <p className="aic-pool">
            Percentile against the {EXAMPLE.pool} qualified players of {EXAMPLE.season}.{' '}
            <a href={EXAMPLE.card}>Open his NBA Savant card</a>
          </p>
        </div>
      </div>
    </figure>
  )
}

export default function AiConnector() {
  return (
    <section id="ai" className="aic">
      <div className="home-wrap">
        <div className="aic-say">
          <h2>Ask your AI. It answers from the Savants.</h2>
          <p>
            Add Western Conference Elitists to Claude, then ask in plain words. Instead of guessing, it
            looks the answer up here: the same percentiles you see on the page, the group each one is
            measured against, and a link back to the card.
          </p>
          <p>
            It covers the NBA, CBB, NFL and UFC Savants, NFL coaches, draft prospects, the Big Board, the
            Dynasty board, and our news and articles.
          </p>
        </div>

        <Example />

        <div className="aic-add">
          <h3>Get your own address</h3>
          <p>
            Enter your email and we’ll send you a connector address that’s yours. Free, with nothing
            to install and no account to make. {FOUNDING}
          </p>
          <KeyForm />
          <details className="aic-public">
            <summary>Rather not give an email? Use the public address</summary>
            <CopyAddress />
          </details>
        </div>

        <div className="aic-add">
          <h3>Then add it in Claude</h3>
          <p>
            Open <b>Customize</b>, then <b>Connectors</b>. Add a <b>custom</b> connector, name it WCE,
            and paste your address. It asks for no sign-in.
          </p>
          <p>
            In a chat, press <b>+</b>, open <b>Connectors</b> and switch WCE on. Then ask, in your own
            words: “{PROMPTS[0]}”, “{PROMPTS[1]}” or “{PROMPTS[2]}”
          </p>
          <a className="home-link" href={CLAUDE_GUIDE} target="_blank" rel="noreferrer">
            Claude’s own guide <span aria-hidden="true">↗</span>
          </a>
          <p className="aic-fine">
            It only looks things up: it cannot vote, post or change anything. Built on MCP, the open
            standard for AI connectors, so other AI apps that take a connector by address can use it
            too. What a key records is on the <Link to="/privacy#connector-keys">privacy page</Link>.
          </p>
        </div>
      </div>
    </section>
  )
}
