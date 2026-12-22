import { useStars } from '../hooks/useStars'
import { useMemo, useRef, useState } from 'react'
import type { Job } from '../../../types'
import { classifyRoles } from '../../../utils/classify'
import { OVERSEAS, placeOf, UNKNOWN_REGION } from '../utils/region'
import { usePaged, PAGE_SIZE_DENSE as PAGE_SIZE } from '../../../hooks/usePaged'
import { onLinkClick, onRowClick } from '../../../utils/navigation'
import { paths } from '../../../utils/urls'
import { EmptyState } from '../../../components/ui'
import { Pager } from '../../../components/Pager'
import { plainCompany } from '../../../utils/companyName'
import { daysUntil } from '../utils/recruit'
import { HiringTestLine } from '../../../components/HiringTests'
import { estimateWage, man, useWage } from '../utils/wage'
import { RoleMark, RoleMarkSr } from '../../../components/RoleMark'
import { useHasReading } from '../hooks/useRoleReading'

interface Props {
  jobs: Job[]
  /**
   * 서버가 이미 한 쪽으로 잘라 보낸 목록(공고 API)일 때. 있으면 `jobs` 가 곧 지금 쪽이고
   * 전체 건수와 쪽 번호는 여기서 온다. 없으면 예전처럼 `jobs` 전량을 화면에서 자른다.
   */
  server?: { page: number; total: number; onChange: (page: number) => void }
  /** 수집된 공고 자체가 없다(첫 크롤 전). 이때 "필터를 줄이라" 는 엉뚱한 안내다. */
  noData?: boolean
}

/** 마감까지 이만큼 남으면 줄을 붉게 칠하고 '지원 서두르기' 를 단다. */
const HURRY_DAYS = 14

/**
 * 공고 목록(캐치형 잡 리스트) — 한 공고가 한 줄: 회사 | 제목·직군·기술 | 경력·지역·출처 | 마감 | 별.
 * 마감이 2주 안이면 줄 전체를 옅은 분홍으로 칠한다. 공고 제목은 목록 안에서 유일한 '진짜 링크'다 —
 * 줄 전체를 <a> 로 감싸면 안의 별 단추와 겹쳐 잘못된 마크업이 되므로 제목만 링크로 두고
 * 줄 클릭은 그대로 살린다. 크롤러는 이 제목 링크를 따라 공고 상세로 들어온다.
 */
export function JobList({ jobs, server, noData }: Props) {
  const local = usePaged(jobs, PAGE_SIZE)
  const page = server ? server.page : local.page
  const setPage = server ? server.onChange : local.setPage
  const total = server ? server.total : jobs.length
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE))
  const slice = server ? jobs : local.slice
  const stars = useStars()
  const wage = useWage()
  const hasReading = useHasReading()
  // 별을 누른 뒤 화면 읽기 프로그램에 한 줄 알린다(토스트 없음 — 줄을 훑는 눈을 가리지 않게)
  const [said, setSaid] = useState('')

  const rows = useMemo(
    () =>
      slice.map((j) => ({
        job: j,
        // 공고 API 는 직군을 서버에서 계산해 보낸다(목록 응답엔 자격요건 본문이 없다).
        roles: j.roles ?? classifyRoles(j.title, j.tech_stack, j.qualifications || ''),
        place: placeText(j),
        left: j.status === 'closed' ? null : daysUntil(j.deadline_date),
        // 연봉 추정 — 직종(제목) × 이 공고의 경력 구간 전국 시세, 대기업·중견이면 규모 보정(utils/wage.ts)
        pay: wage ? estimateWage(wage, { ...j, overseas: j.overseas || (j.place ?? placeOf(j)).region === OVERSEAS }) : null,
      })),
    [slice, wage],
  )

  if (total === 0 && noData) {
    return <EmptyState title="아직 수집된 공고가 없습니다" hint="크롤링이 돌고 있으면 첫 회차가 끝나는 대로 여기에 공고가 뜹니다." />
  }
  if (total === 0) {
    return <EmptyState title="조건에 맞는 공고가 없습니다" hint="필터를 줄이거나 검색어를 바꿔보세요." />
  }

  return (
    <div className="flex flex-col">
      <ul>
        {rows.map(({ job: j, roles, place, left, pay }) => {
          const to = paths.job(j)
          const hurry = left != null && left >= 0 && left <= HURRY_DAYS
          const key = `${j.site}-${j.pid}`
          const read = hasReading(j)
          return (
            <li
              key={`${key}-${j.idx}`}
              onClick={onRowClick(to)}
              onAuxClick={onRowClick(to)}
              // 가운데 버튼을 누르는 순간 크롬의 자동 스크롤(↕ 표시)이 켜지면 auxclick 이 안 온다 — 줄 위에서만 끈다
              onMouseDown={(e) => e.button === 1 && e.preventDefault()}
              data-hurry={hurry || undefined}
              className={
                'ix-row group cursor-pointer flex flex-col md:flex-row md:items-center gap-2 md:gap-0 border-b px-4 md:px-0 py-4 md:py-0 ' +
                (hurry ? 'border-(--color-accent) md:min-h-[130px]' : 'border-[#e2e2e2] md:min-h-[117px]') +
                (j.status === 'closed' ? ' opacity-60' : '')
              }
            >
              {/* 직무 풀이(형광펜) — 휴대폰은 별 왼쪽, 데스크톱은 제목 줄 오른쪽 끝(아래 제목 칸 안) */}
              {read && (
                <span className="md:hidden absolute right-[52px] top-[20px]">
                  <RoleMark size="mini" />
                </span>
              )}
              <div className={'md:w-[226px] md:shrink-0 md:pl-5 min-w-0 md:pr-0 ' + (read ? 'pr-[88px]' : 'pr-12')}>
                <div className="text-lg leading-[26px] tracking-[-0.16px] text-[#272727] truncate">{plainCompany(j.company)}</div>
                <div className="text-sm leading-[21px] tracking-[-0.16px] text-[#666]">{j.company_size ?? ''}</div>
                {hurry && <div className="mt-[5px] text-[11px] leading-4 text-[#f89a9a]">마감 임박</div>}
              </div>
              <div className={'md:w-[640px] md:shrink-0 md:pl-5 min-w-0 ' + (read ? 'md:pr-[76px]' : 'md:pr-6')}>
                {hurry && (
                  <span className="mb-[6px] inline-block rounded bg-[#f67979] px-[7px] text-[13px] leading-[22px] tracking-[-0.13px] text-white tabular-nums">
                    ⏰ {left === 0 ? '오늘 마감' : `D-${left} 마감`}
                  </span>
                )}
                <div className="relative">
                  <a
                    href={to}
                    onClick={onLinkClick(to)}
                    className="block text-lg font-medium leading-[26px] tracking-[-0.16px] text-[#272727] line-clamp-1"
                  >
                    <span className="ix-link">{j.title}</span>
                    {read && <RoleMarkSr />}
                  </a>
                  {/* 제목 칸 오른쪽 76px 여백(풀이 있는 줄만) 안 — 제목 줄과 높이를 맞춘다 */}
                  {read && (
                    <span className="hidden md:block absolute -right-[60px] -top-px">
                      <RoleMark />
                    </span>
                  )}
                </div>
                <div className="mt-1.5 text-[15px] leading-[21px] tracking-[-0.16px] truncate">
                  <span className="text-[#474747]">{roles.length ? roles.join(' · ') : '기타'}</span>
                  {j.tech_stack?.length > 0 && <span className="text-[#999]"> | {j.tech_stack.slice(0, 5).join(', ')}</span>}
                </div>
                <HiringTestLine tests={j.hiring_tests} className="mt-1.5" />
              </div>
              <ul className="md:w-[200px] md:shrink-0 md:pl-5 flex flex-wrap md:flex-nowrap md:flex-col gap-x-4 gap-y-[3px] text-sm leading-[21px] tracking-[-0.16px] text-[#474747]">
                <Meta icon="career">{j.career || '경력 무관'}</Meta>
                <Meta icon="place">{place || '지역 미표기'}</Meta>
                <Meta icon="site">{sourceText(j)}</Meta>
                {pay && (
                  <Meta
                    icon="won"
                    title={`연봉 추정 — 고용노동부 ${pay.year}년 실태조사의 ${pay.occName} · ${pay.careerLabel} 전국 평균${pay.sizeLabel ? `, ${pay.sizeLabel} 규모 보정` : ''}. 이 회사의 실제 연봉이 아닙니다.`}
                  >
                    <span className="text-[#999]">추정 </span>
                    <span className="tabular-nums text-[#272727]">{man(pay.annual)}</span>
                    <span className="text-[13px] text-[#999]"> · {pay.careerShort}</span>
                  </Meta>
                )}
              </ul>
              <Deadline job={j} left={left} hurry={hurry} />
              {/* 별 — 데스크톱은 맨 오른쪽 칸, 휴대폰은 줄 오른쪽 위(44×44). 회사 줄이 pr-12 로 자리를 비워 둔다 */}
              <div className="absolute right-1 top-2 md:static md:flex md:w-[50px] md:shrink-0 md:items-center">
                <StarButton
                  disabled={stars.busy}
                  on={stars.has(key)}
                  onClick={() => {
                    void stars.toggle(key).then(ok => {
                      if (ok) setSaid(stars.has(key) ? '관심 공고에서 뺐어요' : '관심 공고에 담았어요')
                    })
                  }}
                />
              </div>
              <span aria-hidden className="ix-chev hidden xl:grid left-[1188px]">
                <svg width="8" height="14" viewBox="0 0 8 14" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round">
                  <path d="M1.5 1.5 6.5 7l-5 5.5" />
                </svg>
              </span>
            </li>
          )
        })}
      </ul>
      <div aria-live="polite" className="sr-only">
        {said}
      </div>
      <Pager page={page} totalPages={totalPages} onChange={setPage} scrollTo="[data-jobs-top]" />
    </div>
  )
}

function Meta({ icon, children, title }: { icon: 'career' | 'place' | 'site' | 'won'; children: React.ReactNode; title?: string }) {
  return (
    <li className="flex items-center gap-[7px] min-w-0" title={title}>
      <svg width="14" height="14" viewBox="0 0 14 14" fill="none" stroke="#474747" strokeWidth="1.3" aria-hidden className="shrink-0">
        {icon === 'career' && (
          <>
            <circle cx="7" cy="7" r="5.5" />
            <path d="M7 4v3.2l2 1.2" strokeLinecap="round" />
          </>
        )}
        {icon === 'place' && (
          <>
            <path d="M7 12.5s4-3.6 4-6.6a4 4 0 0 0-8 0c0 3 4 6.6 4 6.6Z" />
            <circle cx="7" cy="5.8" r="1.5" />
          </>
        )}
        {icon === 'won' && (
          <>
            <circle cx="7" cy="7" r="5.5" />
            <path d="M4.3 5.2l1.2 4 1.5-3.4 1.5 3.4 1.2-4M4 7h6" strokeLinecap="round" strokeLinejoin="round" />
          </>
        )}
        {icon === 'site' && (
          <>
            <rect x="1.5" y="4" width="11" height="8" rx="1.5" />
            <path d="M5 4V2.5h4V4" />
          </>
        )}
      </svg>
      <span className="truncate">{children}</span>
    </li>
  )
}

/** 마감 칸 — 2주 안이면 붉은 '지원 서두르기' 알약 + 날짜 + D-day, 아니면 날짜·D-day 또는 상시/채용시. */
function Deadline({ job, left, hurry }: { job: Job; left: number | null; hurry: boolean }) {
  const date = job.deadline_date ? `~${job.deadline_date.slice(5, 7)}/${job.deadline_date.slice(8, 10)}` : null
  return (
    <div className="md:w-[140px] md:shrink-0 flex md:flex-col items-center gap-x-2 gap-y-[2px] text-[13px] leading-[19px] tracking-[-0.16px] text-[#272727] tabular-nums">
      {job.status === 'closed' ? (
        <span className="text-[#999]">마감</span>
      ) : left != null && left >= 0 ? (
        <>
          {hurry && <span className="mb-[4px] h-[25px] px-[10px] rounded-[13px] bg-(--color-accent) text-xs leading-[25px] text-white">지원 서두르기</span>}
          {date && <span>{date}</span>}
          <span className="font-medium text-(--color-accent)">{left === 0 ? '오늘 마감' : `D-${left}`}</span>
        </>
      ) : (
        <span>{job.status_source === 'always_open' ? '상시' : '채용시'}</span>
      )}
    </div>
  )
}

/**
 * 관심 별 — 누름 자리 40×40(휴대폰 44×44), 그림은 24 그대로. 담는 순간(꺼짐→켜짐)에만 한 번 튀어오르고
 * 코랄 점 네 개가 퍼진다(.ix-star.is-just-on). 뺄 때는 조용히. 줄 클릭으로 번지지 않는다.
 */
function StarButton({ on, onClick, disabled }: { on: boolean; onClick: () => void; disabled: boolean }) {
  const ref = useRef<HTMLButtonElement>(null)
  return (
    <button
      ref={ref}
      disabled={disabled}
      type="button"
      aria-label={on ? '관심 공고에서 빼기' : '관심 공고로 담기'}
      aria-pressed={on}
      data-ix-nested=""
      onClick={(e) => {
        e.stopPropagation()
        e.preventDefault()
        const b = ref.current
        if (b && !on) {
          b.classList.remove('is-just-on')
          void b.offsetWidth // 다시 담으면 애니메이션을 처음부터
          b.classList.add('is-just-on')
        }
        onClick()
      }}
      onAuxClick={(e) => e.stopPropagation()}
      onAnimationEnd={(e) => {
        if (e.animationName === 'ix-burst') ref.current?.classList.remove('is-just-on')
      }}
      className="ix-star w-11 h-11 p-1.5 md:w-10 md:h-10 md:p-1 grid place-items-center"
    >
      <svg width="24" height="24" viewBox="0 0 24 24" fill={on ? '#f45757' : 'none'} stroke={on ? '#f45757' : '#767676'} strokeWidth="1.5" strokeLinejoin="round" aria-hidden>
        <path d="M12 3.5l2.6 5.3 5.8.8-4.2 4.1 1 5.8-5.2-2.7-5.2 2.7 1-5.8-4.2-4.1 5.8-.8Z" />
      </svg>
    </button>
  )
}

// 출처 — 보드 이름만('gamejob:dev' → 'gamejob'), 보드가 없으면 사이트 이름.
function sourceText(j: Job): string {
  return j.source_board ? j.source_board.split(/[.:]/)[0] : j.site
}

// 목록에 보일 근무지 — 시도만('서울'). 시군구까지 적으면 메타 칸이 넘친다.
function placeText(job: Job): string {
  const p = job.place ?? placeOf(job)
  return p.region === UNKNOWN_REGION ? '' : p.region
}
