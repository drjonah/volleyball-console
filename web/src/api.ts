export interface Job {
  id: string
  status: 'queued' | 'running' | 'complete' | 'failed' | 'canceled'
  progress: number
  error: string | null
}

export interface Match {
  id: string
  name: string
  demo: boolean
  error: string | null
  duration_us: number
  width: number
  height: number
  fps: number
  video_codec: string
  audio_codec: string | null
  native: boolean
  proxy_bytes: number
  job: Job | null
}

export interface Mark {
  id: string
  time_us: number
  label: string
}

export async function api<T>(path: string, method = 'GET', data?: unknown): Promise<T> {
  const response = await fetch('/api/v1' + path, {
    method,
    headers: { 'X-Volleyball': '1', 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  })
  if (!response.ok) {
    const detail = (await response.json().catch(() => null))?.detail
    throw new Error(typeof detail === 'string' ? detail : 'Request failed. Check the local console.')
  }
  return response.json()
}

export function time(seconds: number, precise = false) {
  const minutes = Math.floor(seconds / 60)
  const pad = (value: number) => String(value).padStart(2, '0')
  const prefix = minutes >= 60 ? Math.floor(minutes / 60) + ':' : ''
  const suffix = precise ? '.' + pad(Math.floor(seconds * 100) % 100) : ''
  return prefix + pad(minutes % 60) + ':' + pad(Math.floor(seconds) % 60) + suffix
}
