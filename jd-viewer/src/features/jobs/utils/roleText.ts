// 공고 풀이 글의 작은 표기 — **굵게**, [n] 출처 번호, {추론} 표시 — 를 조각으로 나눈다.
// 공고 줄과 풀이의 quote 를 맞출 때는 글머리표·공백·문장부호 차이를 지운 꼴로 비교한다(engine/roles/validate.py 의 norm 과 같은 규칙).

export type RoleToken =
  | { kind: 'text'; text: string }
  | { kind: 'bold'; text: string }
  | { kind: 'ref'; n: number }
  | { kind: 'guess' }

const TOKEN = /(\*\*[^*]+\*\*|\[\d{1,2}\]|\{추론\})/g

const REF_RE = /^\[\d{1,2}\]$/

/** 문자열이 아니면(데이터 모양이 어긋나도) 빈 목록 — 화면이 하얗게 죽지 않게 절대 던지지 않는다. */
export function roleTokens(s: unknown): RoleToken[] {
  const out: RoleToken[] = []
  if (typeof s !== 'string' || !s) return out
  const parts = s.split(TOKEN)
  parts.forEach((part, i) => {
    if (!part) return
    if (part.startsWith('**') && part.endsWith('**')) out.push({ kind: 'bold', text: part.slice(2, -2) })
    else if (REF_RE.test(part)) out.push({ kind: 'ref', n: Number(part.slice(1, -1)) })
    else if (part === '{추론}') out.push({ kind: 'guess' })
    else {
      // 출처 번호 앞 공백은 지운다 — "다 ³ ." 가 아니라 "다³."
      const nextTok = parts.slice(i + 1).find((x) => x)
      const text = nextTok && REF_RE.test(nextTok) ? part.replace(/\s+$/, '') : part
      if (text) out.push({ kind: 'text', text })
    }
  })
  return out
}

/** 링크 안·title 처럼 칩을 못 넣는 자리 — 표기를 지운 맨 글. */
export const plainRole = (s: unknown): string =>
  roleTokens(s)
    .map((t) => (t.kind === 'text' || t.kind === 'bold' ? t.text : t.kind === 'guess' ? '(추론)' : ''))
    .join('')
    .trim()

export function normLine(s: unknown): string {
  if (typeof s !== 'string') return ''
  return s
    .replace(/^[\s\-•·*○●▶▪✓✔\d.)]+/, '')
    .replace(/[\s.,·!?~'"“”‘’()]+/g, '')
    .toLowerCase()
}

/** 공고 줄 하나에 붙는 풀이 줄들. 사이트가 '항목 - 하위 항목' 을 한 줄로 합치면 여럿이다.
 *  같은 풀이를 두 줄에 붙이지 않게 used 를 같이 넘긴다(한 화면에서 한 번만 놓인다).
 *  포함 관계가 없으면 오타·띄어쓰기 차이를 글자쌍 겹침(Dice) 0.8 이상으로 본다. */
export function matchRoleLines<T extends { quote: string }>(lines: T[], rowText: string, used: Set<T>): T[] {
  const n = normLine(rowText)
  if (n.length < 8) return []
  const free = lines.filter((l) => !used.has(l))
  let hits = free.filter((l) => {
    const q = normLine(l.quote)
    return q.length >= 8 && (n.includes(q) || q.includes(n))
  })
  if (!hits.length) {
    let best: T | undefined
    let score = 0
    for (const l of free) {
      const s = dice(n, normLine(l.quote))
      if (s > score) {
        score = s
        best = l
      }
    }
    hits = best && score >= 0.8 ? [best] : []
  }
  hits.forEach((h) => used.add(h))
  return hits
}

/** 글자쌍(bigram) Dice 계수 — 0..1. */
export function dice(a: string, b: string): number {
  if (a.length < 2 || b.length < 2) return 0
  const m = new Map<string, number>()
  for (let i = 0; i < a.length - 1; i++) {
    const k = a.slice(i, i + 2)
    m.set(k, (m.get(k) ?? 0) + 1)
  }
  let inter = 0
  for (let i = 0; i < b.length - 1; i++) {
    const k = b.slice(i, i + 2)
    const c = m.get(k) ?? 0
    if (c) {
      inter++
      m.set(k, c - 1)
    }
  }
  return (2 * inter) / (a.length + b.length - 2)
}
