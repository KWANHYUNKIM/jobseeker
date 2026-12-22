import { useMemo, useState } from 'react'
import { ApplyButton } from '../../account/components/ApplyButton'
import { rememberLeave } from '../../account/utils/pendingApply'
import { usePaged, PAGE_SIZE_DENSE as PAGE_SIZE } from '../../../hooks/usePaged'
import { EmptyState, ErrorState, Loader } from '../../../components/ui'
import { Pager } from '../../../components/Pager'
import { SiteFooter } from '../../../components/SiteFooter'
import { absUrl, useSeo } from '../../../utils/seo'
import { useRoute, useSetQuery } from '../../../utils/navigation'
import { paths, TAB_SEO } from '../../../utils/urls'
import { useAlba } from '../hooks/useAlba'
import {
  ALL_FILTER,
  CONDITIONS,
  MARKETING,
  categoryTotal,
  countBy,
  dayLabel,
  deadlineLabel,
  filterPosts,
  payLabel,
  SOURCE_ORDER,
  sourceLabel,
  sourceOf,
  type AlbaData,
  type AlbaFilter,
  type AlbaPost,
} from '../utils/alba'

// 컴퓨터 알바 모음 — 당근알바·알바천국·알바몬·사람인·잡코리아의 알바 중 컴퓨터로 하는 일만
// (웹·앱 제작, 개발, 코딩 강사, 디자인·영상 편집, 쇼핑몰 운영, 엑셀·데이터 작업, PC 설치).
//
// 요약과 링크만 싣는다(본문·상호·연락처 없음). 그래서 상세 화면이 없고, 줄마다 '원문에서 보기 ↗' 로
// 그 출처에 나간다. 남의 목록을 다시 보여 주는 화면이라 색인하지 않는다. 같은 공고가 여러 곳에 올라오면
// 둘 다 두고 '같은 공고' 표시만 단다(크롤러의 dup_of).
// 데이터: public/alba.json (catch_capture/crawlers/crawl_alba.py 가 누적한다).

const NOINDEX = 'noindex, follow'

export function AlbaView() {
  const { data, loading, error } = useAlba()
  const route = useRoute()
  const [f, setF] = useState<AlbaFilter>(() => route.query.get('category') === 'marketing'
    ? { ...ALL_FILTER, status: 'open', category: MARKETING }
    : ALL_FILTER)

  useSeo({ title: TAB_SEO.alba.title, description: TAB_SEO.alba.desc, robots: NOINDEX, canonical: absUrl(paths.alba()) })

  const posts = useMemo(() => data?.posts ?? [], [data])
  const shown = useMemo(() => filterPosts(posts, f), [posts, f])
  const catCount = useMemo(() => countBy(posts, 'category', f), [posts, f])
  const taskCount = useMemo(() => countBy(posts, 'task', f), [posts, f])
  const total = useMemo(() => categoryTotal(posts, f), [posts, f])
  const sidoCount = useMemo(() => countBy(posts, 'sido', f), [posts, f])
  const srcCount = useMemo(() => countBy(posts, 'source', f), [posts, f])
  const openN = useMemo(() => posts.filter((p) => p.status === 'open').length, [posts])
  const paged = usePaged(shown, PAGE_SIZE)
  // `/alba?id=<공고 id>` — 그 공고를 맨 위에 고정해 보여 준다(새 알바 알림·메시지함·직접 링크가 쓴다).
  const setQuery = useSetQuery()
  const pinId = route.query.get('id')
  const pinned = useMemo(() => (pinId ? (posts.find((p) => p.id === pinId) ?? null) : null), [posts, pinId])

  if (loading) return <Loader label="컴퓨터 알바 불러오는 중…" />
  if (error)
    return (
      <ErrorState
        title="alba.json 로드 실패"
        detail={error}
        hint={
          <>
            생성: <code className="text-(--color-text)">python -m crawlers.crawl_alba</code>
          </>
        }
      />
    )
  if (!data) return null

  const sidos = [...sidoCount.entries()].sort((a, b) => b[1] - a[1])
  const selected = f.conditions ?? []
  const set = (patch: Partial<AlbaFilter>) => setF((x) => ({
    ...x, ...patch, ...('category' in patch ? { task: null } : {}),
  }))

  return (
    <div data-scroll className="flex-1 min-h-0 overflow-auto bg-white">
      <div className="jd-container pt-[43px] pb-[40px]">
        <h1 className="text-[28px] font-bold leading-10 tracking-[-0.6px] text-[#272727]">컴퓨터 알바 모음</h1>
        <p className="mt-1 text-base leading-6 tracking-[-0.16px] text-[#666]">
          개발, 디자인, 디지털 마케팅, AI 작업 등 현재 모집 중인 컴퓨터 알바{' '}
          <b className="font-bold text-(--color-accent)">{openN.toLocaleString()}건</b>을 모았어요. 자세한 내용과 지원은 원문에서 해요.
        </p>

        <section data-alba-top className="mt-[29px] scroll-mt-4">
          <div className="mb-4 flex flex-wrap items-center gap-3 rounded-xl bg-[#f5f7fa] p-4">
            <input type="search" aria-label="알바 제목 검색" placeholder="공고 제목 검색 (예: 엑셀, 숏폼)"
              value={f.query ?? ''} onChange={e => set({ query: e.target.value })}
              className="min-w-0 w-full sm:w-64 rounded-lg border border-[#d8dce3] bg-white px-3 py-2 text-sm" />
            <div role="group" aria-label="근무 조건" className="flex flex-wrap gap-x-4 gap-y-2">
              {CONDITIONS.map(condition => (
                <label key={condition} className="flex cursor-pointer items-center gap-1.5 py-1 text-sm font-medium">
                  <input type="checkbox" className="size-4 accent-(--color-accent)" checked={selected.includes(condition)}
                    onChange={e => set({ conditions: e.target.checked
                      ? [...selected, condition] : selected.filter(c => c !== condition) })} />
                  {condition}
                </label>
              ))}
            </div>
            <button type="button" onClick={() => setF(ALL_FILTER)} className="ml-auto text-sm text-[#555] underline underline-offset-4">조건 초기화</button>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <div role="group" aria-label="모집 상태" className="inline-flex h-9 rounded-[18px] border border-[#d8d8d8] p-[3px]">
              {(['all', 'open', 'closed'] as const).map((s) => (
                <button
                  key={s}
                  type="button"
                  aria-pressed={f.status === s}
                  onClick={() => set({ status: s })}
                  className={
                    'px-[14px] rounded-[15px] text-sm font-medium tracking-[-0.3px] ' +
                    (f.status === s ? 'bg-[#272727] text-white' : 'text-[#474747] hover:text-text')
                  }
                >
                  {s === 'all' ? '전체' : s === 'open' ? '모집중' : '마감'}
                </button>
              ))}
            </div>
            <label className="ml-auto relative inline-flex items-center h-9 rounded-[18px] border border-(--color-accent) bg-white">
              <select
                aria-label="지역"
                value={f.sido ?? ''}
                onChange={(e) => set({ sido: e.target.value || null })}
                className="appearance-none h-full bg-transparent pl-[17px] pr-[34px] text-sm font-medium tracking-[-0.3px] text-(--color-accent) outline-none cursor-pointer"
              >
                <option value="">전국</option>
                {sidos.map(([k, n]) => (
                  <option key={k} value={k}>
                    {k} ({n})
                  </option>
                ))}
              </select>
              <svg className="pointer-events-none absolute right-[17px]" width="10" height="8" viewBox="0 0 10 8" fill="none" stroke="#f45757" strokeWidth="1.5" strokeLinecap="round" aria-hidden>
                <path d="M1.5 2.5 5 6l3.5-3.5" />
              </svg>
            </label>
          </div>

          <div role="group" aria-label="출처" className="mt-3 flex flex-wrap gap-2">
            <Chip on={!f.source} onClick={() => set({ source: null })} label="모든 출처" n={[...srcCount.values()].reduce((a, b) => a + b, 0)} />
            {SOURCE_ORDER.filter((s) => srcCount.has(s) || f.source === s).map((s) => (
              <Chip key={s} on={f.source === s} onClick={() => set({ source: s })} label={sourceLabel(s, data.source_labels)} n={srcCount.get(s) ?? 0} />
            ))}
          </div>

          <div className="mt-3 flex flex-wrap gap-2">
            <Chip on={!f.category} onClick={() => set({ category: null })} label="전체" n={total} />
            {data.categories.map((c) => (
              <Chip key={c} on={f.category === c} onClick={() => set({ category: c })} label={c} n={catCount.get(c) ?? 0} />
            ))}
          </div>

          {f.category === MARKETING && (
            <div role="group" aria-label="마케팅 세부 업무" className="mt-4 rounded-xl bg-[#f5f7fa] p-4">
              <p className="mb-3 text-sm text-[#474747]">공고 제목에서 확인한 업무예요. 한 공고에 여러 업무가 포함될 수 있어요.</p>
              <div className="flex flex-wrap gap-2">
                <Chip on={!f.task} label="전체 업무" n={catCount.get(MARKETING) ?? 0} onClick={() => set({ task: null })} />
                {[...new Set([...taskCount.keys(), ...(f.task ? [f.task] : [])])].map(task => (
                  <Chip key={task} on={f.task === task} label={task} n={taskCount.get(task) ?? 0} onClick={() => set({ task })} />
                ))}
              </div>
            </div>
          )}

          {pinId && (
            <div className="mt-[23px] rounded-xl border-2 border-(--color-navy) px-3">
              <div className="flex items-center justify-between gap-3 pt-3 text-sm">
                <span className="font-bold text-(--color-navy)">{pinned ? '찾는 공고' : '공고를 찾지 못했어요(내려갔거나 주소가 달라요)'}</span>
                <button type="button" onClick={() => setQuery('id', null)} className="text-[#666] underline underline-offset-2">
                  전체 목록 보기
                </button>
              </div>
              {pinned && (
                <ul>
                  <AlbaRow p={pinned} labels={data.source_labels} />
                </ul>
              )}
            </div>
          )}

          <p className="mt-5 text-sm text-[#555]" aria-live="polite">
            <strong className="text-[#272727]">{shown.length.toLocaleString()}건</strong>
            {selected.length > 0 && ' · 공고 제목과 근무 시간에서 선택한 조건을 모두 확인했어요.'}
            {shown.some(p => p.dup_of) && ' · 중복 표시된 공고 포함'}
          </p>
          {shown.length === 0 ? (
            <EmptyState title="조건에 맞는 공고가 없습니다" hint="다른 분류나 지역을 골라 보세요." />
          ) : (
            <ul className="mt-[23px] border-t border-[#e2e2e2]">
              {paged.slice.map((p) => (
                <AlbaRow key={p.id} p={p} labels={data.source_labels} />
              ))}
            </ul>
          )}
          <Pager page={paged.page} totalPages={paged.totalPages} onChange={paged.setPage} scrollTo="[data-alba-top]" />
        </section>

        <p className="text-xs leading-5 text-[#999]">
          각 사이트의 알바 목록에서 컴퓨터 일로 보이는 것만 골라 제목·급여·지역(시/군/구까지)·근무 시간·마감일과 원문 링크만 옮겼어요. 원본이
          마감하거나 내리면 다음 확인 때 마감으로 옮기고, 마감한 공고도 목록에 남겨 둬요. 같은 공고가 여러 곳에 올라오면 ‘같은 공고’로 표시해요.
          수집 {data.updated_at.slice(0, 16).replace('T', ' ')}
        </p>
      </div>
      <SiteFooter updated={data.updated_at} sources="당근알바·알바천국·알바몬·사람인·잡코리아" />
    </div>
  )
}

function Chip({ on, onClick, label, n }: { on: boolean; onClick: () => void; label: string; n: number }) {
  return (
    <button
      type="button"
      aria-pressed={on}
      onClick={onClick}
      className={
        'h-9 px-[15px] rounded-[18px] border text-sm font-medium tracking-[-0.3px] ' +
        (on ? 'bg-(--color-accent) border-(--color-accent) text-white' : 'bg-white border-[#d8d8d8] text-[#272727] hover:border-hover-line')
      }
    >
      {label} <span className={'tabular-nums ' + (on ? 'text-white/80' : 'text-[#999]')}>{n}</span>
    </button>
  )
}

function AlbaRow({ p, labels }: { p: AlbaPost; labels?: AlbaData['source_labels'] }) {
  const where = [p.sido, p.sigungu].filter(Boolean).join(' ')
  const src = sourceOf(p)
  const due = deadlineLabel(p)
  return (
    <li className="flex flex-col md:flex-row md:items-center gap-2 md:gap-4 border-b border-[#e2e2e2] px-[14px] py-[18px]">
      <div className="flex-1 min-w-0">
        <div className="flex flex-wrap gap-1">
          <span className="rounded border border-[#e2e2e2] px-[6px] text-[12px] leading-[20px] text-[#666]">{sourceLabel(src, labels)}</span>
          <span className="rounded bg-[#f1efff] px-[7px] text-[13px] leading-[22px] text-[#5b4fd6]">{p.category}</span>
          {p.marketing?.map(task => <span key={task} className="rounded bg-[#e9f6f3] px-2 text-[13px] leading-[22px] text-[#106456]">{task}</span>)}
          {p.conditions?.map(condition => <span key={condition} className="rounded bg-[#eef4ff] px-2 text-[13px] leading-[22px] text-[#284c8c]">{condition}</span>)}
          {p.employment && <span className="rounded bg-[#f4f4f4] px-[7px] text-[13px] leading-[22px] text-[#474747]">{p.employment}</span>}
          {p.status === 'closed' && (
            <span className="rounded bg-[#fdecec] px-[7px] text-[13px] font-bold leading-[22px] text-[#b42318]" title={p.closed_reason}>
              마감 {dayLabel(p.closed_at)}
            </span>
          )}
          {p.dup_of && (
            <span className="rounded bg-[#f4f4f4] px-[7px] text-[13px] leading-[22px] text-[#999]" title="제목과 지역이 같은 공고가 다른 곳(또는 같은 곳)에도 올라와 있어요">
              같은 공고
            </span>
          )}
        </div>
        <div className={`mt-2 break-keep [overflow-wrap:anywhere] text-[17px] font-medium leading-[25px] tracking-[-0.16px] ${p.status === 'closed' ? 'text-[#999]' : 'text-[#272727]'}`}>{p.title}</div>
        <div className="mt-1 flex flex-wrap gap-x-[14px] text-[13px] leading-[19px] text-[#666]">
          {where && <span>{where}</span>}
          {p.hours && <span>{p.hours}</span>}
          {due && <span>{due}</span>}
          {p.posted_at ? <span>{dayLabel(p.posted_at)} 등록</span> : <span title="등록일을 못 받아 처음 본 날로 대신했어요">{dayLabel(p.first_seen_at)} 처음 봄</span>}
        </div>
      </div>
      <div className="md:w-[170px] md:shrink-0 md:text-right">
        <div className={'text-base font-bold leading-6 ' + (p.pay?.amount ? 'text-(--color-accent)' : 'text-[#999] font-medium')}>{payLabel(p.pay, src)}</div>
      </div>
      <div className="flex items-center gap-3 md:w-[120px] md:shrink-0 md:flex-col md:items-end md:gap-2">
        <a
          href={p.url}
          target="_blank"
          rel="noopener noreferrer nofollow"
          onClick={() => rememberLeave({ kind: 'alba', refId: p.id, title: p.title, url: p.url })}
          className="text-sm font-medium text-[#272727] underline-offset-2 hover:underline md:text-right"
        >
          원문에서 지원 ↗
        </a>
        {/* 원문에서 지원했다면 내 정보에 담아 단계·이력서를 기록한다. */}
        <ApplyButton kind="alba" refId={p.id} title={p.title} url={p.url} />
      </div>
    </li>
  )
}
