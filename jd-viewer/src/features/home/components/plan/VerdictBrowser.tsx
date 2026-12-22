import { useEffect, useState } from 'react'
import { accountApi, type Band, type GoalSize, type PlanJob, type VerdictGroup, type VerdictPage, type VerdictSort } from '../../../account/api'
import { ago, BAND } from './band'
import { QueueRow } from './PlanQueue'

const VIEW_KEY = 'jd.plan.view.v1'
const MORE = 20
const BANDS: Band[] = ['high', 'mid', 'low', 'none']
const SORTS: [VerdictSort, string][] = [['band', '판정순'], ['score', '점수순'], ['deadline', '마감 가까운 순'], ['new', '새 공고순'], ['fit', '맞춤순']]
const GROUPS: [VerdictGroup, string][] = [['band', '판정별'], ['company', '회사별'], ['adapter', '지원 방식별'], ['role', '직군별'], ['none', '안 묶음']]
const CHIP: Record<Band, string> = {
  high: 'border-[#0f7b4a] text-[#0f7b4a]',
  mid: 'border-[#9a3a06] text-[#9a3a06]',
  low: 'border-[#c0392b] text-[#c0392b]',
  none: 'border-[#888] text-[#666]',
}
type View = { bands: Band[]; sort: VerdictSort; group: VerdictGroup; goalOnly: boolean }
const DEFAULT: View = { bands: ['high', 'mid'], sort: 'band', group: 'band', goalOnly: true }

function readView(): View {
  try {
    const v = JSON.parse(localStorage.getItem(VIEW_KEY) ?? 'null') as Partial<View> | null
    return { ...DEFAULT, ...(v ?? {}), bands: v?.bands?.length ? v.bands.filter((b) => BANDS.includes(b)) : DEFAULT.bands }
  } catch {
    return DEFAULT
  }
}

/** ③ 지원할 곳 › 전체 판정·찜 — 모든 공고 판정을 거르고(판정 칩·목표 규모) 줄 세우고 묶어서 본다(시안 v5).
 *  설정은 이 브라우저에 기억한다. 묶음마다 5곳만 그리고 '펼치기'로 20곳씩 더 받는다 — 16,370곳을 한 번에 그리지 않는다. */
export function VerdictBrowser({ scope, goalSize }: { scope: 'all' | 'star'; goalSize: GoalSize | null }) {
  const [view, setView] = useState<View>(readView)
  const [page, setPage] = useState<VerdictPage | null>(null)
  const [error, setError] = useState('')
  const [more, setMore] = useState<Record<string, PlanJob[]>>({})
  const [open, setOpen] = useState<string | null>(null)
  const [sheet, setSheet] = useState(false)
  const [loadedFor, setLoadedFor] = useState('')
  const size = view.goalOnly ? goalSize : null
  const want = JSON.stringify([scope, view.bands, view.sort, view.group, size])
  const pending = loadedFor !== want

  useEffect(() => {
    localStorage.setItem(VIEW_KEY, JSON.stringify(view))
  }, [view])

  useEffect(() => {
    let live = true
    accountApi.verdicts({ scope, bands: view.bands, sort: view.sort, group: view.group, size }).then(
      (p) => {
        if (!live) return
        setPage(p)
        setMore({})
        setError('')
        setLoadedFor(want)
      },
      (e: Error) => {
        if (!live) return
        setError(e.message)
        setLoadedFor(want)
      },
    )
    return () => {
      live = false
    }
  }, [scope, view.bands, view.sort, view.group, size, want])

  const change = (next: Partial<View>) => setView((v) => ({ ...v, ...next }))
  const toggleBand = (b: Band) => {
    const has = view.bands.includes(b)
    if (has && view.bands.length === 1) return
    change({ bands: has ? view.bands.filter((x) => x !== b) : BANDS.filter((x) => x === b || view.bands.includes(x)) })
  }
  const loadMore = async (key: string, have: number) => {
    try {
      const p = await accountApi.verdicts({ scope, bands: view.bands, sort: view.sort, group: view.group, size, only: key, offset: have, limit: MORE })
      setMore((m) => ({ ...m, [key]: [...(m[key] ?? []), ...(p.groups[0]?.items ?? [])] }))
    } catch (e) {
      setError(e instanceof Error ? e.message : '더 받지 못했어요')
    }
  }

  if (!page) return <p className="mt-4 px-1 text-sm text-[#666]" role="status">{error ? `판정 결과를 불러오지 못했어요 — ${error}` : '판정 결과를 불러오는 중…'}</p>
  if (page.total === 0 && page.version_seq == null) {
    return <p className="mt-4 rounded-xl border border-(--color-border) px-5 py-8 text-center text-sm text-[#666]">이력서를 저장하면 모집 중인 공고를 모두 판정해 여기에 보여 드려요(1~2분).</p>
  }

  const bar = (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-2.5">
      <span className="flex flex-wrap items-center gap-1.5">
        <b className="mr-0.5 text-[12.5px] text-[#666]">판정</b>
        {BANDS.map((b) => (
          <button
            key={b}
            type="button"
            aria-pressed={view.bands.includes(b)}
            onClick={() => toggleBand(b)}
            className={`h-7 rounded-[14px] border bg-white px-2.5 text-[12.5px] ${view.bands.includes(b) ? CHIP[b] : 'border-(--color-border) text-[#999]'}`}
          >
            {BAND[b].text} <b className="tabular-nums">{page.counts[b].toLocaleString()}</b>
          </button>
        ))}
      </span>
      <Seg label="정렬" items={SORTS} value={view.sort} onPick={(sort) => change({ sort })} />
      <Seg label="묶기" items={GROUPS} value={view.group} onPick={(group) => change({ group })} />
      {goalSize && (
        <label className="flex items-center gap-1.5 text-[12.5px] text-[#444]">
          <input type="checkbox" checked={view.goalOnly} onChange={(e) => change({ goalOnly: e.target.checked })} />
          목표({goalSize})만
        </label>
      )}
      <span className="text-[12px] text-[#999] sm:ml-auto">
        설정 기억함 ·{' '}
        <button type="button" onClick={() => setView(DEFAULT)} className="underline underline-offset-2">
          처음대로
        </button>
      </span>
    </div>
  )

  return (
    <div className="mt-3">
      <p className="px-1 text-[13px] text-[#666]">
        {page.version_seq != null
          ? `내 이력서(${page.version_seq}번째 판)로 모집 중 ${size ? `${size} ` : ''}${scope === 'star' ? '찜한 ' : ''}공고 ${page.total.toLocaleString()}곳을 판정했어요`
          : ''}
        {page.judged_s != null ? ` · ${ago(page.judged_s)}` : ''}
      </p>
      <div className="mt-2 hidden rounded-xl border border-(--color-border) bg-(--color-band) px-3.5 py-3 sm:block">{bar}</div>
      <div className="mt-2 sm:hidden">
        <button type="button" aria-expanded={sheet} onClick={() => setSheet((v) => !v)} className="h-9 w-full rounded-[18px] border border-(--color-navy) text-[13px] font-medium text-(--color-navy)">
          보기 설정 · {view.bands.map((b) => BAND[b].text).join('·')} / {SORTS.find(([k]) => k === view.sort)?.[1]} {sheet ? '▴' : '▾'}
        </button>
        {sheet && <div className="mt-2 rounded-xl border border-(--color-border) bg-(--color-band) px-3.5 py-3">{bar}</div>}
      </div>
      {error && <p className="mt-2 text-xs text-[#c0392b]" role="status">{error}</p>}
      <div aria-busy={pending} className={`transition-opacity ${pending ? 'opacity-50' : ''}`}>
      {page.groups.length === 0 && <p className="mt-4 rounded-xl border border-(--color-border) px-5 py-8 text-center text-sm text-[#666]">고른 판정에 맞는 공고가 없어요.</p>}
      {page.groups.map((g) => {
        const rows = [...g.items, ...(more[g.key] ?? [])]
        const left = g.n - rows.length
        return (
          <div key={g.key} className="mt-5">
            <div className="flex flex-wrap items-center gap-2 border-b-2 border-[#272727] px-1 pb-1.5">
              {page.group === 'band' ? (
                <b className={`rounded-[11px] px-2 text-xs leading-[22px] ${BAND[g.key as Band].cls}`}>{g.label}</b>
              ) : (
                <b className="text-[15px] text-[#272727]">{g.label}</b>
              )}
              <b className="text-[15px] tabular-nums">{g.n.toLocaleString()}곳</b>
              {g.hint && <span className="text-[12.5px] text-[#666]">{g.hint}</span>}
              {page.group !== 'band' && (
                <span className="flex gap-1">
                  {BANDS.filter((b) => g.bands[b] > 0).map((b) => (
                    <span key={b} className={`rounded-[10px] px-1.5 text-[11.5px] font-bold leading-[20px] ${BAND[b].cls}`}>
                      {BAND[b].text} {g.bands[b]}
                    </span>
                  ))}
                </span>
              )}
            </div>
            <div className="overflow-hidden rounded-b-xl border border-t-0 border-(--color-border)">
              {rows.map((j) => (
                <QueueRow key={j.key} j={j} open={open === j.key} onToggle={() => setOpen(open === j.key ? null : j.key)} />
              ))}
              {left > 0 && (
                <button type="button" onClick={() => void loadMore(g.key, rows.length)} className="block w-full border-t border-(--color-border-soft) bg-white p-2.5 text-center text-[13px] font-bold text-(--color-navy) hover:bg-hover-bg">
                  {Math.min(left, MORE)}곳 더 보기 ▾ <span className="font-normal text-[#999]">(남은 {left.toLocaleString()}곳)</span>
                </button>
              )}
            </div>
          </div>
        )
      })}
      {page.n_groups > page.groups.length && (
        <p className="mt-3 px-1 text-[12.5px] text-[#999]">묶음 {page.n_groups.toLocaleString()}개 중 앞쪽 {page.groups.length}개만 보여요 — 판정 칩을 줄이거나 '판정별'로 묶어 보세요.</p>
      )}
      </div>
    </div>
  )
}

function Seg<T extends string>({ label, items, value, onPick }: { label: string; items: [T, string][]; value: T; onPick: (v: T) => void }) {
  return (
    <span className="flex flex-wrap items-center gap-1.5">
      <b className="text-[12.5px] text-[#666]">{label}</b>
      <span role="radiogroup" aria-label={label} className="inline-flex flex-wrap overflow-hidden rounded-lg border border-(--color-border) bg-white">
        {items.map(([k, text]) => (
          <button
            key={k}
            type="button"
            role="radio"
            aria-checked={value === k}
            onClick={() => onPick(k)}
            className={`h-7 border-l border-(--color-border) px-2.5 text-[12.5px] first:border-l-0 ${value === k ? 'bg-[#f1f0f8] font-bold text-(--color-navy)' : 'text-[#444]'}`}
          >
            {text}
          </button>
        ))}
      </span>
    </span>
  )
}

