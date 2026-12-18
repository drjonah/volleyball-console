import { useCallback, useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { CircleAlert, Film, FolderOpen, HardDrive, Link2, LoaderCircle, Plus, X } from 'lucide-react'
import { api, time, type Match } from './api'
import { Review } from './Review'
import './style.css'

function App() {
  const [matches, setMatches] = useState<Match[]>([])
  const [selected, setSelected] = useState(localStorage.getItem('recording'))
  const [busy, setBusy] = useState(false)
  const [loaded, setLoaded] = useState(false)
  const [error, setError] = useState('')
  const revision = useRef(0)
  const current = matches.find(m => m.id === selected) ?? matches[0]

  const refresh = useCallback(async () => {
    const request = ++revision.current
    try {
      const rows = await api<Match[]>('/matches')
      if (request === revision.current) setMatches(rows)
    } catch (e) {
      setError(String(e))
    } finally {
      setLoaded(true)
    }
  }, [])

  useEffect(() => {
    void refresh()
    window.addEventListener('focus', refresh)
    return () => window.removeEventListener('focus', refresh)
  }, [refresh])

  const converting = matches.some(m => ['queued', 'running'].includes(m.job?.status ?? ''))
  useEffect(() => {
    if (!converting) return
    const timer = window.setInterval(refresh, 1000)
    return () => clearInterval(timer)
  }, [converting, refresh])

  function select(id: string) {
    setSelected(id)
    localStorage.setItem('recording', id)
    setError('')
  }

  async function choose(relink?: string) {
    setError('')
    setBusy(true)
    try {
      const path = relink ? '/matches/' + relink + '/relink' : '/matches'
      const { id } = await api<{ id: string | null }>(path, 'POST')
      if (id) {
        await refresh()
        select(id)
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }

  return <>
    <header>
      <div className="wrap bar">
        <div className="brand"><img src="/ball.svg" width="32" height="32" alt="" />Volleyball Console</div>
        <span className="local"><HardDrive size={16} /> Local only</span>
        <button className="primary" disabled={busy} onClick={() => choose()}>
          {busy ? <LoaderCircle className="spin" /> : <Plus />} {busy ? 'Importing…' : 'Import recording'}
        </button>
      </div>
    </header>
    <main className="wrap">
      {error && <div className="banner" role="alert">
        <CircleAlert /> <span>{error}</span>
        <button aria-label="Dismiss" onClick={() => setError('')}><X /></button>
      </div>}
      {current ? <>
        <div className="heading">
          <h1>{current.name}</h1>
          {current.demo && <span className="tag">Synthetic demo</span>}
          {!current.demo && <button className="text" disabled={busy} onClick={() => choose(current.id)}>
            <Link2 /> Relink file
          </button>}
        </div>
        <div className="workspace">
          <Review key={current.id} match={current} refresh={refresh} report={setError}
            relink={() => choose(current.id)} />
          <section className="panel library">
            <h2><FolderOpen /> Library <span>{matches.length}</span></h2>
            <div className="list">
              {matches.map(m => <button key={m.id} aria-pressed={m.id === current.id}
                className="recording" onClick={() => select(m.id)}>
                <span className="tile">{m.error ? <CircleAlert /> : <Film />}</span>
                <span className="details">
                  <strong>{m.name}</strong>
                  <small>{m.error ? 'Unavailable' : time(m.duration_us / 1e6) + (m.demo ? ' · Demo' : ' · ' + m.height + 'p')}</small>
                </span>
                {current.id === m.id && <span className="dot" />}
              </button>)}
            </div>
          </section>
        </div>
      </> : <div className="empty">{loaded ? 'Import a recording to start your library.' : 'Opening library…'}</div>}
    </main>
  </>
}

createRoot(document.getElementById('root')!).render(<App />)
