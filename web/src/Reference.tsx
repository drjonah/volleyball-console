import { useEffect, useState, type RefObject } from 'react'
import { Map, Route, Users } from 'lucide-react'
import { api } from './api'

interface Point {
  x: number
  y: number
  court_x: number
  court_y: number
}
interface Frame {
  time_us: number
  ball: Point
  players: (Point & { id: string })[]
}
interface Tracks {
  width: number
  height: number
  frames: Frame[]
}
interface Props {
  id: string
  player: RefObject<HTMLVideoElement | null>
  report: (message: string) => void
}

export function Reference({ id, player, report }: Props) {
  const [tracks, setTracks] = useState<Tracks>()
  const [ids, setIds] = useState(false)
  const [trail, setTrail] = useState(true)
  const [court, setCourt] = useState(false)
  const [stamp, setStamp] = useState(0)

  useEffect(() => {
    api<Tracks>('/media/' + id + '/reference').then(setTracks).catch(e => report(e.message))
    const video = player.current!
    const update = (seconds: number) => setStamp(Math.round(seconds * 1e6))
    if (!video.requestVideoFrameCallback) {
      const fallback = () => update(video.currentTime)
      video.addEventListener('timeupdate', fallback)
      return () => video.removeEventListener('timeupdate', fallback)
    }
    let request: number
    function next(_: number, frame: VideoFrameCallbackMetadata) {
      update(frame.mediaTime)
      request = video.requestVideoFrameCallback(next)
    }
    request = video.requestVideoFrameCallback(next)
    return () => video.cancelVideoFrameCallback(request)
  }, [id, player, report])

  if (!tracks) return null
  // For the synthetic clip each position is known at the exact presentation time.
  const { frames, width, height } = tracks
  const index = frames.findLastIndex(f => f.time_us <= stamp + 1)
  const frame = frames[index]
  if (!frame) return null
  const path = frames.slice(Math.max(0, index - 10), index + 1)
    .map(f => f.ball.x + ',' + f.ball.y).join(' ')
  return <>
    <svg className="overlay" aria-label="Synthetic reference" viewBox={'0 0 ' + width + ' ' + height}
      data-time-us={frame.time_us}>
      {trail && <g fill="none">
        <polyline points={path} stroke="#152439" strokeOpacity=".65" strokeWidth="6" />
        <polyline points={path} stroke="#ffec5f" strokeWidth="3" />
        <circle cx={frame.ball.x} cy={frame.ball.y} r="14" stroke="#fff" strokeWidth="2" />
      </g>}
      {ids && frame.players.map(p => <g key={p.id} transform={'translate(' + p.x + ',' + (p.y + 14) + ')'}>
        <circle r="11" fill="#111824" />
        <text y="5" textAnchor="middle" fill="white" fontSize="14" fontWeight="bold">{p.id}</text>
      </g>)}
      {court && <g transform="translate(750 10) scale(10)">
        <rect width="20" height="11" rx=".7" fill="#142236" opacity=".96" />
        <g transform="translate(1 1)">
          <path d="M0 0h18v9H0z M6 0v9 M12 0v9" fill="none" stroke="#8696aa" strokeWidth=".1" />
          <path d="M9 0v9" stroke="white" strokeWidth=".2" />
          {frame.players.map(p => <circle key={p.id} cx={p.court_y} cy={p.court_x} r=".36"
            fill={p.court_y < 9 ? '#70c1ff' : '#ff8666'} />)}
          <circle cx={frame.ball.court_y} cy={frame.ball.court_x} r=".42" fill="#ffed13" stroke="#142236" strokeWidth=".12" />
        </g>
      </g>}
    </svg>
    <div className="toggles">
      <span>Reference</span>
      <button aria-pressed={ids} onClick={() => setIds(!ids)}><Users /> Player IDs</button>
      <button aria-pressed={trail} onClick={() => setTrail(!trail)}><Route /> Ball trail</button>
      <button aria-pressed={court} onClick={() => setCourt(!court)}><Map /> Court</button>
    </div>
  </>
}
