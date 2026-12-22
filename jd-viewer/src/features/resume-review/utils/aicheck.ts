import type { AiCheck, AiFinding, AiLevel, AiSignal } from '../api'
import type { SectionKey } from './sections'

/** AI 글 검사 화면 문구·계산 — 서버 `aicheck.py` 가 낸 값을 그대로 보이고, 여기서 다시 판정하지 않는다. */
export const AI_LEVEL_TEXT: Record<AiLevel, { word: string; dots: number }> = {
  low: { word: '적음', dots: 1 },
  mid: { word: '조금 있음', dots: 2 },
  high: { word: '강함', dots: 3 },
}

export function levelLine(c: AiCheck): string {
  if (!c.enough || !c.level) return `문장이 ${c.n_sentences}개라 아직 판단하기에 짧아요(${c.min_sentences}문장부터). 아래 문장 단서만 참고하세요.`
  return `AI 글 흔적 ${AI_LEVEL_TEXT[c.level].word} · 문장 ${c.n_sentences}개 기준`
}

const fmt = (v: number, unit: AiSignal['unit']) => (unit === 'pct' ? `${Math.round(v * 10) / 10}%` : String(Math.round(v * 100) / 100))

export type SignalRow = { id: string; label: string; value: string; ref: string; hit: boolean; used: boolean }

export function signalRows(c: AiCheck): SignalRow[] {
  return c.signals.map((s) => {
    const side = s.direction === 'ge' ? '이상' : '이하'
    const ref =
      s.ref.human != null && s.ref.ai != null
        ? `사람 ${fmt(s.ref.human, s.unit)} · AI ${fmt(s.ref.ai, s.unit)}`
        : `${fmt(s.threshold, s.unit)} ${side}면 AI 쪽(자체 가정)`
    return { id: s.id, label: s.label, value: s.value == null ? '—' : fmt(s.value, s.unit), ref, hit: s.hit, used: s.used }
  })
}

export function calibrationLine(c: AiCheck): string {
  const cal = c.calibration
  if (cal.source === 'calibrated') return `문턱: 사람·AI 글${cal.n_docs ? ` ${cal.n_docs.toLocaleString()}개` : ''}로 맞춘 값${cal.date ? `(${cal.date})` : ''}`
  return '문턱: 논문의 사람·AI 값 가운데(이력서용으로 아직 맞추지 않음)'
}

export type Segment = { text: string; n: number | null; finding: AiFinding | null }

/**
 * 한 칸의 글을 표시 조각으로 — 걸린 문장은 번호(n, 1부터 findings 순서)와 함께 따로 떼어 낸다.
 * 자리가 글과 맞지 않거나(인용이 그 자리의 글과 다름) 앞 조각과 겹치는 단서는 강조하지 않는다.
 */
export function segments(text: string, findings: AiFinding[], section: SectionKey, numbering: Map<AiFinding, number>): Segment[] {
  const mine = findings
    .filter((f) => f.section === section && f.span_start >= 0 && f.span_end <= text.length && text.slice(f.span_start, f.span_end) === f.quote)
    .sort((a, b) => a.span_start - b.span_start)
  const out: Segment[] = []
  let pos = 0
  for (const f of mine) {
    if (f.span_start < pos) continue
    if (f.span_start > pos) out.push({ text: text.slice(pos, f.span_start), n: null, finding: null })
    out.push({ text: f.quote, n: numbering.get(f) ?? null, finding: f })
    pos = f.span_end
  }
  if (pos < text.length) out.push({ text: text.slice(pos), n: null, finding: null })
  return out
}

export function numberFindings(findings: AiFinding[]): Map<AiFinding, number> {
  return new Map(findings.map((f, i) => [f, i + 1]))
}

export function aiCheckErrorText(code: string, status: number): string {
  if (code === 'too_long') return '글이 너무 길어요. 다섯 칸을 합쳐 20,000자까지 검사할 수 있어요.'
  if (code === 'empty') return status === 400 ? '소개·경력·프로젝트 가운데 하나는 적어 주세요.' : '검사할 글이 없어요.'
  if (code === 'network') return '서버에 연결할 수 없어요. 잠시 뒤에 다시 해 주세요.'
  if (status === 401) return '로그인이 풀렸어요. 다시 로그인해 주세요.'
  return '지금은 검사할 수 없어요. 잠시 뒤에 다시 해 주세요.'
}
