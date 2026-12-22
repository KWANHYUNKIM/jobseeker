import { useState } from 'react'
import { navigate } from '../../../utils/navigation'
import { mutedLink, pillLine } from '../components/styles'
import type { GapApplication } from './api'

/**
 * 판정 카드 밑 한 줄 — '이 공고에 지원했어요'. 누르면 지원 기록을 만들거나 잇고, 지금 본 판정을 그 기록에 사진으로 남긴다.
 * 서류 결과를 '지원 기록'에서 바꾸면 그 사진과 결과가 짝이 되어, 판정이 실제와 맞는지 잴 수 있다(서버 passrate).
 */
export function AppliedBar({ initial, onApply }: { initial: GapApplication | null; onApply?: () => Promise<GapApplication | null> }) {
  const [app, setApp] = useState(initial)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  if (!onApply && !app) return null
  if (app)
    return (
      <p aria-live="polite" className="mt-3 break-keep text-sm leading-relaxed text-(--color-text)">
        <span aria-hidden>✓ </span>지원 기록에 남겼어요{app.appliedOn ? ` (${app.appliedOn})` : ''}. 서류 결과가 나오면{' '}
        <button type="button" className={mutedLink} onClick={() => navigate('/me')}>
          지원 기록
        </button>
        에서 단계를 바꿔 주세요. 결과가 모이면 이 판정이 실제와 얼마나 맞는지 잴 수 있어요.
      </p>
    )
  const apply = async () => {
    setBusy(true)
    setError('')
    try {
      const got = await onApply!()
      if (got) setApp(got)
      else setError('기록을 확인하지 못했어요. 잠시 뒤에 다시 눌러 주세요.')
    } catch {
      setError('지금은 기록하지 못했어요. 잠시 뒤에 다시 눌러 주세요.')
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-2">
      <button type="button" disabled={busy} onClick={() => void apply()} className={pillLine}>
        {busy ? '남기는 중…' : '이 공고에 지원했어요'}
      </button>
      <span className="break-keep text-sm text-(--color-muted)">지원했다면 눌러 주세요. 지금 판정을 지원 기록에 함께 남겨요.</span>
      {error && (
        <p role="alert" className="w-full text-sm text-(--color-text)">
          {error}
        </p>
      )}
    </div>
  )
}
