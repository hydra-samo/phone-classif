export type AnyObj = Record<string, any>
const BASE = ''

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const r = await fetch(BASE + path, {
    headers: { 'Content-Type': 'application/json', ...(init?.headers || {}) },
    ...init,
  })
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

export const api = {
  device: () => req<AnyObj>('/api/device'),
  connect: () => req<AnyObj>('/api/device/connect', { method: 'POST' }),
  scanFiles: (max_depth=7) => req<AnyObj>(`/api/scan/files?max_depth=${max_depth}`, { method: 'POST' }),
  scanApps: () => req<AnyObj>('/api/scan/apps', { method: 'POST' }),
  overview: () => req<AnyObj>('/api/overview'),
  files: (params: AnyObj) => {
    const sp = new URLSearchParams()
    Object.entries(params).forEach(([k,v]) => { if(v!==undefined && v!=='' && v!==null) sp.set(k,String(v)) })
    return req<AnyObj>(`/api/files?${sp.toString()}`)
  },
  duplicates: () => req<AnyObj>('/api/files/duplicates'),
  rootClutter: () => req<AnyObj>('/api/files/root-clutter'),
  cleanup: () => req<AnyObj>('/api/files/cleanup-candidates'),
  apps: (params: AnyObj) => {
    const sp = new URLSearchParams()
    Object.entries(params).forEach(([k,v]) => { if(v!==undefined && v!=='' && v!==null) sp.set(k,String(v)) })
    return req<AnyObj>(`/api/apps?${sp.toString()}`)
  },
  actions: (status?: string) => req<AnyObj>(`/api/actions${status?`?status=${encodeURIComponent(status)}`:''}`),
  plan: (body: AnyObj) => req<AnyObj>('/api/actions/plan', { method:'POST', body: JSON.stringify(body) }),
  execute: (id: number) => req<AnyObj>(`/api/actions/${id}/execute`, { method:'POST' }),
}
