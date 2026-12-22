import { useCallback, useEffect, useMemo, useState } from 'react'
import { FitCards } from '../fit/FitCards'
import { GapPanel } from '../gap/GapView'
import { addProjectBlock, type GapTarget, type Insert } from '../gap/utils'
import { StylePanel } from './StylePanel'
import { AiCheckPanel } from './AiCheckPanel'
import { composeAndWait, newEventKey, reviewApi, ReviewError, type ReasonCode, type ReviewItem, type ReviewJob } from '../api'
import { useIsWide } from '../hooks/useIsWide'
import { useResume } from '../hooks/useResume'
import { useReviewJob } from '../hooks/useReviewJob'
import { assembleDraft, decisionsFromReactions, numberItems, resolveSpan, type Decision, type Decisions, type Numbered } from '../utils/draft'
import { announce, counts, failText, isActive, jobUi, pickJobs, requestText, requestUi, shortDate, type RequestUi } from '../utils/reviewState'
import { REVIEW_MIN, tooShortToReview, totalChars } from '../utils/sections'
import { DocumentPane } from './DocumentPane'
import { previousFacts } from '../utils/draft'
import { SECTION_LABEL } from '../utils/sections'
import { EntryNotice } from './EntryNotice'
import { FindingCard, ProcessedRow } from './FindingCard'
import { ResumeForm } from './ResumeForm'
import { LetterStudio } from './LetterStudio'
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
  const { detail, jobs, quota, serverReady, error, loading, reload } = useResume(rid)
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
  const [pickedId, setSelectedId] = useState<number | null>(null)
  const [mode, setMode] = useState<'view' | 'write'>('view')
  const [answers, setAnswers] = useState<Record<number, string[]>>({})
  const [busyId, setBusyId] = useState<number | null>(null)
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
  const numbered: Numbered[] = useMemo(() => (result && latest && !readOnly ? numberItems(latest.sections, result.items) : (result?.items ?? []).map((item, i) => ({ item, n: i + 1 }))), [result, latest, readOnly])
  const openItems = numbered.filter((x) => !decisions[x.item.id])
  const doneItems = numbered.filter((x) => decisions[x.item.id])
  const draft = useMemo(() => (result && latest && !readOnly ? assembleDraft(latest.sections, result.items, decisions) : null), [result, latest, readOnly, decisions])
  const c = counts(result?.items ?? [], decisions)
  // 좁은 화면은 늘 카드 하나가 펴져 있다 — 고른 것이 없으면 남은 첫 제안.
  const selectedId = pickedId ?? (wide || readOnly ? null : (openItems[0]?.item.id ?? null))

  if (loading) return <p className="py-16 text-center text-sm text-(--color-muted)">불러오는 중…</p>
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
    setBusyId(item.id)
    setActionError('')
    try {
      await reviewApi.react({ event_key: newEventKey(), item_id: item.id, job_id: result.id, action: d.action, ...(d.reason ? { reason_code: d.reason } : {}) })
      if (!before) {
        const next = openItems.find((x) => x.item.id !== item.id)
        setSelectedId(next ? next.item.id : null)
      }
    } catch (e) {
      setDecision(item.id, before)
      const ui = toUi(e)
      if (!gate(ui)) setActionError(`선택을 저장하지 못했어요. ${requestText(ui)}`)
      setBusyId(null)
      return
    }
    // 고름은 이미 저장됐다 — AI 문장 줄의 결과 기록은 따로 보내고, 실패해도 선택을 되돌리지 않는다(다시 누르면 반응이 두 번 쌓인다).
    try {
      if (d.compose) await reviewApi.composeOutcome(d.compose.id, d.compose.outcome)
    } catch (e) {
      const ui = toUi(e)
      if (!gate(ui)) setActionError(`선택은 저장했지만 AI 문장 기록을 남기지 못했어요. ${requestText(ui)}`)
    } finally {
      setBusyId(null)
    }
  }

  const select = (id: number) => {
    setSelectedId(id)
    if (wide) scrollToId(decisions[id] ? `rr-done-${id}` : `rr-card-${id}`)
    else if (!decisions[id]) scrollToId(`rr-card-${id}`)
  }
  const jumpToText = (id: number) => {
    setSelectedId(id)
    scrollToId(`rr-row-${id}`)
  }
  const canJump = (item: ReviewItem) => !!latest && !readOnly && !!resolveSpan(latest.sections[item.section], item)
  const nextOpen = () => {
    if (!openItems.length) return
    const i = openItems.findIndex((x) => x.item.id === selectedId)
    const next = openItems[(i + 1) % openItems.length]
    setSelectedId(next.item.id)
    scrollToId(`rr-row-${next.item.id}`)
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

  const saveDraft = async () => {
    if (!latest || !draft || !draft.applied.length || working) return
    setWorking(true)
    setActionError('')
    try {
      await reviewApi.saveBody(rid, {
        sections: draft.sections,
        contact: latest.contact,
        source: 'form',
        base_seq: latest.seq,
        // 어느 점검의 어떤 제안이 새 글의 어디에 들어갔는지 — 번호와 자리만 보낸다(글은 본문에만 있다).
        ...(result ? { from_review_id: result.id, applied: draft.spans } : {}),
      })
      setAdopted(null)
      setSaved(`반영한 제안 ${draft.applied.length}개를 넣어 새 버전으로 저장했어요. v${latest.seq} 글은 그대로 남아 있어요.`)
      setSelectedId(null)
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
    const from = latest ? { sections: draft && draft.applied.length ? draft.sections : latest.sections, contact: latest.contact } : undefined
    const ins = latest ? insert : null
    const facts = latest && result && readOnly && !ins ? previousFacts(latest.sections, result.items, answers) : null
    const leave = () => {
      setInsert(null)
      setMode('view')
    }
    return (
      <div className="max-w-[1120px] space-y-5">
        <button type="button" onClick={latest ? leave : onBack} className={mutedLink}>
          ← {latest ? (gap ? '빈칸 화면으로' : '점검 화면으로') : '내 이력서 목록'}
        </button>
        <h2 id="rr-write-title" tabIndex={-1} className="scroll-mt-6 text-xl font-bold text-(--color-text)">{latest ? '새 버전 쓰기' : '글 적기'}</h2>
        {facts && facts.notes.length > 0 && (
          <div className="space-y-2 rounded-lg bg-(--color-band) p-4 text-sm">
            <h3 className="font-bold">앞 버전의 질문에 쓴 답</h3>
            {facts.notes.map(({ item, text }) => (
              <p key={item.id} className="break-words">
                <strong>{SECTION_LABEL[item.section]} · {facts.applied.includes(item.id) ? '초안에 추가' : '직접 옮겨 주세요'}</strong>
                {item.quote && <span className="block text-(--color-muted)">{item.quote}</span>}
                <span className="block select-all">{text}</span>
              </p>
            ))}
            {facts.notes.length > facts.applied.length && <p>답이 비었거나 원문 위치가 확실하지 않은 경우 자동으로 넣지 않았어요.</p>}
          </div>
        )}
        {latest && draft && draft.applied.length > 0 && <p className="break-keep text-sm text-(--color-muted)">반영한 제안 {draft.applied.length}개를 넣은 글에서 시작해요.</p>}
        {ins && (
          <p className="break-keep border-l-2 border-(--color-navy) pl-3 text-sm text-(--color-text)">
            프로젝트 칸에 {ins.ins.name ? `‘${ins.ins.name}’ ` : ''}블록을 하나 더해 두었어요. 이름·한 일·결과는 직접 고쳐 적어 주세요 — 저장해야 새 버전이 되고, 그 글이 공고 줄을 보여 줄 때만 ✓ 로 바뀌어요.
          </p>
        )}
        <ResumeForm
          key={latest ? `v${latest.seq}${ins ? `-i${ins.n}` : ''}` : 'body'}
          mode={latest ? 'version' : 'body'}
          rid={rid}
          title={detail.title}
          initial={from}
          factSections={facts?.applied.length ? facts.sections : undefined}
          baseSeq={latest?.seq}
          prefill={ins ? (f) => addProjectBlock(f, ins.ins) : undefined}
          showNotice={!latest && !detail.consents.resume_notice?.active}
          consents={detail.consents}
          onGate={onGate}
          onCancel={latest ? leave : onBack}
          onSaved={() => {
            setAnswers({})
            setInsert(null)
            setMode('view')
            setSaved('새 버전으로 저장했어요.')
            setSelectedId(null)
            void reload()
            onChanged?.()
          }}
        />
      </div>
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
  const manualIds = new Set(draft?.manual ?? [])
  const card = (x: Numbered) => (
    <div key={x.item.id} id={`rr-card-${x.item.id}`} tabIndex={-1} className={`scroll-mt-4 outline-offset-4 ${wide ? '' : 'my-3 pl-2'}`}>
      <FindingCard
        item={x.item}
        n={x.n}
        narrowed={!!result?.narrowed}
        readOnly={readOnly}
        previous={readOnly && x.item.kind === 'ask_fact' ? {
          answers: answers[x.item.id] ?? [],
          change: values => setAnswers(cur => ({ ...cur, [x.item.id]: values })),
          review: () => {
            setMode('write')
            requestAnimationFrame(() => {
              const title = document.getElementById('rr-write-title')
              title?.focus({ preventScroll: true })
              title?.scrollIntoView({ block: 'start' })
            })
          },
        } : undefined}
        busy={busyId === x.item.id}
        compose={!readOnly && x.item.kind === 'ask_fact' ? (values, signal) => composeAndWait(x.item.id, values, signal) : undefined}
        onDecide={(d) => void decide(x.item, d)}
        onJumpToText={wide && canJump(x.item) ? () => jumpToText(x.item.id) : undefined}
      />
    </div>
  )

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
      {readOnly && <p className="break-keep text-sm text-(--color-text)">아래 제안은 앞 버전을 점검한 것이에요. 지금 글(v{latest.seq})은 아직 점검하지 않았어요.</p>}

      {limited ? (
        <div className="space-y-1">
          <h3 className="text-base font-bold text-(--color-text)">24시간에 3회를 다 썼어요</h3>
          <p role={startUi ? 'alert' : undefined} className="break-keep text-sm text-(--color-text)">
            {requestText({ name: 'rate_limited', retry_after: retryAfter })}
          </p>
        </div>
      ) : needNotice ? (
        <div className="space-y-3">
          <EntryNotice consents={detail.consents} />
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

  const remaining = result && (
    <section aria-labelledby="rr-open-title">
      <h3 id="rr-open-title" className="text-base font-bold text-(--color-text)">
        {readOnly ? `앞 버전의 제안 ${numbered.length}` : `남은 제안 ${openItems.length}`}
      </h3>
      <p className="mt-1 text-sm text-(--color-muted)">{AI_NOTE}</p>
      {result.items.length === 0 && <p className="mt-4 break-keep text-sm text-(--color-text)">이번 점검에서는 제안이 없었어요.</p>}
      {result.items.length > 0 && openItems.length === 0 && !readOnly && <p className="mt-4 break-keep text-sm text-(--color-text)">제안을 모두 처리했어요.</p>}
      {(wide || readOnly) && <div className="mt-5 space-y-8">{(readOnly ? numbered : openItems).map(card)}</div>}
    </section>
  )

  const processed = result && !readOnly && doneItems.length > 0 && (
    <section aria-labelledby="rr-done-title">
      <h3 id="rr-done-title" className="text-base font-bold text-(--color-text)">
        처리한 제안 {doneItems.length}
      </h3>
      <ul className="mt-2 divide-y divide-(--color-border-soft)">
        {doneItems.map((x) => (
            <ProcessedRow
              key={x.item.id}
              id={`rr-done-${x.item.id}`}
              item={x.item}
              n={x.n}
              decision={decisions[x.item.id]!}
              busy={busyId === x.item.id}
              note={manualIds.has(x.item.id) ? '글에 자동으로 넣지 못했어요. ‘새 버전 쓰기’에서 직접 고쳐 주세요.' : undefined}
              onReopen={() => {
                setDecision(x.item.id, undefined)
                setSelectedId(x.item.id)
              }}
              onReason={(r: ReasonCode) => void decide(x.item, { action: 'rejected', reason: r })}
              onJumpToText={canJump(x.item) ? () => jumpToText(x.item.id) : undefined}
            />
        ))}
      </ul>
    </section>
  )

  const side = (
    <>
      {job && isActive(job) && (
        <ReviewProgress job={job} stopped={poll.stopped} pollError={poll.error} onCheckNow={poll.checkNow} onCancel={() => void cancel()} cancelError={cancelError} />
      )}
      {!isActive(job) && cancelError && (
        <p role="alert" className={alertText}>
          {cancelError}
        </p>
      )}
      {startBlock}
      {resultSeed && !result && !actionError && <p className="text-sm text-(--color-muted)">제안을 불러오는 중…</p>}
      {remaining}
      {processed}
    </>
  )

  const canSave = !!draft && draft.applied.length > 0
  // 끝난 점검은 제안까지 받은 뒤에 알린다(목록 응답에는 제안이 없어 '0개'로 읽히지 않게).
  const liveJob = job?.status === 'done' ? (result && result.id === job.id ? result : null) : job
  return (
    <div className="rr-work space-y-5">
      <div className="rr-nav">
        <button type="button" onClick={() => {
          if (!book.dirty || window.confirm('파일로 저장하지 않은 자기소개서는 사라집니다. 목록으로 돌아갈까요?')) onBack()
        }} className={mutedLink}>← 내 이력서 목록</button>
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
            <p>최신 이력서 · {totalChars(latest.sections).toLocaleString()}자{readOnly ? ' · 이전 버전의 제안을 보고 있어요' : ''}</p>
          </div>
          <div className="flex flex-wrap gap-2">
          <button type="button" onClick={() => setMode('write')} className={pillLine}>새 버전 쓰기</button>
          <button type="button" onClick={() => setTab('letter')} className={canSave ? pillLine : pillFill}>자기소개서 쓰기 →</button>
          {result && !readOnly && wide && (
            <button type="button" disabled={!canSave || working} onClick={() => void saveDraft()} className={pillFill} aria-describedby="rr-save-hint">
              새 버전으로 저장
            </button>
          )}
          </div>
        </div>
        {result && !readOnly && (
          <div className="mt-2 flex flex-wrap items-baseline gap-x-6 gap-y-1">
            <p className="text-base font-medium text-(--color-text)">
              제안 {c.total} · 처리 {c.handled} · 남음 {c.left}
            </p>
            <p className="text-sm text-(--color-muted)">{c.byKind.map((k) => `${k.label} ${k.n}`).join(' · ')}</p>
            <p className="text-sm text-(--color-muted) xl:ml-auto">
              {shortDate(result.finished_at ?? result.created_at, true) && `점검 ${shortDate(result.finished_at ?? result.created_at, true)}`}
            </p>
          </div>
        )}
        {result && !readOnly && (
          <p id="rr-save-hint" className="mt-1 break-keep text-sm text-(--color-muted)">
            {canSave
              ? `반영한 제안 ${draft!.applied.length}개가 초안에 들어 있어요. ‘새 버전으로 저장’을 누르면 v${latest.seq + 1}이 만들어져요.`
              : '제안을 반영하면 초안에 쌓이고, ‘새 버전으로 저장’으로 새 버전을 낼 수 있어요. 이 버전의 글은 바뀌지 않아요.'}
            {draft && draft.manual.length > 0 && ` 반영한 제안 중 ${draft.manual.length}개는 글에 자동으로 넣지 못했어요.`}
          </p>
        )}
        {result?.partial && !readOnly && (
          <p className="mt-2 break-keep border-l-2 border-(--color-text) pl-3 text-sm text-(--color-text)">
            시간이 모자라 일부 칸만 점검하고 끝났어요
            {result.sections_total > 0 && `(${result.sections_total}칸 중 ${Math.min(result.sections_done, result.sections_total)}칸)`}. 아래는 점검한 칸의 제안이에요.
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
        <div className="rr-body grid grid-cols-[minmax(0,1fr)_minmax(360px,35%)] items-start gap-6">
          <DocumentPane sections={latest.sections} contact={latest.contact} numbered={readOnly ? [] : numbered} decisions={decisions} selectedId={selectedId} onSelect={select} />
          <aside className="min-w-0 space-y-10" aria-label="AI 점검">
            {side}
          </aside>
        </div>
      ) : (
        <div className="space-y-8">
          {job && isActive(job) && (
            <ReviewProgress job={job} stopped={poll.stopped} pollError={poll.error} onCheckNow={poll.checkNow} onCancel={() => void cancel()} cancelError={cancelError} />
          )}
          {!isActive(job) && cancelError && (
            <p role="alert" className={alertText}>
              {cancelError}
            </p>
          )}
          {startBlock}
          {resultSeed && !result && !actionError && <p className="text-sm text-(--color-muted)">제안을 불러오는 중…</p>}
          {remaining}
          <DocumentPane
            sections={latest.sections}
            contact={latest.contact}
            numbered={readOnly ? [] : numbered}
            decisions={decisions}
            selectedId={selectedId}
            onSelect={select}
            renderUnder={readOnly ? undefined : card}
          />
          {processed}
          {result && !readOnly && (
            <div className="sticky bottom-0 z-10 -mx-4 flex items-center justify-between gap-3 border-t border-(--color-border) bg-white px-4 py-3">
              <button type="button" onClick={nextOpen} disabled={!openItems.length} className="h-11 text-left text-sm font-medium text-(--color-text) disabled:text-(--color-muted)">
                남음 {openItems.length}
                {openItems.length > 0 && ' · 다음 제안 ↓'}
              </button>
              <button type="button" disabled={!canSave || working} onClick={() => void saveDraft()} className={pillFill} aria-describedby="rr-save-hint">
                새 버전으로 저장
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
  )
}
