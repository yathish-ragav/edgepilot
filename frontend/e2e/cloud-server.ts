// Loopback HTTPS harness for the real gateway and the built frontend.
import { readFile } from 'node:fs/promises'
import { createServer } from 'node:https'
import { extname, resolve, sep } from 'node:path'
import { Readable } from 'node:stream'
import type { ReadableStream } from 'node:stream/web'
import gateway from '../api/proxy.ts'

const origin = new URL(process.env.EDGEPILOT_PUBLIC_ORIGIN ?? '')
if (origin.hostname !== '127.0.0.1' || origin.protocol !== 'https:') {
  throw new Error('The cloud browser harness requires a loopback HTTPS origin')
}
const root = resolve('dist')
const files: Record<string, string> = {
  '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css',
  '.json': 'application/json', '.svg': 'image/svg+xml', '.woff2': 'font/woff2',
}
const config = JSON.parse(await readFile('vercel.json', 'utf8'))
const securityHeaders = Object.fromEntries(
  config.headers[0].headers.map(({ key, value }: { key: string; value: string }) => [key, value]),
)
const server = createServer({
  cert: await readFile(process.env.CONSOLE_TEST_CERT!),
  key: await readFile(process.env.CONSOLE_TEST_KEY!),
}, async (req, res) => {
  const url = new URL(req.url ?? '/', origin)
  for (const [key, value] of Object.entries(securityHeaders)) res.setHeader(key, value)
  try {
    if (url.pathname === '/__archive') {
      if (!process.env.EDGEPILOT_ARCHIVE_BEARER ||
          req.headers.authorization !== `Bearer ${process.env.EDGEPILOT_ARCHIVE_BEARER}`) {
        res.writeHead(403).end()
        return
      }
      res.end(await readFile(process.env.CONSOLE_TEST_ARCHIVE!))
    } else if (url.pathname.startsWith('/api/')) {
      if (url.pathname.startsWith('/api/v1/')) {
        url.searchParams.append('edgepilot_route', url.pathname.slice('/api/v1/'.length))
        url.pathname = '/api/proxy'
      }
      const headers = new Headers()
      for (const [key, value] of Object.entries(req.headers)) {
        if (Array.isArray(value)) value.forEach(item => headers.append(key, item))
        else if (value) headers.set(key, value)
      }
      const init = {
        method: req.method,
        headers,
        duplex: 'half',
        body: req.method === 'POST' ? Readable.toWeb(req) : undefined,
      } as RequestInit
      const response = await gateway.fetch(new Request(url, init))
      res.statusCode = response.status
      for (const [key, value] of response.headers) if (key !== 'set-cookie') res.setHeader(key, value)
      const cookies = response.headers.getSetCookie()
      if (cookies.length) res.setHeader('Set-Cookie', cookies)
      if (response.body) Readable.fromWeb(response.body as ReadableStream).pipe(res)
      else res.end()
    } else {
      const path = resolve(root, '.' + decodeURIComponent(url.pathname))
      if (path !== root && !path.startsWith(root + sep)) {
        res.writeHead(404).end()
        return
      }
      const file = extname(path) ? path : resolve(root, 'index.html')
      res.setHeader('Content-Type', files[extname(file)] ?? 'application/octet-stream')
      res.end(await readFile(file))
    }
  } catch {
    res.writeHead(500).end()
  }
})
server.listen(Number(origin.port), origin.hostname)
