/** 唯一 fetch 封装：BASE、problem+json 解析、错误码、请求方法。 */
export const API_BASE: string = import.meta.env.VITE_API_BASE ?? '/api/v1'

export interface ProblemBody {
  type?: string
  title?: string
  status?: number
  detail?: string
  code?: string
  errors?: Array<{ field: string; code: string; message: string }>
  findings?: Array<{ severity: string; code: string; path: string; message: string }>
  [key: string]: unknown
}

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
    public body: ProblemBody = {},
  ) {
    super(message)
    this.name = 'ApiError'
  }
}

async function parseError(res: Response): Promise<ApiError> {
  let body: ProblemBody = {}
  try {
    body = (await res.json()) as ProblemBody
  } catch {
    body = {}
  }
  const code = body.code ?? 'HTTP_ERROR'
  const detail = body.detail ?? body.title ?? res.statusText
  return new ApiError(res.status, code, detail, body)
}

export async function apiRequest<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...init.headers },
  })
  if (!res.ok) throw await parseError(res)
  if (res.status === 204) return undefined as T
  const text = await res.text()
  return (text ? JSON.parse(text) : undefined) as T
}

export const apiGet = <T>(path: string) => apiRequest<T>(path)
export const apiPost = <T>(path: string, body?: unknown) =>
  apiRequest<T>(path, { method: 'POST', body: body === undefined ? undefined : JSON.stringify(body) })
export const apiPut = <T>(path: string, body?: unknown, headers?: Record<string, string>) =>
  apiRequest<T>(path, {
    method: 'PUT',
    body: body === undefined ? undefined : JSON.stringify(body),
    headers,
  })
export const apiDelete = <T>(path: string) => apiRequest<T>(path, { method: 'DELETE' })
