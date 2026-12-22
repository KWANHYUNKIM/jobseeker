import type { StyleSignals } from '../api'
import { styleRows } from '../utils/style'

/**
 * AI 문체 지표 — 글 전체를 숫자로만 본 참고 지표(판정 아님). 근거:
 * KatFishNet(ACL 2025) 쉼표 지표, LREAD(2026) '문장 첫 접속어 + 쉼표', 문장 길이 고르기(burstiness).
 * 문턱은 논문 사람·AI 값의 가운데이고, 이력서용 보정 전이다.
 */
const LEVEL: Record<'low' | 'mid' | 'high', { text: string; dots: number }> = {
  low: { text: 'AI 글 느낌이 적어요', dots: 1 },
  mid: { text: 'AI 글 느낌이 조금 있어요', dots: 2 },
  high: { text: 'AI 글 느낌이 강해요', dots: 3 },
}

export function StylePanel({ style }: { style: StyleSignals }) {
  if (!style.enough || !style.level)
    return (
      <section aria-label="AI 문체 지표" className="rounded-lg bg-(--color-band) px-4 py-3">
        <p className="text-sm text-(--color-muted)">AI 문체 지표: 문장이 {style.n_sentences}개라 아직 판단하기에 짧아요(8문장부터).</p>
      </section>
    )
  const lv = LEVEL[style.level]
  return (
    <section aria-labelledby="rr-style-title" className="rounded-lg bg-(--color-band) px-4 py-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h3 id="rr-style-title" className="text-base font-bold text-(--color-text)">
          AI 문체 지표 · <span className="text-(--color-navy)">{lv.text}</span>
          <span className="sr-only"> (3단계 중 {lv.dots}단계)</span>
        </h3>
        <span className="text-xs text-(--color-muted)">문장 {style.n_sentences}개 기준 · 참고용, 판정 아님</span>
      </div>
      <ul className="mt-2 space-y-1">
        {styleRows(style).map((r) => (
          <li key={r.label} className="flex flex-wrap items-baseline gap-x-2 text-sm">
            <span aria-hidden className={r.hit ? 'text-[#c0392b]' : 'text-(--color-muted)'}>
              {r.hit ? '●' : '○'}
            </span>
            <span className="text-(--color-text)">{r.label}</span>
            <span className="font-medium tabular-nums text-(--color-text)">{r.value}</span>
            <span className="text-xs text-(--color-muted)">{r.ref}</span>
            {r.hit && <span className="sr-only">AI 쪽 신호</span>}
          </li>
        ))}
      </ul>
      <p className="mt-2 break-keep text-xs text-(--color-muted)">
        근거: KatFishNet(ACL 2025, 한국어 LLM 글의 쉼표 사용), LREAD(2026, 문장 첫 접속어 뒤 쉼표). 논문은 에세이 기준이라 기술 목록처럼 쉼표가 많은 줄이 있으면 높게 나올 수 있어요.
      </p>
    </section>
  )
}
