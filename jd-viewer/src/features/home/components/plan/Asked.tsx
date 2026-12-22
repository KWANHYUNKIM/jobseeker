import { useEffect, useState } from 'react'
import type { Job } from '../../../../types'
import { accountApi, AccountError, type AnswerDraft } from '../../../account/api'
import { fetchJob } from '../../../jobs/api'
import { essayQuestions } from './essay'

const TEST_LABEL: Record<string, string> = {
  coding: '코딩테스트', assignment: '과제', live: '라이브 코딩', aptitude: '인적성', written: '필기',
  presentation: 'PT', english: '영어', trial: '실무 체험',
}

/** ③ 지원 준비 — 공고가 묻는 것: 전형 단계(공고 본문의 '전형 절차'), 자기소개서 문항과 문항별 AI 초안(워커가 쓴다). */
export function Asked({ jobKey }: { jobKey: string }) {
  const [job, setJob] = useState<Job | null | undefined>(undefined)
  useEffect(() => {
    const ctl = new AbortController()
    fetchJob(jobKey, ctl.signal).then(setJob, () => !ctl.signal.aborted && setJob(null))
    return () => ctl.abort()
  }, [jobKey])

  if (job === undefined) return <p className="text-[13px] text-[#999]">공고를 읽는 중…</p>
  if (!job) return <p className="text-[13px] text-[#999]">공고 본문을 불러오지 못했어요.</p>
  const steps = job.hiring_process ?? []
  const tests = [...new Set((job.hiring_tests ?? []).map((t) => t.kind))]
  const qs = essayQuestions(job.full_jd)
  return (
    <div className="space-y-2.5 text-[13px]">
      {steps.length > 0 ? (
        <div className="flex flex-wrap items-center gap-1">
          {steps.map((s, i) => (
            <span key={`${s.name}-${i}`} className="flex items-center gap-1">
              {i > 0 && <i className="not-italic text-[#c4c4c4]">›</i>}
              <span className={`rounded-md px-2 py-0.5 ${s.tests.length ? 'bg-[#fff7ed] font-bold text-[#9a3a06]' : 'bg-[#f1f3f5]'}`}>
                {s.name}
                {s.optional && ' (필요 시)'}
              </span>
            </span>
          ))}
        </div>
      ) : (
        <p className="text-[#999]">공고에 전형 절차가 적혀 있지 않아요.</p>
      )}
      {tests.length > 0 && (
        <p className="flex flex-wrap gap-1">
          <b className="mr-1">준비할 것</b>
          {tests.map((k) => (
            <span key={k} className="rounded-[11px] bg-[#f1f3f5] px-2 text-xs leading-[22px] text-[#666]">{TEST_LABEL[k] ?? k}</span>
          ))}
        </p>
      )}
      <div className="border-t border-(--color-border-soft) pt-2">
        <b className="mb-1 block">자기소개서 문항 {qs.length > 0 ? '(공고 원문에서 찾음)' : ''}</b>
        {qs.length === 0 && <p className="text-[#999]">공고 본문에 따로 적힌 문항이 없어요. 원문 지원 화면에서 문항이 나오면 그때 초안을 만들어요.</p>}
        {qs.map((q) => (
          <DraftLine key={q} jobKey={jobKey} question={q} />
        ))}
      </div>
    </div>
  )
}

function DraftLine({ jobKey, question }: { jobKey: string; question: string }) {
  const [d, setD] = useState<AnswerDraft | null>(null)
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState('')
  const [copied, setCopied] = useState(false)

  const make = async () => {
    setBusy(true)
    setMsg('')
    try {
      let cur = (await accountApi.answerDraft({ job_key: jobKey, question })).draft
      for (let i = 0; i < 60 && (cur.status === 'queued' || cur.status === 'running'); i += 1) {
        await new Promise((r) => setTimeout(r, (cur.poll_after_s ?? 2) * 1000))
        cur = (await accountApi.getAnswerDraft(cur.id)).draft
      }
      setD(cur)
      if (!cur.answer) setMsg(cur.status === 'failed' ? 'AI가 초안을 만들지 못했어요. 잠시 뒤 다시 눌러 주세요.' : cur.dropped ? '이력서에 근거가 부족해 초안을 버렸어요.' : '아직 만드는 중이에요.')
    } catch (e) {
      setMsg(e instanceof AccountError && e.status === 404 ? 'AI 초안은 이력서 AI를 쓸 수 있는 계정에서만 만들어요.' : e instanceof Error ? e.message : '초안을 만들지 못했어요.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="mt-1.5 rounded-lg bg-(--color-band) px-2.5 py-2">
      <p className="text-[12.5px] text-[#444]">{question}</p>
      {d?.answer && <p className="mt-1.5 whitespace-pre-wrap rounded-md bg-white px-2.5 py-2 text-[12.5px] leading-relaxed text-[#272727]">{d.answer}</p>}
      {msg && <p className="mt-1 text-xs text-[#c0392b]">{msg}</p>}
      <div className="mt-1.5 flex flex-wrap gap-1.5">
        <button type="button" disabled={busy} onClick={() => void make()} className="h-7 rounded-2xl border border-(--color-navy) px-2.5 text-xs font-medium text-(--color-navy) disabled:opacity-50">
          {busy ? '초안 쓰는 중…' : d?.answer ? '다시 만들기' : 'AI 초안 만들기'}
        </button>
        {d?.answer && (
          <button
            type="button"
            onClick={() => navigator.clipboard?.writeText(d.answer ?? '').then(() => setCopied(true), () => setCopied(false))}
            className="h-7 rounded-2xl border border-[#dcdcdc] px-2.5 text-xs text-[#666]"
          >
            {copied ? '✓ 복사했어요' : '복사'}
          </button>
        )}
      </div>
    </div>
  )
}
