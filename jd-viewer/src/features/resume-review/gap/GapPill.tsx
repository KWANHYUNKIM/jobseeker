import { JobCheck } from '../ai-check/JobCheck'
import { useEffect, useState } from 'react'
import { useAccount } from '../../account/hooks/useAccount'
import { navigate } from '../../../utils/navigation'
import { gapApi } from './api'
import { entryFor } from './entry'
import { companyPillTarget, JOB_KEY, pillTarget } from './utils'

const pillCls =
  'ix-btn inline-flex h-[30px] shrink-0 items-center rounded-2xl border border-[#d8d8d8] px-[12px] text-[13px] font-medium whitespace-nowrap text-[#272727] hover:border-(--color-navy)'

function PillLink({ t }: { t: { href: string; label: string; hint: string } }) {
  return (
    <a
      href={t.href}
      onClick={(e) => {
        if (e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return
        e.preventDefault()
        navigate(t.href)
      }}
      title={t.hint}
      className={pillCls}
    >
      {t.label}
    </a>
  )
}

export function GapPill({ jobKey }: { jobKey: string }) {
  const [open, setOpen] = useState(false)
  const { user } = useAccount()
  const [res, setRes] = useState<{ uid: number; resumeId: number | null } | null>(null)
  const uid = user?.id ?? null
  useEffect(() => {
    if (uid == null || !JOB_KEY.test(jobKey)) return
    let live = true
    entryFor(uid).then((r) => live && r && setRes({ uid, resumeId: r.resumeId }))
    return () => {
      live = false
    }
  }, [uid, jobKey])
  if (uid == null || !res || res.uid !== uid || !JOB_KEY.test(jobKey)) return null
  if (!res.resumeId) return <PillLink t={pillTarget(null, jobKey)} />
  return <>
    <button type="button" className={pillCls + ' bg-(--color-violet-weak) font-bold text-(--color-navy)'} onClick={() => setOpen(true)}>이 공고 AI 검사</button>
    {open && <JobCheck key={uid + ':' + jobKey} jobKey={jobKey} rid={res.resumeId} onClose={() => setOpen(false)} />}
  </>
}

/**
 * 회사 화면의 '내 이력서와 견주기' — 공고 화면 단추와 같은 문지기(로그인 + 기능이 켜진 회원만). 회사 id 는 이름(norm)으로
 * 빈칸 API 의 회사 고르기에서 찾는다 — 모집 중 개발 공고가 없는 회사면 단추를 그리지 않는다.
 */
export function GapCompanyPill({ norm }: { norm: string }) {
  const { user } = useAccount()
  const [res, setRes] = useState<{ uid: number; norm: string; resumeId: number | null; companyId: number } | null>(null)
  const uid = user?.id ?? null
  useEffect(() => {
    if (uid == null || !norm) return
    let live = true
    entryFor(uid)
      .then((r) => (r ? gapApi.companies({ norm }).then((hits) => ({ r, hit: hits.find((h) => h.norm === norm) ?? null })) : null))
      .then(
        (x) => live && x && x.hit && setRes({ uid, norm, resumeId: x.r.resumeId, companyId: x.hit.id }),
        () => {},
      )
    return () => {
      live = false
    }
  }, [uid, norm])
  if (uid == null || !res || res.uid !== uid || res.norm !== norm) return null
  return <PillLink t={companyPillTarget(res.resumeId, res.companyId)} />
}
