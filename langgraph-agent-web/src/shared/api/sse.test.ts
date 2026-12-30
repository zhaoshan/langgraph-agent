import { describe, expect, it } from 'vitest'

import { parseSSEBuffer } from './sse'

describe('parseSSEBuffer', () => {
  it('解析完整 SSE 帧并保留未完成缓冲', () => {
    const env = { seq: 1, ts: 't', run_id: 'run_1', thread_id: 'thr_1', type: 'run.created', data: {} }
    const buffer = `id: 1\nevent: run.created\ndata: ${JSON.stringify(env)}\n\nid: 2\nevent: message.delta\ndata: {"seq":2`
    const { events, rest } = parseSSEBuffer(buffer)
    expect(events).toHaveLength(1)
    expect(events[0].type).toBe('run.created')
    expect(rest).toContain('"seq":2')
  })

  it('忽略非法 JSON 帧', () => {
    const { events } = parseSSEBuffer('data: not-json\n\n')
    expect(events).toEqual([])
  })
})
