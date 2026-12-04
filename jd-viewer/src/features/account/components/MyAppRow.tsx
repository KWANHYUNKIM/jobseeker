import { useId, useState } from 'react'
import type { AlbaPost } from '../../alba/utils/alba'
import { accountApi, AccountError, STAGE_LABEL, STAGES, type Application, type MyPage, type Resume, type Stage } from '../api'
import { needsCheck } from '../utils/noReply'
import { NoReplyPanel } from './NoReplyPanel'
import { today } from '../utils/my'
import { historyText, metaParts, statusText, trackCells, trackLabel, withRo } from '../utils/myFormat'

/** 5점 트랙 — 지원 · 서류 합격 · 과제·코테 · 면접 · 최종 합격. 끝난(불합격·포기) 건은 회색. */
export function StageTrack({ a }: { a: Application }) {
  const ended = a.stage === 'rejected' || a.stage === 'withdrawn'
  const on = ended ? 'bg-[#666] border-[#666]' : 'bg-(--color-navy) border-(--color-navy)'
  const skip = ended ? 'border-[#666]' : 'border-(--color-navy)'
  return (
    <span role="img" aria-label={trackLabel(a)} className="inline-flex shrink-0 items-center gap-1">
      {trackCells(a).map((c, i) => (
        <span key={i} className={`h-2 w-2 rounded-full border ${c === 'done' ? on : c === 'skip' ? skip : 'border-[#d8d8d8]'}`} />
      ))}
    </span>
  )
}

const Dot = () => <span aria-hidden className="shrink-0 px-1">·</span>

/** 지원 한 건 = 3줄(제목 / 회사·이력서·지원일 / 트랙·현재 단계). 행 안에 select 없음 — `수정`을 눌러 펼친다. */
export function MyAppRow({
  a,
  resumes,
  open,
  onToggle,
  reload,
  data,
  albaPosts,
  userName,
}: {
  a: Application
  resumes: Resume[]
  open: boolean
  onToggle: () => void
  reload: () => Promise<void>
  data: MyPage
  albaPosts: AlbaPost[] | null
  userName: string
}) {
  const m = metaParts(a, resumes)
  const st = statusText(a)
  const check = needsCheck(a)
  const [why, setWhy] = useState(false)
  return (
    <li className="py-4">
      <div className="grid grid-cols-[minmax(0,1fr)_auto] items-start gap-x-3">
        <h3 className="line-clamp-2 break-keep text-base font-medium leading-6 text-[#272727]">
          {a.url ? (
            <a href={a.url} target="_blank" rel="noopener noreferrer nofollow" className="hover:underline">
              {a.title}
            </a>
          ) : (
            a.title
          )}
        </h3>
        <button
          type="button"
          aria-expanded={open}
          onClick={onToggle}
          className="h-9 w-[60px] rounded-[18px] border border-[#d8d8d8] text-sm text-[#272727] hover:border-hover-line"
        >
          {open ? '닫기' : '수정'}
        </button>
        <p className="col-span-2 mt-1 flex min-w-0 items-baseline whitespace-nowrap text-sm text-[#666]">
          {m.head && (
            <>
              <span className="min-w-0 truncate">{m.head}</span>
              <Dot />
            </>
          )}
          {m.resume ? (
            <span className="min-w-0 truncate">{m.resume}</span>
          ) : (
            <button type="button" onClick={open ? undefined : onToggle} className="shrink-0 text-(--color-navy) underline underline-offset-2">
              이력서 선택
            </button>
          )}
          <Dot />
          <span className="shrink-0">{m.date}</span>
        </p>
        <p className="col-span-2 mt-1 flex items-center gap-2 text-sm font-medium text-[#272727]">
          <StageTrack a={a} />
          <span className="min-w-0 break-keep">{st.text}</span>
        </p>
        {check && (
          <button
            type="button"
            aria-expanded={why}
            onClick={() => setWhy((v) => !v)}
            className="col-span-2 mt-1 justify-self-start text-sm text-(--color-navy) underline underline-offset-2"
          >
            {why ? '점검 닫기' : '왜 연락이 없을까?'}
          </button>
        )}
      </div>
      {check && why && (
        <NoReplyPanel a={a} data={data} albaPosts={albaPosts} userName={userName} onEdit={() => (open ? undefined : onToggle())} reload={reload} />
      )}
      {open && <MyAppEdit a={a} resumes={resumes} onClose={onToggle} reload={reload} />}
    </li>
  )
}

/** 펼친 편집 — 고르는 순간 저장하지 않는다. 바뀐 것만 PATCH 1회. */
function MyAppEdit({ a, resumes, onClose, reload }: { a: Application; resumes: Resume[]; onClose: () => void; reload: () => Promise<void> }) {
  const [stage, setStage] = useState<Stage>(a.stage)
  const [on, setOn] = useState(today())
  const [resume, setResume] = useState(a.resume_id == null ? '' : String(a.resume_id))
  const [note, setNote] = useState(a.note ?? '')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const stageChanged = stage !== a.stage
  const resumeChanged = resume !== (a.resume_id == null ? '' : String(a.resume_id))
  const noteChanged = note !== (a.note ?? '')
  const dirty = stageChanged || resumeChanged || noteChanged
  const notes = a.events.filter((e) => e.note)
  const uid = useId()

  const save = async () => {
    const b: Parameters<typeof accountApi.editApplication>[1] = {}
    if (stageChanged) Object.assign(b, { stage, stage_on: on })
    if (resumeChanged) Object.assign(b, resume ? { resume_id: Number(resume) } : { clear_resume: true })
    if (noteChanged) b.note = note
    setBusy(true)
    try {
      await accountApi.editApplication(a.id, b)
      setErr('')
      await reload()
      onClose()
    } catch (e) {
      setErr((e as AccountError).status === 0 ? (e as AccountError).message : '저장하지 못했어요. 잠시 후 다시 시도해 주세요.')
    } finally {
      setBusy(false)
    }
  }
  const remove = async () => {
    if (!window.confirm(`'${a.title}' 지원을 삭제할까요? 단계 이력도 함께 삭제돼요.`)) return
    setBusy(true)
    try {
      await accountApi.deleteApplication(a.id)
      await reload()
    } catch {
      setErr('삭제하지 못했어요. 다시 시도해 주세요.')
      setBusy(false)
    }
  }

  const field = 'mt-1 h-9 w-full rounded-lg border border-[#d8d8d8] bg-white px-2 text-sm text-[#272727]'
  return (
    <div className="mt-3 border-l-2 border-(--color-navy) pl-4">
      <p className="text-sm text-[#666] break-keep">{historyText(a)}</p>
      {notes.map((e, i) => (
        <p key={i} className="mt-1 text-sm text-[#666]">
          {STAGE_LABEL[e.stage]} 메모: {e.note}
        </p>
      ))}
      <div className="mt-3 grid gap-3 sm:grid-cols-3">
        <div className="text-sm text-[#272727]">
          <label htmlFor={`${uid}-stage`}>단계</label>
          <select id={`${uid}-stage`} className={field} value={stage} onChange={(e) => setStage(e.target.value as Stage)}>
            {STAGES.map((s) => (
              <option key={s} value={s}>
                {STAGE_LABEL[s]}
              </option>
            ))}
          </select>
        </div>
        <div className="text-sm text-[#272727]">
          <label htmlFor={`${uid}-on`}>바뀐 날</label>
          <input id={`${uid}-on`} type="date" className={field} value={on} disabled={!stageChanged} onChange={(e) => setOn(e.target.value)} />
        </div>
        <div className="text-sm text-[#272727]">
          <label htmlFor={`${uid}-resume`}>이력서</label>
          <select id={`${uid}-resume`} className={field} value={resume} onChange={(e) => setResume(e.target.value)}>
            <option value="">이력서 미지정</option>
            {resumes.map((r) => (
              <option key={r.id} value={r.id}>
                {r.title}
              </option>
            ))}
          </select>
        </div>
      </div>
      <label className="mt-3 block text-sm text-[#272727]">
        메모
        <textarea
          value={note}
          onChange={(e) => setNote(e.target.value)}
          rows={2}
          maxLength={4000}
          placeholder="받은 질문, 피드백, 연봉 제안"
          className="mt-1 w-full rounded-lg border border-[#d8d8d8] bg-white p-2 text-sm text-[#272727]"
        />
      </label>
      {stageChanged && <p className="mt-1 text-sm text-[#666]">단계를 바꾸면 단계 이력에 추가돼요.</p>}
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <button
          type="button"
          disabled={!dirty || busy}
          onClick={() => void save()}
          className="h-9 rounded-[18px] bg-(--color-navy) px-4 text-sm font-medium text-white disabled:opacity-40"
        >
          {busy ? '저장 중…' : stageChanged ? `${withRo(STAGE_LABEL[stage])} 기록` : '저장'}
        </button>
        <button type="button" onClick={onClose} className="h-9 rounded-[18px] border border-[#d8d8d8] px-4 text-sm text-[#272727]">
          취소
        </button>
        <button type="button" disabled={busy} onClick={() => void remove()} className="ml-auto h-9 px-1 text-sm text-[#c0392b] underline-offset-2 hover:underline">
          이 지원 삭제
        </button>
      </div>
      {err && (
        <p role="alert" className="mt-2 text-sm text-[#c0392b]">
          {err}
        </p>
      )}
    </div>
  )
}
