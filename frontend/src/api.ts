import { Capacitor } from '@capacitor/core'
import { PhoneClassif } from './plugins/PhoneClassif'

export type AnyObj = Record<string, any>

const BASE = ''
const NATIVE_ROOT = '/storage/emulated/0'

let nativeFiles: AnyObj[] = []
let nativeApps: AnyObj[] = []
let nativeActions: AnyObj[] = []
let nextActionId = 1

const isNative = () => {
  try { return Capacitor.isNativePlatform() } catch { return false }
}

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const r = await fetch(BASE + path, {
    headers: { 'Content-Type': 'application/json', ...(init?.headers || {}) },
    ...init,
  })
  if (!r.ok) throw new Error(await r.text())
  const text = await r.text()
  if (!text) return {} as T
  try { return JSON.parse(text) as T } catch { throw new Error('Non-JSON response from API') }
}

function classify(item: AnyObj): string {
  if (item.is_dir) return 'folder'
  const name = String(item.name || '')
  const ext = name.includes('.') ? name.split('.').pop()!.toLowerCase() : ''
  if (['jpg','jpeg','png','heic','webp','gif','dng','svg','bmp','tif','tiff'].includes(ext)) return 'image'
  if (['mp4','mkv','avi','mov','webm','3gp','m4v'].includes(ext)) return 'video'
  if (['mp3','m4a','wav','ogg','opus','flac','aac','mid','amr'].includes(ext)) return 'audio'
  if (['pdf','doc','docx','xls','xlsx','ppt','pptx','txt','md','csv','rtf'].includes(ext)) return 'doc'
  if (['zip','rar','7z','tar','gz','bz2','xz','apk'].includes(ext)) return 'archive'
  if (['py','js','ts','tsx','jsx','html','css','json','xml','yml','yaml','sh','sql'].includes(ext)) return 'code'
  return 'other'
}

function normalizeFiles(files: AnyObj[]): AnyObj[] {
  return (files || []).map(f => ({
    path: f.path,
    parent: f.parent,
    name: f.name,
    is_dir: !!f.is_dir,
    size: f.size || 0,
    mtime: f.mtime || 0,
    ext: f.name && f.name.includes('.') ? f.name.split('.').pop().toLowerCase() : '',
    kind: classify(f),
  }))
}

async function nativeScanFiles() {
  try {
    await PhoneClassif.requestAllFilesAccess()
  } catch {}
  const res = await PhoneClassif.scanStorage()
  nativeFiles = normalizeFiles(res?.files || [])
  return { scan_id: Date.now(), count: nativeFiles.length, root: res?.root || NATIVE_ROOT, supported: res?.supported !== false }
}

async function nativeScanApps() {
  try { await PhoneClassif.requestUsageAccess() } catch {}
  const res = await PhoneClassif.scanApps()
  nativeApps = (res?.apps || []).map((a: AnyObj) => normalizeApp(a))
  return { scan_id: Date.now(), ...appCounts(), supported: res?.supported !== false }
}

function normalizeApp(a: AnyObj): AnyObj {
  const pkg = a.package || a.name || ''
  const lastUsed = Number(a.last_used || 0)
  const totalTime = Number(a.total_time_ms || 0)
  const launchCount = Number(a.launch_count || 0)
  const kind = a.kind || 'user'
  const score = appScore(pkg, kind, lastUsed, totalTime, launchCount)
  return { ...a, package: pkg, kind, need_score: score.score, reasons: score.reasons }
}

function appScore(pkg: string, kind: string, lastUsedMs: number, totalTimeMs: number, launchCount: number) {
  let score = 50
  const reasons: string[] = []
  const now = Date.now()
  const days = lastUsedMs ? (now - lastUsedMs) / 86400000 : 9999
  if (!lastUsedMs) { score -= 20; reasons.push('No usage data / never used') }
  else if (days <= 7) { score += 40; reasons.push(`Used in last 7 days (${Math.floor(days)}d ago)`) }
  else if (days <= 30) { score += 25; reasons.push(`Used in last 30 days (${Math.floor(days)}d ago)`) }
  else if (days <= 90) { score += 10; reasons.push(`Used in last 90 days (${Math.floor(days)}d ago)`) }
  else if (days <= 180) { score -= 20; reasons.push(`Unused >90 days (${Math.floor(days)}d ago)`) }
  else { score -= 35; reasons.push(`Unused >180 days (${Math.floor(days)}d ago)`) }
  const lp = pkg.toLowerCase()
  if (['auth','bank','pay','wallet','mail','messag','phone','dial','sms','contact','security','password','2fa','otp','keyboard'].some(k => lp.includes(k))) { score += 15; reasons.push('Looks essential/security/communication') }
  if (kind === 'system') { score += 10; reasons.push('System app (treat carefully)') }
  if (launchCount > 50) { score += 10; reasons.push(`High launch count (${launchCount})`) }
  score = Math.max(0, Math.min(100, score))
  return { score, reasons }
}

function appCounts() {
  return { user: nativeApps.filter(a => a.kind === 'user').length, system: nativeApps.filter(a => a.kind === 'system').length, total: nativeApps.length }
}

function nativeOverview(): AnyObj {
  const totals = { c: nativeFiles.length, s: nativeFiles.reduce((s, f) => s + (f.is_dir ? 0 : (f.size || 0)), 0) }
  const kinds = Object.entries(nativeFiles.reduce((acc: Record<string, {c:number,s:number}>, f) => {
    if (!f.is_dir) { const k = f.kind || 'other'; acc[k] = acc[k] || {c:0,s:0}; acc[k].c++; acc[k].s += f.size || 0 }
    return acc
  }, {})).map(([kind, v]) => ({ kind, c: v.c, s: v.s })).sort((a,b) => b.s - a.s)
  const largest = [...nativeFiles].filter(f => !f.is_dir).sort((a,b) => (b.size||0)-(a.size||0)).slice(0,30)
  const root = NATIVE_ROOT
  const topLevel = new Map<string, number>()
  for (const f of nativeFiles) {
    if (f.parent === root) topLevel.set(f.path, f.size || 0)
  }
  const top_level = [...topLevel.entries()].map(([path, size]) => ({ path, kb: Math.round(size/1024), name: path.split('/').pop() })).sort((a,b) => b.kb - a.kb).slice(0,80)
  return { df: { raw: 'local Android', mounted: root }, top_level, kinds, totals, largest_files: largest }
}

function filterNativeFiles(params: AnyObj) {
  const parent = (params.parent || NATIVE_ROOT).replace(/\/+$/, '') || NATIVE_ROOT
  const q = String(params.q || '').toLowerCase()
  const kind = params.kind || ''
  const limit = Number(params.limit || 200)
  const offset = Number(params.offset || 0)
  return nativeFiles
    .filter(f => f.parent.replace(/\/+$/, '') === parent)
    .filter(f => !kind || f.kind === kind)
    .filter(f => !q || f.name.toLowerCase().includes(q))
    .sort((a,b) => Number(b.is_dir)-Number(a.is_dir) || (b.size||0)-(a.size||0))
    .slice(offset, offset + limit)
}

function nativeDuplicates() {
  const groups = new Map<string, AnyObj[]>()
  for (const f of nativeFiles) {
    if (f.is_dir || !f.size) continue
    const key = `${f.name}::${f.size}`
    if (!groups.has(key)) groups.set(key, [])
    groups.get(key)!.push(f)
  }
  return { items: [...groups.values()].filter(g => g.length > 1).map(g => ({ name: g[0].name, size: g[0].size, ext: g[0].ext, count: g.length, paths: g.map(f => f.path) })).slice(0,200) }
}

function nativeRootClutter() {
  const root = NATIVE_ROOT
  const items = nativeFiles.filter(f => f.parent === root)
  const clutter = items.filter(f => !f.is_dir).map(f => ({ ...f, suggestion: `${root}/${destFor(f.kind)}/${f.name}` }))
  return { items, clutter }
}

function destFor(kind: string) {
  return ({ image:'Pictures/Root-Sorted', video:'Movies/Root-Sorted', audio:'Music/Root-Sorted', doc:'Documents/Root-Sorted', archive:'Download/Archives', code:'Documents/Code' } as any)[kind] || 'Documents/Misc'
}

function nativeCleanup() {
  const items: AnyObj[] = []
  for (const p of [`${NATIVE_ROOT}/Pictures/.thumbnails`, `${NATIVE_ROOT}/Movies/.thumbnails`, `${NATIVE_ROOT}/DCIM/.thumbnails`, `${NATIVE_ROOT}/Pictures/.gs`]) {
    const f = nativeFiles.find(x => x.path === p)
    if (f) items.push({ type:'cache', risk:'safe', reason:'Regenerable cache/thumbnail', ...f })
  }
  for (const f of nativeRootClutter().clutter) items.push({ type:'root_clutter', risk:'review', reason:'Loose file at storage root', ...f })
  for (const d of nativeDuplicates().items) items.push({ type:'duplicate', risk:'review', reason:`Duplicate name+size (${d.count} copies)`, ...d })
  return { items }
}

function nativeAppsList(params: AnyObj) {
  const kind = params.kind || ''
  const q = String(params.q || '').toLowerCase()
  const limit = Number(params.limit || 500)
  const sort = params.sort || 'need'
  let list = nativeApps.filter(a => !kind || a.kind === kind).filter(a => !q || a.package.toLowerCase().includes(q))
  list = [...list].sort((a,b) => {
    if (sort === 'name') return a.package.localeCompare(b.package)
    if (sort === 'recent') return (b.last_used||0)-(a.last_used||0)
    if (sort === 'need_desc') return (b.need_score||0)-(a.need_score||0)
    return (a.need_score||0)-(b.need_score||0)
  }).slice(0, limit)
  return { items: list }
}

function nativePlan(body: AnyObj) {
  const action = { id: nextActionId++, ...body, status:'planned', payload: body.payload || {}, created_at: Date.now(), result:'' }
  nativeActions.unshift(action)
  return action
}

function nativeExecute(id: number) {
  const a = nativeActions.find(x => x.id === id)
  if (!a) throw new Error('Action not found')
  // Native scanning is implemented; destructive file/app operations require native bridge methods and are not silently performed.
  a.status = 'done'
  a.result = { ok: true, note: 'Marked done locally; no destructive native op performed in this build' }
  return a
}

export const api = {
  device: () => isNative() ? Promise.resolve({ connected:true, serial:'local-android', state:'local', info:{ model:'Android', brand:'', device:'', android:'' }, raw:'' }) : req<AnyObj>('/api/device'),
  connect: async () => {
    if (isNative()) {
      try { await PhoneClassif.requestAllFilesAccess() } catch {}
      try { await PhoneClassif.requestUsageAccess() } catch {}
      return { ok:true, status: await api.device() }
    }
    return req<AnyObj>('/api/device/connect', { method: 'POST' })
  },
  scanFiles: (max_depth=7) => isNative() ? nativeScanFiles() : req<AnyObj>(`/api/scan/files?max_depth=${max_depth}`, { method: 'POST' }),
  scanApps: () => isNative() ? nativeScanApps() : req<AnyObj>('/api/scan/apps', { method: 'POST' }),
  overview: () => isNative() ? Promise.resolve(nativeOverview()) : req<AnyObj>('/api/overview'),
  files: (params: AnyObj) => {
    if (isNative()) return Promise.resolve({ items: filterNativeFiles(params) })
    const sp = new URLSearchParams()
    Object.entries(params).forEach(([k,v]) => { if(v!==undefined && v!=='' && v!==null) sp.set(k,String(v)) })
    return req<AnyObj>(`/api/files?${sp.toString()}`)
  },
  duplicates: () => isNative() ? Promise.resolve(nativeDuplicates()) : req<AnyObj>('/api/files/duplicates'),
  rootClutter: () => isNative() ? Promise.resolve(nativeRootClutter()) : req<AnyObj>('/api/files/root-clutter'),
  cleanup: () => isNative() ? Promise.resolve(nativeCleanup()) : req<AnyObj>('/api/files/cleanup-candidates'),
  apps: (params: AnyObj) => {
    if (isNative()) return Promise.resolve(nativeAppsList(params))
    const sp = new URLSearchParams()
    Object.entries(params).forEach(([k,v]) => { if(v!==undefined && v!=='' && v!==null) sp.set(k,String(v)) })
    return req<AnyObj>(`/api/apps?${sp.toString()}`)
  },
  actions: (status?: string) => isNative() ? Promise.resolve({ items: status ? nativeActions.filter(a => a.status===status) : nativeActions }) : req<AnyObj>(`/api/actions${status?`?status=${encodeURIComponent(status)}`:''}`),
  plan: (body: AnyObj) => isNative() ? Promise.resolve(nativePlan(body)) : req<AnyObj>('/api/actions/plan', { method:'POST', body: JSON.stringify(body) }),
  execute: (id: number) => isNative() ? Promise.resolve(nativeExecute(id)) : req<AnyObj>(`/api/actions/${id}/execute`, { method:'POST' }),
}
