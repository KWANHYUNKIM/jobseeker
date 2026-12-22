import { useEffect, useState } from 'react'
import { docFetch } from '../../../api/client'

// 실사 렌더 — 블렌더로 미리 그려 둔 그림(hw-engine/blender/render_all.py). 우리 3D 모델을 우리가 그린 것이라 공개해도 된다.
export interface RenderIndex {
  parts: Record<string, { views: string[]; name: string; turn?: number; rendered_at: string }>
  builds: Record<string, { views: string[]; moods: string[]; cables: string; parts: Record<string, { part?: string; model?: string | null }>; turn?: number; rendered_at: string }>
}
let renderIndex: Promise<RenderIndex | null> | null = null
export function useRenders(): RenderIndex | null {
  const [idx, setIdx] = useState<RenderIndex | null>(null)
  useEffect(() => {
    renderIndex ??= docFetch('/hardware/renders/index.json')
      .then((r) => (r.ok ? (r.json() as Promise<RenderIndex>) : null))
      .catch(() => null)
    let alive = true
    renderIndex.then((x) => alive && setIdx(x))
    return () => {
      alive = false
    }
  }, [])
  return idx
}
