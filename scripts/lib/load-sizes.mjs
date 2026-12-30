// Tell the site's loader (public/wce-load.js) how big each data file is once it is unpacked.
//
// The progress meter counts bytes as they arrive. The browser is told a file's packed size but hands
// over unpacked bytes, so "how much is left" needs the unpacked size, and only the build knows it. This
// writes them into dist/wce-load.js in place of '__WCE_SIZES__':
//   'savant-data.json': 74722611      a file every reader of a page downloads, exactly
//   'gms/g/*': [812345, 6.1]          a folder of many: the average, and unpacked bytes per packed byte
// Runs after compress-data.mjs, so it reads the files as they will be served. A file that is not listed
// still loads; the meter then works from the packed size, or sweeps without a number.
import { closeSync, existsSync, openSync, readdirSync, readFileSync, readSync, statSync, writeFileSync } from 'node:fs'
import path from 'node:path'

const MARK = "'__WCE_SIZES__'"
// Data files in the site's root folder that a page downloads on its own.
const ROOT_FILES = /^(savant|football-savant|ufc-savant|coaching-savant)-[a-z-]+\.json$|^(data|news)\.json$/
// Folders whose own files are listed one by one, and whose subfolders are averaged. data/ holds the raw tables,
// which pages don't read, except the ones in ALSO.
const FOLDERS = ['gms', 'bcs', 'cbcs', 'cbb', 'cfb', 'intl', 'contracts', 'contract-value', 'lineups', 'shots', 'months', 'savant-ext', 'lab-data', 'football-games']
const ALSO = ['cbcs/data/programs.json', 'film-room/401920685.json', 'film-room/gettysburg-2015.json', 'film-room/gettysburg-2017.json']
const MAX_LISTED = 12      // a top folder with more files than this is averaged too
const SAMPLE = 40

// A gzip file's last four bytes are its unpacked size.
export function sizeOf(file) {
  const packed = statSync(file).size
  if (!file.endsWith('.gz')) return { raw: packed, packed: 0 }
  const fd = openSync(file, 'r'), tail = Buffer.alloc(4)
  readSync(fd, tail, 0, 4, packed - 4)
  closeSync(fd)
  return { raw: tail.readUInt32LE(0), packed }
}

export function loadSizes(dist) {
  const out = {}
  const plain = (f) => f.replace(/\.gz$/, '')
  for (const f of readdirSync(dist)) if (ROOT_FILES.test(plain(f))) out[plain(f)] = sizeOf(path.join(dist, f)).raw
  const walk = (dir, depth) => {
    const abs = path.join(dist, dir)
    if (!existsSync(abs)) return
    const all = readdirSync(abs, { withFileTypes: true })
    const files = all.filter((e) => e.isFile() && /\.json(\.gz)?$/.test(e.name)).map((e) => e.name).sort()
    if (depth === 1 && files.length <= MAX_LISTED) for (const f of files) out[`${dir}/${plain(f)}`] = sizeOf(path.join(abs, f)).raw
    else if (files.length) {
      const step = Math.max(1, Math.floor(files.length / SAMPLE))
      const seen = files.filter((_, i) => i % step === 0).map((f) => sizeOf(path.join(abs, f)))
      const raw = seen.reduce((s, x) => s + x.raw, 0), packed = seen.reduce((s, x) => s + x.packed, 0)
      const at = [Math.round(raw / seen.length)]
      if (packed) at.push(Math.round((10 * raw) / packed) / 10)
      out[`${dir}/*`] = at
    }
    if (depth < (dir.startsWith('lab-data') ? 3 : 2)) for (const e of all) if (e.isDirectory() && e.name !== 'data') walk(`${dir}/${e.name}`, depth + 1)
  }
  for (const f of FOLDERS) walk(f, 1)
  for (const f of ALSO) for (const x of [f, `${f}.gz`]) if (existsSync(path.join(dist, x))) out[f] = sizeOf(path.join(dist, x)).raw
  return out
}

export function writeSizes(dist) {
  const file = path.join(dist, 'wce-load.js')
  const code = readFileSync(file, 'utf8')
  if (code.split(MARK).length !== 2) throw new Error(`wce-load.js should hold ${MARK} exactly once`)
  const sizes = loadSizes(dist)
  writeFileSync(file, code.replace(MARK, () => JSON.stringify(sizes)))
  return Object.keys(sizes).length
}

export default function loadSizesPlugin() {
  let dist
  return {
    name: 'wce-load-sizes',
    apply: 'build',
    configResolved(c) { dist = path.resolve(c.root, c.build.outDir) },
    closeBundle: { order: 'post', sequential: true, handler() { console.log(`  loader: ${writeSizes(dist)} file sizes for the progress meter`) } },
  }
}
