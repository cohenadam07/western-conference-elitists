// The part of the build that doesn't have to wait its turn.
//
// Vercel bills a build by the minute, rounded up, times the machine's processors (Dec 30, 2026: most of the bill), and
// the build used one processor from start to finish. Three slow jobs read only public/, so they run beside the rest, in
// one worker thread, while the main thread writes the AI connector's files, the rest of the Lab and the search lists:
//
//   contract   dist/savant-api/contract            savant-api-contract.mjs
//   lab        dist/lab-data/{cbb,cfb,intl}        lab-data.mjs (the sports in LAB_ALONE)
//   compress   dist's big page files, gzipped      compress-data.mjs
//
// The functions are the same ones, called the same way, so every file comes out the same byte for byte; only the order
// of the work changes (tools/ops/build_cost.mjs holds that). Each job's log lines are kept and printed where they always
// were. If the worker can't start or dies, its jobs run on the main thread as they did before it: slower, never missing.
//
// The worker's own file is side-worker.mjs, apart from this one because Vite packs everything its config imports into one
// file. savant-api.mjs starts it, and each job's plugin collects its result with sideJob().

import { Worker } from 'node:worker_threads'

export const JOBS = ['contract', 'lab', 'compress']

const started = new Map()   // dist → { job: promise of { value, lines }, { error } or null (the worker is gone) }

export function startSideWork({ publicDir, dist, jobs = JOBS, file = new URL('./side-worker.mjs', import.meta.url) }) {
  const wait = {}, settle = {}
  for (const j of jobs) wait[j] = new Promise((r) => { settle[j] = r })
  const gone = (why) => { if (why) console.warn(`  side work: ${why}; its jobs run in turn instead`); for (const j of jobs) settle[j](null) }
  try {
    const w = new Worker(file, { workerData: { publicDir, dist, jobs } })
    w.on('message', (m) => settle[m.job](m.error ? { error: m.error } : m))
    w.on('error', (e) => gone(e.message))
    w.on('exit', () => gone(null))
  } catch (e) { gone(e.message) }
  started.set(dist, wait)
}

// A job's value from the worker, its log lines printed now. null when there is none, and the caller does the work itself.
// A job that failed on its own terms (bad data, say) throws here just as it would have on the main thread.
export async function sideJob(dist, job, { log = console.log, warn = console.warn } = {}) {
  const r = await started.get(dist)?.[job]
  if (!r) return null
  if (r.error) throw new Error(r.error)
  for (const [kind, s] of r.lines) (kind === 'warn' ? warn : log)(s)
  return r.value
}
