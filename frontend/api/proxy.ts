const API_LIMIT = 256 * 1024
const DEMO_LIMIT = 2048
const RESPONSE_LIMIT = 4_000_000
const noStore = {
  'Cache-Control': 'private, no-store',
  'CDN-Cache-Control': 'no-store',
  'Vercel-CDN-Cache-Control': 'no-store',
  'X-Content-Type-Options': 'nosniff',
}

const reads = /^(?:health|readiness|session|(?:demo\/)?policies|runs|(?:demo\/)?runs\/[a-f0-9-]{36}(?:\/result)?|artifacts\/(?:benchmark|training(?:\/[a-z0-9-]+)?))$/
const writes = /^(?:session\/(?:login|logout)|scenarios\/validate|runs|demo\/(?:runs|validate))$/

function problem(status: number, code: string, message: string) {
  return Response.json({ error: { code, message } }, { status, headers: noStore })
}

async function readBounded(stream: ReadableStream<Uint8Array> | null, limit: number) {
  if (!stream) return undefined
  const chunks: Uint8Array[] = []
  const reader = stream.getReader()
  let size = 0
  for (;;) {
    const { value, done } = await reader.read()
    if (done) return Buffer.concat(chunks, size)
    size += value.byteLength
    if (size > limit) {
      void reader.cancel().catch(() => {})
      throw new RangeError('Body limit exceeded')
    }
    chunks.push(value)
  }
}

async function proxy(request: Request): Promise<Response> {
  const { EDGEPILOT_BACKEND_URL, EDGEPILOT_PUBLIC_ORIGIN, EDGEPILOT_GATEWAY_SECRET, VERCEL_ENV } = process.env
  if (VERCEL_ENV !== 'production' || !EDGEPILOT_BACKEND_URL ||
      !EDGEPILOT_PUBLIC_ORIGIN || !/^[a-f0-9]{64}$/.test(EDGEPILOT_GATEWAY_SECRET ?? '')) {
    return problem(503, 'proxy_unavailable', 'The production API is unavailable on this deployment.')
  }
  const incoming = new URL(request.url)
  if (incoming.origin !== EDGEPILOT_PUBLIC_ORIGIN) {
    return problem(403, 'invalid_origin', 'Use the canonical EdgePilot domain.')
  }
  const routes = incoming.searchParams.getAll('edgepilot_route')
  const route = incoming.pathname.startsWith('/api/v1/')
    ? incoming.pathname.slice('/api/v1/'.length)
    : incoming.pathname === '/api/proxy' && routes.length === 1 ? routes[0] : ''
  const method = request.method
  if (!(method === 'GET' && reads.test(route) || method === 'POST' && writes.test(route))) {
    return problem(404, 'route_not_found', 'API route was not found.')
  }
  const origin = request.headers.get('origin')
  if (method === 'POST' && origin !== EDGEPILOT_PUBLIC_ORIGIN) {
    return problem(403, 'invalid_origin', 'Expected the configured HTTPS origin.')
  }

  const headers = new Headers({ 'X-EdgePilot-Gateway': EDGEPILOT_GATEWAY_SECRET! })
  for (const name of ['cookie', 'content-type', 'origin']) {
    const value = request.headers.get(name)
    if (value) headers.set(name, value)
  }

  let body
  if (method === 'POST') {
    if (headers.get('content-type')?.split(';')[0].trim().toLowerCase() !== 'application/json') {
      return problem(415, 'unsupported_media_type', 'Expected application/json.')
    }
    try {
      body = await readBounded(request.body, route.startsWith('demo/') ? DEMO_LIMIT : API_LIMIT)
    } catch {
      return problem(413, 'request_too_large', 'Request body is unavailable or exceeds its limit.')
    }
  }

  try {
    const backend = new URL(EDGEPILOT_BACKEND_URL)
    if (backend.protocol !== 'https:' || backend.origin !== EDGEPILOT_BACKEND_URL) {
      throw new Error('Invalid backend origin')
    }
    const target = new URL(`/api/v1/${route}`, backend)
    if (route === 'runs' && method === 'GET') {
      for (const key of ['limit', 'offset']) {
        const value = incoming.searchParams.get(key)
        if (value !== null) target.searchParams.set(key, value)
      }
    }
    const upstream = await fetch(target, {
      method, headers, body, redirect: 'error', cache: 'no-store',
      signal: AbortSignal.timeout(9_000),
    })
    const output = new Headers(noStore)
    for (const cookie of upstream.headers.getSetCookie()) output.append('Set-Cookie', cookie)
    const type = upstream.headers.get('content-type')
    if (type) output.set('Content-Type', type)
    const payload = await readBounded(upstream.body, RESPONSE_LIMIT)
    return new Response(payload, { status: upstream.status, headers: output })
  } catch {
    return problem(502, 'upstream_unavailable', 'The simulation API could not complete the request.')
  }
}

export default { fetch: proxy }
