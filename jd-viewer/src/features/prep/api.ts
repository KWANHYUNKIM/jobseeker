/**
 * 전형별 준비 — 코딩테스트·과제·컬처핏 인터뷰… 처음 보는 전형 단계마다 "무엇이고, 어떻게 준비하나".
 *
 * 두 겹이다.
 *  - 원고(public/prep/stages.json): 뜻·진행 방식·준비 팁·당황 포인트·공개 자료 링크. 우리가 쓴 글이라
 *    공고 상세(공개 화면)에도 싣는다. docFetch 로 API(/api/docs) 먼저, 없으면 정적 파일.
 *  - 후기 숫자(/api/careers/prep): 취업후기 DB 에서 그 단계를 겪었다고 한 경험담 수·형식·받은 질문·조언.
 *    남의 글에서 뽑은 것이라 취업후기 화면(noindex)에서만 보인다. 정적 사본이 없다.
 *
 * 갈래 열쇠는 backend/app/features/jobs/hiring_tests.py 의 STAGES 와 같다.
 */
import { apiGet, docFetch } from '../../api/client'
import type { Count, Voice } from '../careers/api'

export type StageKey =
  | 'coding' | 'live' | 'assignment' | 'aptitude' | 'written' | 'presentation' | 'english'
  | 'screen' | 'tech' | 'culture' | 'exec' | 'reference' | 'offer' | 'trial'

export interface PrepResource {
  title: string
  url: string
  source: string
  type: 'official' | 'youtube' | 'academy' | 'blog'
  date: string | null
  summary: string
}

/** 이 단계를 잘 가르치는 사람(강사·유튜버·책 저자·면접 코치) — 공개 활동으로 확인한 사람만. */
export interface Teacher {
  name: string
  known_for: string
  why: string
  free: { title: string; url: string }[]
  paid: string | null
  active: string | null
  type: 'youtube' | 'book' | 'course' | 'academy' | 'coach'
}

export interface StageGuide {
  name: string
  aka: string[]
  what: string
  how: string[]
  /** 왜 조심해야 하나 — 이 단계에서 흔히 떨어지는 이유 */
  pitfalls: { point: string; detail: string; source?: string | null }[]
  /** 어떻게 준비하나 — 언제 무엇을 */
  plan: { when: string; do: string }[]
  tips: string[]
  teachers?: Teacher[]
  resources?: PrepResource[]
  /** 인적성 — 그룹별 시험의 공개된 기본 정보 */
  tests?: { name: string; group: string; areas: string; format: string; source: string }[]
}

export interface StageGuideFile {
  updated: string
  order: StageKey[]
  stages: Record<StageKey, StageGuide>
}

export interface StageStats {
  n: number
  /** 경험담의 '같이 지원한 회사'에서 이 단계에서 떨어졌다고 적은 건수 */
  fails: number
  /** 불합격 경험담이 꼽은 떨어진 이유 */
  fail_reasons: Voice[]
  types: Count[]
  formats: Count[]
  questions: Count[]
  advice: Voice[]
}

export interface PrepStats {
  total: number
  stages: Partial<Record<StageKey, StageStats>>
}

let guideCache: Promise<StageGuideFile> | null = null

/** 원고는 한 번만 받는다(공고 상세를 넘겨 다녀도 다시 안 받게). 실패하면 다음에 다시 시도한다. */
export function fetchStageGuide(): Promise<StageGuideFile> {
  if (!guideCache) {
    guideCache = docFetch('/prep/stages.json')
      .then((r) => {
        if (!r.ok) throw new Error(`준비 팁을 못 읽었다 (${r.status})`)
        return r.json() as Promise<StageGuideFile>
      })
      .catch((e) => {
        guideCache = null
        throw e
      })
  }
  return guideCache
}

export const fetchPrepStats = (signal?: AbortSignal) => apiGet<PrepStats>('/api/careers/prep', { signal })
