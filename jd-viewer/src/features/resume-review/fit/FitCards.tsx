import { useEffect, useState } from 'react'
import { navigate } from '../../../utils/navigation'
import { FitError, fitApi, type FitCard, type FitList } from './api'
import { bandDots, coldLines, deadlineText, EMPTY_TEXT, filtersText, sectionLabel, summaryText, TITLE, visibleCards } from './utils'

const pill = 'inline-flex h-11 shrink-0 items-center justify-center whitespace-nowrap rounded-[22px] px-4 text-sm sm:h-9 sm:rounded-[18px]'
const pillLine = `${pill} border border-[#d8d8d8] bg-white text-(--color-text) hover:border-(--color-hover-line) disabled:text-(--color-muted)`
const quiet = 'inline-flex h-11 items-center text-sm text-(--color-muted) underline underline-offset-2 hover:text-(--color-text) sm:h-9'

type Props = { card: FitCard; busy?: boolean; applied?: boolean; onOpen?: () => void; onApply?: () => void; onDismiss?: () => void; onGap?: () => void; onCompany?: () => void }

/** 카드 한 장 — 회사 · 공고 · 비슷한 정도(세 단계 + 자격요건 줄 개수) · 내 경험에서 맞는 줄 · 맞는 점 · 안 보이는 점 · 권유. */
export function FitCardView({ card, busy, applied, onOpen, onApply, onDismiss, onGap, onCompany }: Props) {
  const id = `fit-card-${card.position}`
  const deadline = deadlineText(card.posting)
  return (
    <article aria-labelledby={`${id}-t`} className="space-y-3 border-t border-(--color-border-soft) pt-4">
      <header className="space-y-1">
        <h4 id={`${id}-t`} className="break-keep text-base font-bold text-(--color-text)">
          {onCompany && card.company.id > 0 ? (
            <button type="button" onClick={onCompany} className="text-left font-bold text-(--color-text) underline decoration-(--color-border) underline-offset-2 hover:text-(--color-navy)" aria-label={`${card.company.name} — 이 회사에서 찾는 것 보기`}>
              {card.company.name}
            </button>
          ) : (
            card.company.name
          )}
          <span className="font-normal text-(--color-muted)"> · </span>
          <a
            href={card.postingPath}
            onClick={(e) => {
              if (e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return
              e.preventDefault()
              onOpen?.()
              navigate(card.postingPath)
            }}
            className="font-medium text-(--color-navy) underline underline-offset-2"
          >
            {card.posting.title}
          </a>
        </h4>
        {deadline && <p className="text-sm text-(--color-muted)">{deadline}</p>}
      </header>

      <p className="break-keep text-sm text-(--color-text)">
        <span aria-hidden="true" className="mr-1.5 tracking-[0.1em] text-(--color-navy)">
          {bandDots(card.band)}
        </span>
        <strong className="font-bold">{card.bandLabel}</strong>
        {card.coverageText && <span className="text-(--color-muted)"> · {card.coverageText}</span>}
      </p>

      {card.resumeLines.length > 0 && (
        <div>
          <p className="text-[13px] font-medium text-[#474747]">내 경험에서 맞는 줄</p>
          <ul className="mt-1 space-y-1">
            {card.resumeLines.map((l, i) => (
              <li key={i} className="break-keep border-l-2 border-(--color-navy) pl-2 text-sm text-(--color-text)">
                {sectionLabel(l.section) && <span className="mr-1 text-(--color-muted)">{sectionLabel(l.section)}</span>}
                {l.text}
              </li>
            ))}
          </ul>
        </div>
      )}

      {(card.matched.length > 0 || card.stacksMet.length > 0) && (
        <div>
          <p className="text-[13px] font-medium text-[#474747]">맞는 점</p>
          <ul className="mt-1 list-disc space-y-0.5 pl-5 text-sm text-(--color-text)">
            {card.matched.map((l, i) => (
              <li key={i} className="break-keep">
                {l.kind === 'preferred' && <span className="text-(--color-muted)">우대 · </span>}
                {l.text}
              </li>
            ))}
            {card.stacksMet.length > 0 && <li className="break-keep">기술 {card.stacksMet.join(', ')}</li>}
          </ul>
        </div>
      )}

      {(card.missing.length > 0 || card.unknown.length > 0 || card.stacksMissing.length > 0) && (
        <div>
          <p className="text-[13px] font-medium text-[#474747]">이력서에 안 보이는 점</p>
          <ul className="mt-1 list-disc space-y-0.5 pl-5 text-sm text-(--color-text)">
            {card.missing.map((l, i) => (
              <li key={`m${i}`} className="break-keep">
                {l.text}
                {l.detail && <span className="text-(--color-muted)"> — {l.detail}</span>}
              </li>
            ))}
            {card.unknown.map((l, i) => (
              <li key={`u${i}`} className="break-keep">
                {l.text}
                <span className="text-(--color-muted)"> — 이력서에서 확인 못함</span>
              </li>
            ))}
            {card.stacksMissing.length > 0 && <li className="break-keep">공고 기술 중 {card.stacksMissing.join(', ')}</li>}
          </ul>
        </div>
      )}

      {card.nudge && card.nudgeText && <p className="break-keep text-sm font-medium text-(--color-text)">{card.nudgeText}</p>}

      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <a
          href={card.postingPath}
          onClick={(e) => {
            if (e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return
            e.preventDefault()
            onOpen?.()
            navigate(card.postingPath)
          }}
          className={pillLine}
          aria-label={`${card.company.name} ${card.posting.title} 공고 보기`}
        >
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
      {card.also && <p className="break-keep text-sm text-(--color-muted)">같은 회사 다른 공고: {card.also.title}</p>}
    </article>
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
            <div className="space-y-5">
              {cards.map((c) => (
                <FitCardView
                  key={c.position}
                  card={c}
                  busy={busy === c.position}
                  applied={applied?.has(c.position)}
                  onOpen={() => onOpen?.(c)}
                  onApply={() => onApply?.(c)}
                  onDismiss={() => onDismiss?.(c)}
                  onGap={onGap ? () => onGap(c) : undefined}
                  onCompany={onCompany ? () => onCompany(c) : undefined}
                />
              ))}
            </div>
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
