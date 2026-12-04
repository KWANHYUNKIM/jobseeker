import { useState } from 'react'
import { navigate } from '../../../utils/navigation'
import { accountApi, AccountError, type Kind } from '../api'
import { useAccount } from '../hooks/useAccount'

/**
 * '내 지원에 담기' — 공고·알바·공모전·외주 한 건을 내 정보의 지원 기록으로 보낸다.
 * 로그인 전이면 로그인 화면으로 보내고, 돌아오면 다시 누르면 된다.
 * 이미 담은 것은 서버가 400(이미 있음)을 주고, 버튼은 '담았어요' 로 바뀐다.
 */
export function ApplyButton({
  kind,
  refId,
  title,
  company,
  url,
  className = '',
}: {
  kind: Kind
  refId: string
  title: string
  company?: string | null
  url?: string | null
  className?: string
}) {
  const { user } = useAccount()
  const [state, setState] = useState<'idle' | 'busy' | 'done' | 'error'>('idle')
  const [msg, setMsg] = useState('')

  const onClick = async () => {
    if (!user) {
      navigate(`/login?next=${encodeURIComponent(window.location.pathname)}`)
      return
    }
    setState('busy')
    try {
      await accountApi.addApplication({ ref_kind: kind, ref_id: refId, title, company, url })
      setState('done')
      setMsg('내 정보에 담았어요')
    } catch (e) {
      const err = e as AccountError
      if (err.status === 400 && err.message.includes('이미')) {
        setState('done')
        setMsg('이미 담겨 있어요')
      } else {
        setState('error')
        setMsg(err.message)
      }
    }
  }

  return (
    <span className={`inline-flex items-center gap-2 ${className}`}>
      <button
        type="button"
        onClick={onClick}
        disabled={state === 'busy' || state === 'done'}
        title="지원했다면 내 정보에 담아 단계(서류·면접·합격)와 이력서를 기록해요"
        // min-w — '내 지원에 담기 → 담는 중… → ✓ 담았어요' 로 글자가 바뀌어도 폭이 안 흔들리게
        className={`ix-btn h-[30px] min-w-[112px] shrink-0 rounded-2xl border px-[12px] text-[13px] font-medium whitespace-nowrap ${
          state === 'done'
            ? 'border-[#dcdcdc] bg-[#f4f4f4] text-[#666]'
            : 'border-(--color-navy) text-(--color-navy) hover:bg-(--color-navy) hover:text-white'
        }`}
      >
        {state === 'done' ? '✓ 담았어요' : state === 'busy' ? '담는 중…' : '내 지원에 담기'}
      </button>
      {msg && state !== 'done' && <span className="text-xs text-[#c0392b]">{msg}</span>}
      {state === 'done' && (
        <a href="/me" onClick={(e) => (e.preventDefault(), navigate('/me'))} className="text-xs text-[#666] underline">
          {msg} · 보기
        </a>
      )}
    </span>
  )
}
