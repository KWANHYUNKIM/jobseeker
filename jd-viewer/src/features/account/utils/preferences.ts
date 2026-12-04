import type { Preferences } from '../api'

/**
 * 관심 분야를 공고에 맞춰 보는 규칙 — 잡 리스트(필터 씨앗)·홈(인기 TOP 걸러 보기)·모집 캘린더가 같이 쓴다.
 * 축마다 하나라도 맞으면 통과, 비어 있는 축은 따지지 않는다(잡 리스트 필터와 같은 뜻).
 */

export const PREF_ROLES = ['AI/ML', '백엔드', '프론트엔드', 'DevOps/인프라', '데이터', '모바일', '펌웨어/임베디드', '풀스택', '보안', 'QA', '게임'] as const
export const PREF_CAREERS = ['신입/무관', '1-2년', '3-4년', '5-7년', '8년+'] as const
export const PREF_REGIONS = ['서울', '경기', '인천', '부산', '대구', '광주', '대전', '울산', '세종', '강원', '충북', '충남', '전북', '전남', '경북', '경남', '제주', '해외·원격'] as const
export const PREF_SIZES = ['대기업', '중견기업', '중소기업'] as const

export const EMPTY_PREFS: Preferences = { roles: [], careers: [], regions: [], sizes: [], stacks: [], apply_default: true, updated_at: null }

export function hasPrefs(p: Preferences | null | undefined): p is Preferences {
  return !!p && (p.roles.length + p.careers.length + p.regions.length + p.sizes.length + p.stacks.length) > 0
}

/** 화면 머리에 쓰는 한 줄 — "백엔드·데이터 · 신입/무관 · 서울 · 대기업". */
export function prefSummary(p: Preferences): string {
  return [p.roles, p.careers, p.regions, p.sizes, p.stacks.slice(0, 3)]
    .filter((a) => a.length)
    .map((a) => a.join('·'))
    .join(' · ')
}

export interface PrefTarget {
  roles?: string[] | null
  career_bucket?: string | null
  size?: string | null
  region?: string | null
  tech_stack?: string[] | null
}

export function matchesPrefs(j: PrefTarget, p: Preferences): boolean {
  const any = (want: string[], have: (string | null | undefined)[]) =>
    !want.length || have.some((h) => !!h && want.includes(h))
  return (
    any(p.roles, j.roles ?? []) &&
    any(p.careers, [j.career_bucket]) &&
    any(p.sizes, [j.size]) &&
    any(p.regions, [j.region]) &&
    (!p.stacks.length || (j.tech_stack ?? []).some((t) => p.stacks.some((s) => s.toLowerCase() === t.toLowerCase())))
  )
}
