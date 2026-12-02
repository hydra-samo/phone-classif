import { useEffect, useMemo, useState } from 'react'
import { api } from './api'

type Tab = 'overview' | 'files' | 'cleanup' | 'apps' | 'actions'
const TABS: {id:Tab; label:string}[] = [
  {id:'overview', label:'Overview'},
  {id:'files', label:'Files'},
  {id:'cleanup', label:'Cleanup'},
  {id:'apps', label:'Apps'},
  {id:'actions', label:'Actions'},
]

function fmtBytes(n: number) {
  if (!n || n < 0) return '0 B'
  const u = ['B','KB','MB','GB','TB']
  let i = 0; let v = n
  while (v >= 1024 && i < u.length-1) { v/=1024; i++ }
  return `${v.toFixed(v>=10||i===0?0:1)} ${u[i]}`
}
function fmtKB(kb: number) { return fmtBytes(kb*1024) }
function fmtDate(ms: number) { if (!ms) return '—'; const d = new Date(ms>1e12?ms:ms*1000); return d.toLocaleString() }
function scoreClass(s: number) { return s < 35 ? 'low' : s < 65 ? 'mid' : 'high' }

export default function App() {
  const [tab, setTab] = useState<Tab>('overview')
  const [device, setDevice] = useState<any>(null)
  const [busy, setBusy] = useState('')
  const [err, setErr] = useState('')
  const [overview, setOverview] = useState<any>(null)
  const [files, setFiles] = useState<any[]>([])
  const [parent, setParent] = useState('/storage/emulated/0')
  const [q, setQ] = useState('')
  const [kind, setKind] = useState('')
  const [dups, setDups] = useState<any[]>([])
  const [clutter, setClutter] = useState<any>(null)
  const [cleanup, setCleanup] = useState<any[]>([])
  const [apps, setApps] = useState<any[]>([])
  const [appKind, setAppKind] = useState('user')
  const [appSort, setAppSort] = useState('need')
  const [appQ, setAppQ] = useState('')
  const [actions, setActions] = useState<any[]>([])

  async function run(label: string, fn: () => Promise<void>) {
    setErr(''); setBusy(label)
    try { await fn() } catch(e:any) { setErr(e.message || String(e)) } finally { setBusy('') }
  }

  const refreshDevice = () => run('device', async () => setDevice(await api.device()))
  const refreshOverview = () => run('overview', async () => setOverview(await api.overview()))
  const refreshFiles = () => run('files', async () => setFiles((await api.files({parent, kind, q, limit: 200})).items || []))
  const refreshCleanup = () => run('cleanup', async () => {
    const [d,c,cc] = await Promise.all([api.duplicates(), api.rootClutter(), api.cleanup()])
    setDups(d.items||[]); setClutter(c); setCleanup(cc.items||[])
  })
  const refreshApps = () => run('apps', async () => setApps((await api.apps({kind: appKind, sort: appSort, q: appQ, limit: 500})).items || []))
  const refreshActions = () => run('actions', async () => setActions((await api.actions()).items || []))

  useEffect(() => { refreshDevice() }, [])
  useEffect(() => { if (tab==='overview') refreshOverview(); if (tab==='files') refreshFiles(); if (tab==='cleanup') refreshCleanup(); if (tab==='apps') refreshApps(); if (tab==='actions') refreshActions() }, [tab])

  async function doScanFiles() { await run('scan files', async () => { await api.scanFiles(7); await refreshOverview(); await refreshFiles(); await refreshCleanup() }) }
  async function doScanApps() { await run('scan apps', async () => { await api.scanApps(); await refreshApps() }) }
  async function plan(body:any) { await run('plan', async () => { await api.plan(body); await refreshActions(); setTab('actions') }) }
  async function exec(id:number) { await run('execute', async () => { await api.execute(id); await refreshActions(); await refreshOverview() }) }

  const connected = !!device?.connected
  const totals = overview?.totals || {}
  const kinds = overview?.kinds || []

  return <div className="app">
    <div className="topbar">
      <div className="brand">Phone Command Center <small>MVP1-5 local console</small></div>
      <div className="row">
        <span className={`pill ${connected?'ok':'bad'}`}>{connected ? `Connected: ${device?.serial}` : 'Disconnected'}</span>
        <button className="btn" onClick={() => run('connect', async()=>{ await api.connect(); await refreshDevice() })}>Connect</button>
        <button className="btn" onClick={refreshDevice}>Refresh</button>
      </div>
    </div>
    <div className="layout">
      <aside className="sidebar">
        {TABS.map(t => <button key={t.id} className={`navbtn ${tab===t.id?'active':''}`} onClick={()=>setTab(t.id)}>{t.label}</button>)}
        <div style={{marginTop:14}} className="muted mono">LAN: http://&lt;pc-ip&gt;:8787<br/>API: /api/*</div>
      </aside>
      <main className="main">
        {err && <div className="card" style={{borderColor:'#6a3030', marginBottom:14}}><strong style={{color:'var(--danger)'}}>Error</strong><div className="mono" style={{marginTop:6}}>{err}</div></div>}
        {busy && <div className="muted" style={{marginBottom:12}}>Working: {busy}…</div>}

        {tab==='overview' && <div className="grid" style={{gap:14}}>
          <div className="section-title">
            <h2>Overview</h2>
            <div className="row">
              <button className="btn primary" onClick={doScanFiles} disabled={!connected}>Scan Files</button>
              <button className="btn" onClick={doScanApps} disabled={!connected}>Scan Apps</button>
              <button className="btn" onClick={refreshOverview}>Refresh</button>
            </div>
          </div>
          <div className="grid cards">
            <div className="card"><h3>Device</h3><div className="big">{device?.info?.model || '—'}</div><div className="muted">{device?.info?.brand} {device?.info?.android ? `Android ${device.info.android}`:''}</div></div>
            <div className="card"><h3>Storage Used</h3><div className="big">{overview?.df?.used || '—'}</div><div className="muted">{overview?.df?.size ? `of ${overview.df.size} (${overview.df.use_pct})` : 'Scan or refresh'}</div></div>
            <div className="card"><h3>Indexed Files</h3><div className="big">{totals.c ?? '—'}</div><div className="muted">{fmtBytes(totals.s || 0)} total</div></div>
            <div className="card"><h3>Connection</h3><div className="big">{connected?'Online':'Offline'}</div><div className="muted mono">{device?.serial}</div></div>
          </div>
          <div className="split">
            <div className="card">
              <h3>Top-level storage</h3>
              <div className="list">
                {(overview?.top_level||[]).slice(0,12).map((x:any)=><div key={x.path} className="item"><div><div>{x.name}</div><div className="muted mono">{x.path}</div></div><div><strong>{fmtKB(x.kb)}</strong></div></div>)}
                {!overview && <div className="muted">No data yet. Connect device and click Scan Files.</div>}
              </div>
            </div>
            <div className="card">
              <h3>By type</h3>
              <div className="list">
                {kinds.map((k:any)=><div key={k.kind} className="item"><div>{k.kind}</div><div className="muted">{k.c} files · {fmtBytes(k.s||0)}</div></div>)}
              </div>
            </div>
          </div>
          <div className="card">
            <h3>Largest files</h3>
            <div className="table-wrap"><table><thead><tr><th>Name</th><th>Kind</th><th>Size</th><th>Path</th></tr></thead><tbody>
              {(overview?.largest_files||[]).map((f:any)=><tr key={f.path}><td>{f.name}</td><td>{f.kind}</td><td>{fmtBytes(f.size||0)}</td><td className="mono">{f.path}</td></tr>)}
            </tbody></table></div>
          </div>
        </div>}

        {tab==='files' && <div className="grid" style={{gap:14}}>
          <div className="section-title">
            <h2>Files</h2>
            <div className="row">
              <input type="text" value={parent} onChange={e=>setParent(e.target.value)} style={{minWidth:280}} />
              <select value={kind} onChange={e=>setKind(e.target.value)}><option value="">All kinds</option>{['folder','project','image','video','audio','doc','archive','code','other'].map(k=><option key={k} value={k}>{k}</option>)}</select>
              <input type="text" placeholder="search name" value={q} onChange={e=>setQ(e.target.value)} />
              <button className="btn primary" onClick={refreshFiles}>Browse</button>
            </div>
          </div>
          <div className="card">
            <div className="table-wrap"><table><thead><tr><th>Name</th><th>Kind</th><th>Size</th><th>Modified</th><th>Action</th></tr></thead><tbody>
              {files.map((f:any)=><tr key={f.path}>
                <td>{f.is_dir ? <button className="btn" style={{padding:'2px 8px'}} onClick={()=>{setParent(f.path); setTimeout(refreshFiles,0)}}>{f.name}/</button> : f.name}<div className="muted mono">{f.path}</div></td>
                <td>{f.kind}</td><td>{f.is_dir?'—':fmtBytes(f.size||0)}</td><td>{fmtDate(f.mtime)}</td>
                <td className="row">
                  {!f.is_dir && <button className="btn" onClick={()=>plan({action_type:'quarantine', target:f.path, risk:'review', payload:{reason:'manual quarantine'}})}>Quarantine</button>}
                </td>
              </tr>)}
              {!files.length && <tr><td colSpan={5} className="muted">No indexed files. Run Scan Files from Overview.</td></tr>}
            </tbody></table></div>
          </div>
        </div>}

        {tab==='cleanup' && <div className="grid" style={{gap:14}}>
          <div className="section-title"><h2>Cleanup & Sorting</h2><div className="row"><button className="btn primary" onClick={refreshCleanup}>Refresh</button></div></div>
          <div className="split">
            <div className="card">
              <h3>Cleanup candidates</h3>
              <div className="list">
                {cleanup.slice(0,80).map((c:any,i:number)=><div key={i} className="item">
                  <div style={{minWidth:0}}>
                    <div><strong>{c.type}</strong> <span className={`risk-${c.risk}`}>[{c.risk}]</span></div>
                    <div className="muted">{c.reason}</div>
                    <div className="mono">{c.path || (c.paths||[]).join(', ')}</div>
                  </div>
                  <div className="row">
                    {c.size ? <span className="muted">{fmtBytes(c.size)}</span> : null}
                    {c.path && <button className="btn" onClick={()=>plan({action_type:'quarantine', target:c.path, risk:c.risk, payload:{reason:c.reason}})}>Queue</button>}
                  </div>
                </div>)}
                {!cleanup.length && <div className="muted">No candidates. Scan files first.</div>}
              </div>
            </div>
            <div className="card">
              <h3>Root clutter</h3>
              <div className="list">
                {(clutter?.clutter||[]).slice(0,60).map((c:any)=><div key={c.path} className="item">
                  <div style={{minWidth:0}}><div>{c.name}</div><div className="muted mono">{c.path}</div><div className="muted">→ {c.suggestion}</div></div>
                  <div className="row">
                    <button className="btn" onClick={()=>plan({action_type:'move', target:c.path, risk:'review', payload:{dst:c.suggestion}})}>Move</button>
                  </div>
                </div>)}
              </div>
              <h3 style={{marginTop:18}}>Duplicates (name+size heuristic)</h3>
              <div className="list">
                {dups.slice(0,40).map((d:any,i:number)=><div key={i} className="item">
                  <div style={{minWidth:0}}><div>{d.name} <span className="muted">({d.count} copies)</span></div><div className="mono">{(d.paths||[]).slice(0,3).join(' | ')}</div></div>
                  <div className="muted">{fmtBytes(d.size||0)}</div>
                </div>)}
              </div>
            </div>
          </div>
        </div>}

        {tab==='apps' && <div className="grid" style={{gap:14}}>
          <div className="section-title">
            <h2>Apps</h2>
            <div className="row">
              <select value={appKind} onChange={e=>setAppKind(e.target.value)}><option value="user">User</option><option value="system">System</option><option value="">All</option></select>
              <select value={appSort} onChange={e=>setAppSort(e.target.value)}><option value="need">Need score (low first)</option><option value="need_desc">Need score (high first)</option><option value="recent">Recently used</option><option value="name">Name</option></select>
              <input type="text" placeholder="search package" value={appQ} onChange={e=>setAppQ(e.target.value)} />
              <button className="btn primary" onClick={refreshApps}>Refresh</button>
              <button className="btn" onClick={doScanApps} disabled={!connected}>Scan Apps</button>
            </div>
          </div>
          <div className="card">
            <div className="table-wrap"><table><thead><tr><th>Package</th><th>Kind</th><th>Need</th><th>Last used</th><th>Launches</th><th>Reasons</th><th>Action</th></tr></thead><tbody>
              {apps.map((a:any)=><tr key={a.package}>
                <td className="mono">{a.package}</td>
                <td>{a.kind}</td>
                <td><span className={`score ${scoreClass(a.need_score)}`}>{a.need_score}</span></td>
                <td>{fmtDate(a.last_used)}</td>
                <td>{a.launch_count||0}</td>
                <td>{(a.reasons||[]).map((r:string,i:number)=><div key={i} className="muted" style={{fontSize:12}}>{r}</div>)}</td>
                <td className="row">
                  {a.kind==='user' && <button className="btn danger" onClick={()=>plan({action_type:'uninstall', target:a.package, risk:'risky', payload:{reason:'user requested uninstall'}})}>Uninstall</button>}
                  {a.kind==='system' && <button className="btn" onClick={()=>plan({action_type:'disable', target:a.package, risk:'risky', payload:{reason:'disable system app'}})}>Disable</button>}
                </td>
              </tr>)}
              {!apps.length && <tr><td colSpan={7} className="muted">No app data. Click Scan Apps.</td></tr>}
            </tbody></table></div>
          </div>
        </div>}

        {tab==='actions' && <div className="grid" style={{gap:14}}>
          <div className="section-title"><h2>Action Queue</h2><div className="row"><button className="btn primary" onClick={refreshActions}>Refresh</button></div></div>
          <div className="card">
            <div className="muted" style={{marginBottom:10}}>Actions are staged first. File deletes go to quarantine on the device (`/storage/emulated/0/.phone-command-center/quarantine/...`) unless explicitly direct.</div>
            <div className="table-wrap"><table><thead><tr><th>ID</th><th>Type</th><th>Target</th><th>Risk</th><th>Status</th><th>Result</th><th></th></tr></thead><tbody>
              {actions.map((a:any)=><tr key={a.id}>
                <td>{a.id}</td><td>{a.action_type}</td><td className="mono">{a.target}</td><td className={`risk-${a.risk}`}>{a.risk}</td><td>{a.status}</td>
                <td className="mono"><pre>{typeof a.result==='string'?a.result:JSON.stringify(a.result||a.payload||{}, null, 0).slice(0,180)}</pre></td>
                <td>{a.status==='planned' && <button className="btn primary" onClick={()=>exec(a.id)}>Execute</button>}</td>
              </tr>)}
              {!actions.length && <tr><td colSpan={7} className="muted">No actions yet. Queue from Cleanup/Files/Apps.</td></tr>}
            </tbody></table></div>
          </div>
        </div>}
      </main>
    </div>
  </div>
}
