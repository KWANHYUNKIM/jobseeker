/**
 * 이력서 첨삭(학습 › 이력서 첨삭) — 파이프라인(catch_capture/resume_clinic)이 구운 공개 파일의 모양과 거르기.
 *
 * 카드는 우리가 쓴 칸만 싣는다(남의 캡션·이미지·개인 계정 이름은 없다). 직군과 주제는 따로 고르는 두 축이다.
 */

export const GROUPS = [
  'AI/ML', '백엔드', '프론트엔드', 'DevOps/인프라', '데이터', '모바일', '펌웨어/임베디드', '풀스택', '보안', 'QA', '게임',
] as const
export const COMMON = '공통'

export type Topic = 'resume' | 'portfolio' | 'cover_letter' | 'posting' | 'interview'
export const TOPIC_LABEL: Record<Topic, string> = {
  resume: '이력서·경력기술서',
  portfolio: '포트폴리오',
  cover_letter: '자소서',
  posting: '채용공고 분석',
  interview: '면접',
}

export interface ClinicItem {
  id: string
  source: 'youtube' | 'instagram'
  url: string
  title: string | null
  channel: string | null
  published_on: string
  duration_s: number | null
  groups: string[]
  topic: Topic
  takeaway: string | null
  takeaway_basis: 'title' | 'caption' | 'transcript' | null
}

export interface ClinicIndex {
  schema_version: number
  generated_at: string
  year: number
  window_from: string
  items: ClinicItem[]
}

export interface Statement {
  key: string
  statement: string
  status: 'new' | 'kept' | 'dropped'
  reason: string
  evidence: { cards: number; postings: number; postings_share: number; postings_total: number; stories: number | null }
  card_ids: string[]
}

export interface GroupCounts {
  cards: number
  postings: number
  /** 공고 하나뿐인 근거 — 문장으로 싣지 못한 직군에 '공고에서는 이렇게 보였다'로만 보여 준다 */
  posting_themes: { key: string; statement: string; share: number }[]
}

export interface Edition {
  year: number
  frozen: boolean
  generated_at: string
  rules?: { min_cards: number; min_share: number; k_stories: number }
  counts?: Record<string, GroupCounts>
  groups: Record<string, Statement[]>
}

export const STATUS_LABEL: Record<Statement['status'], string> = { new: '새로', kept: '유지', dropped: '빠짐' }
export const BASIS_LABEL: Record<NonNullable<ClinicItem['takeaway_basis']>, string> = {
  title: '제목 기준 요약',
  caption: '캡션 기준 요약',
  transcript: '영상 자막 기준',
}

/** 직군 필터 — 특정 직군을 고르면 그 직군 카드 + 공통 카드(모든 직군에 해당)를 보여 준다. */
export function filterItems(items: ClinicItem[], group: string | null, topic: Topic | null): ClinicItem[] {
  return items.filter(
    (it) =>
      (!group || (group === COMMON ? it.groups.includes(COMMON) : it.groups.includes(group) || it.groups.includes(COMMON))) &&
      (!topic || it.topic === topic),
  )
}

/** 직군별 '그 직군만의' 카드 수 — 0 인 직군도 칩에 그대로 남는다(자리가 흔들리지 않게). */
export function groupCounts(items: ClinicItem[]): Record<string, number> {
  const c: Record<string, number> = Object.fromEntries([...GROUPS, COMMON].map((g) => [g, 0]))
  for (const it of items) for (const g of it.groups) if (g in c) c[g] += 1
  return c
}

export function durationLabel(s: number | null): string | null {
  if (!s) return null
  const h = Math.floor(s / 3600)
  const m = Math.floor((s % 3600) / 60)
  const sec = s % 60
  return h ? `${h}:${String(m).padStart(2, '0')}:${String(sec).padStart(2, '0')}` : `${m}:${String(sec).padStart(2, '0')}`
}
