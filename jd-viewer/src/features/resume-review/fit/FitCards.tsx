import { useEffect, useRef, useState, type MouseEvent, type ReactNode } from 'react'
import { navigate } from '../../../utils/navigation'
import { FitError, fitApi, type FitCard, type FitList } from './api'
import { bandDots, coldLines, deadlineText, EMPTY_TEXT, filtersText, sectionLabel, summaryText, TITLE, visibleCards } from './utils'

const pill = 'inline-flex h-11 shrink-0 items-center justify-center whitespace-nowrap rounded-[22px] px-4 text-sm sm:h-9 sm:rounded-[18px]'
const pillLine = `${pill} border border-[#d8d8d8] bg-white text-(--color-text) hover:border-(--color-hover-line) disabled:text-(--color-muted)`
const quiet = 'inline-flex h-11 items-center text-sm text-(--color-muted) underline underline-offset-2 hover:text-(--color-text) sm:h-9'

type Props = { card: FitCard; busy?: boolean; applied?: boolean; onOpen?: () => void; onApply?: () => void; onDismiss?: () => void; onGap?: () => void; onCompany?: () => void }

const blockHead = 'mb-1.5 text-[13px] font-bold text-[#474747]'
const tick = "relative pl-[18px] before:absolute before:left-0 before:font-bold"

/** 카드 한 장 — 회사·마감 · 공고 · 비슷한 정도, 그 아래 세 칸(내 경험에서 맞는 줄 · 맞는 점 ✓ · 이력서에 안 보이는 점 –) · 할 일. */
export function FitCardView({ card, busy, applied, onOpen, onApply, onDismiss, onGap, onCompany }: Props) {
  const id = `fit-card-${card.position}`
  const deadline = deadlineText(card.posting)
  const open = (e: MouseEvent<HTMLAnchorElement>) => {
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return
    e.preventDefault()
    onOpen?.()
    navigate(card.postingPath)
  }
  const missingN = card.missing.length + card.unknown.length + (card.stacksMissing.length > 0 ? 1 : 0)
  const matchedN = card.matched.length + (card.stacksMet.length > 0 ? 1 : 0)
  return (
    <article aria-labelledby={`${id}-t`} className="rounded-[14px] border border-(--color-border) bg-white px-4 py-4 sm:px-5">
      <header>
        <p className="flex flex-wrap items-center gap-2 text-[13px] text-(--color-muted)">
          {onCompany && card.company.id > 0 ? (
            <button type="button" onClick={onCompany} className="text-left underline decoration-(--color-border) underline-offset-2 hover:text-(--color-navy)" aria-label={`${card.company.name} — 이 회사에서 찾는 것 보기`}>
              {card.company.name}
            </button>
          ) : (
            card.company.name
          )}
          {deadline && <span className="rounded-[10px] bg-[#fdecec] px-2 text-xs font-bold text-[#c0392b]">{deadline}</span>}
        </p>
        <h4 id={`${id}-t`} className="mt-0.5 break-keep text-[17px] font-bold leading-snug">
          <a href={card.postingPath} onClick={open} className="text-(--color-navy) underline underline-offset-[3px]">
            {card.posting.title}
          </a>
        </h4>
        <p className="mt-1.5 break-keep text-[13.5px] text-(--color-text)">
          <span aria-hidden="true" className="mr-1.5 tracking-[0.1em] text-(--color-navy)">
            {bandDots(card.band)}
          </span>
          <strong className="font-bold">{card.bandLabel}</strong>
          {card.coverageText && <span className="text-(--color-muted)"> · {card.coverageText}</span>}
        </p>
      </header>

      <div className="mt-3.5 grid gap-x-5 gap-y-3.5 border-t border-(--color-border-soft) pt-3.5 [grid-template-columns:repeat(auto-fit,minmax(240px,1fr))]">
        {card.resumeLines.length > 0 && (
          <div className="min-w-0">
            <p className={blockHead}>내 경험에서 맞는 줄</p>
            <ul className="space-y-1.5">
              {card.resumeLines.map((l, i) => (
                <li key={i} title={l.text} className="line-clamp-2 border-l-2 border-(--color-navy) pl-2 text-[13px] leading-relaxed text-(--color-text)">
                  {sectionLabel(l.section) && <span className="mr-1 text-(--color-muted)">{sectionLabel(l.section)}</span>}
                  {l.text}
                </li>
              ))}
            </ul>
          </div>
        )}
        {matchedN > 0 && (
          <div className="min-w-0">
            <p className={blockHead}>
              맞는 점 <span className="font-normal text-(--color-muted)">{matchedN}</span>
            </p>
            <ul className="space-y-0.5 text-[13px] leading-relaxed text-(--color-text)">
              {card.matched.map((l, i) => (
                <li key={i} className={`${tick} break-keep before:text-[#0f7b4a] before:content-['✓']`}>
                  {l.kind === 'preferred' && <span className="text-(--color-muted)">우대 · </span>}
                  {l.text}
                </li>
              ))}
              {card.stacksMet.length > 0 && <li className={`${tick} break-keep before:text-[#0f7b4a] before:content-['✓']`}>기술 {card.stacksMet.join(', ')}</li>}
            </ul>
          </div>
        )}
        {missingN > 0 && (
          <div className="min-w-0">
            <p className={blockHead}>
              이력서에 안 보이는 점 <span className="font-normal text-(--color-muted)">{missingN}</span>
            </p>
            <ul className="space-y-0.5 text-[13px] leading-relaxed text-(--color-text)">
              {card.missing.map((l, i) => (
                <li key={`m${i}`} className={`${tick} break-keep before:left-0.5 before:text-[#c0392b] before:content-['–']`}>
                  {l.text}
                  {l.detail && <span className="text-(--color-muted)"> — {l.detail}</span>}
                </li>
              ))}
              {card.unknown.map((l, i) => (
                <li key={`u${i}`} className={`${tick} break-keep before:left-0.5 before:text-[#c0392b] before:content-['–']`}>
                  {l.text}
                  <span className="text-(--color-muted)"> — 이력서에서 확인 못함</span>
                </li>
              ))}
              {card.stacksMissing.length > 0 && (
                <li className={`${tick} break-keep before:left-0.5 before:text-[#c0392b] before:content-['–']`}>공고 기술 중 {card.stacksMissing.join(', ')}</li>
              )}
            </ul>
          </div>
        )}
      </div>

      {card.nudge && card.nudgeText && <p className="mt-3 break-keep text-sm font-medium text-(--color-text)">{card.nudgeText}</p>}
      {card.also && <p className="mt-3 break-keep text-[13px] text-(--color-muted)">같은 회사 다른 공고: {card.also.title}</p>}

      <div className="mt-3.5 flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-(--color-border-soft) pt-3">
        <a href={card.postingPath} onClick={open} className={pillLine} aria-label={`${card.company.name} ${card.posting.title} 공고 보기`}>
          공고 보기
        </a>
        <button type="button" disabled={busy || applied} onClick={onApply} className={pillLine} aria-label={`${card.company.name} 공고를 내 지원에 담기`}>
          {applied ? '내 지원에 담았어요' : '내 지원에 담기'}
        </button>
        {onGap && (
          <button type="button" onClick={onGap} className={quiet} aria-label={`${card.company.name} ${card.posting.title} — 이 공고에 필요한 것 보기`}>
            이 공고에 필요한 것 보기
          </button>
        )}
        <button type="button" disabled={busy} onClick={onDismiss} className={`${quiet} sm:ml-auto`} aria-label={`${card.company.name} 관심 없음`}>
          관심 없음
        </button>
      </div>
    </article>
  )
}

const SWIPE_PX = 50
const shortName = (name: string) => name.replace(/\(주\)|주식회사/g, '').trim() || name
const arrow = 'grid h-9 w-9 place-items-center rounded-full border border-[#d8d8d8] bg-white text-lg text-(--color-text) disabled:text-[#ccc]'

/** 맞는 회사 카드를 한 장씩 옆으로 넘긴다(시안 v8) — 화살표·회사 칩·키보드 ← →·손가락으로 밀기. 카드 띠를 카드 폭만큼 옮긴다(스크롤에 기대지 않는다). */
function FitCarousel({ cards, render }: { cards: FitCard[]; render: (c: FitCard) => ReactNode }) {
  const [want, setWant] = useState(0)
  const i = Math.min(want, cards.length - 1)
  const chipsRef = useRef<HTMLDivElement>(null)
  const start = useRef<{ x: number; y: number } | null>(null)
  const go = (k: number) => {
    const next = Math.max(0, Math.min(cards.length - 1, k))
    setWant(next)
    const strip = chipsRef.current
    const chip = strip?.children[next] as HTMLElement | undefined
    if (strip && chip) strip.scrollLeft = Math.max(0, chip.offsetLeft - strip.offsetLeft - (strip.clientWidth - chip.offsetWidth) / 2)
  }
  return (
    <div>
      <div className="flex items-center gap-2">
        <div ref={chipsRef} role="tablist" aria-label="맞는 회사" className="no-scrollbar flex min-w-0 flex-1 gap-1.5 overflow-x-auto pb-0.5">
          {cards.map((c, k) => (
            <button
              key={c.position}
              type="button"
              role="tab"
              aria-selected={k === i}
              aria-controls={`fit-slide-${c.position}`}
              onClick={() => go(k)}
              className={`flex h-8 flex-none items-center gap-1.5 rounded-2xl border px-3 text-[13px] ${k === i ? 'border-(--color-navy) bg-(--color-navy) text-white' : 'border-[#d8d8d8] bg-white text-(--color-text)'}`}
            >
              <span aria-hidden="true" className={`text-[11px] tracking-[0.05em] ${k === i ? 'text-[#cfcbe8]' : 'text-(--color-navy)'}`}>
                {bandDots(c.band)}
              </span>
              {shortName(c.company.name)}
            </button>
          ))}
        </div>
        <div className="flex flex-none items-center gap-1.5">
          <button type="button" onClick={() => go(i - 1)} disabled={i === 0} className={`${arrow} max-sm:hidden`} aria-label="이전 회사">
            ‹
          </button>
          <span className="min-w-10 text-center text-[13px] text-(--color-muted)" aria-live="polite">
            {i + 1} / {cards.length}
          </span>
          <button type="button" onClick={() => go(i + 1)} disabled={i === cards.length - 1} className={`${arrow} max-sm:hidden`} aria-label="다음 회사">
            ›
          </button>
        </div>
      </div>
      <div
        tabIndex={0}
        aria-roledescription="넘기는 카드"
        aria-label="맞는 회사 카드 — 좌우 화살표로 넘겨요"
        onKeyDown={(e) => {
          if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') {
            e.preventDefault()
            go(i + (e.key === 'ArrowRight' ? 1 : -1))
          }
        }}
        onPointerDown={(e) => {
          if (e.pointerType !== 'mouse') start.current = { x: e.clientX, y: e.clientY }
        }}
        onPointerUp={(e) => {
          const s0 = start.current
          start.current = null
          if (!s0) return
          const dx = e.clientX - s0.x
          if (Math.abs(dx) > SWIPE_PX && Math.abs(dx) > Math.abs(e.clientY - s0.y)) go(i + (dx < 0 ? 1 : -1))
        }}
        className="mt-3 touch-pan-y overflow-hidden rounded-[14px] focus-visible:outline-2 focus-visible:outline-(--color-navy)"
      >
        <div
          className="flex items-start gap-4 transition-transform duration-300 ease-out [--w:calc(100%-28px)] motion-reduce:transition-none sm:[--w:100%]"
          style={{ transform: `translateX(calc(${i} * -1 * (var(--w) + 16px)))` }}
        >
          {cards.map((c, k) => (
            <div key={c.position} id={`fit-slide-${c.position}`} role="tabpanel" inert={k !== i} className="min-w-0 flex-[0_0_var(--w)]">
              {render(c)}
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}

/** 목록 전체(상태별) — 불러오기와 분리해 테스트한다. */
export function FitCardsView({ list, hidden, busy, applied, error, onRetry, onOpen, onApply, onDismiss, onGap, onCompany }: {
  list: FitList | null
  hidden: ReadonlySet<number>
  busy?: number | null
  applied?: ReadonlySet<number>
  error?: string
  onRetry?: () => void
  onOpen?: (c: FitCard) => void
  onApply?: (c: FitCard) => void
  onDismiss?: (c: FitCard) => void
  onGap?: (c: FitCard) => void
  onCompany?: (c: FitCard) => void
}) {
  const cards = list ? visibleCards(list.cards, hidden) : []
  return (
    <section aria-labelledby="fit-title" className="space-y-3 border-t border-(--color-border) pt-6">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <h3 id="fit-title" className="text-base font-bold text-(--color-text)">
          {TITLE}
        </h3>
        {list?.compared && <p className="break-keep text-sm text-(--color-muted)">{list.compared}</p>}
      </div>
      <p role="status" aria-live="polite" className="sr-only">
        {summaryText(list, cards.length)}
      </p>
      {!list && !error && <p className="text-sm text-(--color-muted)">맞는 회사를 찾는 중…</p>}
      {error && (
        <p className="break-keep text-sm text-[#c0392b]">
          {error}{' '}
          {onRetry && (
            <button type="button" onClick={onRetry} className="text-(--color-navy) underline underline-offset-2">
              다시 찾기
            </button>
          )}
        </p>
      )}
      {list?.status === 'cold' && (
        <div className="space-y-1">
          <p className="break-keep text-sm text-(--color-text)">{summaryText(list, 0)}</p>
          <ul className="list-disc pl-5 text-sm text-(--color-text)">
            {coldLines(list.cold).map((t) => (
              <li key={t} className="break-keep">
                {t}
              </li>
            ))}
          </ul>
        </div>
      )}
      {list && (list.status === 'ok' || list.status === 'empty') && (
        <>
          <p className="break-keep text-sm text-(--color-muted)">
            {filtersText(list.filtersOn)}
            {!list.embedded && ' 지금은 글 비교 없이 기술·자격요건 줄로만 골랐어요.'}
          </p>
          {cards.length === 0 ? (
            <p className="break-keep text-sm text-(--color-text)">{EMPTY_TEXT}</p>
          ) : (
            <FitCarousel
              cards={cards}
              render={(c) => (
                <FitCardView
                  card={c}
                  busy={busy === c.position}
                  applied={applied?.has(c.position)}
                  onOpen={() => onOpen?.(c)}
                  onApply={() => onApply?.(c)}
                  onDismiss={() => onDismiss?.(c)}
                  onGap={onGap ? () => onGap(c) : undefined}
                  onCompany={onCompany ? () => onCompany(c) : undefined}
                />
              )}
            />
          )}
        </>
      )}
    </section>
  )
}

/**
 * 이 이력서와 맞는 회사 — 작업 화면이 열릴 때, 그리고 새 버전을 저장해 versionId 가 바뀔 때 저절로 불러온다.
 * 같은 버전이면 서버가 15분 동안 같은 목록을 돌려준다(새 노출 기록 없음). 이 기능이 꺼진 회원(404)에게는 아무것도 그리지 않는다.
 */
export function FitCards({ rid, versionId, onGap, onCompany }: { rid: number; versionId: number | null; onGap?: (postingKey: string) => void; onCompany?: (companyId: number) => void }) {
  const [tick, setTick] = useState(0)
  const key = `${rid}:${versionId}:${tick}`
  // 불러온 결과는 그것을 부른 열쇠(이력서·버전·다시 찾기 횟수)와 같이 둔다 — 열쇠가 바뀌면 저절로 '불러오는 중'이 된다.
  const [res, setRes] = useState<{ key: string; list: FitList | null; error: string; off: boolean } | null>(null)
  const [marks, setMarks] = useState<{ key: string; hidden: Set<number>; applied: Set<number> }>({ key: '', hidden: new Set(), applied: new Set() })
  const [busy, setBusy] = useState<number | null>(null)
  const [actionError, setActionError] = useState('')

  useEffect(() => {
    if (versionId == null) return
    let live = true
    fitApi.companies(rid).then(
      (list) => live && setRes({ key, list, error: '', off: false }),
      (e) => {
        if (!live) return
        const off = e instanceof FitError && (e.status === 404 || e.status === 401 || e.status === 403)
        setRes({ key, list: null, error: off ? '' : '맞는 회사를 불러오지 못했어요.', off })
      },
    )
    return () => {
      live = false
    }
  }, [key, rid, versionId])

  const cur = res && res.key === key ? res : null
  const list = cur?.list ?? null
  const mine = marks.key === key ? marks : { key, hidden: new Set<number>(), applied: new Set<number>() }
  if (cur?.off || versionId == null) return null
  if (list?.status === 'no_version') return null

  const send = async (c: FitCard, action: 'click' | 'dismiss' | 'apply') => {
    if (!list?.listId) return
    if (action === 'click') {
      void fitApi.event(list.listId, c.position, 'click').catch(() => {})
      return
    }
    setBusy(c.position)
    setActionError('')
    try {
      await fitApi.event(list.listId, c.position, action)
      setMarks((m) => {
        const base = m.key === key ? m : { key, hidden: new Set<number>(), applied: new Set<number>() }
        return action === 'dismiss'
          ? { ...base, hidden: new Set(base.hidden).add(c.position) }
          : { ...base, applied: new Set(base.applied).add(c.position) }
      })
    } catch {
      setActionError(action === 'dismiss' ? '관심 없음을 저장하지 못했어요.' : '내 지원에 담지 못했어요.')
    } finally {
      setBusy(null)
    }
  }

  return (
    <FitCardsView
      list={list}
      hidden={mine.hidden}
      busy={busy}
      applied={mine.applied}
      error={cur?.error || actionError}
      onRetry={cur?.error ? () => setTick((t) => t + 1) : undefined}
      onOpen={(c) => void send(c, 'click')}
      onApply={(c) => void send(c, 'apply')}
      onDismiss={(c) => void send(c, 'dismiss')}
      onGap={onGap ? (c) => onGap(c.posting.key) : undefined}
      onCompany={onCompany ? (c) => onCompany(c.company.id) : undefined}
    />
  )
}
