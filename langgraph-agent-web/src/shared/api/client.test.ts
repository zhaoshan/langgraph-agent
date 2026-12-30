import { describe, expect, it } from 'vitest'

import { API_BASE, ApiError } from './client'

describe('web api client config', () => {
  it('AC-P2-11: API 基址来自 VITE_API_BASE（默认 /api/v1），错误码可携带 problem 扩展字段', () => {
    expect(API_BASE).toBe('/api/v1')
    const err = new ApiError(409, 'SPEC_HASH_MISMATCH', '草稿冲突', { findings: [] })
    expect(err.status).toBe(409)
    expect(err.code).toBe('SPEC_HASH_MISMATCH')
    expect(err.body.findings).toEqual([])
  })
})
