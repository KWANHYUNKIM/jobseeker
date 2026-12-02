import { Fragment, useEffect, useState, type ReactNode } from 'react'
import { fetchSectors, type HomeSectors } from '../api'
import { SIZE_SHORT } from '../utils'
import { PickCard } from './CompanyCard'

// 회사 유형별 — 윗줄은 방산·회계법인·은행·증권보험·SI·SM·공기업·외국계, 아랫줄은 그 밖의 회사를 업종으로.
// 헤드헌팅을 뺀 모든 회사가 한 칸에 들어간다. 취업 준비생이 '어디 갈래' 를 말할 때 쓰는 갈래로
// 묶었다(업종 칩과 겹쳐도 된다). 회사 이름과 공고 제목으로 가른다(backend home/sectors.py).
// API 가 없으면(정적 배포) 칸째 숨는다 — 이 칸은 사본을 굽지 않는다.

const FETCH = 24
const SHOW = 8
const BANDS = [
  ['kind', '갈래'],
  ['industry', '업종'],
  ['domain', '하는 일'],
] as const

export function SectorSection({ open, onOpen, unfold }: { open: string | null; onOpen: (slug: string) => void; unfold: () => ReactNode }) {
  const [d, setD] = useState<HomeSectors | null>(null)
  const [tab, setTab] = useState<string | null>(null)
  const [more, setMore] = useState(false)
  useEffect(() => {
    const ctl = new AbortController()
    fetchSectors(FETCH, { signal: ctl.signal })
      .then(setD)
      .catch(() => {}) // 정적 배포 — 칸을 숨긴다
    return () => ctl.abort()
  }, [])
  if (!d || d.groups.length === 0) return null
  const g = d.groups.find((x) => x.key === tab) ?? d.groups[0]
  const shown = more ? g.companies : g.companies.slice(0, SHOW)
  return (
    <section id="sec-sectors" aria-label="회사 유형별" className="scroll-mt-16 mt-[70px]">
      <div className="pl-[10px]">
        <p className="text-[13px] font-medium leading-[19px] text-(--color-accent)">› 회사 유형별</p>
        <h2 className="mt-[3px] text-[22px] font-bold leading-8 tracking-[-0.22px] text-[#272727]">가고 싶은 회사 유형부터 골라 보세요</h2>
        <p className="mt-0.5 text-base leading-6 tracking-[-0.16px] text-[#666]">
          지금 개발자를 뽑는 회사 {d.totals.companies.toLocaleString()}곳·공고 {d.totals.jobs.toLocaleString()}건(상시 채용 포함)을 방산·회계법인·은행·SI 같은 갈래, 업종, 공고의 하는 일로 나눴어요.
        </p>
      </div>
      <div role="tablist" aria-label="회사 유형" className="mt-5 space-y-2 pl-[10px]">
        {BANDS.map(([band, label]) => (
          <div key={band} className="flex flex-wrap items-center gap-2">
            <span className="w-[52px] shrink-0 text-[13px] font-medium text-[#999]">{label}</span>
            {d.groups
              .filter((x) => x.band === band)
              .map((x) => {
                const on = x.key === g.key
                return (
                  <button
                    key={x.key}
                    type="button"
                    role="tab"
                    aria-selected={on}
                    onClick={() => {
                      setTab(x.key)
                      setMore(false)
                    }}
                    className={
                      'home-press inline-flex items-center gap-1.5 h-9 px-4 rounded-full border text-sm font-medium tracking-[-0.28px] ' +
                      (on ? 'border-[#272727] bg-[#272727] text-white' : 'border-[#d8d8d8] bg-white text-[#474747] hover:border-[#272727]')
                    }
                  >
                    {x.title}
                    <span className={'tabular-nums text-[13px] ' + (on ? 'text-white/70' : 'text-[#999]')}>{x.total.toLocaleString()}</span>
                  </button>
                )
              })}
          </div>
        ))}
      </div>
      <p className="mt-3 pl-[10px] text-[13px] leading-5 text-[#666]">
        {g.lead} · 회사 {g.total.toLocaleString()}곳 · 모집 {g.jobs.toLocaleString()}건
      </p>
      <div role="tabpanel" className="mt-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 grid-flow-dense gap-2">
        {shown.map((c) => (
          <Fragment key={c.slug}>
            <PickCard
              name={c.name}
              logo={c.logo}
              dday={c.soonest_dday}
              chip={`${SIZE_SHORT[c.size] ?? c.size} · 모집 ${c.active}건${c.new_7d ? ` · 이번 주 +${c.new_7d}` : ''}`}
              title={c.titles[0]?.title ?? ''}
              active={open === c.slug}
              onOpen={() => onOpen(c.slug)}
            />
            {open === c.slug && unfold()}
          </Fragment>
        ))}
      </div>
      {g.companies.length > SHOW && (
        <div className="mt-[14px] text-center">
          <button
            type="button"
            onClick={() => setMore((v) => !v)}
            aria-expanded={more}
            className="home-press inline-flex items-center h-[26px] px-[15px] rounded-[13px] border border-[#d8d8d8] bg-white text-xs font-medium tracking-[-0.3px] text-[#272727] hover:border-[#272727]"
          >
            {more ? '접기' : `${g.title} ${g.companies.length}곳까지 보기`}
          </button>
        </div>
      )}
    </section>
  )
}
