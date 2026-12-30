/** 唯一 fetch 封装（阶段 2 起补全 Bearer / problem+json 解析；阶段 0 仅基础形态）。 */
export const API_BASE = '/api/v1'

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
  ) {
    super(message)
    this.name = 'ApiError'
  }
}

export async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...init?.headers },
  })
  if (!res.ok) {
    let code = 'HTTP_ERROR'
    let detail = res.statusText
    try {
      const body = (await res.json()) as { code?: string; detail?: string; title?: string }
      code = body.code ?? code
      detail = body.detail ?? body.title ?? detail
    } catch {
      // 非 JSON 错误体保持默认
    }
    throw new ApiError(res.status, code, detail)
  }
  if (res.status === 204) return undefined as T
  return (await res.json()) as T
}
