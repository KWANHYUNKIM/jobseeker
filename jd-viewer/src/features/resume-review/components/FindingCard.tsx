import { useEffect, useId, useRef, useState, type ReactNode } from 'react'
import type { Compose, ComposeOutcome, ReasonCode, ReviewItem } from '../api'
import { askFactText, composeTag, fillSlots, interviewFollowUps, moveTarget, questionsOf, slotsOf, type Decision } from '../utils/draft'
import { decisionWord, itemLabel, KIND_LABEL, REASON_CODES, REASON_LABEL, SUGGESTION_LABEL } from '../utils/reviewState'
import { SECTION_LABEL } from '../utils/sections'
import { alertText, field, mutedLink, pillLine } from './styles'

/** 번호 동그라미 — 열려 있는 제안은 남색 채움, 처리한 제안은 테두리만. 번호는 글자로도 읽힌다. */
export function NumberMark({ n, open }: { n: number; open: boolean }) {
  return (
    <span
      aria-hidden
      className={`inline-grid h-5 w-5 shrink-0 place-items-center rounded-full text-xs font-bold tabular-nums ${
        open ? 'bg-(--color-navy) text-white' : 'border border-(--color-muted) text-(--color-muted)'
      }`}
    >
      {n}
    </span>
  )
}

/** AI 문장을 못 만든 이유 — 내 답을 고치면 풀리는 것은 무엇을 고칠지 말해 준다. */
const DROPPED_TEXT: Record<string, string> = {
  c7_math: '답에 적은 비율(%)이 전·후 값과 맞지 않아요. 비율을 다시 계산하거나 전·후 값만 적어 주세요. 면접에서 바로 짚힐 수 있는 자리예요.',
  c6_puff: '답에 자랑하는 말만 있고 한 일·숫자가 없어요. 무엇을 했고 얼마나 달라졌는지 적어 주세요.',
  c3_lost: '답의 숫자를 문장에 담지 못했어요. 한 문장에 한 가지 결과만 적어 주세요.',
  c5_empty: '답에 문장으로 옮길 사실이 없어요. 실제로 한 일과 값을 적어 주세요.',
  c8_thin: '서류를 읽는 사람은 ‘주도·협업·소통’만으로는 무엇을 했는지 알 수 없어요. 내가 직접 만든 것(기능·문서·도구)과 그 결과(숫자·기간)를 한 가지만 적어 주세요.',
  default: '답만으로는 사실을 바꾸지 않는 문장을 못 만들었어요. 괄호로 넣거나 직접 고쳐 주세요.',
}

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="grid grid-cols-[3.25rem_minmax(0,1fr)] gap-x-2">
      <dt className="text-sm text-(--color-muted)">{label}</dt>
      <dd className="min-w-0 break-words text-sm leading-[22px] text-(--color-text)">{children}</dd>
    </div>
  )
}

/**
 * 제안 한 장 — 원문 / 왜 / 제안(고친 글·물음) + 단추(반영 · 고쳐서 반영 · 넘기기 — 종류에 따라 있는 것만).
 * 한 번 누르면 그게 판정이다(모달·필수 이유 없음). AI 가 쓴 글은 전부 React 글자로만 그린다.
 * AI 가 비워 둔 칸 `[…]` 과 사실 확인의 물음은 **내가 채워야** 반영할 수 있다 — 화면이 숫자를 지어 넣지 않는다.
 */
export function FindingCard({
  item,
  n,
  narrowed,
  readOnly,
  previous,
  busy,
  compose,
  onDecide,
  onJumpToText,
}: {
  item: ReviewItem
  n: number
  /** 좁힌 모드 — '고쳐서 반영'이 없다. */
  narrowed: boolean
  /** 앞 버전에는 이전 점검 반응을 기록하지 않는다. */
  readOnly?: boolean
  previous?: { answers: string[]; change: (answers: string[]) => void; review: () => void }
  busy: boolean
  /** 사실 확인 답 → AI 문장(서버 검증을 넘은 것만). 없으면 단추를 보이지 않는다. */
  compose?: (answers: string[], signal: AbortSignal) => Promise<Compose>
  onDecide: (d: Decision) => void
  /** 글에서 이 문장으로 가기(자리를 아는 제안만). */
  onJumpToText?: () => void
}) {
  const uid = useId()
  const [localValues, setValues] = useState<string[]>([])
  const values = previous?.answers ?? localValues
  const [editing, setEditing] = useState(false)
  const [editText, setEditText] = useState('')
  const [editError, setEditError] = useState('')
  const [ai, setAi] = useState<{ state: 'loading' | 'done' | 'dropped' | 'error'; key: string; c?: Compose } | null>(null)
  const polling = useRef<AbortController | null>(null)
  useEffect(() => () => polling.current?.abort(), [])                // 카드가 사라지면 다시 묻기를 멈춘다

  const kind = item.kind
  const slots = kind === 'rewrite' ? slotsOf(item.suggestion) : []
  const questions = kind === 'ask_fact' ? questionsOf(item.suggestion) : []
  const target = kind === 'move' ? moveTarget(item) : null
  const setValue = (i: number, v: string) => {
    const next = values.slice()
    next[i] = v
    if (previous) previous.change(next)
    else setValues(next)
  }

  // '반영'했을 때 글에 들어갈 문장. null 이면 아직 반영할 수 없다(빈칸이 남았다).
  const acceptText: string | null | undefined =
    kind === 'rewrite' ? (slots.length ? fillSlots(item.suggestion, values) : item.suggestion) : kind === 'ask_fact' ? askFactText(item.quote, values, questions.length) : undefined
  const canAccept = kind === 'ask_fact' ? questions.length > 0 && acceptText != null : acceptText !== null
  const needFill = (slots.length > 0 || questions.length > 0) && !canAccept
  const showAccept = !(kind === 'ask_fact' && questions.length === 0)
  // '고쳐서 반영'(edited)은 고친 글이 있는 제안에만 있다(서버도 그렇게 받는다). 사실 확인은 답을 채우는 대신
  // 문장을 내 말로 직접 고쳐 쓸 수 있다 — 내가 쓴 사실이므로 '반영'으로 남긴다.
  const showEdit = (kind === 'rewrite' && !narrowed) || kind === 'ask_fact'
  const hintId = `${uid}-hint`

  // AI 문장은 그 답으로 만든 것만 쓴다 — 답을 고치면 다시 만들어야 한다.
  const answerKey = questions.map((_, i) => (values[i] ?? '').trim()).join('\u0001')
  const aiNow = ai && ai.key === answerKey ? ai : null
  const aiSentence = aiNow?.state === 'done' ? aiNow.c?.sentence ?? null : null
  const tag = (outcome: ComposeOutcome) => composeTag(aiNow?.c, outcome)
  const runCompose = async () => {
    if (!compose) return
    const key = answerKey
    setAi({ state: 'loading', key })
    polling.current?.abort()
    const ctl = new AbortController()
    polling.current = ctl
    try {
      const c = await compose(key.split('\u0001'), ctl.signal)
      if (ctl.signal.aborted) return
      setAi({ state: c.status === 'done' ? (c.sentence ? 'done' : 'dropped') : 'error', key, c })
    } catch {
      if (!ctl.signal.aborted) setAi({ state: 'error', key })      // 새 요청이 이미 떠 있으면 그 상태를 덮지 않는다
    }
  }

  const startEdit = () => {
    setEditText(kind === 'rewrite' ? (acceptText ?? item.suggestion) : aiSentence ?? item.quote)
    setEditError('')
    setEditing(true)
  }
  const saveEdit = () => {
    const t = editText.trim()
    if (!t) return setEditError('반영할 글을 적어 주세요.')
    if (slotsOf(t).length) return setEditError('대괄호로 남은 빈칸을 내 말로 채워 주세요.')
    setEditing(false)
    onDecide({ action: kind === 'rewrite' ? 'edited' : 'accepted', text: t, ...tag('edited') })
  }

  return (
    <article aria-labelledby={`${uid}-t`} className="border-l-2 border-(--color-navy) pl-4">
      <h4 id={`${uid}-t`} className="flex items-center gap-2 text-sm font-bold text-(--color-navy)">
        <NumberMark n={n} open />
        <span>
          <span className="sr-only">{n}번 제안, </span>
          {SECTION_LABEL[item.section]} · {kind === item.kind ? itemLabel(item) : KIND_LABEL[kind]}
        </span>
        {onJumpToText && (
          <button type="button" onClick={onJumpToText} className={`${mutedLink} ml-auto font-normal`}>
            글에서 보기
          </button>
        )}
      </h4>
      <dl className="mt-3 space-y-2">
        {item.quote && (
          <Row label="원문">
            <span className={kind === 'remove' ? 'line-through' : undefined}>{item.quote}</span>
          </Row>
        )}
        {item.reason && <Row label="왜">{item.reason}</Row>}
        <Row label={SUGGESTION_LABEL[kind]}>
          {kind === 'rewrite' && <span className="font-medium">{item.suggestion}</span>}
          {kind === 'remove' && <span className="font-medium">이 문장을 빼요.</span>}
          {kind === 'move' && <span className="font-medium">{target ? `‘${SECTION_LABEL[target]}’ 칸으로 옮겨요.` : item.suggestion || '다른 칸으로 옮겨요.'}</span>}
          {kind === 'check' && <span className="font-medium">{item.suggestion || '새 버전을 쓸 때 확인해 주세요.'}</span>}
          {kind === 'ask_fact' &&
            (questions.length ? (
              <span className="block space-y-2">
                {questions.map((q, i) => (
                  <label key={i} className="block">
                    <span className="font-medium">{q}</span>
                    <input
                      className={`${field} h-11 border-(--color-navy) sm:h-9`}
                      placeholder="내 답 입력"
                      value={values[i] ?? ''}
                      disabled={readOnly && !previous}
                      onChange={(e) => setValue(i, e.target.value)}
                    />
                  </label>
                ))}
              </span>
            ) : (
              <span className="font-medium">이 문장의 사실을 내 말로 채워 주세요.</span>
            ))}
        </Row>
        {compose && canAccept && !editing && (
          <Row label="AI 문장">
            <span aria-live="polite" className="block">
              {aiSentence ? (
                <>
                  <span className="font-medium">{aiSentence}</span>
                  <span className="mt-2 block text-[13px] text-(--color-muted)">면접에서 이 문장에 이렇게 물을 수 있어요</span>
                  <ul className="mt-1 list-disc space-y-0.5 pl-5 text-[13px] text-(--color-text)">
                    {interviewFollowUps(answerKey.split('\u0001')).map((q) => (
                      <li key={q} className="break-keep">{q}</li>
                    ))}
                  </ul>
                </>
              ) : aiNow?.state === 'loading' ? (
                <span className="text-(--color-muted)">내 답으로 문장을 만드는 중이에요…</span>
              ) : (
                <>
                  {aiNow?.state === 'dropped' && (
                    <span className="block text-(--color-muted)">{DROPPED_TEXT[aiNow.c?.reason ?? ''] ?? DROPPED_TEXT.default}</span>
                  )}
                  {aiNow?.state === 'error' && (
                    <span className="block text-(--color-muted)">지금은 문장을 만들 수 없어요. 잠시 뒤에 다시 해 주세요.</span>
                  )}
                  {aiNow?.state !== 'dropped' && (
                    <button type="button" disabled={busy} onClick={() => void runCompose()} className={`${pillLine} mt-1`}>
                      AI로 문장 만들기
                    </button>
                  )}
                </>
              )}
            </span>
          </Row>
        )}
        {slots.length > 0 && !readOnly && (
          <Row label="빈칸">
            <span className="grid gap-2 sm:grid-cols-2">
              {slots.map((s, i) => (
                <label key={i} className="block">
                  <span className="sr-only">{s}</span>
                  <input className={`${field} mt-0 h-11 border-(--color-navy) sm:h-9`} placeholder={`${s} 입력`} value={values[i] ?? ''} onChange={(e) => setValue(i, e.target.value)} />
                </label>
              ))}
            </span>
          </Row>
        )}
      </dl>

      {previous && questions.length > 0 && (
        <div className="mt-3 space-y-2">
          <p className="text-sm text-(--color-muted)">답은 이 화면에만 남아요. 입력한 답을 모아 최신 글에서 확인한 뒤 새 버전으로 저장하세요.</p>
          <button type="button" disabled={!canAccept || busy} className={pillLine} onClick={previous.review}>
            최신 글에서 답 확인하기
          </button>
          {needFill && values.some(v => v.trim()) && <p className="text-sm text-(--color-muted)">이 제안의 질문에 모두 답해 주세요.</p>}
        </div>
      )}
      {readOnly ? null : editing ? (
        <div className="mt-3 space-y-2">
          <label className="block text-sm text-(--color-text)">
            내가 고친 글
            <textarea className={`${field} py-2 leading-6`} rows={3} value={editText} onChange={(e) => setEditText(e.target.value)} autoFocus />
          </label>
          {editError && (
            <p role="alert" className={alertText}>
              {editError}
            </p>
          )}
          <div className="flex flex-wrap gap-2">
            <button type="button" disabled={busy} onClick={saveEdit} className={pillLine}>
              이 글로 반영
            </button>
            <button type="button" onClick={() => setEditing(false)} className={pillLine}>
              취소
            </button>
          </div>
        </div>
      ) : (
        <>
          {needFill && (
            <p id={hintId} className="mt-3 break-keep text-sm text-(--color-muted)">
              {kind === 'ask_fact'
                ? compose ? '답을 채우고 ‘AI로 문장 만들기’를 누르면 내 답만으로 문장을 다시 써 드려요. 숫자는 바꾸거나 보태지 않아요.' : '답을 채우면 반영할 수 있어요. 적은 답은 문장 뒤 괄호로 들어가요.'
                : '빈칸을 채우면 반영할 수 있어요.'}
            </p>
          )}
          {kind === 'move' && !target && <p className="mt-3 break-keep text-sm text-(--color-muted)">옮길 칸은 ‘새 버전 쓰기’에서 직접 골라 주세요.</p>}
          <div className="mt-3 flex flex-wrap gap-2">
            {aiSentence && (
              <button type="button" disabled={busy} onClick={() => onDecide({ action: 'accepted', text: aiSentence, ...tag('accepted') })} className={pillLine}>
                이 문장으로 반영
              </button>
            )}
            {showAccept && (
              <button
                type="button"
                disabled={busy || !canAccept}
                aria-describedby={needFill ? hintId : undefined}
                onClick={() => onDecide({ action: 'accepted', ...(typeof acceptText === 'string' ? { text: acceptText } : {}), ...tag('fallback') })}
                className={pillLine}
              >
                {kind === 'check' ? '확인했어요' : aiNow?.c ? '답을 괄호로 넣기' : '반영'}
              </button>
            )}
            {showEdit && (
              <button type="button" disabled={busy} onClick={startEdit} className={pillLine}>
                {kind === 'rewrite' || aiSentence ? '고쳐서 반영' : '문장 직접 고치기'}
              </button>
            )}
            <button type="button" disabled={busy} onClick={() => onDecide({ action: 'rejected', ...tag('rejected') })} className={pillLine}>
              넘기기
            </button>
          </div>
        </>
      )}
    </article>
  )
}

/**
 * 처리한 제안 한 줄 — 무엇을 골랐는지 + '다시 고르기'.
 * 넘긴 제안에는 이유 칩이 붙는다(선택 — 안 눌러도 된다).
 * 서버의 반응 기록은 덧붙이기만 한다(지우는 길이 없다) — 그래서 '되돌리기' 대신, 카드를 다시 열어 새로 고르게 한다.
 */
export function ProcessedRow({
  id,
  item,
  n,
  decision,
  busy,
  note,
  onReopen,
  onReason,
  onJumpToText,
}: {
  id?: string
  item: ReviewItem
  n: number
  decision: Decision
  busy: boolean
  /** 반영했지만 글에 자동으로 넣지 못한 제안에 붙는 말. */
  note?: string
  onReopen: () => void
  onReason: (r: ReasonCode) => void
  onJumpToText?: () => void
}) {
  const label = `${SECTION_LABEL[item.section]} · ${itemLabel(item)}`
  return (
    <li id={id} tabIndex={-1} className="scroll-mt-4 py-3">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <NumberMark n={n} open={false} />
        {onJumpToText ? (
          <button type="button" onClick={onJumpToText} className="text-left text-sm text-(--color-text) hover:underline">
            <span className="sr-only">{n}번 제안, </span>
            {label}
          </button>
        ) : (
          <span className="text-sm text-(--color-text)">
            <span className="sr-only">{n}번 제안, </span>
            {label}
          </span>
        )}
        <span className="ml-auto text-sm text-(--color-muted)">
          {decision.action !== 'rejected' && <span aria-hidden>✓ </span>}
          {decisionWord(decision, item.kind)}
        </span>
        <button type="button" disabled={busy} onClick={onReopen} className={mutedLink} aria-label={`${n}번 제안 다시 고르기`}>
          다시 고르기
        </button>
      </div>
      {note && <p className="mt-1 break-keep pl-8 text-sm text-(--color-muted)">{note}</p>}
      {decision.action === 'rejected' && !decision.reason && (
        <div className="mt-2 flex flex-wrap items-center gap-2 pl-8" role="group" aria-label={`${n}번 제안을 넘긴 이유(선택)`}>
          <span className="text-sm text-(--color-muted)">이유(선택)</span>
          {REASON_CODES.map((r) => (
            <button
              key={r}
              type="button"
              disabled={busy}
              onClick={() => onReason(r)}
              className="inline-flex h-11 items-center rounded-full border border-[#d8d8d8] px-3 text-sm text-(--color-text) hover:border-hover-line sm:h-8"
            >
              {REASON_LABEL[r]}
            </button>
          ))}
        </div>
      )}
    </li>
  )
}
