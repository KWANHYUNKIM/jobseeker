import { useMemo, useState } from 'react'
import type { AlbaPost } from '../../alba/utils/alba'
import { KIND_LABEL, type Kind, type MyPage } from '../api'
import { isDone } from '../utils/my'
import { applyFilter, isFiltered, NO_FILTER, sortApps, type ListFilter } from '../utils/myFormat'
import { AddApplicationForm } from './MyForms'
import { MyAppRow } from './MyAppRow'

/** 지원 목록(주인공) — 상태 탭 · 필터(종류·이력서) · `+ 지원 추가` · 빈 상태. 기본 정렬 최신 지원순. */
export function MyAppList({
  data,
  filter,
  setFilter,
  reload,
  albaPosts,
  userName,
}: {
  data: MyPage
  filter: ListFilter
  setFilter: (f: ListFilter) => void
  reload: () => Promise<void>
  albaPosts: AlbaPost[] | null
  userName: string
}) {
  const [editing, setEditing] = useState<number | null>(null)
  const [adding, setAdding] = useState(false)
  const all = data.applications
  const apps = useMemo(() => sortApps(applyFilter(all, filter)), [all, filter])
  const kinds = useMemo(() => [...new Set(all.map((a) => a.ref_kind))], [all])
  const active = all.filter((a) => !isDone(a)).length
  const tabs: [ListFilter['status'], string][] = [
    ['all', `전체 ${all.length}`],
    ['active', `진행 중 ${active}`],
    ['done', `종료 ${all.length - active}`],
  ]
  if (filter.status === 'quiet') tabs.push(['quiet', '2주 넘게 변화 없음'])
  const extra = filter.kind !== 'all' || filter.resume !== 'all'
  const sel = 'mt-1 h-9 w-full rounded-lg border border-[#d8d8d8] bg-white px-2 text-sm text-[#272727]'

  return (
    <section id="my-apps" className="scroll-mt-4">
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
        <h2 className="text-base font-bold text-[#272727]">지원 목록</h2>
        <button
          type="button"
          aria-expanded={adding}
          onClick={() => setAdding((v) => !v)}
          className="h-9 rounded-[18px] bg-(--color-navy) px-4 text-sm font-medium text-white"
        >
          + 지원 추가
        </button>
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-x-1 gap-y-2 border-b border-[#eee]">
        <div role="tablist" aria-label="상태" className="flex min-w-0 flex-wrap gap-x-1">
          {tabs.map(([k, label]) => (
            <button
              key={k}
              role="tab"
              type="button"
              aria-selected={filter.status === k}
              onClick={() => setFilter({ ...filter, status: k })}
              className={`-mb-px border-b-2 px-2 py-2 text-sm ${filter.status === k ? 'border-(--color-navy) font-bold text-[#272727]' : 'border-transparent text-[#666]'}`}
            >
              {label}
            </button>
          ))}
        </div>
        <details className="relative ml-auto">
          <summary className={`cursor-pointer list-none rounded-[18px] px-3 py-1.5 text-sm ${extra ? 'font-bold text-(--color-navy)' : 'text-[#666]'}`}>
            필터{extra ? ' 적용' : ''} ▾
          </summary>
          <div className="absolute right-0 z-20 mt-1 w-[240px] space-y-3 rounded-lg border border-[#d8d8d8] bg-white p-3 shadow-lg">
            <label className="block text-sm text-[#272727]">
              종류
              <select className={sel} value={filter.kind} onChange={(e) => setFilter({ ...filter, kind: e.target.value as Kind | 'all' })}>
                <option value="all">전체</option>
                {kinds.map((k) => (
                  <option key={k} value={k}>
                    {KIND_LABEL[k]} {all.filter((a) => a.ref_kind === k).length}
                  </option>
                ))}
              </select>
            </label>
            <label className="block text-sm text-[#272727]">
              이력서
              <select
                className={sel}
                value={String(filter.resume)}
                onChange={(e) => {
                  const v = e.target.value
                  setFilter({ ...filter, resume: v === 'all' || v === 'none' ? v : Number(v) })
                }}
              >
                <option value="all">전체</option>
                <option value="none">이력서 미지정</option>
                {data.resumes.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.title}
                  </option>
                ))}
              </select>
            </label>
          </div>
        </details>
      </div>

      <AddApplicationForm open={adding} resumes={data.resumes} onClose={() => setAdding(false)} reload={reload} />

      {!all.length ? (
        <p className="py-10 text-center text-sm text-[#666] break-keep">아직 지원이 없어요. 공고 화면의 '내 지원에 담기'나 '지원 추가'로 시작하세요.</p>
      ) : !apps.length ? (
        <p className="py-10 text-center text-sm text-[#666]">
          조건에 맞는 지원이 없어요.{' '}
          {isFiltered(filter) && (
            <button type="button" onClick={() => setFilter(NO_FILTER)} className="text-(--color-navy) underline underline-offset-2">
              필터 초기화
            </button>
          )}
        </p>
      ) : (
        <ul className="divide-y divide-[#eee]">
          {apps.map((a) => (
            <MyAppRow
              key={a.id}
              a={a}
              resumes={data.resumes}
              open={editing === a.id}
              onToggle={() => setEditing((v) => (v === a.id ? null : a.id))}
              reload={reload}
              data={data}
              albaPosts={albaPosts}
              userName={userName}
            />
          ))}
        </ul>
      )}
    </section>
  )
}
