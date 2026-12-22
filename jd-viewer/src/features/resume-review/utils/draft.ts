/**
 * 반영한 제안으로 새 버전 초안을 만든다 — 점검한 버전의 글은 그대로 두고, 그 글에 고친 자리만 바꾼 사본을 낸다.
 *
 * · 자리는 서버가 준 `span_start/end`(그 칸 글의 코드 포인트 자리). 그 자리의 글이 `quote` 와 다르면
 *   글에서 `quote` 를 찾아 쓰고, 그래도 없으면 그 제안은 글에 손대지 않는다(화면이 '직접 옮겨 주세요'라고 알린다).
 * · AI 가 비워 둔 칸 `[…]` 은 사람이 채운 값으로만 채운다 — 비어 있으면 반영할 수 없다(숫자를 지어내지 않는 화면 쪽 문).
 * · 고친 글은 메모리에만 있다(서버의 반응 기록에는 글 칸이 없다).
 */
import type { Compose, ComposeOutcome, ItemKind, ReasonCode, ReviewItem } from '../api'
import { indexOfCp, SECTION_KEYS, SECTION_LABEL, sliceCp, type Block, type SectionKey, type Sections } from './sections'

export type Decision = {
  action: 'accepted' | 'edited' | 'rejected'
  /** 글에 들어갈 문장 — 고쳐서 반영한 글, 또는 빈칸을 채운 고친 글. 없으면 제안 그대로. */
  text?: string
  reason?: ReasonCode
  /** AI 문장 만들기를 거친 사실 확인 카드 — 그 줄에 무엇을 골랐는지 남긴다. */
  compose?: { id: number; outcome: ComposeOutcome }
}
export type Decisions = Record<number, Decision | undefined>

export type Span = { start: number; end: number }

/** 제안이 가리키는 자리 — 서버 자리가 원문과 맞으면 그것, 아니면 글에서 찾은 자리. 없으면 null. */
export function resolveSpan(sectionText: string, item: Pick<ReviewItem, 'span_start' | 'span_end' | 'quote'>): Span | null {
  const { span_start: s, span_end: e, quote } = item
  if (s != null && e != null && e > s && (!quote || sliceCp(sectionText, s, e) === quote)) return { start: s, end: e }
  if (!quote) return null
  const i = indexOfCp(sectionText, quote)
  return i < 0 ? null : { start: i, end: i + Array.from(quote).length }
}

const SLOT = /\[([^[\]\n]{1,40})\]/g

/** 고친 글 안의 빈칸 이름들 — `"[맡은 기능]을 개발해 [달라진 점]"` → `['맡은 기능', '달라진 점']`. */
export function slotsOf(text: string): string[] {
  return Array.from(text.matchAll(SLOT), (m) => m[1])
}

/** 빈칸을 채운 글. 하나라도 비어 있으면 null — 대괄호가 남은 글은 이력서에 넣지 않는다. */
export function fillSlots(text: string, values: string[]): string | null {
  let i = 0
  let missing = false
  const out = text.replace(SLOT, () => {
    const v = (values[i] ?? '').trim()
    i += 1
    if (!v) missing = true
    return v
  })
  return missing ? null : out
}

/** 사실 확인 카드의 물음들 — 서버가 줄바꿈으로 이어 보낸다. */
export function questionsOf(suggestion: string): string[] {
  return suggestion
    .split('\n')
    .map((q) => q.trim())
    .filter(Boolean)
}

/** 사실 확인을 '반영'했을 때 들어갈 문장 — 원문 뒤 괄호에 내가 적은 답. 답이 하나라도 비면 null. */
export function askFactText(quote: string, answers: string[], nQuestions: number): string | null {
  const a = Array.from({ length: nQuestions }, (_, i) => answers[i]?.trim() ?? '')
  if (a.length < nQuestions || a.some((x) => !x)) return null
  return `${quote} (${a.join(', ')})`
}

// 숫자 + 단위(아는 단위만 — 조사가 딸려 오지 않게). '2024년'·'3월' 같은 때는 측정값이 아니다.
const NUM_UNIT = /(?<![A-Za-z0-9.])(\d+(?:[.,]\d+)*)\s*(%p|%|ms|fps|ma|gb|mb|tb|kb|rps|tps|qps|초|분|시간|일|주|개월|건|개|회|명|배|원|줄|편|대|만|천|억)?/gi
const DATE = /^(?:(?:19|20)\d\d\s*년|\d{1,2}\s*월)/

/** compose 줄에 회원의 고름을 달 수 있나 — 서버는 끝난(done) 줄에만 결과를 받는다(실패·시간 초과 줄은 404). */
export function composeTag(c: Compose | undefined, outcome: ComposeOutcome): { compose?: { id: number; outcome: ComposeOutcome } } {
  return c && c.status === 'done' ? { compose: { id: c.id, outcome } } : {}
}

/**
 * AI 문장을 만든 뒤 — 그 문장에 면접관이 붙일 꼬리 질문(모델 없이, 내 답의 숫자로만). 최대 3개.
 * 숫자 문장은 '어떻게 쟀나' → 기술 선택 이유 → 내 몫과 팀 몫 순서로 묻는다(이력서 숫자는 면접에서 가장 먼저 검증된다).
 * 단위가 같은 두 값이면 전→후로, 다르면 쉼표로 잇는다.
 */
export function interviewFollowUps(answers: string[]): string[] {
  const found: { text: string; unit: string }[] = []
  for (const a of answers) {
    for (const m of a.matchAll(NUM_UNIT)) {
      if (!m[2] || DATE.test(a.slice(m.index ?? 0))) continue             // 단위 없는 수(버전·이름의 숫자)와 때는 측정값이 아니다
      const text = m[1] + m[2]
      if (!found.some((f) => f.text === text)) found.push({ text, unit: m[2].toLowerCase() })
    }
  }
  const pair = found.slice(0, 2)
  const joined = pair.length === 2 && pair[0].unit === pair[1].unit ? `${pair[0].text} → ${pair[1].text}` : pair.map((f) => f.text).join(', ')
  const out: string[] = []
  if (pair.length) out.push(`${joined} — 이 값은 무엇으로, 어떤 조건에서 쟀나요?`)
  out.push('그 방법을 고른 이유와, 검토했지만 고르지 않은 다른 방법은 무엇이었나요?')
  out.push('이 일에서 직접 한 부분과 팀이 한 부분을 나눠 말해 주세요.')
  return out.slice(0, 3)
}

/** 앞 버전의 위치나 처리 기록은 재사용하지 않는다. 지금 글에서 유일한 인용만 자동 반영한다. */
export function previousFacts(sections: Sections, items: ReviewItem[], answers: Record<number, string[]>) {
  const edits: Decisions = {}
  const notes: { item: ReviewItem; text: string }[] = []
  for (const item of items) {
    if (item.kind !== 'ask_fact') continue
    const values = answers[item.id] ?? []
    if (!values.some(v => v.trim())) continue
    const { quote, section } = item
    const text = askFactText(quote, values, questionsOf(item.suggestion).length)
    notes.push({ item, text: values.filter(v => v.trim()).join(', ') })
    const src = sections[section]
    if (!text || !quote.trim() || !src.includes(quote) || src.indexOf(quote) !== src.lastIndexOf(quote)) continue
    if (src.slice(src.indexOf(quote) + quote.length).trimStart().startsWith('(')) continue
    edits[item.id] = { action: 'accepted', text }
  }
  const draft = assembleDraft(sections, items, edits)
  return { ...draft, notes }
}

/** 옮기기 제안이 가리키는 칸 — 제안 글에서 다른 칸 이름을 찾는다. 못 찾으면 null(사람이 직접 옮긴다). */
export function moveTarget(item: Pick<ReviewItem, 'section' | 'suggestion'>): SectionKey | null {
  const s = item.suggestion
  let best: { key: SectionKey; at: number } | null = null
  for (const k of SECTION_KEYS) {
    if (k === item.section) continue
    const at = Math.max(s.lastIndexOf(SECTION_LABEL[k]), s.lastIndexOf(k))
    if (at >= 0 && (!best || at > best.at)) best = { key: k, at }
  }
  return best?.key ?? null
}

/** 이 결정이 글의 그 자리를 무엇으로 바꾸나. undefined = 글을 바꾸지 않는다. */
function replacement(kind: ItemKind, item: ReviewItem, d: Decision): string | undefined {
  if (d.action === 'rejected') return undefined
  if (kind === 'check') return undefined
  if (d.action === 'edited') return d.text?.trim() ? d.text.trim() : undefined
  if (kind === 'remove' || kind === 'move') return ''
  if (kind === 'rewrite') {
    const t = d.text ?? item.suggestion
    // 채우지 않은 빈칸이 남은 글은 넣지 않는다.
    return t.trim() && slotsOf(t).length === 0 ? t.trim() : undefined
  }
  // ask_fact — 내가 답을 채운 문장이 있을 때만.
  return d.text?.trim() ? d.text.trim() : undefined
}

/** 문장을 뺄 때 같이 치울 자리 — 뒤따르는 공백, 줄 전체였으면 그 줄바꿈, 글 끝이었으면 앞의 공백. */
function widenRemoval(cps: string[], span: Span, floor: number): Span {
  let { start, end } = span
  while (end < cps.length && (cps[end] === ' ' || cps[end] === '\t')) end += 1
  const lineStart = start === 0 || cps[start - 1] === '\n'
  if (lineStart && end < cps.length && cps[end] === '\n') end += 1
  else if (end === cps.length) while (start > floor && /\s/.test(cps[start - 1])) start -= 1
  return { start, end }
}

export type DraftResult = {
  sections: Sections
  /** 글에 실제로 들어간 제안 id. */
  applied: number[]
  /** 그 제안이 새 글의 어디에 들어갔나 — 그 제안의 칸 안에서의 자리(코드 포인트). 뺀 문장은 길이 0. 서버에 글 없이 자리만 보낸다. */
  spans: { item_id: number; span_start: number; span_end: number }[]
  /** 반영을 눌렀지만 글에 넣지 못한 제안 id(자리를 못 찾음·다른 제안과 겹침·옮길 칸을 모름·내 글이 없음) — 사람이 새 버전을 쓸 때 직접 고친다. */
  manual: number[]
}

/** 점검한 버전의 글 + 내 결정 → 새 버전 초안. 원본은 바꾸지 않는다. */
export function assembleDraft(sections: Sections, items: ReviewItem[], decisions: Decisions): DraftResult {
  const out: Sections = { ...sections }
  const applied: number[] = []
  const spans: DraftResult['spans'] = []
  const manual: number[] = []
  const appended: Partial<Record<SectionKey, string[]>> = {}

  for (const key of SECTION_KEYS) {
    const edits: { span: Span; insert: string; id: number; move?: { to: SectionKey; text: string } }[] = []
    for (const it of items) {
      if (it.section !== key) continue
      const d = decisions[it.id]
      if (!d || d.action === 'rejected' || it.kind === 'check') continue
      const insert = replacement(it.kind, it, d)
      const span = resolveSpan(sections[key], it)
      if (insert === undefined || !span) {
        manual.push(it.id)
        continue
      }
      if (it.kind === 'move' && d.action === 'accepted') {
        const to = moveTarget(it)
        if (!to) {
          manual.push(it.id)
          continue
        }
        edits.push({ span, insert, id: it.id, move: { to, text: sliceCp(sections[key], span.start, span.end) } })
      } else {
        edits.push({ span, insert, id: it.id })
      }
    }
    // 앞에서부터 겹치지 않는 것만 고른다 — 겹친 뒤쪽 제안은 사람이 직접 고친다.
    edits.sort((a, b) => a.span.start - b.span.start)
    const src = Array.from(sections[key])
    const built: string[] = []
    let cursor = 0
    for (const e of edits) {
      if (e.span.start < cursor) {
        manual.push(e.id)
        continue
      }
      const span = e.insert === '' ? widenRemoval(src, e.span, cursor) : e.span
      built.push(...src.slice(cursor, span.start))
      const at = built.length
      built.push(...Array.from(e.insert))
      spans.push({ item_id: e.id, span_start: at, span_end: built.length })
      applied.push(e.id)
      cursor = span.end
      if (e.move) (appended[e.move.to] ??= []).push(e.move.text)
    }
    built.push(...src.slice(cursor))
    out[key] = built.join('')
  }
  for (const key of SECTION_KEYS) {
    const add = appended[key]
    if (add?.length) out[key] = [out[key].replace(/\s+$/, ''), ...add].filter(Boolean).join('\n')
  }
  const byId = (a: number, b: number) => a - b
  return { sections: out, applied: applied.sort(byId), spans: spans.sort((a, b) => a.item_id - b.item_id), manual: manual.sort(byId) }
}

/** 서버가 기억하는 내 마지막 반응 → 화면의 결정. 고친 글은 서버에 없으므로 비어 온다. */
export function decisionsFromReactions(reactions: { item_id: number; action: Decision['action']; reason_code: ReasonCode | null }[]): Decisions {
  const out: Decisions = {}
  for (const r of reactions) out[r.item_id] = { action: r.action, reason: r.reason_code ?? undefined }
  return out
}

/** 화면 번호가 붙은 제안. */
export type Numbered = { item: ReviewItem; n: number }

/** 제안을 그 문장 조각에 붙인다 — 자리가 겹치는 첫 조각 하나에만. 자리를 못 찾은 제안은 그 칸의 '칸 전체'(loose)로 간다. */
export function placeItems(sectionText: string, blocks: Block[], list: Numbered[]): { byBlock: Map<number, Numbered[]>; loose: Numbered[] } {
  const byBlock = new Map<number, Numbered[]>()
  const loose: Numbered[] = []
  for (const x of list) {
    const span = resolveSpan(sectionText, x.item)
    const i = span ? blocks.findIndex((b) => span.start < b.end && span.end > b.start) : -1
    if (i < 0) loose.push(x)
    else byBlock.set(i, [...(byBlock.get(i) ?? []), x])
  }
  return { byBlock, loose }
}

/**
 * 화면 번호 — 글에 나오는 순서(칸 순서 → 그 칸 안의 자리)로 1부터. 자리를 모르는 제안은 그 칸의 맨 앞.
 * 서버가 준 순서(rank_shown)는 같은 자리끼리의 순서로만 쓴다.
 */
export function numberItems(sections: Sections, items: ReviewItem[]): Numbered[] {
  const at = (it: ReviewItem) => resolveSpan(sections[it.section], it)?.start ?? -1
  return items
    .slice()
    .sort((a, b) => SECTION_KEYS.indexOf(a.section) - SECTION_KEYS.indexOf(b.section) || at(a) - at(b) || a.seq - b.seq)
    .map((item, i) => ({ item, n: i + 1 }))
}
