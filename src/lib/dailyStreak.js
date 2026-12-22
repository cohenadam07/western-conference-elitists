// Comp Chain's daily streak, by the reader's own calendar. The saved number only changes on a
// win, so on its own it goes on claiming a run that ended days ago: a streak is alive only if
// the last daily win was today, or yesterday with today's puzzle still to play.
export const dayKey = (d = new Date()) => d.toLocaleDateString('en-CA')
export const dayBefore = (d = new Date()) => { const y = new Date(d); y.setDate(y.getDate() - 1); return dayKey(y) }

export const liveStreak = ({ streak, lastDaily } = {}, now = new Date()) =>
  (lastDaily === dayKey(now) || lastDaily === dayBefore(now) ? streak || 0 : 0)
