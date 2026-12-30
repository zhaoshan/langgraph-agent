import { API_BASE, ApiError, type ProblemBody } from './client'

export interface SSEEnvelope {
  seq: number
  ts: string
  run_id: string
  thread_id: string
  type: string
  data: Record<string, unknown>
}

/** 解析 SSE 文本缓冲：返回完整帧（data JSON）与剩余未完整部分。纯函数便于单测。 */
export function parseSSEBuffer(buffer: string): { events: SSEEnvelope[]; rest: string } {
  const events: SSEEnvelope[] = []
  const blocks = buffer.split('\n\n')
  const rest = blocks.pop() ?? ''
  for (const block of blocks) {
    for (const line of block.split('\n')) {
      if (!line.startsWith('data: ')) continue
      try {
        const parsed = JSON.parse(line.slice(6)) as SSEEnvelope
        events.push(parsed)
      } catch {
        // 非法帧忽略
      }
    }
  }
  return { events, rest }
}

/** POST 并流式解析 SSE（fetch + ReadableStream）；事件逐个回调，支持 AbortSignal。 */
export async function streamSSE(
  path: string,
  body: unknown,
  onEvent: (event: SSEEnvelope) => void,
  options: { method?: string; signal?: AbortSignal } = {},
): Promise<void> {
  const res = await fetch(`${API_BASE}${path}`, {
    method: options.method ?? 'POST',
    headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
    body: body === undefined ? undefined : JSON.stringify(body),
    signal: options.signal,
  })
  if (!res.ok) {
    let problem: ProblemBody = {}
    try {
      problem = (await res.json()) as ProblemBody
    } catch {
      problem = {}
    }
    throw new ApiError(res.status, problem.code ?? 'HTTP_ERROR', problem.detail ?? res.statusText, problem)
  }
  if (!res.body) return
  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  for (;;) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    const { events, rest } = parseSSEBuffer(buffer)
    buffer = rest
    for (const event of events) onEvent(event)
  }
  buffer += decoder.decode()
  const { events } = parseSSEBuffer(buffer + '\n\n')
  for (const event of events) onEvent(event)
}
