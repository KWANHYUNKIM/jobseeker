/**
 * 이력서 글의 다섯 칸(소개·경력·프로젝트·기술·학력) + 연락처 — 글자 수 세기와 저장 전 검사.
 *
 * 글자 수는 서버(PostgreSQL `char_length`)와 같게 **코드 포인트**로 센다 — JS 의 `length` 는 이모지를 2로 센다.
 * 한도(20,000)와 '점검할 수 있는 최소'(300)는 **다섯 칸의 합**에만 걸린다. 연락처는 AI 로 가지 않고 1,000자까지.
 */
export const SECTION_KEYS = ['intro', 'career', 'project', 'skill', 'edu'] as const
export type SectionKey = (typeof SECTION_KEYS)[number]
export type Sections = Record<SectionKey, string>

export const SECTION_LABEL: Record<SectionKey, string> = {
  intro: '소개',
  career: '경력',
  project: '프로젝트',
  skill: '기술',
  edu: '학력',
}
export const SECTION_HINT: Record<SectionKey, string> = {
  intro: '어떤 개발자인지 두세 문장으로',
  career: '회사 · 기간 · 한 일을 문장으로',
  project: '무엇을 만들었고 무엇을 맡았는지',
  skill: '쓰는 언어와 도구',
  edu: '학교 · 전공 · 자격증',
}

export const BODY_MAX = 20000
export const REVIEW_MIN = 300
export const CONTACT_MAX = 1000
export const TITLE_MAX = 80

export const EMPTY_SECTIONS: Sections = { intro: '', career: '', project: '', skill: '', edu: '' }

/** 코드 포인트 수(서버 char_length 와 같은 셈). */
export function charCount(s: string): number {
  return Array.from(s).length
}

export function totalChars(sections: Sections): number {
  return SECTION_KEYS.reduce((sum, k) => sum + charCount(sections[k]), 0)
}

/** 서버가 주지 않은 칸은 빈 글로 채운다(모양이 덜 와도 화면이 죽지 않게). */
export function normalizeSections(raw: unknown): Sections {
  const o = (raw && typeof raw === 'object' ? raw : {}) as Record<string, unknown>
  const out = { ...EMPTY_SECTIONS }
  for (const k of SECTION_KEYS) out[k] = typeof o[k] === 'string' ? (o[k] as string) : ''
  return out
}

export type FormIssue =
  | 'title_required'
  | 'title_too_long'
  | 'career_or_project_required'
  | 'body_too_long'
  | 'contact_too_long'

export const ISSUE_TEXT: Record<FormIssue, string> = {
  title_required: '이력서 이름을 적어 주세요.',
  title_too_long: `이력서 이름은 ${TITLE_MAX}자까지 적을 수 있어요.`,
  career_or_project_required: '경력과 프로젝트 중 하나는 꼭 적어 주세요.',
  body_too_long: `다섯 칸을 합쳐 ${BODY_MAX.toLocaleString()}자까지 저장할 수 있어요.`,
  contact_too_long: `연락처는 ${CONTACT_MAX.toLocaleString()}자까지 적을 수 있어요.`,
}

/** 저장 전 검사 — 서버의 CHECK 와 같은 규칙. 빈 배열이면 저장할 수 있다. */
export function validateForm(v: { title: string; sections: Sections; contact: string }): FormIssue[] {
  const issues: FormIssue[] = []
  const title = v.title.trim()
  if (!title) issues.push('title_required')
  else if (charCount(title) > TITLE_MAX) issues.push('title_too_long')
  if (!v.sections.career.trim() && !v.sections.project.trim()) issues.push('career_or_project_required')
  if (totalChars(v.sections) > BODY_MAX) issues.push('body_too_long')
  if (charCount(v.contact) > CONTACT_MAX) issues.push('contact_too_long')
  return issues
}

/** 점검하기엔 짧은가 — 저장은 되지만 서버가 점검을 '거절(refused)'한다. 미리 알려 주는 용도. */
export function tooShortToReview(sections: Sections): boolean {
  return totalChars(sections) < REVIEW_MIN
}

/** 두 글이 같은가(저장할 것이 있는지) — 다섯 칸 + 연락처. */
export function sameBody(a: { sections: Sections; contact: string }, b: { sections: Sections; contact: string }): boolean {
  return a.contact === b.contact && SECTION_KEYS.every((k) => a.sections[k] === b.sections[k])
}

/** 화면에 한 줄씩 보이는 조각 — 위치는 그 칸 글의 **코드 포인트** 자리(서버 span 과 같은 단위). */
export type Block = { start: number; end: number; text: string }

/**
 * 한 칸의 글을 문장 조각으로 나눈다 — 줄바꿈과 문장 끝(. ! ? 뒤 공백)에서 끊는다.
 * 원문을 바꾸지 않는다: 조각의 text 는 원문의 그 자리 그대로(앞뒤 공백만 뺀 것)이고 start/end 가 그 자리를 가리킨다.
 */
export function splitBlocks(text: string): Block[] {
  const cps = Array.from(text)
  const out: Block[] = []
  let from = 0
  const push = (a: number, b: number) => {
    let s = a
    let e = b
    while (s < e && /\s/.test(cps[s])) s += 1
    while (e > s && /\s/.test(cps[e - 1])) e -= 1
    if (e > s) out.push({ start: s, end: e, text: cps.slice(s, e).join('') })
  }
  for (let i = 0; i < cps.length; i += 1) {
    const c = cps[i]
    if (c === '\n') {
      push(from, i)
      from = i + 1
    } else if ((c === '.' || c === '!' || c === '?') && i + 1 < cps.length && /[ \t]/.test(cps[i + 1])) {
      // "2024.03 ~" 같은 날짜·버전의 점은 문장 끝이 아니다 — 점 앞이 숫자면 끊지 않는다.
      if (c === '.' && i > 0 && /[0-9]/.test(cps[i - 1])) continue
      push(from, i + 1)
      from = i + 1
    }
  }
  push(from, cps.length)
  return out
}

/** 코드 포인트 자리로 자른다(서버 span 은 파이썬 문자열 자리다). */
export function sliceCp(text: string, start: number, end: number): string {
  return Array.from(text).slice(start, end).join('')
}

/** 코드 포인트 자리로 찾는다. 없으면 -1. */
export function indexOfCp(text: string, needle: string): number {
  const i = text.indexOf(needle)
  return i < 0 ? -1 : charCount(text.slice(0, i))
}
