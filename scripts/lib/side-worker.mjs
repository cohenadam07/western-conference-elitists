// The worker thread side-work.mjs starts: runs each job in turn and posts back its value and its log lines.
// Nothing imports this file; it is opened by path.

import { parentPort, workerData } from 'node:worker_threads'

async function run(job, { publicDir, dist }) {
  const lines = []
  const log = (s) => lines.push(['log', s]), warn = (s) => lines.push(['warn', s])
  if (job === 'contract') {
    const { writeContractApi } = await import('./savant-api-contract.mjs')
    return { value: writeContractApi({ publicDir, dist }), lines }
  }
  if (job === 'lab') {
    const { LAB_ALONE, writeLabSport } = await import('./lab-data.mjs')
    return { value: Object.fromEntries(LAB_ALONE.map((sport) => [sport, writeLabSport(sport, { publicDir, dist, log, warn })])), lines }
  }
  const { compressData } = await import('./compress-data.mjs')
  return { value: compressData(dist), lines }
}

for (const job of workerData.jobs) {
  try { parentPort.postMessage({ job, ...(await run(job, workerData)) }) }
  catch (e) { parentPort.postMessage({ job, error: e.message || String(e) }) }
}
