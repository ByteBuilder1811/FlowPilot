export class ApiError extends Error {
  status: number; code: string; detail: any
  constructor(status: number, detail: any) {
    super(typeof detail === 'string' ? detail : detail?.message || `HTTP ${status}`)
    this.status = status; this.code = detail?.code || 'error'; this.detail = detail
  }
}

export type AuthStatus = { mode: 'local' | 'users'; has_users: boolean; user: { id: string; email: string; name: string; role: string } | null; csrf: string | null }
export const authStatus = () => fetch('/api/auth/status').then(r => { if (!r.ok) throw new Error(`HTTP ${r.status}`); return r.json() as Promise<AuthStatus> })

/** Headers a write needs: the local admin token in single-user mode, the signed-in user's CSRF token in team mode. */
let writePromise: Promise<Record<string, string>> | null = null
const writeHeaders = () => (writePromise ??= (async (): Promise<Record<string, string>> => {
  const s = await authStatus()
  if (s.mode === 'users') return s.csrf ? { 'X-FlowPilot-CSRF': s.csrf } : {}
  return { 'X-FlowPilot-Token': (await (await fetch('/api/session')).json()).token as string }
})().catch(e => { writePromise = null; throw e }))

async function req<T>(method: string, path: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = {}
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  if (method !== 'GET' && path !== '/api/auth/login') Object.assign(headers, await writeHeaders())
  const r = await fetch(path, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) })
  const text = await r.text()
  const data = text ? JSON.parse(text) : null
  if (!r.ok) {
    if (data?.detail?.code === 'login_required') window.dispatchEvent(new Event('fp-signed-out'))   // session expired
    throw new ApiError(r.status, data?.detail ?? data)
  }
  return data as T
}

export const api = {
  get: <T = any>(p: string) => req<T>('GET', p),
  post: <T = any>(p: string, b: unknown = {}) => req<T>('POST', p, b),
  put: <T = any>(p: string, b: unknown) => req<T>('PUT', p, b),
  patch: <T = any>(p: string, b: unknown) => req<T>('PATCH', p, b),
  del: <T = any>(p: string) => req<T>('DELETE', p),
}
export const TERMINAL = ['succeeded', 'failed', 'cancelled', 'timed_out']
