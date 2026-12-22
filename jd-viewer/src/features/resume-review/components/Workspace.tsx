import { useCallback, useEffect, useMemo, useState } from 'react'
import { FitCards } from '../fit/FitCards'
import { GapPanel } from '../gap/GapView'
import { addProjectBlock, type GapTarget, type Insert } from '../gap/utils'
import { StylePanel } from './StylePanel'
import { AiCheckPanel } from './AiCheckPanel'
import { newEventKey, reviewApi, ReviewError, type ReviewItem, type ReviewJob } from '../api'
import { useIsWide } from '../hooks/useIsWide'
import { useResume } from '../hooks/useResume'
import { useReviewJob } from '../hooks/useReviewJob'
import { decisionsFromReactions, type Decision, type Decisions } from '../utils/draft'
import { announce, failText, isActive, jobUi, pickJobs, requestText, requestUi, shortDate, type RequestUi } from '../utils/reviewState'
import { REVIEW_MIN, tooShortToReview, totalChars } from '../utils/sections'
import { ReviewDoc } from './ReviewDoc'
import { MemoCard, MemoRail, type MemoAction } from './MemoRail'
import { buildMemos, firstLine, gainText, replaceQuote, type Memo } from '../utils/memos'
import { usePlan } from '../../account/hooks/usePlan'
import { SECTION_KEYS, type SectionKey, type Sections } from '../utils/sections'
import { EntryNotice } from './EntryNotice'
import { ResumeForm } from './ResumeForm'
import { LetterStudio } from './LetterStudio'
import { PageDrop } from './FileImport'
import { useLetterBook } from '../hooks/useLetterBook'
import { ReviewProgress } from './ReviewProgress'
import { alertText, mutedLink, pillFill, pillLine } from './styles'

const AI_NOTE = 'AI가 만든 제안이에요. 사실과 다를 수 있어요.'
const LIMIT_NOTE = '점검은 24시간에 3회까지 할 수 있어요.'
const NONE: Decisions = {}

function toUi(e: unknown): RequestUi {
  return e instanceof ReviewError ? requestUi(e) : { name: 'error' }
}

function scrollToId(id: string) {
  requestAnimationFrame(() => {
    const el = document.getElementById(id)
    if (!el) return
    const calm = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    el.scrollIntoView({ block: 'nearest', behavior: calm ? 'auto' : 'smooth' })
    el.focus({ preventScroll: true })
  })
}

/**
 * 이력서 하나의 작업 화면(시안 A — 문서 + 여백 메모).
 * 왼쪽 = 그 버전의 글(칸별, 제안이 붙은 문장에 번호) · 오른쪽 = 남은 제안 카드 → 처리한 제안.
 * 좁은 화면은 한 단 — 고른 제안의 카드가 그 문장 바로 아래에 펴지고, 아래 막대가 '남음 N · 다음 제안'을 준다.
 * 반영·고쳐서 반영한 제안은 초안에 쌓이고 '새 버전으로 저장'이 그 초안을 새 버전으로 낸다(점검한 버전은 바뀌지 않는다).
 */
export function Workspace({ rid, onBack, onGate, onChanged, gap = null, onGap }: {
  rid: number
  onBack: () => void
  onGate: (ui: RequestUi) => void
  onChanged?: () => void
  /** 주소의 `gap=` — 있으면 이 화면 대신 빈칸 화면(이 공고에 필요한 것 · 직무에서 자주 찾는 것). */
  gap?: GapTarget | null
  /** replace = 고르기 상자·기본값 맞추기(방문 기록을 쌓지 않는다). */
  onGap?: (t: GapTarget | null, opts?: { replace?: boolean }) => void
}) {
  const wide = useIsWide()
  const book = useLetterBook()
  const [tab, setTab] = useState<'resume' | 'letter' | 'library'>(() => {
    const view = new URLSearchParams(window.location.search).get('view')
    return view === 'letter' || view === 'library' ? view : 'resume'
  })
  const { detail, jobs, quota, serverReady, error, missing, loading, reload } = useResume(rid)
  // 같은 글(다섯 칸이 같은 다른 버전)을 이미 점검했으면 서버가 그 점검을 돌려준다 — 그 결과를 이 글의 결과로 쓴다.
  const [adopted, setAdopted] = useState<ReviewJob | null>(null)
  const latest = detail?.latest ?? null
  const picked = useMemo(() => pickJobs(jobs, latest?.id ?? null), [jobs, latest?.id])
  const poll = useReviewJob(picked.current, () => void reload())
  const job = poll.job
  // 결과를 보여 줄 점검: 지금 글의 끝난 점검, 없으면 앞 버전의 끝난 점검(읽기만).
  const resultSeed = job?.status === 'done' ? job : !isActive(job) ? (adopted ?? picked.previous) : null
  const readOnly = !!resultSeed && resultSeed !== job && resultSeed !== adopted

  const [full, setFull] = useState<ReviewJob | null>(null)
  const [decided, setDecided] = useState<{ jobId: number; map: Decisions }>({ jobId: 0, map: {} })
  const [mode, setMode] = useState<'view' | 'write'>('view')
  // 화면에 끌어다 놓은 이력서 파일(시안 v10) — 다음 판으로 가져온다. n 은 같은 파일을 다시 놓아도 다시 읽게.
  const [imported, setImported] = useState<{ file: File; n: number } | null>(null)
  const importFile = (file: File) => {
    if (dirty && !window.confirm('저장하지 않은 고친 글이 사라져요. 이 파일로 새 판을 만들까요?')) return
    setImported((cur) => ({ file, n: (cur?.n ?? 0) + 1 }))
    setEdits({})
    setMode('write')
  }
  // 문서에서 바로 고친 칸(저장 전) · 고치는 중인 칸 · 고른 메모 · 메모 버튼이 기다리는 중
  const [edits, setEdits] = useState<Partial<Sections>>({})
  const [editing, setEditing] = useState<SectionKey | null>(null)
  const [memoSel, setMemoSel] = useState<string | null>(null)
  const [memoBusy, setMemoBusy] = useState<string | null>(null)
  const [hiddenState, setHiddenState] = useState<{ vid: number; keys: string[] }>({ vid: 0, keys: [] })
  const { plan } = usePlan()
  const [actionError, setActionError] = useState('')
  const [startUi, setStartUi] = useState<RequestUi | null>(null)
  const [startNote, setStartNote] = useState('')
  const [working, setWorking] = useState(false)
  const [cancelError, setCancelError] = useState('')
  const [saved, setSaved] = useState('')
  // 빈칸 화면의 '이력서에 넣기' — 새 버전 쓰기 폼에 더할 프로젝트 블록(글은 회원이 고쳐 저장한다).
  const [insert, setInsert] = useState<{ n: number; ins: Insert } | null>(null)

  const gate = useCallback(
    (ui: RequestUi): boolean => {
      if (ui.name === 'login' || ui.name === 'not_enabled') {
        onGate(ui)
        return true
      }
      return false
    },
    [onGate],
  )

  useEffect(() => {
    if (error) gate(error)
  }, [error, gate])
  useEffect(() => {
    if (poll.error) gate(poll.error)
  }, [poll.error, gate])

  // 끝난 점검의 제안과 내 반응을 받는다(목록 응답에는 제안이 없을 수 있다). 지금 글의 점검이면 '봤다'도 남긴다.
  const resultId = resultSeed?.id ?? null
  useEffect(() => {
    if (resultId == null) return
    let live = true
    reviewApi.getReview(resultId).then(
      (j) => {
        if (!live) return
        setFull(j)
        setDecided({ jobId: j.id, map: decisionsFromReactions(j.reactions) })
        if (!readOnly) void reviewApi.markShown(j.items.map((x) => x.id)).catch(() => {})
      },
      (e) => live && !gate(toUi(e)) && setActionError('제안을 불러오지 못했어요. 새로 고쳐 주세요.'),
    )
    return () => {
      live = false
    }
  }, [resultId, readOnly, gate])

  const result = full && full.id === resultId ? full : null
  const decisions = result && decided.jobId === result.id ? decided.map : NONE
  const current: Sections | null = latest ? { ...latest.sections, ...edits } : null
  const dirty = !!latest && SECTION_KEYS.some((k) => edits[k] != null && edits[k] !== latest.sections[k])
  // 앞 버전을 점검한 결과라도 그 문장이 지금 글에 그대로 남아 있으면 메모로 붙인다(반응은 못 남기니 이 버전에서 숨기기만)
  const openItems = (result?.items ?? []).filter((it) => !decisions[it.id] && (!readOnly || (!!current && current[it.section].includes(firstLine(it.quote)))))
  const gains = plan && latest && plan.screen.resume_id === rid ? (plan.background?.gains ?? null) : null
  const vid = latest?.id ?? 0
  const hiddenKeys = hiddenState.vid === vid ? hiddenState.keys : readHidden(vid)
  const memos: Memo[] = current ? buildMemos(current, openItems, gains, new Set(hiddenKeys)) : []
  const bestAdd = memos.find((m) => m.type === 'add')
  const bestGain = bestAdd && gains ? gains[bestAdd.key.slice(1)] : null
  const nMemo = memos.filter((m) => m.type !== 'good').length

  if (loading) return <p className="py-16 text-center text-sm text-(--color-muted)">불러오는 중…</p>
  if (missing)
    return (
      <div className="space-y-3 py-8">
        <p className="break-keep text-sm text-(--color-text)">이 이력서를 찾을 수 없어요. 지웠거나 주소가 바뀐 것 같아요.</p>
        <button type="button" onClick={onBack} className={mutedLink}>
          ← 내 이력서 목록
        </button>
      </div>
    )
  if (error && !detail)
    return (
      <div className="space-y-3 py-8">
        <p className={alertText}>{error.name === 'login' || error.name === 'not_enabled' ? '' : `이력서를 불러오지 못했어요. ${requestText(error)}`}</p>
        <button type="button" onClick={onBack} className={mutedLink}>
          ← 내 이력서 목록
        </button>
      </div>
    )
  if (!detail) return null

  const setDecision = (id: number, d: Decision | undefined) => {
    if (!result) return
    setDecided((cur) => ({ jobId: result.id, map: { ...(cur.jobId === result.id ? cur.map : {}), [id]: d } }))
  }

  /** 누를 때마다 반응 한 건 — 새 event_key 로. 실패하면 화면의 선택을 되돌린다. */
  const decide = async (item: ReviewItem, d: Decision) => {
    if (!result || readOnly) return
    const before = decisions[item.id]
    setDecision(item.id, d)
    setActionError('')
    try {
      await reviewApi.react({ event_key: newEventKey(), item_id: item.id, job_id: result.id, action: d.action, ...(d.reason ? { reason_code: d.reason } : {}) })
    } catch (e) {
      setDecision(item.id, before)
      const ui = toUi(e)
      if (!gate(ui)) setActionError(`선택을 저장하지 못했어요. ${requestText(ui)}`)
    }
  }

  const selectMemo = (key: string) => {
    setMemoSel(key)
    scrollToId(`memo-${key}`)
  }
  const hide = (key: string) => {
    const keys = [...new Set([...hiddenKeys, key])]
    try {
      localStorage.setItem(`${HIDDEN_KEY}${vid}`, JSON.stringify(keys))
    } catch {
      /* 저장 못 하면 이번 화면에서만 숨긴다 */
    }
    setHiddenState({ vid, keys })
  }
  /** 메모 버튼 — 제안대로 바꾸기·빼기는 문서 글을 바로 고치고, 점검 제안이면 반응을 남긴다. 빈칸 메모는 이 버전에서 숨긴다. */
  const onMemo = async (m: Memo, a: MemoAction) => {
    if (!current) return
    if (a === 'apply' && m.item) {
      const to = m.item.kind === 'remove' ? '' : m.item.suggestion
      const next = replaceQuote(current[m.section], m.item.quote, to) ?? (m.quote ? replaceQuote(current[m.section], m.quote, to) : null)
      if (next == null) {
        setActionError('글에서 그 문장을 찾지 못했어요. 문서에서 직접 고쳐 주세요.')
        return
      }
      setEdits((e) => ({ ...e, [m.section]: next }))
    }
    if (!m.item || readOnly) {
      hide(m.key)
      return
    }
    setMemoBusy(m.key)
    await decide(m.item, a === 'skip' ? { action: 'rejected' } : { action: a === 'apply' ? 'accepted' : 'edited' })
    setMemoBusy(null)
  }

  const start = async (ackFirst = false) => {
    if (!latest || working) return
    setWorking(true)
    setStartUi(null)
    setSaved('')
    setStartNote('')
    setCancelError('')
    try {
      const notice = detail?.consents.resume_notice
      if (ackFirst && notice) await reviewApi.putConsent('resume_notice', notice.current_version)
      const j = await reviewApi.startReview(latest.id)
      if (j.version_id != null && j.version_id !== latest.id && j.status === 'done') setAdopted(j)
      if (j.version_id != null && j.version_id !== latest.id && isActive(j)) setStartNote('다른 글을 점검하는 중이에요. 한 번에 하나만 점검해요. 그 점검이 끝난 뒤에 다시 눌러 주세요.')
      await reload()
    } catch (e) {
      const ui = toUi(e)
      if (gate(ui)) return
      setStartUi(ui)
      if (ui.name === 'already_running') await reload()
    } finally {
      setWorking(false)
    }
  }

  const cancel = async () => {
    if (!job || working) return
    setWorking(true)
    setCancelError('')
    try {
      await reviewApi.cancelReview(job.id)
    } catch (e) {
      const ui = toUi(e)
      if (gate(ui)) return
      setCancelError(ui.name === 'already_running' || ui.name === 'conflict' ? '이미 점검을 시작해서 취소할 수 없어요.' : `취소하지 못했어요. ${requestText(ui)}`)
    } finally {
      await reload()
      setWorking(false)
    }
  }

  const saveEdits = async () => {
    if (!latest || !current || !dirty || working) return
    setEditing(null)
    setWorking(true)
    setActionError('')
    try {
      await reviewApi.saveBody(rid, { sections: current, contact: latest.contact, source: 'form', base_seq: latest.seq })
      setEdits({})
      setAdopted(null)
      setSaved(`고친 글을 v${latest.seq + 1}로 저장했어요. 공고 판정과 메모는 잠시 뒤 새 글로 다시 맞춰져요. v${latest.seq} 글은 그대로 남아 있어요.`)
      await reload()
      onChanged?.()
    } catch (e) {
      const ui = toUi(e)
      if (!gate(ui)) setActionError(ui.name === 'conflict' ? '다른 창에서 이미 새 버전을 저장했어요. 이 화면을 새로 고친 뒤 다시 해 주세요.' : `새 버전을 저장하지 못했어요. ${requestText(ui)}`)
    } finally {
      setWorking(false)
    }
  }

  // ── 글이 아직 없는 이력서(이름·링크만) / 새 버전 쓰기 ─────────────────────────
  if (!latest || mode === 'write') {
    const from = latest && current ? { sections: current, contact: latest.contact } : undefined
    const ins = latest ? insert : null
    const leave = () => {
      setInsert(null)
      setImported(null)
      setMode('view')
    }
    return (
      <PageDrop onFile={importFile}>
      <div className="max-w-[1120px] space-y-5">
        <button type="button" onClick={latest ? leave : onBack} className={mutedLink}>
          ← {latest ? (gap ? '빈칸 화면으로' : '이력서로') : '내 이력서 목록'}
        </button>
        <h2 id="rr-write-title" tabIndex={-1} className="scroll-mt-6 break-all text-xl font-bold text-(--color-text)">
          {imported ? `‘${imported.file.name}’에서 가져오기` : latest ? '칸별로 쓰기' : '글 적기'}
        </h2>
        {ins && (
          <p className="break-keep border-l-2 border-(--color-navy) pl-3 text-sm text-(--color-text)">
            프로젝트 칸에 {ins.ins.name ? `‘${ins.ins.name}’ ` : ''}블록을 하나 더해 두었어요. 이름·한 일·결과는 직접 고쳐 적어 주세요 — 저장해야 새 버전이 되고, 그 글이 공고 줄을 보여 줄 때만 ✓ 로 바뀌어요.
          </p>
        )}
        <ResumeForm
          key={`${latest ? `v${latest.seq}${ins ? `-i${ins.n}` : ''}` : 'body'}${imported ? `-f${imported.n}` : ''}`}
          importFile={imported?.file ?? null}
          mode={latest ? 'version' : 'body'}
          rid={rid}
          title={detail.title}
          initial={from}
          baseSeq={latest?.seq}
          prefill={ins ? (f) => addProjectBlock(f, ins.ins) : undefined}
          showNotice={!latest && !detail.consents.resume_notice?.active}
          consents={detail.consents}
          onGate={onGate}
          onCancel={latest ? leave : onBack}
          onSaved={() => {
            setEdits({})
            setInsert(null)
            setSaved(imported ? `‘${imported.file.name}’에서 가져온 글을 새 버전으로 저장했어요. 검토 메모는 AI 점검을 돌리면 붙어요.` : '새 버전으로 저장했어요.')
            setImported(null)
            setMode('view')
            setMemoSel(null)
            void reload()
            onChanged?.()
          }}
        />
      </div>
      </PageDrop>
    )
  }

  if (gap && onGap)
    return (
      <div className="space-y-4">
        <GapPanel
          rid={rid}
          versionId={latest.id}
          target={gap}
          savedNote={saved}
          onTarget={(t, opts) => onGap(t, opts)}
          onBack={() => onGap(null)}
          onInsert={(ins) => {
            setInsert((cur) => ({ n: (cur?.n ?? 0) + 1, ins }))
            setSaved('')
            setMode('write')
          }}
        />
      </div>
    )

  const short = tooShortToReview(latest.sections)
  const ui = job ? jobUi(job) : null
  const showStart = !isActive(job) && job?.status !== 'done' && !adopted
  const needNotice = startUi?.name === 'consent_required' || (!!detail.consents.resume_notice && !detail.consents.resume_notice.active)
  const spent = !!quota && quota.left <= 0
  const limited = spent || startUi?.name === 'rate_limited'
  const retryAfter = startUi?.name === 'rate_limited' ? startUi.retry_after : spent ? quota.retry_after_s : null
  const startBlock = showStart && (
    <section aria-label="AI 점검 시작" className="space-y-3">
      {ui?.name === 'failed' && (
        <div className="space-y-1">
          <h3 className="text-base font-bold text-[#c0392b]">점검을 끝내지 못했어요</h3>
          <p className="break-keep text-sm text-(--color-text)">{failText(ui.error_code)} 적어 둔 글은 그대로 있어요.</p>
          <p className="break-keep text-sm text-(--color-muted)">이번 시도는 24시간 3회에 넣지 않았어요.</p>
        </div>
      )}
      {ui?.name === 'refused' && (
        <div className="space-y-1">
          <h3 className="text-base font-bold text-(--color-text)">{short ? '글이 짧아 점검하지 않았어요' : '이 글은 점검하지 않았어요'}</h3>
          <p className="break-keep text-sm text-(--color-text)">
            {short
              ? `다섯 칸을 합쳐 ${REVIEW_MIN}자 이상이면 점검할 수 있어요(지금 ${totalChars(latest.sections).toLocaleString()}자). ‘새 버전 쓰기’로 글을 더 적어 주세요.`
              : '점검할 수 없는 글이었어요. 주민등록번호처럼 보이는 숫자가 있으면 지우고 ‘새 버전 쓰기’로 다시 저장해 주세요.'}
          </p>
          <p className="break-keep text-sm text-(--color-muted)">이번 시도는 24시간 3회에 넣지 않았어요.</p>
        </div>
      )}
      {ui?.name === 'cancelled' && <p className="break-keep text-sm text-(--color-text)">점검을 취소했어요. 횟수에 넣지 않았어요.</p>}
      {!ui && !readOnly && <p className="break-keep text-sm text-(--color-text)">이 글(v{latest.seq})은 아직 점검하지 않았어요.</p>}
      {readOnly && <p className="break-keep text-sm text-(--color-text)">검토 메모 중 점검 문장은 앞 버전을 점검한 결과에서 지금 글에도 그대로 남은 것이에요. 지금 글(v{latest.seq})도 점검하면 새로 맞춰져요.</p>}

      {limited ? (
        <div className="space-y-1">
          <h3 className="text-base font-bold text-(--color-text)">24시간에 3회를 다 썼어요</h3>
          <p role={startUi ? 'alert' : undefined} className="break-keep text-sm text-(--color-text)">
            {requestText({ name: 'rate_limited', retry_after: retryAfter })}
          </p>
        </div>
      ) : needNotice ? (
        <div className="space-y-3">
          <details className="text-sm">
            <summary className="cursor-pointer text-(--color-muted)">점검 전 안내(무엇을 저장하고 얼마나 보관하는지) 보기</summary>
            <div className="mt-2"><EntryNotice consents={detail.consents} /></div>
          </details>
          <button type="button" disabled={working} onClick={() => void start(true)} className={pillFill}>
            {working ? '접수 중…' : '확인하고 점검 시작'}
          </button>
        </div>
      ) : null}
      {!needNotice || limited ? (
        <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
          <button type="button" disabled={working || limited || !serverReady} onClick={() => void start()} className={limited || !serverReady ? pillLine : pillFill}>
            {working ? '접수 중…' : ui?.name === 'failed' || ui?.name === 'refused' || ui?.name === 'cancelled' ? '다시 점검' : 'AI 점검'}
          </button>
          <span className="break-keep text-sm text-(--color-muted)">
            {limited
              ? `${quota ? `${quota.limit}회 중 ${quota.used}회 사용 · ` : ''}지금은 누를 수 없어요`
              : short
                ? `지금 ${totalChars(latest.sections).toLocaleString()}자예요. ${REVIEW_MIN}자보다 짧으면 점검하지 않아요.`
                : quota
                  ? `24시간에 ${quota.limit}회 중 ${quota.used}회 사용`
                  : LIMIT_NOTE}
          </span>
        </div>
      ) : null}
      {!serverReady && !limited && !startUi && (
        <p className="break-keep text-sm text-(--color-text)">
          AI 점검이 지금 꺼져 있어 누를 수 없어요. 적어 둔 글은 그대로 있어요.{' '}
          <button type="button" onClick={() => void reload()} className="text-(--color-navy) underline underline-offset-2">
            다시 확인
          </button>
        </p>
      )}
      {startUi && startUi.name !== 'consent_required' && startUi.name !== 'rate_limited' && (
        <p role="alert" className={alertText}>
          {requestText(startUi)}
        </p>
      )}
      {startNote && (
        <p role="alert" className="break-keep text-sm text-(--color-text)">
          {startNote}
        </p>
      )}
    </section>
  )

  const running = job && isActive(job) && (
    <ReviewProgress job={job} stopped={poll.stopped} pollError={poll.error} onCheckNow={poll.checkNow} onCancel={() => void cancel()} cancelError={cancelError} />
  )
  const progress = (
    <>
      {!isActive(job) && cancelError && (
        <p role="alert" className={alertText}>
          {cancelError}
        </p>
      )}
      {startBlock}
      {resultSeed && !result && !actionError && <p className="text-sm text-(--color-muted)">점검 결과를 불러오는 중…</p>}
    </>
  )
  const card = (m: Memo) => (
    <MemoCard m={m} on={memoSel === m.key} busy={memoBusy === m.key} readOnly={false} onSelect={() => setMemoSel(m.key)} onAction={(a) => void onMemo(m, a)} />
  )
  const doc = current && (
    <ReviewDoc
      sections={current}
      memos={memos}
      selected={memoSel}
      editing={editing}
      readOnly={false}
      onSelect={wide ? selectMemo : setMemoSel}
      onEdit={setEditing}
      onChange={(k, t) => setEdits((e) => ({ ...e, [k]: t }))}
      renderCard={wide ? undefined : card}
    />
  )
  // 끝난 점검은 제안까지 받은 뒤에 알린다(목록 응답에는 제안이 없어 '0개'로 읽히지 않게).
  const liveJob = job?.status === 'done' ? (result && result.id === job.id ? result : null) : job
  const leave = () => {
    if (dirty && !window.confirm('저장하지 않은 고친 글이 사라져요. 목록으로 돌아갈까요?')) return
    if (!book.dirty || window.confirm('파일로 저장하지 않은 자기소개서는 사라집니다. 목록으로 돌아갈까요?')) onBack()
  }
  return (
    <PageDrop onFile={importFile} disabled={tab !== 'resume'}>
    <div className="rr-work space-y-5">
      <div className="rr-nav">
        <button type="button" onClick={leave} className={mutedLink}>← 내 이력서 목록</button>
        <nav aria-label="지원서 작업">
          {([['resume','이력서 · 첨삭'],['letter','자기소개서'],['library','작성 자료']] as const).map(([key, label]) =>
            <button key={key} type="button" aria-pressed={tab === key} onClick={() => setTab(key)}>{label}</button>)}
        </nav>
      </div>
      {tab !== 'resume' && <LetterStudio sections={latest.sections} book={book} library={tab === 'library'} goWrite={() => setTab('letter')} />}
      <div hidden={tab !== 'resume'} className="space-y-5">
      {/* 상태가 바뀔 때만 읽어 준다 — 글이 같으면 다시 읽지 않는다(3초마다 묻는다고 3초마다 읽지 않는다). */}
      <p role="status" aria-live="polite" className="sr-only">
        {saved || (liveJob ? announce(liveJob).text : '')}
      </p>

      <div>
        <div className="rr-summary">
          <div>
            <h2>{detail.title} <span className="text-base text-(--color-navy)">v{latest.seq}{detail.primary && ' · 대표'}</span></h2>
            <p>
              {totalChars(current ?? latest.sections).toLocaleString()}자 · 검토 메모 {nMemo}개
              {bestAdd && bestGain ? ` · ${bestAdd.title.replace('추가 내용 필요 · ', '')} 한 줄이면 ${gainText(bestGain)}` : ''}
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button type="button" onClick={() => setMode('write')} className={pillLine}>칸별로 쓰기</button>
            <button type="button" onClick={() => setTab('letter')} className={pillLine}>자기소개서 쓰기 →</button>
            {wide && (
              <button type="button" disabled={!dirty || working} onClick={() => void saveEdits()} className={pillFill}>
                {working ? '저장 중…' : dirty ? `고친 글 저장(v${latest.seq + 1})` : '고친 곳 없음'}
              </button>
            )}
          </div>
        </div>
        {result?.partial && !readOnly && (
          <p className="mt-2 break-keep border-l-2 border-(--color-text) pl-3 text-sm text-(--color-text)">
            시간이 모자라 일부 칸만 점검하고 끝났어요
            {result.sections_total > 0 && `(${result.sections_total}칸 중 ${Math.min(result.sections_done, result.sections_total)}칸)`}. 메모는 점검한 칸의 것이에요.
          </p>
        )}
        {saved && <p className="mt-2 break-keep border-l-2 border-(--color-navy) pl-3 text-sm text-(--color-text)">{saved}</p>}
        {actionError && (
          <p role="alert" className={`mt-2 ${alertText}`}>
            {actionError}
          </p>
        )}
      </div>

      <details className="text-sm">
        <summary className="cursor-pointer text-(--color-muted)">저장 내역 · {detail.versions.length}개 버전</summary>
        <div className="mt-3 flex flex-wrap items-center gap-x-5 gap-y-2">
        <ul className="flex flex-wrap items-center gap-x-5 gap-y-1" aria-label="버전 목록">
          {detail.versions.map((v) => (
            <li
              key={v.id}
              aria-current={v.id === latest.id ? 'true' : undefined}
              className={v.id === latest.id ? 'border-b-2 border-(--color-navy) pb-0.5 font-bold text-(--color-text)' : 'text-(--color-muted)'}
            >
              v{v.seq}
              {v.id === latest.id && detail.primary ? ' · 대표' : ''} {shortDate(v.created_at)}
              {v.id === latest.id && shortDate(v.created_at) ? ' 저장' : ''}
            </li>
          ))}
        </ul>
        {detail.versions.length > 1 && <p className="w-full text-(--color-muted)">앞 버전은 지워지지 않고 남아 있어요. 여기서는 가장 새 버전의 글을 보여 줘요.</p>}
        </div>
      </details>

      {wide ? (
        <div className="rr-body grid grid-cols-[minmax(0,1fr)_minmax(330px,32%)] items-start gap-8">
          <div className="min-w-0">
            {doc}
            <Contact text={latest.contact} />
          </div>
          <aside className="min-w-0 space-y-6" aria-label="검토 메모">
            {running}
            <div>
              <h3 className="mb-3 flex items-baseline justify-between gap-2 text-sm font-bold text-(--color-text)">
                검토 메모 <span className="text-xs font-normal text-(--color-muted)">칠해진 문장을 누르면 여기서 열려요</span>
              </h3>
              <p className="-mt-1 mb-3 text-xs text-(--color-muted)">{AI_NOTE}</p>
              <MemoRail memos={memos} selected={memoSel} busyKey={memoBusy} readOnly={false} onSelect={setMemoSel} onAction={(m, a) => void onMemo(m, a)} />
            </div>
            <div className="border-t border-(--color-border-soft) pt-5">{progress}</div>
          </aside>
        </div>
      ) : (
        <div className="space-y-6">
          {running}
          {doc}
          <Contact text={latest.contact} />
          <div className="border-t border-(--color-border-soft) pt-5">{progress}</div>
          {dirty && (
            <div className="sticky bottom-0 z-10 -mx-4 flex items-center justify-between gap-3 border-t border-(--color-border) bg-white px-4 py-3">
              <span className="text-sm text-(--color-text)">고친 글이 있어요</span>
              <button type="button" disabled={working} onClick={() => void saveEdits()} className={pillFill}>
                {working ? '저장 중…' : `v${latest.seq + 1}로 저장`}
              </button>
            </div>
          )}
        </div>
      )}
      {result?.style && <StylePanel style={result.style} />}
      <AiCheckPanel key={latest.id} run={() => reviewApi.aiCheckResume(rid)} sections={latest.sections} textKey={String(latest.id)} />
      <FitCards rid={rid} versionId={latest.id} onGap={onGap ? (key) => onGap({ kind: 'job', key }) : undefined} onCompany={onGap ? (companyId) => onGap({ kind: 'company', companyId, role: '' }) : undefined} />
      </div>
    </div>
    </PageDrop>
  )
}

const HIDDEN_KEY = 'rr.memo.hidden.'

function readHidden(vid: number): string[] {
  try {
    const v = JSON.parse(localStorage.getItem(`${HIDDEN_KEY}${vid}`) ?? '[]') as unknown
    return Array.isArray(v) ? v.filter((x): x is string => typeof x === 'string') : []
  } catch {
    return []
  }
}

function Contact({ text }: { text: string }) {
  return (
    <div className="mt-6 rounded-lg bg-(--color-band) px-4 py-3 text-sm">
      <b className="text-(--color-text)">연락처</b> <span className="font-medium text-(--color-navy)">AI에 보내지 않아요</span>
      <p className="mt-1 whitespace-pre-wrap break-words text-(--color-text)">{text || <span className="text-(--color-muted)">적지 않았어요</span>}</p>
    </div>
  )
}
