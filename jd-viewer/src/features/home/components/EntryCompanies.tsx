import { useEffect, useState } from 'react'
import { getJson } from '../../../api/client'
import { CompanyMark } from '../../../components/ui'
import type { HomeJob } from '../api'
import { ddayLabel, ddayUrgent } from '../utils'
import { onLinkClick } from '../../../utils/navigation'
import { paths } from '../../../utils/urls'

type EntryData = { date: string; groups: { name: string; total: number; jobs: HomeJob[] }[] }

export function EntryCompanies() {
  const [data, setData] = useState<EntryData>()
  const [page, setPage] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    getJson<EntryData>('/home_entry.json', { signal: controller.signal })
      .then(setData).catch(() => undefined)
    return () => controller.abort()
  }, [])
  const [today] = useState(() => new Date(Date.now() + 9 * 3600000).toISOString().slice(0, 10))
  if (!data?.groups?.length) return null
  const groups = data.groups.map(group => ({
    ...group,
    jobs: group.jobs.filter(j => !j.deadline || j.deadline >= today).map(j => ({
      ...j, dday: j.deadline ? (Date.parse(j.deadline) - Date.parse(today)) / 86400000 : null,
    })),
  })).filter(g => g.jobs.length && g.jobs.length * 2 >= g.total)
  if (!groups.length) return null
  const pages = Math.ceil(groups.length / 3)
  const current = Math.min(page, pages - 1)
  return (
    <section aria-label="신입 개발자 채용" className="mt-7 lg:mt-10">
      <div className="flex items-center justify-between gap-2 sm:px-2">
        <h2 className="text-lg sm:text-[22px] font-bold tracking-tight">
          신입 개발자 채용 <span className="text-(--color-accent)">{groups.length}곳</span>
        </h2>
        {pages > 1 && <div className="flex items-center gap-1 text-sm">
          <span aria-live="polite" className="mr-1 tabular-nums text-[#565c68]">{current + 1} / {pages}</span>
          {[-1, 1].map(step => (
            <button key={step} type="button" aria-label={step < 0 ? '이전 회사 목록' : '다음 회사 목록'}
              onClick={() => setPage((current + step + pages) % pages)}
              className="grid size-10 place-items-center rounded-full border border-[#dde1e6] hover:bg-[#f3f6f8]">
              <svg width="16" height="16" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                <path d={step < 0 ? 'M10 3L5 8l5 5' : 'M6 3l5 5-5 5'} stroke="currentColor" strokeWidth="1.6" />
              </svg>
            </button>
          ))}
        </div>}
      </div>
      <p className="mt-1 mb-4 text-sm text-[#555] break-keep sm:px-2">IT 공고의 절반 이상이 신입 개발자 채용인 회사예요.</p>
      <div className="border-y border-[#dce1e7] divide-y divide-[#e6e9ee]">
        {groups.slice(current * 3, current * 3 + 3).map(({ name, jobs, total }) => (
          <article key={jobs[0].company_slug} className="grid items-center md:grid-cols-[30%_1fr] py-3 md:py-1">
            <div className="flex items-center gap-2 md:px-3 md:py-3">
              <CompanyMark name={name} logo={jobs[0].logo} size={32} />
              <div className="flex flex-1 flex-wrap items-center justify-between gap-x-2 md:block">
                <h3 className="font-bold break-keep">{name}</h3>
                <span className="text-[13px] text-[#586071]">IT {total}건 중 신입 개발 {jobs.length}건</span>
              </div>
            </div>
            <div className="min-w-0 divide-y divide-[#edf0f4]">
              {jobs.map(j => {
                const to = paths.job(j)
                return (
                  <a key={to} href={to} onClick={onLinkClick(to)}
                    className="grid grid-cols-[1fr_auto] items-center gap-x-3 gap-y-1 py-2 md:grid-cols-[1fr_120px_72px] md:p-3 hover:bg-[#f6f8fb] group">
                    <span className="col-span-2 md:col-span-1 text-[15px] font-medium break-keep [overflow-wrap:anywhere] group-hover:underline">{j.title}</span>
                    <span className="text-[13px] text-[#586071]">{[j.region, j.district].filter(Boolean).join(' ')}</span>
                    <span className={`text-right text-[13px] font-semibold ${ddayUrgent(j.dday) ? 'text-[#cf302c]' : 'text-[#465067]'}`}>{ddayLabel(j.dday)}</span>
                  </a>
                )
              })}
            </div>
          </article>
        ))}
      </div>
      <p className="mt-3 text-xs leading-5 text-[#606873] break-keep sm:px-2">{data.date} 기준 · 제목과 경력란 모두 신입 명시 · 경력 병행, 경력 무관, 인턴 제외</p>
    </section>
  )
}
