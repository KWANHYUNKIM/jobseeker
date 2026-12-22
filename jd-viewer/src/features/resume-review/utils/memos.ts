import type { ReviewItem } from '../api'
import { SECTION_KEYS, SECTION_LABEL, type SectionKey, type Sections } from './sections'

/**
 * 검토 메모(시안 v7) — 이력서를 문서 그대로 두고, 고칠 곳에 붙이는 말.
 *   fix  = AI 점검이 찾은 문장(보완 필요) · add = 공고가 요구하는데 이력서에 없는 기술(추가 내용 필요) · good = 잘된 점.
 * 입력칸은 없다 — '여기에 이런 내용이 더 필요해요'라고만 알리고, 고치는 건 문서에서 한다.
 * 번호는 fix·add 에만, 문서에 나오는 순서로 단다(잘된 점은 ✓).
 */
export type MemoType = 'fix' | 'add' | 'good'
export type Gain = { jobs: number; line: string; to_high: number; to_mid: number }
export type Memo = {
  key: string
  type: MemoType
  n: number | null
  section: SectionKey
  title: string
  body: string
  why?: string
  /** 문서에서 칠할 글 — 그 칸 안의 한 줄(여러 줄 인용은 첫 줄). 없으면 칸 끝의 콜아웃. */
  quote?: string
  /** 점검 제안(fix) — 버튼이 반응을 남긴다. */
  item?: ReviewItem
  /** add 메모가 놓일 자리 — 경력은 첫 회사 블록 뒤, 나머지는 칸 끝. */
  at?: 'first-block' | 'end'
}

/** 메모 종류별 색 — 번호 동그라미·문서의 형광펜·목록의 점. */
export const MEMO_COLOR: Record<MemoType, { badge: string; mark: string; dot: string }> = {
  fix: { badge: 'bg-[#e8730c] text-white', mark: 'bg-[linear-gradient(transparent_55%,#ffd8b8_55%)]', dot: 'bg-[#e8730c]' },
  add: { badge: 'bg-[#2f6fd6] text-white', mark: 'bg-[linear-gradient(transparent_55%,#cfe3ff_55%)]', dot: 'bg-[#2f6fd6]' },
  good: { badge: 'bg-[#0f7b4a] text-white', mark: 'bg-[linear-gradient(transparent_55%,#c9eed9_55%)]', dot: 'bg-[#0f7b4a]' },
}

const ADD_MAX = 2
/** 전후 숫자가 있는 줄(6~8초 → 0.15초, 30% 단축, 1억 건 …) — 잘된 점 후보. */
const NUMBERED_RESULT = /\d[\d.,~]*\s*[가-힣A-Za-z%]{0,3}\s*(→|에서)\s*\d|\d+(\.\d+)?\s*%\s*(단축|향상|감소|개선|줄)/

export const firstLine = (s: string) => s.split('\n').map((x) => x.trim()).find(Boolean) ?? ''

function fixText(item: ReviewItem): { title: string; body: string } {
  const title = item.reason.replace(/\.$/, '') || '보완하면 좋은 문장이에요'
  switch (item.kind) {
    case 'ask_fact':
      return { title, body: `${item.suggestion.trim()} 그 답을 이 문장에 한 줄로 더해 보세요.` }
    case 'rewrite':
      return { title, body: '이렇게 바꿔 보면 어때요?' }
    case 'remove':
      return { title, body: '이 문장은 빼는 편이 나아요.' }
    default:
      return { title, body: item.suggestion.trim() }
  }
}

function score(g: Gain) {
  return g.to_high * 3 + g.to_mid
}

export function gainText(g: Pick<Gain, 'to_high' | 'to_mid'>): string {
  return [g.to_high ? `유력 +${g.to_high}곳` : null, g.to_mid ? `보통 +${g.to_mid}곳` : null].filter(Boolean).join(' · ')
}

/** 이력서 글(지금 고친 글) + 남은 점검 제안 + 빈칸별 효과 → 메모. 이미 이력서에 적힌 기술의 add 메모는 만들지 않는다. */
export function buildMemos(sections: Sections, items: ReviewItem[], gains: Record<string, Gain> | null, hidden: ReadonlySet<string> = new Set()): Memo[] {
  const out: Memo[] = []
  for (const item of items) {
    const quote = firstLine(item.quote)
    out.push({ key: `i${item.id}`, type: 'fix', n: null, section: item.section, ...fixText(item), quote: quote || undefined, item })
  }
  const all = Object.values(sections).join('\n').toLowerCase()
  const adds = Object.entries(gains ?? {})
    .filter(([stack, g]) => score(g) > 0 && !all.includes(stack.toLowerCase()))
    .sort((a, b) => score(b[1]) - score(a[1]))
    .slice(0, ADD_MAX)
  adds.forEach(([stack, g], i) => {
    const section: SectionKey = i === 0 && sections.career.trim() ? 'career' : 'skill'
    out.push({
      key: `g${stack}`, type: 'add', n: null, section, at: section === 'career' ? 'first-block' : 'end',
      title: `추가 내용 필요 · ${stack}`,
      body: section === 'career'
        ? `${stack} 경험이 있다면 이 회사 경력에 어디서 무엇을 했는지 한 줄을 더해 보세요(예: ${g.line}).`
        : `${stack}를 써 봤다면 ${SECTION_LABEL[section]} 칸에 적고, 아직이면 프로젝트로 먼저 채운 뒤 적어요.`,
      why: `공고 ${g.jobs.toLocaleString()}곳이 요구 · 적으면 ${gainText(g)}`,
    })
  })
  const flagged = out.map((x) => x.quote).filter((q): q is string => !!q)
  const good = findGood(sections, flagged)
  if (good) out.push({ key: `good:${good.section}`, type: 'good', n: null, section: good.section, quote: good.line, title: '잘된 점', body: '전후 숫자가 있어 성과가 바로 보여요. 다른 줄도 이렇게 숫자로 끝내면 좋아요.' })

  const visible = out.filter((m) => !hidden.has(m.key))
  const order = (m: Memo) => {
    const text = sections[m.section]
    const at = m.quote ? text.indexOf(m.quote) : m.at === 'first-block' ? firstBlockEnd(text) : text.length
    return SECTION_KEYS.indexOf(m.section) * 1e6 + (at < 0 ? text.length : at)
  }
  visible.sort((a, b) => order(a) - order(b))
  let n = 0
  for (const m of visible) if (m.type !== 'good') m.n = ++n
  return visible
}

/** 잘된 점 — 소개·경력·프로젝트에서 전후 숫자가 있는 첫 줄(글머리표 '- ' 는 뺀 글). */
function findGood(sections: Sections, flagged: string[]): { section: SectionKey; line: string } | null {
  for (const section of ['intro', 'career', 'project'] as const) {
    for (const raw of sections[section].split('\n')) {
      const line = raw.replace(/^\s*-\s*/, '').trim()
      if (line.length >= 10 && line.length <= 160 && NUMBERED_RESULT.test(line) && !flagged.some((q) => line.includes(q) || q.includes(line))) return { section, line }
    }
  }
  return null
}

/** 회사·프로젝트 머리 줄(날짜가 든, 글머리표가 아닌 줄) — 문서에서 굵게. */
export const isHeadLine = (section: SectionKey, line: string) =>
  (section === 'career' || section === 'project') && !/^\s*-/.test(line) && /\d{4}\.\d{1,2}/.test(line)

/** 경력 칸의 첫 회사 블록이 끝나는 글자 위치(두 번째 머리 줄의 시작, 없으면 끝). */
export function firstBlockEnd(text: string): number {
  const lines = text.split('\n')
  let at = 0
  let heads = 0
  for (const ln of lines) {
    if (isHeadLine('career', ln) && ++heads === 2) return at
    at += ln.length + 1
  }
  return text.length
}

/** 칸 글에서 인용을 바꾼다(제안대로 바꾸기·빼기). 인용을 못 찾으면 null. */
export function replaceQuote(text: string, quote: string, next: string): string | null {
  const i = text.indexOf(quote)
  if (i < 0) return null
  const out = text.slice(0, i) + next + text.slice(i + quote.length)
  return next ? out : out.replace(/\n{3,}/g, '\n\n').replace(/^\s*-\s*\n/gm, '')
}
