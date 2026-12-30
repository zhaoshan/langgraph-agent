import { vi } from 'vitest'

export interface MockRoute {
  method: string
  match: string | RegExp
  handler: (url: string, init?: RequestInit) => { status?: number; body?: unknown }
}

function normalize(url: string): string {
  return url.replace(/^https?:\/\/[^/]+/, '')
}

/** 安装 fetch mock：按顺序匹配 method + URL（字符串为包含匹配，RegExp 直接 test）。 */
export function installFetch(routes: MockRoute[]) {
  const calls: Array<{ method: string; url: string; body: unknown }> = []
  const fn = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = normalize(String(input))
    const method = (init?.method ?? 'GET').toUpperCase()
    let parsed: unknown = undefined
    if (typeof init?.body === 'string') {
      try { parsed = JSON.parse(init.body) } catch { parsed = init.body }
    }
    calls.push({ method, url, body: parsed })
    const route = routes.find((r) => {
      if (r.method.toUpperCase() !== method) return false
      return typeof r.match === 'string' ? url.includes(r.match) : r.match.test(url)
    })
    if (!route) {
      return {
        ok: false,
        status: 404,
        statusText: 'Not Found',
        text: async () => JSON.stringify({ code: 'NOT_FOUND', detail: `no mock: ${method} ${url}` }),
        json: async () => ({ code: 'NOT_FOUND', detail: `no mock: ${method} ${url}` }),
      } as unknown as Response
    }
    const res = route.handler(url, init)
    const status = res.status ?? 200
    const text = JSON.stringify(res.body ?? {})
    return {
      ok: status >= 200 && status < 300,
      status,
      statusText: status >= 400 ? 'Error' : 'OK',
      text: async () => text,
      json: async () => res.body ?? {},
    } as unknown as Response
  })
  vi.stubGlobal('fetch', fn)
  return { fn, calls }
}
