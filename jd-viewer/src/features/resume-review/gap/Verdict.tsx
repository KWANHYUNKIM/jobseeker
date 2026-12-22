import { useState } from 'react'
import type { Verdict, VerdictBand, VerdictReason } from './api'

const MOBILE_REASONS = 3

const TONE: Record<VerdictBand, string> = {
  high: 'border-[#1f7a4d] text-[#1f7a4d]',
  mid: 'border-[#9a6400] text-[#9a6400]',
  low: 'border-[#b3261e] text-[#b3261e]',
  none: 'border-(--color-border) text-(--color-muted)',
}
const MARK: Record<VerdictReason['kind'], string> = { knockout: '✕', risk: '!', plus: '✓' }
const MARK_NAME: Record<VerdictReason['kind'], string> = { knockout: '바로 걸리는 점', risk: '약한 점', plus: '강점' }

function jump(hash: string) {
  const el = document.getElementById(`gap-cond-${hash}`) ?? document.getElementById(`gap-line-${hash}`)
  el?.scrollIntoView({ behavior: 'smooth', block: 'start' })
}

export function VerdictCard({ verdict, compact = false }: { verdict: Verdict; compact?: boolean }) {
  const { band, label, score, required, roles, reasons, excluded } = verdict
  const [allReasons, setAllReasons] = useState(false)
  return (
    <section aria-label="서류 판정" className={`rounded-[14px] border-2 bg-white ${compact ? 'p-4' : 'p-4 sm:p-6'} ${TONE[band].split(' ')[0]}`}>
      <p className="text-[13px] font-bold text-(--color-muted)">서류 판정 · 이 공고 기준</p>
      <h3 className={`mt-1 break-keep font-bold leading-snug ${compact ? 'text-xl' : 'text-2xl'} ${TONE[band].split(' ')[1]}`}>{label}</h3>
      {reasons.length > 0 && (
        <ul className="mt-3 space-y-1.5">
          {reasons.map((r, i) => (
            <li key={r.kind + r.text} className={`${i >= MOBILE_REASONS && !allReasons ? 'max-sm:hidden ' : ''}grid grid-cols-[22px_minmax(0,1fr)] gap-x-2 text-[15px] leading-relaxed text-(--color-text)`}>
              <span aria-label={r.code === 'stacks' ? '참고' : MARK_NAME[r.kind]} className={`mt-0.5 inline-flex size-5 items-center justify-center rounded-full border text-xs font-bold ${r.code === 'stacks' ? TONE.none : r.kind === 'plus' ? TONE.high : r.kind === 'knockout' ? TONE.low : TONE.mid}`}>
                {r.code === 'stacks' ? 'i' : MARK[r.kind]}
              </span>
              {r.hash && !compact ? (
                <button type="button" className="break-keep text-left underline decoration-(--color-border) underline-offset-4 hover:decoration-current" onClick={() => jump(r.hash!)}>
                  {r.text}
                </button>
              ) : (
                <span className="break-keep">{r.text}</span>
              )}
            </li>
          ))}
        </ul>
      )}
      {!allReasons && reasons.length > MOBILE_REASONS && (
        <button type="button" className="mt-2 min-h-8 text-[13px] font-bold text-(--color-navy) underline underline-offset-4 sm:hidden" onClick={() => setAllReasons(true)}>
          사유 {reasons.length - MOBILE_REASONS}개 더 보기
        </button>
      )}
      {band === 'none' && (
        <p className="mt-2 break-keep text-[15px] leading-relaxed text-(--color-text)">
          {reasons.length === 0 ? '이 공고는 자격요건과 기술 목록을 모두 읽지 못했어요. ' : '공고에서 필수 요건을 읽지 못해 판정을 미뤘어요. '}위의 <b>공고 보기</b>로 원문 자격요건을 열고, 요건마다 내 경력 문장이 있는지 직접 대조해 보세요.
        </p>
      )}
      <p className="mt-3 break-keep text-[13px] leading-normal text-(--color-muted)">
        {score != null && `서류 준비 점수 ${score}/100 · `}{required.total > 0 ? `필수 요건 근거 ${required.met}/${required.total}` : '읽은 필수 요건 없음'}
        {required.thin > 0 && ` · 근거 약함 ${required.thin}`}
        {excluded.length > 0 && ` · 점수에서 뺀 줄 ${excluded.length}개(면접 확인·안내)`}
        {roles.guessed && ' · 관심 분야가 비어 있어 이력서 기술로 직군을 짐작했어요'}
      </p>
      {!compact && <p className="mt-1 break-keep text-[13px] leading-normal text-(--color-muted)">{verdict.basis} 판정 {verdict.ver} · 줄 분류 {verdict.model ? `모델 ${verdict.model}` : '규칙'}</p>}
    </section>
  )
}
