import { useEffect, useRef, useState } from 'react'
import {
  Bookmark, BookmarkPlus, ChevronDown, CircleAlert, FileVideo, Link2, LoaderCircle,
  Maximize, Minimize, Pause, Play, Repeat, StepBack, StepForward, Trash2,
  Volume2, VolumeX, X,
} from 'lucide-react'
import { Reference } from './Reference'
import { api, time, type Mark, type Match } from './api'

interface Props {
  match: Match
  refresh: () => Promise<void>
  report: (message: string) => void
  relink: () => void
}

export function Review({ match, refresh, report, relink }: Props) {
  const windowTimes = useRef<number[]>([])
  const stepping = useRef(false)
  const player = useRef<HTMLVideoElement>(null)
  const stage = useRef<HTMLDivElement>(null)
  const [playing, setPlaying] = useState(false)
  const [loop, setLoop] = useState(false)
  const [speed, setSpeed] = useState(1)
  const [muted, setMuted] = useState(false)
  const [full, setFull] = useState(false)
  const [position, setPosition] = useState(0)
  const [decodeError, setDecodeError] = useState(false)
  const [marks, setMarks] = useState<Mark[]>([])
  const [draft, setDraft] = useState<number | null>(null)
  const [saving, setSaving] = useState(false)
  const duration = match.duration_us / 1e6
  const { job } = match
  const proxy = job?.status === 'complete'
  const pending = job?.status === 'queued' || job?.status === 'running'
  const playable = !match.error && !decodeError && (proxy || match.native)
  const path = '/matches/' + match.id
  const markPath = path + '/bookmarks'
  const media = '/api/v1/media/' + match.id + (proxy ? '?proxy=true' : '')

  useEffect(() => {
    api<Mark[]>(markPath).then(setMarks).catch(e => report(e.message))
    const changed = () => setFull(!!document.fullscreenElement)
    document.addEventListener('fullscreenchange', changed)
    return () => document.removeEventListener('fullscreenchange', changed)
  }, [markPath, report])

  useEffect(() => {
    windowTimes.current = []
    setPlaying(false)
    setPosition(0)
    setDecodeError(false)
  }, [media, match.error])

  function toggle() {
    const v = player.current
    if (!v) return
    if (v.paused) void v.play().catch(e => { if (e.name !== 'AbortError') report(e.message) })
    else v.pause()
  }

  function seek(seconds: number, pause = true) {
    const v = player.current
    if (!v) return
    if (pause) v.pause()
    v.currentTime = Math.max(0, Math.min(duration, seconds))
    setPosition(v.currentTime)
  }

  async function step(direction: number) {
    const v = player.current
    if (!v || stepping.current) return
    v.pause()
    const at = Math.min(match.duration_us, Math.round(v.currentTime * 1e6))
    const index = () => windowTimes.current.findLastIndex(t => t <= at + 1)
    stepping.current = true
    try {
      const times = windowTimes.current
      if (!times.length || at < times[0] || at > times[times.length - 1] ||
          times[index() + direction] === undefined) {
        windowTimes.current = await api<number[]>(
          '/media/' + match.id + '/frames?at_us=' + at + '&proxy=' + proxy
        )
      }
      // A drag or a recording switch during a slow seek supersedes the step.
      if (v !== player.current || !v.paused || Math.abs(v.currentTime * 1e6 - at) > 1000) return
      const target = windowTimes.current[index() + direction]
      if (target !== undefined) seek((target + 100) / 1e6)
    } catch (e) {
      report(String(e))
    } finally {
      stepping.current = false
    }
  }

  function startMark() {
    const v = player.current
    if (!v) return
    v.pause()
    setDraft(Math.min(match.duration_us - 1, Math.round(v.currentTime * 1e6)))
  }

  useEffect(() => {
    function keyboard(e: KeyboardEvent) {
      if (e.altKey || e.ctrlKey || e.metaKey || !playable ||
          (e.target as Element).closest('input,select,textarea') ||
          (e.key === ' ' && (e.target as Element).closest('button:focus-visible'))) return
      switch (e.key.toLowerCase()) {
        case ' ': toggle(); break
        case 'arrowleft': step(-1); break
        case 'arrowright': step(1); break
        case 'b': if (!document.fullscreenElement) startMark(); break
        default: return
      }
      e.preventDefault()
    }
    window.addEventListener('keydown', keyboard)
    return () => window.removeEventListener('keydown', keyboard)
  })

  async function changeMark(id?: string, label?: string) {
    setSaving(true)
    try {
      const next = id
        ? await api<Mark[]>(markPath + '/' + id, 'DELETE')
        : await api<Mark[]>(markPath, 'POST', { time_us: draft, label })
      setMarks(next)
      if (!id) setDraft(null)
    } catch (e) {
      report(String(e))
    } finally {
      setSaving(false)
    }
  }

  async function convert() {
    try {
      await api(pending ? '/jobs/' + job.id + '/cancel' : path + '/proxy', 'POST')
      await refresh()
    } catch (e) {
      report(String(e))
    }
  }

  function fullscreen() {
    const action = full ? document.exitFullscreen() : stage.current?.requestFullscreen?.()
    if (action) void action.catch(e => report(e.message))
    else report('Fullscreen is unavailable in this browser.')
  }

  return <>
    <div className="review">
      <div className="player" ref={stage}>
        {playable ? <>
          <video ref={player} src={media} playsInline loop={loop} muted={muted} preload="auto"
            onLoadedMetadata={e => { e.currentTarget.playbackRate = speed }}
            onPlay={() => setPlaying(true)} onPause={() => setPlaying(false)}
            onTimeUpdate={e => setPosition(e.currentTarget.currentTime)}
            onClick={toggle} onDoubleClick={fullscreen}
            onError={() => { setDecodeError(true); void refresh() }} />
          {match.demo && <Reference id={match.id} player={player} report={report} />}
          <div className="controls">
            <div className="timeline">
              <div className="track">
                <div className="played" style={{ width: Math.min(100, position / duration * 100) + '%' }} />
                {marks.map(m => <i key={m.id} style={{ left: m.time_us / match.duration_us * 100 + '%' }} />)}
              </div>
              <input type="range" aria-label="Seek" min={0} max={duration} step="any"
                value={position} onChange={e => seek(e.currentTarget.valueAsNumber, false)} />
            </div>
            <div className="transport">
              <button aria-label={playing ? 'Pause' : 'Play'} onClick={toggle}>
                {playing ? <Pause fill="currentColor" /> : <Play fill="currentColor" />}
              </button>
              <button title="Back one frame" aria-label="Step back" onClick={() => step(-1)}><StepBack /></button>
              <button title="Forward one frame" aria-label="Step forward" onClick={() => step(1)}><StepForward /></button>
              <span className="clock">{time(position, true)} <span>/ {time(duration)}</span></span>
              <div className="spacer" />
              {match.audio_codec && <button aria-label={muted ? 'Unmute' : 'Mute'} onClick={() => setMuted(!muted)}>
                {muted ? <VolumeX /> : <Volume2 />}
              </button>}
              <label className="speed">{speed}× <ChevronDown size={14} />
                <select aria-label="Playback speed" value={speed} onChange={e => {
                  const value = Number(e.target.value)
                  if (player.current) player.current.playbackRate = value
                  setSpeed(value)
                }}>
                  {[0.25, 0.5, 0.75, 1, 1.25, 1.5, 2].map(s => <option value={s} key={s}>{s}×</option>)}
                </select>
              </label>
              <button title="Loop recording" aria-label="Loop" aria-pressed={loop}
                onClick={() => setLoop(!loop)}><Repeat /></button>
              <button title="Fullscreen" aria-label="Fullscreen" onClick={fullscreen}>
                {full ? <Minimize /> : <Maximize />}
              </button>
            </div>
          </div>
        </> : <div className="problem">
          {match.error ? <>
            <CircleAlert />
            <p>{match.error}</p>
            <button className="primary" onClick={relink}><Link2 />Relink file</button>
          </> : pending ? <>
            <LoaderCircle className="spin" />
            <p>Creating playback copy · {Math.round(job.progress * 100)}%</p>
            <button className="primary" onClick={convert}>Cancel</button>
          </> : proxy ? <>
            <CircleAlert />
            <p>Unable to play the H.264 copy. Try a browser with H.264 support.</p>
          </> : <>
            <FileVideo />
            <p>{job?.error ?? 'This format needs a browser-compatible playback copy.'}</p>
            <small>Uses up to {Math.ceil(match.proxy_bytes / 1048576)} MiB locally. The original stays unchanged.</small>
            <button className="primary" onClick={convert}>Create playback copy</button>
          </>}
        </div>}
      </div>
      <div className="meta">
        <span>{match.width} × {match.height}</span>
        <span>{Number(match.fps.toFixed(2))} fps</span>
        <span>{match.video_codec.toUpperCase()}</span>
        <span>{match.audio_codec?.toUpperCase() ?? 'No audio'}</span>
        {proxy && <span>Playing copy</span>}
      </div>
      <div className="shortcuts">
        <span><kbd>Space</kbd> Play / pause</span>
        <span><kbd>←</kbd> <kbd>→</kbd> Step</span>
        <span><kbd>B</kbd> Add bookmark</span>
      </div>
    </div>
    <section className="panel bookmarks">
      <h2><Bookmark /> Bookmarks <span>{marks.length}</span></h2>
      {draft !== null ? <form onSubmit={e => {
        e.preventDefault()
        const label = String(new FormData(e.currentTarget).get('label')).trim()
        if (label) void changeMark(undefined, label)
      }}>
        <div className="formTitle">Bookmark at {time(draft / 1e6, true)}
          <button type="button" aria-label="Cancel bookmark" onClick={() => setDraft(null)}><X /></button>
        </div>
        <div className="fields">
          <input autoFocus name="label" aria-label="Bookmark name" maxLength={100} required
            placeholder="Name this moment" pattern=".*\S.*"
            onKeyDown={e => { if (e.key === 'Escape') setDraft(null) }} />
          <button disabled={saving} className="primary">Save</button>
        </div>
      </form> : <button className="add" onClick={startMark} disabled={!playable}><BookmarkPlus /> Add bookmark</button>}
      <div className="list">
        {!marks.length && <p className="hint">Save a moment to jump back to it here.</p>}
        {marks.map(m => <div className="mark" key={m.id}>
          <button disabled={!playable} onClick={() => seek(m.time_us / 1e6)}>
            <time>{time(m.time_us / 1e6, true)}</time>
            <span>{m.label}</span>
          </button>
          <button className="remove" disabled={saving} aria-label={'Delete ' + m.label}
            onClick={() => { if (confirm('Delete this bookmark?')) void changeMark(m.id) }}>
            <Trash2 />
          </button>
        </div>)}
      </div>
    </section>
  </>
}
