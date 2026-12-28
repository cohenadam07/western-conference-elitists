import { Link } from 'react-router-dom'
import Loading from './Loading.jsx'
import { useLeaderboard, dayLabel } from '../lib/useLeaderboard.js'

// Homepage section — today's Comp Chain puzzle and its daily leaderboard. The standings stay out
// until the leaderboard store is connected.
export default function CompChainBoard() {
  const board = useLeaderboard(true)

  return (
    <div className="home-wrap home-chain">
      <div>
        <h2>Comp Chain</h2>
        <p>
          Hop from one NBA player to a target through their statistical comps, in as few moves as you
          can. One puzzle a day, the same for everyone. Fewest moves wins, and hints cost you.
        </p>
        <Link className="home-btn" to="/comp-chain">Play today&rsquo;s puzzle</Link>
      </div>
      {board.status !== 'unconfigured' && <div>
        <h3>
          Today&rsquo;s standings, {dayLabel()}
          {board.count ? `, ${board.count} player${board.count === 1 ? '' : 's'}` : ''}
        </h3>
        {board.status === 'loading' && !board.entries.length && <Loading kind="rows" size="sm" label="Loading today’s standings" />}
        {board.status === 'error' && <div className="py-8 text-center text-sm text-red">Leaderboard unavailable right now.</div>}
        {board.entries.length > 0 && (
          <ol className="divide-y divide-line-soft">
            {board.entries.slice(0, 8).map((e, i) => (
              <li key={i} className="flex items-center gap-3 py-2.5 text-sm">
                <span className={`w-5 shrink-0 text-right ${i < 3 ? 'font-semibold text-gold-deep' : 'text-faint'}`}>{i + 1}</span>
                <span className="min-w-0 flex-1 truncate text-ink">{e.name}</span>
                <span className="shrink-0 font-medium tabular-nums text-navy">{e.moves}<span className="text-faint"> mv</span></span>
                <span className="w-16 shrink-0 text-right tabular-nums text-faint">{e.hints ? `${e.hints} hint${e.hints === 1 ? '' : 's'}` : 'clean'}</span>
              </li>
            ))}
          </ol>
        )}
        {board.status === 'ready' && !board.entries.length && (
          <div className="py-8 text-center">
            <p className="text-sm text-faint">No scores yet today.</p>
            <div className="mt-4"><Link className="home-link" to="/comp-chain">Be the first</Link></div>
          </div>
        )}
      </div>}
    </div>
  )
}
