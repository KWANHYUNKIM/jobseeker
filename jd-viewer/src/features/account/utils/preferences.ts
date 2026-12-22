import type { Preferences } from '../api'

/**
 * 관심 분야의 허용 값과 한 줄 요약. 공고 순서는 서버의 맞춤순(/api/account/fit — 관심 분야 + 이력서, 임베딩)이 정한다.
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
