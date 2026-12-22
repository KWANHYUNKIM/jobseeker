import type { StyleSignals } from '../api'

/** AI 문체 지표 한 줄 — 문턱은 백엔드 checks.style_signals 와 같다(KatFishNet·LREAD 값의 가운데). */
export type StyleRow = { label: string; value: string; hit: boolean; ref: string }

export function styleRows(s: StyleSignals): StyleRow[] {
  const rows: StyleRow[] = []
  if (s.comma_sentence_pct != null)
    rows.push({ label: '쉼표가 든 문장', value: `${s.comma_sentence_pct}%`, hit: s.comma_sentence_pct >= 43.7, ref: '논문 기준 사람 26% · AI 61%' })
  if (s.clause_comma_pct != null)
    rows.push({ label: '연결 어미(~며, ~고) 뒤 쉼표', value: `쉼표의 ${s.clause_comma_pct}%`, hit: s.clause_comma_pct >= 12, ref: '사람 4% · AI 20%' })
  if (s.connective_comma != null)
    rows.push({ label: "문장 첫 접속어 뒤 쉼표('또한,')", value: `${s.connective_comma}번`, hit: s.connective_comma >= 2, ref: '2번 이상이면 AI 쪽' })
  if (s.sentence_len_cv != null)
    rows.push({ label: '문장 길이 고르기', value: s.sentence_len_cv <= 0.25 ? '고름' : '들쭉날쭉', hit: s.sentence_len_cv <= 0.25, ref: '너무 고르면 AI 쪽' })
  return rows
}

