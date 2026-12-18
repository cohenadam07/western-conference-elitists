// tools/savant-mcp/listen.mjs — no open-ended streams on Vercel.
//
//   node --test tools/savant-mcp/listen.mjs     (part of npm run check:savant-mcp)
//
// An app on MCP 2026-07-28 opens a subscriptions/listen stream when a server says its tools or resources
// can change while connected (listChanged). On Vercel that stream held a function until the 30-second
// limit, and the app opened it again: about twice a minute for every open chat, every one a timeout in
// the logs and 30 seconds of function time (Dec 17 2026, connector 3.12.0). Nothing here changes between
// deploys, so the connector says so, and a listen request is acknowledged and closed at once.
import { after, before, test } from 'node:test'
import assert from 'node:assert/strict'
import http from 'node:http'
import { Client, StreamableHTTPClientTransport } from '@modelcontextprotocol/client'
import defaultHandler, { buildServer } from '../../api/mcp.js'

const MODERN = { versionNegotiation: { mode: { pin: '2026-07-28' } } }
const asVercel = (handle) => http.createServer(async (req, res) => {
  const chunks = []
  for await (const c of req) chunks.push(c)
  const raw = Buffer.concat(chunks).toString('utf8')
  Object.defineProperty(req, 'body', { get() { return raw ? JSON.parse(raw) : undefined } })
  handle(req, res)
})
let app, url
before(async () => {
  app = asVercel(defaultHandler)
  await new Promise((r) => app.listen(0, '127.0.0.1', r))
  url = new URL(`http://127.0.0.1:${app.address().port}/api/mcp`)
})
after(() => app.close())

test('the connector says its tools and resources do not change while connected', () => {
  for (const key of [{ state: 'none' }, { state: 'valid', id: 'aaaaaaaaaaaa', tier: null }, { state: 'valid', id: 'bbbbbbbbbbbb', tier: 'founder' }]) {
    const caps = buildServer(key).server.getCapabilities()
    assert.equal(caps.tools.listChanged, false, JSON.stringify(caps))
    assert.equal(caps.resources?.listChanged ?? false, false, JSON.stringify(caps))
    assert.ok(!caps.resources?.subscribe, JSON.stringify(caps))
    assert.ok(!caps.prompts?.listChanged, JSON.stringify(caps))
  }
})

test('a 2026-07-28 app opens no stream on its own, and a listen it asks for closes at once', async () => {
  const client = new Client({ name: 'listen-check', version: '0' }, MODERN)
  await client.connect(new StreamableHTTPClientTransport(url))
  try {
    assert.equal(client.autoOpenedSubscription, undefined)
    const t = Date.now()
    const sub = await client.listen({ toolsListChanged: true, resourcesListChanged: true, promptsListChanged: true })
    assert.deepEqual(sub.honoredFilter, {})
    const how = await Promise.race([sub.closed, new Promise((r) => setTimeout(() => r('still open'), 3000))])
    assert.equal(how, 'graceful')
    assert.ok(Date.now() - t < 3000, `took ${Date.now() - t} ms`)
    // and the connection still answers
    const { tools } = await client.listTools()
    assert.ok(tools.length > 50)
  } finally { await client.close() }
})
