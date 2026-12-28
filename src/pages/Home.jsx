import { useEffect, useMemo } from 'react'
import { Link, useLocation } from 'react-router-dom'
import '../home.css'
import AiConnector from '../components/AiConnector.jsx'
import Gateway, { Games } from '../components/Gateway.jsx'
import SubscribeForm from '../components/SubscribeForm.jsx'
import { ARTICLES, FEATURED_ARTICLE, NEWSLETTER_COPY, PROSPECTS, SPOTLIGHT_PROSPECT } from '../data/content.js'
import usePageMeta from '../lib/usePageMeta.js'
import { label, pickRecent, stamp } from '../lib/whatsNew.js'
import WHATS_NEW from 'virtual:whats-new'
import TILE from 'virtual:tile-data'

// The line at the top: the newest things on the site, standing still. Three on a wide screen, one
// on a phone.
//
// It is automatic. Articles, YouTube uploads, product updates (src/data/updates.json) and the
// next UFC card are gathered at build time with their dates (scripts/lib/whats-new.mjs), and the page
// keeps only what is still recent when it's opened (src/lib/whatsNew.js): "New" for three days, then
// the date, then gone. When fewer than three are recent, the standing lines below fill in: facts about
// the site that don't go out of date.
// `to` is a page of this app, `href` a page the build writes (or a place on this one).
const STANDING = [
  { text: 'Ask Claude about any player: add the WCE connector', href: '#ai' },
  { text: 'Flappy Hoops: 30 cities, and races with up to 8 friends', to: '/hoops' },
  { text: 'NBA Savant: a page for every player since 1979-80', href: '/player' },
]

// An update's full note runs to a paragraph. Here it is its name: "CBB Savant 1.11.0: New Top 20 page".
const headline = (text) => text.replace(/^(.+? \d+\.\d+\.\d+: [^:.]+)[:.].*$/, '$1')

function Newest() {
  const lines = useMemo(() => {
    const recent = pickRecent(WHATS_NEW.items).map((it) => ({ text: label(it), tag: stamp(it), fresh: it.fresh, to: it.to, href: it.href }))
    return [...recent, ...STANDING].slice(0, 3)
  }, [])
  return (
    <div className="home-new" data-youtube={`live:${WHATS_NEW.youtube?.live ?? 'n/a'} file:${WHATS_NEW.youtube?.file ?? 'n/a'}`}>
      <ul className="home-wrap">
        {lines.map((t) => {
          const inner = <>{t.tag && <b>{t.tag}</b>} {headline(t.text)}</>
          const external = t.href && /^https?:/.test(t.href)
          return (
            <li key={t.text}>
              {t.to ? (
                <Link to={t.to}>{inner}</Link>
              ) : (
                <a href={t.href} {...(external ? { target: '_blank', rel: 'noopener' } : {})}>{inner}</a>
              )}
            </li>
          )
        })}
      </ul>
    </div>
  )
}

function Reading() {
  const a = FEATURED_ARTICLE
  const news = TILE.tiles.news
  return (
    <section className="home-wrap home-read">
      <Link className="home-feature" to={`/articles/${a.slug}`}>
        {a.ogImage && <img src={a.ogImage} width="1280" height="720" alt="" loading="lazy" />}
        <div>
          <h2>{a.title}</h2>
          <p>{a.excerpt}</p>
          <p className="home-by">Published {a.date}, a {a.readTime.replace(' min read', '-minute')} read</p>
        </div>
      </Link>
      <ul>
        {ARTICLES.slice(1, 4).map((x) => (
          <li key={x.slug}><Link to={`/articles/${x.slug}`}>{x.title}</Link> <span>{x.date}</span></li>
        ))}
        {news && (
          <li><Link to="/news">{news.text}</Link> <span>from the news page{news.sub ? `, via ${news.sub}` : ''}</span></li>
        )}
        <li><Link to="/articles">All our articles</Link></li>
      </ul>
    </section>
  )
}

function Board() {
  const p = SPOTLIGHT_PROSPECT
  return (
    <section className="home-board">
      <div className="home-wrap">
        <div>
          <h2>The 2026 Big Board had {p.name} first.</h2>
          <p>{p.summary}</p>
          <p>
            He measured {p.height} with a {p.wingspan} wingspan at {p.weight.replace('lbs', 'pounds')}. Our
            call before draft night: {p.projection.charAt(0).toLowerCase() + p.projection.slice(1)}
          </p>
          <Link className="home-link" to="/draft">His scouting report</Link>
        </div>
        <div>
          <ol>
            {PROSPECTS.slice(0, 8).map((x) => (
              <li key={x.rank}><b>{x.rank}</b> <span>{x.name}</span> <small>{x.school}, {x.position}</small></li>
            ))}
          </ol>
          <Link className="home-link" to="/rankings">All {PROSPECTS.length} prospects, in tiers</Link>
        </div>
      </div>
    </section>
  )
}

export default function Home() {
  usePageMeta(null)

  // /#ai (and any other #place on this page) opens at that place. The browser cannot do it
  // itself: on arrival the page has not been drawn yet, and ScrollToTop has just sent it to
  // the top. So wait a beat for both, then go.
  const { hash } = useLocation()
  useEffect(() => {
    const el = hash.length > 1 && document.getElementById(hash.slice(1))
    if (!el) return
    const t = setTimeout(() => el.scrollIntoView(), 80)
    return () => clearTimeout(t)
  }, [hash])

  return (
    <div className="home">
      <Newest />
      <Gateway />
      <AiConnector />
      <Reading />
      <Board />
      <Games />

      <section className="home-wrap home-why">
        <h2>
          Every grade starts with possessions, not vibes. If a stat does not predict anything, it does
          not make the page. We publish our misses alongside our hits.
        </h2>
        <p>
          We log tendencies, not just outcomes, and test our own models against what actually happened:
          draft results, trade value, lineup performance. Every ranking links back to the reasoning that
          produced it, so you can see where we were right and where we were not.{' '}
          <Link className="home-link" to="/about">Who we are and how we grade</Link>
        </p>
      </section>

      <section className="home-mail">
        <div className="home-wrap">
          <div>
            <h2><Link to="/newsletter">{NEWSLETTER_COPY.heading}</Link></h2>
            <p>{NEWSLETTER_COPY.body}</p>
          </div>
          <SubscribeForm source="home" />
        </div>
      </section>
    </div>
  )
}
