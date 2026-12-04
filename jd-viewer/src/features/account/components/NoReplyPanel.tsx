import { useState } from 'react'
import { navigate } from '../../../utils/navigation'
import type { AlbaPost } from '../../alba/utils/alba'
import { accountApi, type Application, type MyPage } from '../api'
import { today } from '../utils/my'
import { diagnose, followUpMessage, PROFILE_CHECKLIST, type Reason } from '../utils/noReply'

/** '왜 연락이 없을까?' — 이유 후보마다 할 일 버튼 하나. 근거는 크롤한 공고와 내 기록뿐이다(추정). */
export function NoReplyPanel({
  a,
  data,
  albaPosts,
  userName,
  onEdit,
  reload,
}: {
  a: Application
  data: MyPage
  albaPosts: AlbaPost[] | null
  userName: string
  onEdit: () => void
  reload: () => Promise<void>
}) {
  const post = a.ref_kind === 'alba' && a.ref_id ? (albaPosts?.find((p) => p.id === a.ref_id) ?? null) : null
  const reasons = diagnose(a, { post, posts: albaPosts ?? undefined, summary: data.summary, resumes: data.resumes })
  const [done, setDone] = useState('')
  const [showList, setShowList] = useState(false)

  const run = async (r: Reason) => {
    setDone('')
    if (r.action === 'close') {
      try {
        await accountApi.editApplication(a.id, { stage: 'rejected', stage_on: post?.closed_at?.slice(0, 10) ?? today() })
        await reload()
      } catch {
        setDone('저장하지 못했어요. 잠시 후 다시 시도해 주세요.')
      }
    } else if (r.action === 'alerts') {
      navigate('/me?tab=account#alerts')
    } else if (r.action === 'follow_up') {
      try {
        await navigator.clipboard.writeText(followUpMessage(a, userName))
        setDone('문의 메시지를 복사했어요. 지원한 곳 채팅에 붙여 넣고 시간만 채워 보내세요.')
      } catch {
        setDone(followUpMessage(a, userName))
      }
    } else if (r.action === 'switch_resume') {
      onEdit()
    } else {
      setShowList((v) => !v)
    }
  }

  return (
    <div className="mt-3 rounded-lg bg-[#f7f7f8] px-4 py-3">
      <p className="text-sm font-bold text-[#272727]">연락이 없을 때 점검</p>
      {a.ref_kind === 'alba' && !post && albaPosts && (
        <p className="mt-1 text-sm text-[#666]">우리 목록에 없는 공고라 공고 정보 없이 살펴봤어요.</p>
      )}
      <ul className="mt-2 divide-y divide-[#e8e8ec]">
        {reasons.map((r) => (
          <li key={r.key} className="grid grid-cols-[minmax(0,1fr)_auto] items-start gap-x-3 py-2.5">
            <div className="min-w-0">
              <p className="text-sm font-medium text-[#272727] break-keep">{r.title}</p>
              <p className="mt-0.5 text-sm text-[#666] break-keep">{r.detail}</p>
              {r.action === 'profile' && showList && (
                <ul className="mt-2 list-disc pl-5 text-sm text-[#272727]">
                  {PROFILE_CHECKLIST.map((x) => (
                    <li key={x}>{x}</li>
                  ))}
                </ul>
              )}
            </div>
            <button
              type="button"
              onClick={() => void run(r)}
              className="h-9 shrink-0 whitespace-nowrap rounded-[18px] border border-(--color-navy) bg-white px-3 text-sm text-(--color-navy)"
            >
              {r.action === 'profile' && showList ? '접기' : r.actionLabel}
            </button>
          </li>
        ))}
      </ul>
      {done && (
        <p role="status" className="mt-2 whitespace-pre-line text-sm text-[#272727]">
          {done}
        </p>
      )}
    </div>
  )
}
