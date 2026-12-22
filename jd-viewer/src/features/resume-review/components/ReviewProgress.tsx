import type { ReviewJob } from '../api'
import { requestText, stepRows, stepStateWord, type RequestUi, type StepState } from '../utils/reviewState'
import { alertText, mutedLink } from './styles'

/**
 * 점검 중 — 줄 서서 차례대로. 서버가 알려 준 단계만 그린다(접수 → 대기 N번째 → 기본 점검 → 글 읽기 a/b → 확인 → 끝).
 * 돌아가는 그림·%·남은 시간은 없다. 단계마다 표시 + 글자('끝남·지금·아직')로 알린다(색만으로 구분하지 않는다).
 */
export function ReviewProgress({
  job,
  stopped,
  pollError,
  onCheckNow,
  onCancel,
  cancelError,
}: {
  job: ReviewJob
  /** 15분이 지나 자동 확인을 멈췄다. */
  stopped: boolean
  pollError: RequestUi | null
  onCheckNow: () => void
  onCancel?: () => void
  cancelError?: string
}) {
  const rows = stepRows(job)
  return (
    <section aria-labelledby="rr-progress-title" className="rounded-lg border border-(--color-border) px-5 py-5">
      <div className="flex items-baseline justify-between gap-3">
        <h3 id="rr-progress-title" className="text-base font-bold text-(--color-text)">
          AI 점검
        </h3>
        <span className="text-sm font-medium text-(--color-navy)">점검 중</span>
      </div>
      <ol className="mt-4 space-y-4">
        {rows.map((r) => (
          <li key={r.key} aria-current={r.state === 'now' ? 'step' : undefined} className="flex items-start gap-3">
            <StepMark state={r.state} />
            <span className="min-w-0">
              <span className={`text-sm ${r.state === 'now' ? 'font-bold text-(--color-text)' : r.state === 'done' ? 'text-(--color-text)' : 'text-(--color-muted)'}`}>{r.label}</span>
              <span className="ml-3 text-sm text-(--color-muted)">
                {stepStateWord(r.state)}
                {r.note && ` · ${r.note}`}
              </span>
            </span>
          </li>
        ))}
      </ol>
      <div className="mt-5 space-y-2 border-t border-(--color-border-soft) pt-4">
        <p className="break-keep text-sm text-(--color-text)">몇 분 걸릴 수 있어요. 이 화면을 떠나도 계속돼요.</p>
        <p className="break-keep text-sm text-(--color-muted)">한 번에 하나만 점검해요. 점검은 24시간에 3회까지 할 수 있어요.</p>
        {stopped && (
          <p className="break-keep text-sm text-(--color-text)">
            오래 걸려서 자동으로 확인하는 것을 멈췄어요. 점검은 계속되고 있어요.{' '}
            <button type="button" onClick={onCheckNow} className="text-(--color-navy) underline underline-offset-2">
              지금 확인
            </button>
          </p>
        )}
        {pollError && pollError.name !== 'login' && <p className={alertText}>진행 상태를 받지 못했어요. {requestText(pollError)}</p>}
        {onCancel && job.status === 'queued' && (
          <p>
            <button type="button" onClick={onCancel} className={mutedLink}>
              점검 취소
            </button>
            <span className="ml-2 text-sm text-(--color-muted)">시작 전이라 취소할 수 있어요. 취소하면 횟수에 넣지 않아요.</span>
          </p>
        )}
        {cancelError && (
          <p role="alert" className={alertText}>
            {cancelError}
          </p>
        )}
      </div>
    </section>
  )
}

function StepMark({ state }: { state: StepState }) {
  if (state === 'done')
    return (
      <svg width="20" height="20" viewBox="0 0 20 20" fill="none" aria-hidden className="mt-px shrink-0 text-(--color-text)">
        <circle cx="10" cy="10" r="8.25" stroke="currentColor" strokeWidth="1.5" />
        <path d="M6.5 10.2l2.4 2.4 4.6-5" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
    )
  if (state === 'now')
    return (
      <svg width="20" height="20" viewBox="0 0 20 20" fill="none" aria-hidden className="mt-px shrink-0 text-(--color-navy)">
        <circle cx="10" cy="10" r="8.25" stroke="currentColor" strokeWidth="1.5" />
        <circle cx="10" cy="10" r="4.5" fill="currentColor" />
      </svg>
    )
  return (
    <svg width="20" height="20" viewBox="0 0 20 20" fill="none" aria-hidden className="mt-px shrink-0 text-(--color-muted)">
      <circle cx="10" cy="10" r="8.25" stroke="currentColor" strokeWidth="1.5" />
    </svg>
  )
}
