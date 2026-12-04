// 채용 전형의 시험 표시 — 공고 목록·회사 페이지가 같이 쓴다(상세의 '채용 전형' 절은 features/jobs/components/HiringProcess).
//
// 모양은 이 사이트의 다른 정보 줄과 같게 둔다(디자인학습 knowledge 기준): 색 아이콘·이모지·칩 묶음·
// 틴트 박스·점선 없이, 목록의 경력·지역 줄과 같은 14px 라인 아이콘 하나 + 글자. 강조는 단계 안의
// '테스트' 글자에만(굵기 + 포인트 색 한 군데) 둔다.
import type { HiringTest, HiringTestKind } from '../types'
import { HIRING_TESTS, knownKinds, splitTests, testNames } from '../utils/hiringTests'

/** 목록의 경력·지역·출처 아이콘과 같은 규격(14 · stroke 1.3)의 '시험지' 아이콘. */
export function TestIcon({ className = '' }: { className?: string }) {
  return (
    <svg width="14" height="14" viewBox="0 0 14 14" fill="none" stroke="#474747" strokeWidth="1.3" strokeLinecap="round" strokeLinejoin="round" aria-hidden className={'shrink-0 ' + className}>
      <rect x="2.5" y="2" width="9" height="10.5" rx="1.5" />
      <path d="M5 1.5h4M5 7.2l1.4 1.4 2.6-2.8" />
    </svg>
  )
}

/** 목록 한 줄: [아이콘] 코딩테스트 · 과제  (있을 수 있는 것은 뒤에 연하게 "· 사전과제 가능"). */
export function HiringTestLine({ tests, className = '' }: { tests: readonly Pick<HiringTest, 'kind' | 'maybe'>[] | undefined; className?: string }) {
  const { sure, maybe } = splitTests(tests)
  if (!sure.length && !maybe.length) return null
  const tip = [
    sure.length ? `전형에 있음: ${testNames(sure)}` : '',
    maybe.length ? `직무·상황에 따라 있을 수 있음: ${testNames(maybe)}` : '',
  ]
    .filter(Boolean)
    .join('\n')
  return (
    <div className={'flex items-center gap-[7px] min-w-0 text-sm leading-[21px] tracking-[-0.16px] ' + className} title={tip}>
      <TestIcon />
      <span className="truncate">
        {sure.length > 0 && <span className="text-[#474747]">{testNames(sure)}</span>}
        {maybe.length > 0 && (
          <span className="text-[#767676]">
            {sure.length > 0 ? ' · ' : ''}
            {testNames(maybe)} 가능
          </span>
        )}
      </span>
    </div>
  )
}

/** 회사 단위 한 줄: [아이콘] 코딩테스트 12건 · 과제 3건 · 인적성검사 2건 가능 */
export function HiringTestCounts({
  sure,
  maybe,
  className = '',
}: {
  sure?: Partial<Record<HiringTestKind, number>>
  maybe?: Partial<Record<HiringTestKind, number>>
  className?: string
}) {
  const s = knownKinds(Object.keys(sure ?? {}))
  const m = knownKinds(Object.keys(maybe ?? {})).filter((k) => !s.includes(k))
  if (!s.length && !m.length) return null
  return (
    <div className={'flex items-start gap-[7px] text-sm leading-[21px] tracking-[-0.16px] ' + className}>
      <TestIcon className="mt-[3.5px]" />
      <span>
        <span className="text-[#474747]">채용 공고의 전형 테스트 </span>
        <span className="text-[#272727]">{s.map((k) => `${HIRING_TESTS[k].name} ${sure?.[k]}건`).join(' · ')}</span>
        {m.length > 0 && (
          <span className="text-[#767676]">
            {s.length ? ' · ' : ''}
            {m.map((k) => `${HIRING_TESTS[k].name} ${maybe?.[k]}건`).join(' · ')} 가능
          </span>
        )}
      </span>
    </div>
  )
}
