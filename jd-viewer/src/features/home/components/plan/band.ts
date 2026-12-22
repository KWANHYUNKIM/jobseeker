import { createContext } from 'react'
import type { Band } from '../../../account/api'

export const BAND: Record<Band, { text: string; cls: string }> = {
  high: { text: '유력', cls: 'bg-[#eaf7f0] text-[#0f7b4a]' },
  mid: { text: '보통', cls: 'bg-[#fff7ed] text-[#9a3a06]' },
  low: { text: '어려움', cls: 'bg-[#fdecec] text-[#c0392b]' },
  none: { text: '보류', cls: 'bg-[#f1f3f5] text-[#666]' },
}

/** 접힌 칸(시안 v6) 안이면 true — 구역 제목(①②④…)을 숨긴다. 칸 이름이 이미 제목이다. */
export const FoldedContext = createContext(false)

export function ago(s: number): string {
  if (s < 60) return '방금 전'
  if (s < 3600) return `${Math.floor(s / 60)}분 전`
  if (s < 86400) return `${Math.floor(s / 3600)}시간 전`
  return `${Math.floor(s / 86400)}일 전`
}
