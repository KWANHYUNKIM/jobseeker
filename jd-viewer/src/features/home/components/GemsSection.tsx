import { Fragment, useEffect, useState, type ReactNode } from 'react'
import { CompanyMark } from '../../../components/ui'
import { fetchGems, type HomeGems } from '../api'
import { SIZE_SHORT } from '../utils'

// 숨은 알짜 회사 — 이름은 덜 알려졌지만 개발 문화가 분명하고, 요즘 기술을 쓰고, 급여가 같은 규모 평균에 못지않은
// 중소·중견. 판정은 하지 않는다: 회사가 공고에 직접 적은 문구와 공개 통계(국민연금·고용형태별근로실태조사)로 거른다.
// API 가 없으면(정적 배포) 칸째 숨는다 — 이 칸은 사본을 굽지 않는다.

const won = (man: number) => (man >= 10000 ? `${Math.floor(man / 10000)}억 ${(man % 10000).toLocaleString()}만원` : `${man.toLocaleString()}만원`)

function PayLine({ pay }: { pay: HomeGems['companies'][number]['pay'] }) {
  const diff = Math.round((pay.ratio - 1) * 100)
  return (
    <div className="mt-auto pt-4 border-t border-[#eeeeee]">
      <div className="flex items-baseline justify-between gap-2">
        <span className="text-[13px] text-[#666]">평균 연봉</span>
        <span className="text-[17px] font-bold tabular-nums tracking-[-0.3px] text-[#272727]">{won(pay.avg)}</span>
      </div>
      <p className="mt-0.5 text-right text-[13px] leading-5 tabular-nums text-[#666]">
        같은 규모({pay.band}) 평균
        <span className={diff >= 0 ? 'font-medium text-(--color-navy)' : 'text-[#666]'}>
          {diff === 0 ? '과 같음' : diff > 0 ? `보다 +${diff}%` : `보다 ${diff}%`}
        </span>
      </p>
    </div>
  )
}

export function GemsSection({ open, onOpen, unfold }: { open: string | null; onOpen: (slug: string) => void; unfold: (slug: string) => ReactNode }) {
  const [d, setD] = useState<HomeGems | null>(null)
  const [rule, setRule] = useState(false)
  useEffect(() => {
    const ctl = new AbortController()
    fetchGems(8, { signal: ctl.signal })
      .then(setD)
      .catch(() => {}) // 정적 배포 — 칸을 숨긴다
    return () => ctl.abort()
  }, [])
  if (!d || d.companies.length === 0) return null
  return (
    <section id="sec-gems" aria-label="숨은 알짜 회사" className="scroll-mt-16 mt-[70px]">
      <div className="flex flex-wrap items-end justify-between gap-3 pl-[10px]">
        <div>
          <p className="text-[13px] font-medium leading-[19px] text-(--color-accent)">› devgonggo 숨은 알짜</p>
          <h2 className="mt-[3px] text-[22px] font-bold leading-8 tracking-[-0.22px] text-[#272727]">이름보다 문화와 기술로 고른 회사예요</h2>
          <p className="mt-0.5 text-base leading-6 tracking-[-0.16px] text-[#666]">
            많이 알려지진 않았지만, 공고에 개발 문화를 분명히 적고 요즘 기술을 쓰며 급여도 같은 규모 평균에 못지않은 중소·중견이에요.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setRule((v) => !v)}
          aria-expanded={rule}
          className="shrink-0 text-[13px] text-[#666] underline underline-offset-4 hover:text-[#272727]"
        >
          고른 기준 {rule ? '접기' : '보기'}
        </button>
      </div>
      {rule && (
        <ul className="mt-3 ml-[10px] rounded-xl bg-[#f7f9fa] px-5 py-4 text-[13px] leading-6 text-[#474747]">
          <li>· 규모 — 중소·중견기업, 직원 {d.rule.employees}명 이하. 채용대행·해외 기업은 뺐어요.</li>
          <li>· 개발 문화 — 모집중 공고 본문에 코드 리뷰·테스트 코드·CI/CD·사내 스터디·컨퍼런스 지원·도서 지원·기술 공유·오픈소스·페어 프로그래밍·회고 중 {d.rule.culture}가지 이상이 적힌 곳이에요. 칩의 숫자는 그 문구가 적힌 공고 수예요.</li>
          <li>· 기술 — 공고 기술 스택에 요즘 기술(Kotlin·Go·TypeScript·Kubernetes·Kafka·LLM 등)이 {d.rule.trend}개 이상이에요.</li>
          <li>
            · 급여 — 회사 평균 연봉(국민연금 추정, 없으면 원티드 · 전 직원)이 같은 인원 규모 회사 평균(고용형태별근로실태조사 {d.wage_year ?? ''}, 대졸 이상·전 직종)의{' '}
            {Math.round(d.rule.pay_ratio * 100)}% 이상이에요. 급여를 확인할 수 없는 회사는 넣지 않았어요.
          </li>
          <li>· 조건을 모두 갖춘 {d.total}곳 중 문화 신호가 많고 기술이 다양한 순으로 {d.companies.length}곳을 보여 드려요.</li>
        </ul>
      )}
      <div className="mt-5 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 grid-flow-dense gap-2">
        {d.companies.map((c) => (
          <Fragment key={c.slug}>
            <button
              type="button"
              onClick={() => onOpen(c.slug)}
              aria-expanded={open === c.slug}
              className={
                'home-press flex min-h-[318px] flex-col rounded-[18px] border bg-white p-[21px] text-left hover:border-[#272727] focus-visible:outline-2 focus-visible:outline-(--color-accent) ' +
                (open === c.slug ? 'border-(--color-accent)' : 'border-[#d8d8d8]')
              }
            >
              <div className="flex items-center gap-3">
                <CompanyMark name={c.name} logo={c.logo} size={44} />
                <div className="min-w-0">
                  <span className="block truncate text-[18px] font-medium leading-[26px] tracking-[-0.36px] text-[#272727]">{c.name}</span>
                  <span className="block truncate text-[13px] leading-5 text-[#666]">
                    {SIZE_SHORT[c.size] ?? c.size}
                    {c.employees ? ` · 직원 ${c.employees.toLocaleString()}명` : ''} · 모집 {c.active}건
                  </span>
                </div>
              </div>
              <div className="mt-4 flex flex-wrap gap-1">
                {c.culture.slice(0, 5).map((x) => (
                  <span key={x.name} className="rounded bg-[#f4f4f4] px-1.5 text-[13px] leading-[21px] tracking-[-0.13px] text-[#474747]">
                    {x.name}
                  </span>
                ))}
                {c.culture.length > 5 && <span className="px-1 text-[13px] leading-[21px] text-[#666]">+{c.culture.length - 5}</span>}
              </div>
              <p className="mt-3 line-clamp-2 text-[13px] leading-5 text-[#474747]">{c.trend.slice(0, 5).join(' · ')}</p>
              {c.title && <p className="mt-2 line-clamp-2 text-[15px] leading-[22px] tracking-[-0.3px] text-[#272727]">{c.title}</p>}
              <PayLine pay={c.pay} />
            </button>
            {open === c.slug && unfold(c.slug)}
          </Fragment>
        ))}
      </div>
      <p className="mt-3 pl-[10px] text-xs leading-5 text-[#666]">
        평균 연봉은 국민연금 가입 정보 등으로 추정한 전 직원 평균이라 개발자 연봉과 다를 수 있어요. 문화 칩은 회사가 공고에 직접 적은 문구예요.
      </p>
    </section>
  )
}
