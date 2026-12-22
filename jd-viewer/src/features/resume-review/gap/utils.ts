/**
 * 빈칸 화면의 문구와 작은 셈 — 점수·합격·'부족' 낱말 없이, 줄 상태는 글자 + 기호(색만으로 말하지 않는다).
 * 비율(%)은 **직무 화면의 숫자(`roleCountText`) 하나에만** 나온다(대표 2026-12-09 "건수 + 비율 같이", 30건 이상일 때).
 * 금지 낱말 검사(`GAP_BANNED`)는 테스트가 이 파일의 모든 문구와 그린 화면에 건다.
 */
import { BANNED } from '../fit/utils'
import { emptyProject, type ResumeFormState } from '../utils/resumeBlocks'
import { GapError, ROLE_NAMES } from './api'
import type { CompanySkill, CompanyView, Counts, GapIdea, GapLine, GapMark, GapProject, GapView, IdeaReason, ItemKind, LearnItem, LearnKind, LineGuide, LineStatus, MarkStatus, RoleSkill, RoleView } from './api'

/** 맞는 회사 카드의 금지 낱말 + 빈칸 화면에서 더 막을 것. */
export const GAP_BANNED = new RegExp(`${BANNED.source}|모자라요|모자랍니다|미달|탈락|못 가요|못 갑니다|불합격|필수 역량|해야 해요|개만 더 하면`)

export const VIEW_TITLE = '이 공고에 필요한 것'
export const ROLE_TITLE = '직무에서 자주 찾는 것'
export const MISSING_HEAD = '이력서에 안 보이는 점'
export const LEARN_HEAD = '배울 것'
export const PROJECT_HEAD = '근거가 될 프로젝트'
export const NO_MATERIAL = '아직 연결된 자료가 없어요'
export const DONE_NOTE = '끝냈다고 표시했어요. 이력서에는 직접 적어야 들어가요.'
export const TEMPLATE_LABEL = '공고 줄로 만든 틀'
export const GUIDE_LABEL = '취업 브리핑의 실습'
export const EVIDENCE_HEAD = '근거 적기'
export const EVIDENCE_NOTE = '기술 칸에는 있는데 경력·프로젝트 줄에 쓴 곳이 안 보여요. 그 기술로 한 일을 한 줄 적으면 근거가 돼요.'
export const IDEA_HEAD = 'AI 프로젝트 초안'
export const IDEA_WAIT = 'AI 초안을 만드는 중이에요. 그동안 위의 틀을 보세요.'
export const IDEA_REASON_LABEL: Record<IdeaReason, string> = { vague: '막연해요', off_line: '줄과 상관없어요', too_big: '너무 커요', invented: '없는 걸 지어냈어요', already_guide: '위 자료와 같아요', other: '그 밖의 이유' }
export const KIND_LABEL: Record<LearnKind, string> = { guide: '취업 브리핑', roles: '공고 읽기', lecture: '강의 노트', book: '책장', docs: '공식 문서' }

const GLYPH: Record<LineStatus, string> = { met: '✓', missing: '○', unknown: '?' }
const LABEL: Record<LineStatus, string> = { met: '근거 있음', missing: '이력서에 안 보임', unknown: '확인 못함' }
export function glyph(s: LineStatus): string {
  return GLYPH[s]
}
export function statusLabel(s: LineStatus): string {
  return LABEL[s]
}

/** '자격요건 6줄: 근거 있음 4 · 이력서에 안 보임 1 · 확인 못함 1' — 0인 것은 뺀다. */
export function countsText(kind: 'required' | 'preferred', c: Counts): string {
  if (!c.total) return ''
  const parts = (['met', 'ev', 'missing', 'unknown'] as const).filter((s) => c[s] > 0).map((s) => `${s === 'ev' ? EV_LABEL : LABEL[s]} ${c[s]}`)
  return `${kind === 'required' ? '자격요건' : '우대'} ${c.total}줄: ${parts.join(' · ')}`
}

/** 줄 밑의 한 줄 설명 — 여러 기술 줄에서 어느 것이 보이고 어느 것이 안 보이는지. */
export function lineDetail(l: GapLine): string {
  const alt = l.stacksAlt.length ? ` · 예시로 든 것: ${l.stacksAlt.join(', ')}` : ''
  if (l.evidenceOnly) return `${l.stacksMet.join(', ')} — 기술 칸에만 보여요`
  if (l.status === 'unknown' && l.type === 'soft') return '태도·일하는 방식 — 서류보다 면접에서 확인하는 줄이에요'
  if (l.status === 'unknown' && l.type === 'info') return '요건이 아닌 안내 줄이에요'
  if (l.status === 'unknown' && l.type === 'hard')
    return l.blocked ? '이력서에 근거가 안 보여요 · 가까운 경험도 없어 문장만으로는 채우기 어려워요' : '확인할 수 있는 요건인데 이력서에 근거가 안 보여요'
  if (l.status === 'unknown') return '이력서에서 확인 못함 — 빈칸이 아니라 코드가 읽지 못한 줄이에요'
  if (l.status === 'met') return l.stacksMet.length ? `이력서에 보여요: ${l.stacksMet.join(', ')}` : '이력서에 비슷한 줄이 있어요'
  if (l.partial && l.stacksMet.length) return `${l.stacksMet.join(', ')}은 보여요 · ${l.stacksMissing.join(', ')}은 이력서에 안 보여요${alt}`
  return (l.stacksMissing.length ? `${l.stacksMissing.join(', ')} — 이력서에 안 보여요` : '이력서에 안 보여요') + alt
}

const SECTION: Record<string, string> = { intro: '소개', career: '경력', project: '프로젝트', skill: '기술' }
export function sectionName(s: string): string {
  return SECTION[s] ?? ''
}

export const MARK_LABEL: Record<MarkStatus, string> = { todo: '할 것', doing: '하는 중', done: '끝냄', dropped: '안 함' }
export const REASON_LABEL = { not_relevant: '이 공고와 상관없어요', too_big: '너무 커요', already_have: '이미 했어요', wrong: '틀린 내용이에요', other: '그 밖의 이유' } as const

/** 항목(줄 해시 × 종류 × 열쇠)의 지금 표시. 없으면 null(= 아직 표시 안 함). */
export function markOf(marks: GapMark[], lineHash: string, itemKind: ItemKind, itemRef: string): GapMark | null {
  return marks.find((m) => m.lineHash === lineHash && m.itemKind === itemKind && m.itemRef === itemRef) ?? null
}

/** 표시 하나를 바꾼 목록(마지막에 쓴 것이 이긴다). */
export function upsertMark(marks: GapMark[], m: GapMark): GapMark[] {
  const rest = marks.filter((x) => !(x.lineHash === m.lineHash && x.itemKind === m.itemKind && x.itemRef === m.itemRef))
  return [...rest, m]
}

/** 프로젝트 카드의 표시 — 덮는 줄 중 첫 줄에 단다(서버 열쇠가 줄 해시를 요구한다). */
export function projectMark(marks: GapMark[], covers: string[], id: string): GapMark | null {
  for (const h of covers) {
    const m = markOf(marks, h, 'project', id)
    if (m) return m
  }
  return null
}

const COLD: Record<string, string> = {
  few_stacks: '기술 칸에 쓰는 기술 이름을 3개 이상 적으면 더 많은 줄을 견줄 수 있어요.',
  short_experience: '경력·프로젝트 칸을 조금 더 적으면 더 많은 줄을 견줄 수 있어요.',
}
export function coldText(codes: string[]): string[] {
  return codes.map((c) => COLD[c]).filter((x): x is string => !!x)
}

/** 직무 숫자 한 줄 — 30건 이상이면 '모집 중 N건 중 M건(P%) · 회사 K곳', 그 밑이면 비율 없이. 날짜는 화면 머리에 한 번. */
export function roleCountText(s: RoleSkill, n: number): string {
  const share = s.share != null && n >= 30 ? `(${s.share}%)` : ''
  return `모집 중 ${n.toLocaleString()}건 중 ${s.n.toLocaleString()}건${share} · 회사 ${s.companies.toLocaleString()}곳`
}

/** '자격요건 줄에 적은 공고: 줄을 읽은 N건 중 M건(P%)' — 분모는 줄이 있던 공고(nLines). */
export function roleReqText(s: RoleSkill, nLines: number): string {
  if (!s.nReq) return ''
  const share = s.shareReq != null && nLines >= 30 ? `(${s.shareReq}%)` : ''
  return `자격요건 줄에 적은 공고: 줄을 읽은 ${nLines.toLocaleString()}건 중 ${s.nReq.toLocaleString()}건${share}`
}

/** '기술 칩에 단 공고: 칩이 있는 N건 중 M건(P%)' — 분모는 칩이 있던 공고(nChips). */
export function roleChipText(s: RoleSkill, nChips: number): string {
  if (!s.nChip) return ''
  const share = s.shareChip != null && nChips >= 30 ? `(${s.shareChip}%)` : ''
  return `기술 칩에 단 공고: 칩이 있는 ${nChips.toLocaleString()}건 중 ${s.nChip.toLocaleString()}건${share}`
}

export function asOfText(iso: string): string {
  const m = /^\d{4}-(\d{2})-(\d{2})/.exec(iso)
  return m ? `${m[1]}-${m[2]} 기준` : ''
}

// ── 주소의 gap= ─────────────────────────────────────────

/** company.role 이 '' 이면 그 회사의 개발 공고 전부. */
export type GapTarget = { kind: 'job'; key: string } | { kind: 'role'; role: string; career: string } | { kind: 'company'; companyId: number; role: string }
export const JOB_KEY = /^[a-z]+-[A-Za-z0-9_.:-]{1,120}$/
export const ROLES = ROLE_NAMES
export const CAREERS = ['신입/무관', '1-2년', '3-4년', '5-7년', '8년+'] as const

/** `job:wanted-123` · `role:백엔드|1-2년` · `company:42|백엔드`(직군 전체는 `company:42|` 또는 목표 ref 의 `42|*`) → 목표. 모르는 꼴은 null(화면은 평소대로). */
export function parseGap(raw: string | null): GapTarget | null {
  if (!raw) return null
  if (raw.startsWith('company:')) {
    const m = /^company:([1-9][0-9]{0,15})\|(.*)$/.exec(raw)
    if (!m) return null
    const role = m[2] === '*' ? '' : m[2]
    const id = Number(m[1])
    return Number.isSafeInteger(id) && (role === '' || (ROLES as readonly string[]).includes(role)) ? { kind: 'company', companyId: id, role } : null
  }
  if (raw.startsWith('job:')) {
    const key = raw.slice(4)
    return JOB_KEY.test(key) ? { kind: 'job', key } : null
  }
  if (raw.startsWith('role:')) {
    const [role, career] = raw.slice(5).split('|')
    return (ROLES as readonly string[]).includes(role) && (CAREERS as readonly string[]).includes(career) ? { kind: 'role', role, career } : null
  }
  return null
}

export function gapParam(t: GapTarget): string {
  if (t.kind === 'company') return `company:${t.companyId}|${t.role}`
  return t.kind === 'job' ? `job:${t.key}` : `role:${t.role}|${t.career}`
}

/** 작업 화면 주소(이력서 번호 + 목표). 글은 싣지 않는다. */
export function gapHref(rid: number, t: GapTarget): string {
  return `/me?tab=resume&id=${rid}&gap=${encodeURIComponent(gapParam(t))}`
}

// ── '이력서에 넣기' — 새 버전 쓰기 폼을 채워 연다(회원이 고쳐서 저장한다, 저절로 저장하지 않는다) ──

/** line = 줄 길잡이가 만든 문장(회원이 질문에 적은 답 + 인용 줄, 빈칸 그대로) · from = 그 문장이 고쳐 쓰는 내 이력서 줄(인용). */
export type Insert = { name: string; tech: string[]; link: string | null; line?: string; from?: string | null }

const normLine = (s: string) => s.replace(/^\s*(?:[-•·*▪○◦●■□▶>]|\d{1,2}[.)])\s*/, '').replace(/\s+/g, ' ').trim()

/**
 * 프로젝트 블록 하나를 더한다 — 이름·기술·(있으면) 글 주소만. 한 일·결과 줄은 비워 둔다(지어 쓰지 않는다).
 * 비어 있는 프로젝트 블록 하나만 있으면 그 자리에 넣는다.
 * 줄 길잡이의 문장(line)이면: 고쳐 쓰는 줄(from)이 경력·프로젝트 블록에 그대로 있으면 **그 줄을 바꾸고**, 없으면 새 프로젝트 블록의 첫 줄로.
 */
export function addProjectBlock(f: ResumeFormState, ins: Insert): ResumeFormState {
  const sentence = (ins.line ?? '').trim()
  if (sentence && ins.from) {
    const want = normLine(ins.from)
    const swap = <T extends { lines: string[] }>(bs: T[]): [T[], boolean] => {
      let hit = false
      const out = bs.map((b) => {
        if (hit) return b
        const i = b.lines.findIndex((l) => normLine(l) === want)
        if (i < 0) return b
        hit = true
        return { ...b, lines: b.lines.map((l, j) => (j === i ? sentence : l)) }
      })
      return [out, hit]
    }
    const [career, inCareer] = swap(f.career)
    if (inCareer) return { ...f, career }
    const [project, inProject] = swap(f.project)
    if (inProject) return { ...f, project }
  }
  const body = sentence ? [sentence] : ins.link ? [`자세한 글: ${ins.link}`, ''] : ['']
  const block = { ...emptyProject(), name: ins.name.trim(), tech: ins.tech.filter(Boolean).slice(0, 8), lines: sentence && ins.link ? [sentence, `자세한 글: ${ins.link}`] : body }
  const onlyEmpty = f.project.length === 1 && !f.project[0].name.trim() && !f.project[0].tech.length && !f.project[0].lines.some((l) => l.trim())
  return { ...f, project: onlyEmpty ? [block] : [...f.project, block] }
}

// ── 빈칸 순서: 앞 N개 + 외 N개 ───────────────────────────────

/**
 * 줄을 화면 무리로 — gaps(서버 순서)의 앞 top 개는 펴 보이고(rest 는 '외 N개'), ? 는 따로, ✓ 는 접는다.
 * 서버가 gaps 를 안 줬으면(옛 응답) ✓ 가 아닌 줄을 받은 순서대로 쓴다.
 */
export function gapGroups(v: Pick<GapView, 'lines' | 'gaps' | 'gapsTop'>): { top: GapLine[]; rest: GapLine[]; unknown: GapLine[]; met: GapLine[] } {
  const by = new Map(v.lines.map((l) => [l.hash, l]))
  let gaps: GapLine[]
  if (v.gaps.length) gaps = [...v.gaps].sort((a, b) => a.rank - b.rank).map((g) => by.get(g.hash)).filter((l): l is GapLine => !!l)
  else gaps = v.lines.filter((l) => l.status === 'missing')
  const inGaps = new Set(gaps.map((l) => l.hash))
  const top = Math.max(1, v.gapsTop || 5)
  return {
    top: gaps.slice(0, top),
    rest: gaps.slice(top),
    unknown: v.lines.filter((l) => l.status === 'unknown' && !inGaps.has(l.hash)),
    met: v.lines.filter((l) => l.status === 'met' && !inGaps.has(l.hash)),
  }
}

/** 고를 수 있는 줄(옆 카드가 열리는 줄) — ○ 와 근거 적기. */
export function selectable(l: GapLine): boolean {
  return l.status === 'missing' || l.evidenceOnly
}

// ── 표시 저장 흐름(낙관적 → 실패하면 되돌림) — GapPanel 이 쓴다, 테스트가 따로 본다 ──

export async function saveMarkFlow(before: GapMark[], optimistic: GapMark, save: () => Promise<GapMark | null>, set: (list: GapMark[]) => void): Promise<{ ok: boolean; error: unknown }> {
  set(upsertMark(before, optimistic))
  try {
    const saved = await save()
    if (saved) set(upsertMark(before, saved))
    return { ok: true, error: null }
  } catch (e) {
    set(before)
    return { ok: false, error: e }
  }
}

/** 응답이 지금 고른 목표·판·회차의 것인가 — 늦게 온 옛 응답은 그리지 않는다. */
export function isCurrent(res: { key: string } | null, key: string, tick: number): boolean {
  return !!res && res.key === `${key}:${tick}`
}

// ── 공고 화면의 '내 이력서와 견주기' ───────────────────────────

export function pillTarget(resumeId: number | null, jobKey: string): { href: string; label: string; hint: string } {
  if (resumeId) return { href: gapHref(resumeId, { kind: 'job', key: jobKey }), label: '내 이력서와 견주기', hint: '공고 줄마다 내 이력서에 근거가 있는지 봐요' }
  return { href: '/me?tab=resume', label: '이력서 먼저 적기', hint: '이력서를 먼저 적어 주세요 — 적으면 이 공고와 줄마다 견줄 수 있어요' }
}

/** 회사 화면의 '내 이력서와 견주기'(공고 화면 단추와 같은 규칙). */
export function companyPillTarget(resumeId: number | null, companyId: number): { href: string; label: string; hint: string } {
  if (resumeId) return { href: gapHref(resumeId, { kind: 'company', companyId, role: '' }), label: '내 이력서와 견주기', hint: '이 회사 모집 중 공고에서 자주 요구하는 것이 내 이력서에 보이는지 봐요' }
  return { href: '/me?tab=resume', label: '이력서 먼저 적기', hint: '이력서를 먼저 적어 주세요 — 적으면 이 회사 공고와 견줄 수 있어요' }
}

/** 이어 쓸 초안을 열 때도 '이력서에 넣기'로 더한 블록을 다시 얹는다(R5 M1). */
export function withPrefill<T>(f: T, prefill?: (f: T) => T): T {
  return prefill ? prefill(f) : f
}

// ── 화면 보조(GapView 가 쓴다 — 컴포넌트 파일은 컴포넌트만 내보낸다) ──

/** 직무 화면 ○ 기술 → 공고 화면 카드와 같은 모양의 줄(배울 것·프로젝트·표시 열쇠). */
export function skillLine(s: RoleSkill): GapLine {
  return { hash: s.hash, kind: 'required', text: s.name, status: 'missing', partial: false, stacksMet: [], stacksMissing: [s.name], quote: null, learn: s.learn, project: s.project?.id ?? null, noMaterial: s.learn.length === 0, stacksAlt: [], evidenceOnly: false, tier: null, rank: null, guide: null, gist: null, type: null, blocked: false, strength: null, shallow: null, market: null }
}

/** 불러오기 실패 → 꺼짐(404·401·403: 이 계정에 안 열림) 또는 오류(다시 견주기). */
export function loadFailure(e: unknown): { error: string; off: boolean } {
  const off = e instanceof GapError && (e.status === 404 || e.status === 401 || e.status === 403)
  return { error: off ? '' : '불러오지 못했어요.', off }
}

export function markErrorText(e: unknown): string {
  if (e instanceof GapError && e.code === 'mark_limit') return '표시는 100개까지 둘 수 있어요.'
  if (e instanceof GapError && e.code === 'bad_url') return '주소는 https:// 로 시작하는 블로그·GitHub 주소만 받아요.'
  return '표시를 저장하지 못했어요. 다시 눌러 주세요.'
}


// ── R6 A · 할 일 먼저 — 먼저 하면 좋은 3가지(적기 → 만들기 → 배우기) ─────────────────────
// 순수 함수. 서버가 준 tier·rank 순서(자격요건 먼저)만 쓰고, 같은 입력이면 늘 같은 답(동점은 크기 → 종류 → id 로 가른다).

export const PLAN_HEAD = '먼저 하면 좋은'
export const PLAN_SUB = '적기 → 만들기 → 배우기 순 · 자격요건 줄과 여러 줄을 한 번에 덮는 것부터'
export const STEP_LABEL = { write: '적기 · 바로', build: '만들기', learn: '배우기' } as const
export const START = '시작했어요'
export const FINISH = '끝냈어요'
export const DROP = '안 할래요'
export const ALREADY = '이미 적었어요'
export const LATER_HEAD = '그다음에 볼 것'
export const ALL_LINES_HEAD = '공고 줄 전체'
export const DONE_HEAD = '끝냈다고 표시한 것'
export const LEARN_DONE_NOTE = '끝냈다고 표시했어요. 쓴 프로젝트가 있으면 이력서에 넣어 보세요.'
export const EV_LABEL = '근거 약함'

const FINAL_WORDS = new Set(['git', 'c#', 'jit'])

/** 끝소리 받침 — 한글은 글자로, 영문은 끝소리로(l 은 ㄹ 이라 null). 백엔드 line_guide.has_final 과 같은 규칙. */
export function hasFinal(word: string): boolean | null {
  const w = word.trimEnd()
  const c = w.slice(-1)
  if (c >= '가' && c <= '힣') {
    const jong = (c.charCodeAt(0) - 0xac00) % 28
    return jong === 8 ? null : jong > 0
  }
  const low = w.toLowerCase()
  if (low.endsWith('l')) return null
  return FINAL_WORDS.has(low) || /(m|n|ng|k|b|p|d)$/.test(low)
}

/** 받침에 맞는 조사를 붙여 쓴다 — josa('Git', '으로', '로') = 'Git으로'. */
export function josa(word: string, withFinal: string, without: string): string {
  const f = hasFinal(word)
  if (withFinal === '으로') return word + (f ? '으로' : '로')
  return word + (f || f === null ? withFinal : without)
}
/** 줄의 시장 근거 한 문장 — 건수만(공고 화면은 비율을 쓰지 않는다). '백엔드·3-4년 공고 80건 중 40건이 자격요건에 Kafka를 적었어요 · 회사 30곳'. */
export function marketText(m: { stack: string; nReq: number; n: number; companies: number; role: string; career: string }): string {
  const who = [m.role, m.career].filter(Boolean).join('·')
  const where = m.companies > 0 ? ` · 회사 ${m.companies}곳` : ''
  return `${who ? who + ' ' : ''}공고 ${m.n}건 중 ${m.nReq}건이 자격요건에 ${josa(m.stack, '을', '를')} 적었어요${where}`
}
export const UNKNOWN_NOTE = '빈칸이 아니라 코드가 읽지 못한 줄이에요. 했다면 숫자와 함께 적어 보세요.'
export const COND_NOTE = '배울 것이 아니라 조건이라 따로 보여요.'
export const WRITE_ITEM = 'write'

/** 줄 기호 — △ = 기술 칸에만 있어 경력·프로젝트 문장으로 '근거를 적으면' 되는 줄(근거 약함). 기호 모양이 다 달라 색 없이도 읽힌다. */
export function lineGlyph(l: Pick<GapLine, 'status' | 'evidenceOnly'>): string {
  return l.evidenceOnly ? '△' : glyph(l.status)
}
const UNKNOWN_BY_TYPE = { hard: '근거 없음', soft: '면접 확인', info: '안내' } as const
export function lineLabel(l: Pick<GapLine, 'status' | 'evidenceOnly'> & { type?: GapLine['type']; blocked?: boolean; strength?: GapLine['strength'] }): string {
  if (l.evidenceOnly) return EV_LABEL
  if (l.blocked) return '프로젝트 필요'
  if (l.status === 'unknown' && l.type) return UNKNOWN_BY_TYPE[l.type]
  return l.status === 'missing' ? '안 보임' : LABEL[l.status]
}

export type BuildItem = { kind: 'idea'; idea: GapIdea } | { kind: 'project'; project: GapProject }
export type WriteStep = { type: 'write'; lines: GapLine[] }
export type BuildStep = { type: 'build'; item: BuildItem; id: string; title: string; covers: GapLine[]; alts: BuildItem[] }
export type LearnStep = { type: 'learn'; line: GapLine; item: LearnItem; more: LearnItem[] }
export type PlanStep = WriteStep | BuildStep | LearnStep
export type Plan = {
  steps: PlanStep[]
  /** 끝냄 표시가 된 만들기·배우기 — 계획에서 빠지고(다음 것이 올라온다) '끝냈다고 표시한 것'에 남는다. */
  done: (BuildStep | LearnStep)[]
  /** 계획에 안 든 ○·△ 줄(서버 순서). */
  later: GapLine[]
  /** 줄 해시 → 그 줄을 다루는 단계 번호(1부터). */
  stepOf: Record<string, number>
}

export const buildId = (b: BuildItem) => (b.kind === 'idea' ? b.idea.id : b.project.id)
const buildCovers = (b: BuildItem) => (b.kind === 'idea' ? b.idea.covers : b.project.covers)
const buildSize = (b: BuildItem) => (b.kind === 'idea' ? (b.idea.sizeDays ?? 99) : 99)
const closed = (m: GapMark | null) => m?.status === 'done' || m?.status === 'dropped'

/** 계획에 쓸 줄 순서 — gaps(서버 rank) 가 있으면 그것, 없으면 ○·△ 줄을 받은 순서. 자격요건이 늘 우대보다 앞. */
export function orderedLines(v: Pick<GapView, 'lines' | 'gaps'>): GapLine[] {
  const by = new Map(v.lines.map((l) => [l.hash, l]))
  const kindN = (l: GapLine) => (l.kind === 'required' ? 0 : 1)
  if (v.gaps.length) {
    const rank = new Map(v.gaps.map((g) => [g.hash, g.rank]))
    return [...new Set(v.gaps.map((g) => g.hash))]
      .map((h) => by.get(h))
      .filter((l): l is GapLine => !!l && (l.status === 'missing' || l.evidenceOnly))
      .sort((a, b) => kindN(a) - kindN(b) || rank.get(a.hash)! - rank.get(b.hash)! || (a.hash < b.hash ? -1 : 1))
  }
  return v.lines.filter((l) => l.status === 'missing' || l.evidenceOnly).sort((a, b) => kindN(a) - kindN(b))
}

type PlanInput = { ordered: GapLine[]; candidates: BuildItem[]; marks: GapMark[] }

function planCore({ ordered, candidates, marks }: PlanInput): Plan {
  const steps: PlanStep[] = []
  const done: Plan['done'] = []
  const stepOf: Record<string, number> = {}
  const open = ordered.filter((l) => l.status === 'missing' && !l.evidenceOnly)
  const openSet = new Set(open.map((l) => l.hash))
  const reqSet = new Set(open.filter((l) => (l.tier ? l.tier === 'req' || l.tier === 'req_partial' : l.kind === 'required')).map((l) => l.hash))
  const lineBy = new Map(ordered.map((l) => [l.hash, l]))
  const orderIdx = new Map(ordered.map((l, i) => [l.hash, i]))

  // ① 적기 — 기술 칸에만 있는 줄(△). 한 장에 모은다. 이미 적었어요·안 할래요 표시가 된 줄은 뺀다.
  const writeLines = ordered.filter((l) => l.evidenceOnly && !closed(markOf(marks, l.hash, 'line', WRITE_ITEM)))
  if (writeLines.length) {
    steps.push({ type: 'write', lines: writeLines })
    for (const l of writeLines) stepOf[l.hash] = steps.length
  }

  // ② 만들기 — 자격요건 ○ 줄을 가장 많이 덮는 것 하나(같으면 덮는 ○ 줄 수 → 작은 크기 → AI 초안 → 더 앞 줄을 덮는 것 → id).
  const seen = new Set<string>()
  const scored = candidates
    .filter((b) => {
      const id = buildId(b)
      if (seen.has(id)) return false
      seen.add(id)
      return !(b.kind === 'idea' && b.idea.grade?.verdict === 'bad')
    })
    .map((b, i) => {
      const cov = [...new Set(buildCovers(b))].filter((h) => openSet.has(h))
      const top = cov.length ? Math.min(...cov.map((h) => orderIdx.get(h)!)) : Infinity
      return { b, i, cov, top, req: cov.filter((h) => reqSet.has(h)).length, mark: projectMark(marks, buildCovers(b), buildId(b)) }
    })
    .filter((x) => x.cov.length > 0 && x.mark?.status !== 'dropped')
  const toStep = (x: (typeof scored)[number], alts: BuildItem[]): BuildStep => ({
    type: 'build',
    item: x.b,
    id: buildId(x.b),
    title: x.b.kind === 'idea' ? x.b.idea.title : x.b.project.title,
    covers: x.cov.map((h) => lineBy.get(h)!),
    alts,
  })
  for (const x of scored) if (x.mark?.status === 'done') done.push(toStep(x, []))
  const live = scored
    .filter((x) => x.mark?.status !== 'done')
    .sort((a, b) => b.req - a.req || b.cov.length - a.cov.length || buildSize(a.b) - buildSize(b.b) || (a.b.kind === b.b.kind ? 0 : a.b.kind === 'idea' ? -1 : 1) || a.top - b.top || (buildId(a.b) < buildId(b.b) ? -1 : 1) || a.i - b.i)
  const pick = live[0]
  const covered = new Set<string>()
  if (pick) {
    const alts = live.slice(1).filter((x) => x.cov.some((h) => pick.cov.includes(h))).map((x) => x.b)
    steps.push(toStep(pick, alts))
    for (const h of pick.cov) {
      covered.add(h)
      stepOf[h] = steps.length
    }
  }

  // ③ 배우기 — ② 가 덮지 않은 첫 ○ 줄의 첫 자료(끝냄·안 함 자료는 건너뛴다). 나머지 자료는 '자료 N개 더'.
  for (const l of open)
    for (const it of l.learn) if (markOf(marks, l.hash, 'learn', it.ref)?.status === 'done') done.push({ type: 'learn', line: l, item: it, more: [] })
  for (const l of open) {
    if (covered.has(l.hash)) continue
    const items = l.learn.filter((it) => !closed(markOf(marks, l.hash, 'learn', it.ref)))
    if (!items.length) continue
    steps.push({ type: 'learn', line: l, item: items[0], more: items.slice(1) })
    stepOf[l.hash] = steps.length
    break
  }

  // 이미 적었다고 한 △ 줄은 다음 버전에서 ✓ 가 될 줄이라 '그다음'에도 올리지 않는다.
  const later = ordered.filter((l) => !(l.hash in stepOf) && !(l.evidenceOnly && markOf(marks, l.hash, 'line', WRITE_ITEM)?.status === 'done'))
  return { steps, done, later, stepOf }
}

/** 공고 화면의 계획. AI 초안은 다 만들어진 것만(만드는 중이면 공고 줄로 만든 틀이 대신한다). */
export function planOf(v: Pick<GapView, 'lines' | 'gaps' | 'projects' | 'ideas'>, marks: GapMark[] = []): Plan {
  const ideas = v.ideas.status === 'done' || v.ideas.status === 'off' || v.ideas.status === 'failed' ? v.ideas.items : []
  const candidates: BuildItem[] = [...ideas.map((idea) => ({ kind: 'idea' as const, idea })), ...v.projects.map((project) => ({ kind: 'project' as const, project }))]
  return planCore({ ordered: orderedLines(v), candidates, marks })
}

/** 직무 기술 순서 — 모집 중 공고 수가 많은 것부터(같으면 열쇠 순). */
export function rankSkills(skills: RoleSkill[]): RoleSkill[] {
  return [...skills].sort((a, b) => b.n - a.n || (a.key < b.key ? -1 : a.key > b.key ? 1 : 0))
}

/** 직무 화면의 계획 — ○ 기술을 많이 찾는 순서로 줄처럼 세워 같은 규칙을 쓴다(직무에는 △ 가 없다). */
export function planOfRole(v: Pick<RoleView, 'skills'>, marks: GapMark[] = []): Plan {
  const open = rankSkills(v.skills).filter((s) => !s.mine && s.hash)
  const ordered = open.map((s, i) => ({ ...skillLine(s), rank: i + 1 }))
  const candidates: BuildItem[] = open.filter((s) => s.project).map((s) => ({ kind: 'project' as const, project: s.project! }))
  return planCore({ ordered, candidates, marks })
}

/** 직무 한눈에 — 많이 찾는 앞 top 개를 '이력서에 보여요'·'안 보여요'로 가르고 나머지는 접는다. */
export function roleOverview(skills: RoleSkill[], top = 12): { shown: RoleSkill[]; open: RoleSkill[]; rest: RoleSkill[] } {
  const r = rankSkills(skills)
  const head = r.slice(0, top)
  return { shown: head.filter((s) => s.mine), open: head.filter((s) => !s.mine), rest: r.slice(top) }
}

/** 칩 옆 짧은 숫자 — '121건(29%)'. 비율은 30건 이상일 때만. */
export function roleShortText(s: RoleSkill, n: number): string {
  return `${s.n.toLocaleString()}건${s.share != null && n >= 30 ? `(${s.share}%)` : ''}`
}

export function roleSummary(v: Pick<RoleView, 'role' | 'career' | 'n' | 'skills'>, top = 12): string {
  const head = rankSkills(v.skills).slice(0, top)
  return `${v.role} · ${v.career} 모집 중 ${v.n.toLocaleString()}건 기준 · 자주 찾는 기술 ${head.length}개 중 ${head.filter((s) => s.mine).length}개가 이력서에 보여요.`
}

/** 계획에 없는 줄을 펼쳤을 때 보일 다음 한 걸음 — 배울 자료 먼저, 없으면 그 줄을 덮는 다른 프로젝트. */
export function nextOf(line: GapLine, v: Pick<GapView, 'lines' | 'gaps' | 'projects' | 'ideas'> | null, marks: GapMark[] = [], extra: BuildItem[] = []): PlanStep | null {
  if (line.evidenceOnly) return { type: 'write', lines: [line] }
  if (line.status !== 'missing') return null
  const items = line.learn.filter((it) => !closed(markOf(marks, line.hash, 'learn', it.ref)))
  if (items.length) return { type: 'learn', line, item: items[0], more: items.slice(1) }
  const cands: BuildItem[] = v ? [...v.ideas.items.map((idea) => ({ kind: 'idea' as const, idea })), ...v.projects.map((project) => ({ kind: 'project' as const, project }))] : extra
  const b = cands.find((c) => buildCovers(c).includes(line.hash) && !(c.kind === 'idea' && c.idea.grade?.verdict === 'bad') && !closed(projectMark(marks, buildCovers(c), buildId(c))))
  if (!b) return null
  return { type: 'build', item: b, id: buildId(b), title: b.kind === 'idea' ? b.idea.title : b.project.title, covers: [line], alts: [] }
}

/** 첫 화면의 한 문장(두 줄). 점수·% 없이 분모가 있는 셈. */
export function heroText(v: { lines: GapLine[]; status: string; baseStatus: string | null }, plan: Plan): { lead: string; strong: string; rest: string } {
  const req = v.lines.filter((l) => l.kind === 'required')
  const base = req.length ? req : v.lines
  const kindName = req.length ? '자격요건' : '우대'
  const shown = base.filter((l) => l.status === 'met' && !l.evidenceOnly).length
  const unknown = v.lines.filter((l) => l.status === 'unknown').length
  const noEvidence = v.lines.filter((l) => l.status === 'unknown' && l.type === 'hard').length
  const lead = `${kindName} ${base.length}줄 중 `
  const strong = shown ? `${shown}줄은 근거가 이미 보여요.` : '근거가 보이는 줄은 아직 없어요.'
  const n = plan.steps.length
  let rest: string
  if (n) rest = `남은 줄은 아래 ${n}가지${plan.later.length ? '부터' : '로'} 채울 수 있어요.`
  else if (noEvidence) rest = `이력서에 근거가 안 보이는 요건이 ${noEvidence}줄 남아 있어요.`
  else if (v.status === 'none_missing' || v.baseStatus === 'none_missing' || !v.lines.some((l) => l.status === 'missing' || l.evidenceOnly))
    rest = unknown ? `확인할 수 있는 줄은 모두 이력서에 보여요 · 확인 못한 줄 ${unknown}개.` : '확인할 수 있는 줄은 모두 이력서에 보여요.'
  else rest = '남은 줄에 연결된 자료가 아직 없어요. 아래 공고 줄 전체에서 줄마다 볼 수 있어요.'
  return { lead, strong, rest }
}

/** 상태 단추 하나 — 할 것 → 하는 중 → 끝냄. */
export function nextMark(s: MarkStatus | null | undefined): { label: string; to: MarkStatus } {
  return s === 'doing' ? { label: FINISH, to: 'done' } : { label: START, to: 'doing' }
}

/** GET /gap/targets 의 한 줄 → 이 화면에서 갈 수 있는 목표. */
export function targetOf(t: { kind: string; ref: string }): GapTarget | null {
  return parseGap(`${t.kind}:${t.ref}`)
}

// ── 회사 화면(회사 한 곳 × 직군) — 숫자는 늘 '공고 N건 중 k건'(비율 없음) ─────────────────

export const COMPANY_TITLE = '이 회사에서 찾는 것'
export const COMPANY_COMPARED = '이 회사의 모집 중 공고를 한 건씩 이력서와 견주고, 같은 줄은 한 번으로 모았어요. 합격을 뜻하지 않아요.'
export const ALL_ROLE_LABEL = '전체'

/** '공고 4건 중 3건' — 회사 화면의 유일한 숫자 꼴. */
export function companyCountText(k: number, n: number): string {
  return `공고 ${n.toLocaleString()}건 중 ${k.toLocaleString()}건`
}

/** 줄 옆 짧은 숫자 — '4건 중 3건 · 자격요건 2'. */
export function companyLineText(l: { k: number; kReq: number }, n: number): string {
  if (!l.k) return ''
  return `${companyCountText(l.k, n)}${l.kReq && l.kReq !== l.k ? ` · 자격요건 ${l.kReq}건` : ''}`
}

/** 회사 기술 순서 — 적은 공고 수 → 자격요건 수 → 열쇠. */
export function rankCompanySkills(skills: CompanySkill[]): CompanySkill[] {
  return [...skills].sort((a, b) => b.k - a.k || b.kReq - a.kReq || (a.key < b.key ? -1 : a.key > b.key ? 1 : 0))
}

/** 자주 요구하는 것 — 공고 2건 이상이 적은 기술(공고가 1~2건이면 전부), 앞 top 개. */
export function companyOverview(v: Pick<CompanyView, 'skills' | 'n'>, top = 12): { shown: CompanySkill[]; open: CompanySkill[]; rest: CompanySkill[] } {
  const r = rankCompanySkills(v.skills)
  const often = v.n >= 3 ? r.filter((s) => s.k >= 2) : r
  const head = often.slice(0, top)
  const inHead = new Set(head.map((s) => s.key))
  return { shown: head.filter((s) => s.mine), open: head.filter((s) => !s.mine), rest: r.filter((s) => !inHead.has(s.key)) }
}

/** 첫 문장 — '카카오 · 백엔드 모집 중 4건 기준 · 자주 요구하는 것 9개 중 6개가 이력서에 보여요.' */
export function companySummary(v: Pick<CompanyView, 'company' | 'role' | 'n' | 'skills'>): { lead: string; strong: string } {
  const ov = companyOverview(v)
  const total = ov.shown.length + ov.open.length
  const lead = `${v.company.name} · ${v.role ?? '개발 직군'} 모집 중 ${v.n.toLocaleString()}건 기준 · `
  if (!total) return { lead, strong: '공고에서 읽은 기술이 아직 없어요.' }
  return { lead, strong: `자주 요구하는 것 ${total}개 중 ${ov.shown.length}개가 이력서에 보여요.` }
}

/** 회사 ○ 기술 → 공고 화면 카드와 같은 모양의 줄. */
export function companySkillLine(s: CompanySkill): GapLine {
  return { hash: s.hash, kind: s.kReq ? 'required' : 'preferred', text: s.name, status: 'missing', partial: false, stacksMet: [], stacksMissing: [s.name], quote: null, learn: s.learn, project: s.project?.id ?? null, noMaterial: s.learn.length === 0, stacksAlt: [], evidenceOnly: false, tier: null, rank: null, guide: null, gist: null, type: null, blocked: false, strength: null, shallow: null, market: null }
}

// ── 줄 길잡이(대표 2026-12-09) — 자격요건·우대 줄이 화면의 뼈대 ─────────────────────
// "자격조건 하고 우대사항이 가장 중요 … 필요한 부분도 지목해 주고, 어떻게 공부하고 어떻게 이력서를 쓸지도"
// + "공부하면 되니깐 그 부분은 어떻게 끄집어낼 수 있을지" — 줄마다 ① 필요한 것 ② 내 경험에서 끄집어내기 ③ 이력서에 쓰는 법
// ④ 경험이 없다면(접힘). 회원이 질문에 적은 답은 이 화면의 메모리와 이력서 쓰기 폼에만 간다(서버·모델로 보내지 않는다).

export const GUIDE_ITEM = 'guide'
export const BLOCK_HEAD = { need: '필요한 것', draw: '내 경험에서 끄집어내기', write: '이력서에 쓰는 법', study: '경험이 없다면' } as const
export const WEEK_HEAD = '이번 주 먼저 할 것'
export const WEEK_SUB = '끄집어내기 → 만들기 → 배우기 순 · 누르면 그 줄로 가요'
export const WEEK_LABEL = { draw: '끄집어내기', build: '만들기', learn: '배우기' } as const
export const NEAR_NOTE = '이 공고 줄과 가까운 내 이력서 줄이에요. 아래 질문에 답하면 숨어 있던 사실이 문장이 돼요.'
export const NO_NEAR = '가까운 줄이 아직 안 보여요. 아래 질문에 답해 보세요 — 해 본 일이 있다면 문장이 돼요.'
export const REWRITE_HEAD = '이 줄을 이렇게 바꿔 보세요'
export const MODEL_HEAD = '이렇게 써 볼 수 있어요'
export const COMPOSED_HEAD = '내 답으로 만든 문장'
export const BLANK_NOTE = '[측정값]·[무엇] 은 직접 채우는 자리예요. 모르는 숫자는 지어 쓰지 말고 비워 두세요.'
export const ANSWER_NOTE = '답은 이 화면과 이력서 쓰기 폼에만 있어요. 저장하거나 AI 에 보내지 않아요.'
export const INSERT_LABEL = '이력서에 넣기'
export const STUDY_STEP_LABEL = { basics: '기초', hands: '손으로 해 보기', check: '확인 질문', more: '더 읽기' } as const
export const SOFT_STEP_LABEL = { basics: '보여 주는 법', hands: '셀 수 있는 것', check: '말해 보기', more: '더 읽기' } as const
export const SECTION_HEAD = { required: '자격요건', preferred: '우대' } as const

/** 답 한 칸 — 제어 문자·겹친 빈칸을 지우고 120자. */
export function cleanAnswer(s: string): string {
  // eslint-disable-next-line no-control-regex
  return s.replace(/[\u0000-\u001f\u007f]/g, ' ').replace(/\s+/g, ' ').trim().slice(0, 120)
}

/**
 * 이력서에 쓰는 문장 — 답이 없으면 서버의 본보기(가까운 줄이 있으면 그 줄을 고친 것). 답이 있으면 **코드로** 합친다:
 * 인용한 내 줄(없으면 [무엇]) — 질문 틀에 넣은 답들, 숫자가 하나도 없으면 '결과 [측정값]' 빈칸을 붙인다(숫자를 지어 넣지 않는다).
 */
export function composeSentence(g: Pick<LineGuide, 'questions' | 'write'>, answers: Record<string, string>, extra: string[] = []): string {
  if (!g.write) return ''
  const parts = [
    ...g.questions.map((q) => {
      const a = cleanAnswer(answers[q.id] ?? '')
      return a ? q.frame.replace('{a}', a) : ''
    }),
    ...extra.map(cleanAnswer),
  ].filter(Boolean)
  if (!parts.length) return g.write.rewrite ?? g.write.model
  const base = g.write.from ? g.write.from.text.replace(/[\s.]+$/, '') : '[무엇]'
  const body = parts.join(', ')
  return `${base} — ${body}${/\d|\[측정값\]/.test(body) ? '' : ' · 결과 [측정값]'}.`
}

/** 화면 뼈대 — 자격요건·우대 두 칸, 칸 안은 ○·△(서버 빈칸 순서) → ? → ✓. */
export function lineSections(v: Pick<GapView, 'lines' | 'gaps'>): { required: GapLine[]; preferred: GapLine[] } {
  const rank = new Map(v.gaps.map((g) => [g.hash, g.rank]))
  const pos = new Map(v.lines.map((l, i) => [l.hash, i]))
  const grp = (l: GapLine) => (l.status === 'missing' || l.evidenceOnly ? 0 : l.status === 'unknown' ? 1 : 2)
  const sort = (ls: GapLine[]) => [...ls].sort((a, b) => grp(a) - grp(b) || (rank.get(a.hash) ?? 1e9) - (rank.get(b.hash) ?? 1e9) || pos.get(a.hash)! - pos.get(b.hash)!)
  return { required: sort(v.lines.filter((l) => l.kind === 'required')), preferred: sort(v.lines.filter((l) => l.kind === 'preferred')) }
}

/** ○·△ 줄은 처음부터 펼친다(세 블록이 보이게), ✓·? 는 접는다. */
export function openByDefault(l: Pick<GapLine, 'status' | 'evidenceOnly'>): boolean {
  return l.status === 'missing' || l.evidenceOnly
}

/** 줄 표시(할 것·하는 중·끝냄·안 함)는 줄 줄에 단다 — 열쇠 (줄 해시, 'line', 'guide'). */
export function lineMark(marks: GapMark[], hash: string): GapMark | null {
  return markOf(marks, hash, 'line', GUIDE_ITEM)
}

export type WeekItem = { hash: string; kind: keyof typeof WEEK_LABEL; title: string; line: GapLine }

function drawTitle(l: GapLine): string {
  if (l.shallow) return `${josa(l.stacksMet.join(', '), '으로', '로')} ${josa(l.shallow, '을', '를')} 한 일과 결과를 한 줄로`
  if (l.evidenceOnly) return `${josa(l.stacksMet.join(', '), '으로', '로')} 한 일을 경력·프로젝트 줄에 한 줄로`
  const hits = (l.guide?.near[0]?.hits ?? []).slice(0, 2)
  const what = l.stacksMissing.length ? l.stacksMissing.join(', ') : '이 줄'
  return hits.length ? `${hits.join('·')} 경험에서 ${what} 끄집어내기` : `내 경험에서 ${what} 끄집어내기`
}

/**
 * 이번 주 먼저 할 것(≤3) — 줄로 가는 요약일 뿐 내용은 줄에 있다. ① 끄집어내기: △ 줄과, 가까운 내 이력서 줄이 있는 ○ 줄
 * (자격요건 먼저, 서버 순서) ② 만들기: 계획의 프로젝트가 덮는 줄 ③ 배우기: 자료가 있는 남은 ○ 줄. 끝냄·안 함 표시한 줄은 뺀다.
 */
export function weekPlan(v: Pick<GapView, 'lines' | 'gaps' | 'projects' | 'ideas'>, marks: GapMark[] = [], max = 3): WeekItem[] {
  const shut = (l: GapLine) => closed(lineMark(marks, l.hash))
  const ordered = orderedLines(v).filter((l) => !shut(l))
  const out: WeekItem[] = []
  const seen = new Set<string>()
  const add = (l: GapLine, kind: WeekItem['kind'], title: string) => {
    if (out.length >= max || seen.has(l.hash)) return
    seen.add(l.hash)
    out.push({ hash: l.hash, kind, title, line: l })
  }
  for (const l of ordered) if (l.evidenceOnly || (l.status === 'missing' && (l.guide?.near.length ?? 0) > 0)) add(l, 'draw', drawTitle(l))
  for (const s of planOf(v, marks).steps) {
    if (s.type !== 'build') continue
    const l = s.covers.find((c) => !seen.has(c.hash) && !shut(c))
    if (l) add(l, 'build', s.title)
  }
  for (const l of ordered) if (l.status === 'missing' && !l.evidenceOnly && l.learn.length) add(l, 'learn', `${l.stacksMissing.join(', ') || l.text} 익히기`)
  return out
}

/** 첫 문장 — 분모가 있는 셈은 그대로, 둘째 줄은 줄 길잡이 안내. */
export function heroGuideText(v: { lines: GapLine[]; status: string; baseStatus: string | null }, week: WeekItem[]): { lead: string; strong: string; rest: string } {
  const h = heroText(v, { steps: [], done: [], later: [], stepOf: {} })
  if (!v.lines.some((l) => l.status === 'missing' || l.evidenceOnly)) return h
  return { ...h, rest: week.length ? `아래 줄마다 필요한 것과 끄집어낼 것을 짚었어요 · 이번 주에는 ${week.length}가지부터.` : '아래 줄마다 필요한 것과 쓰는 법을 짚었어요.' }
}
