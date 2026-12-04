import { Fragment, useEffect, useState, type ReactNode } from 'react'
import { useRoute, useSetQueries } from '../../../utils/navigation'
import { fetchSector, fetchSectors, type HomeSectorGroup, type HomeSectors, type SectorCompany } from '../api'
import { ChipStrip, type ChipItem } from './ChipStrip'
import { MiniCompanyCard } from './MiniCompanyCard'

// 회사 유형별 — 지금 개발자를 뽑는 회사를 회사 유형 10개(SI·컨설팅·반도체·제조…·IT 스타트업)로 한 번씩만 나눴다
// (backend home/sectors.py, IT_Company _meetings/home-sector-picker 10_plan · CEO 가 고른 시안 B).
// 데스크톱(lg)은 왼쪽 유형 목록 + 오른쪽 3×3 회사 칸, 폰은 한 줄 칩(옆으로 민다) + 2열 칸.
// 하는 일(AI·데이터·핀테크…)은 'IT 스타트업' 을 골랐을 때만 밑줄 탭으로 나온다.
// 고른 유형은 주소에 남는다(?sector= · ?sub=, replace) — 다른 화면에 갔다 뒤로 와도 그대로.
// API 가 없거나(정적 배포) 유형이 하나도 없으면 칸째 숨는다 — 이 칸은 사본을 굽지 않는다.

const FETCH = 9 // 데스크톱 3×3. 폰·태블릿은 앞 8곳(2×4 · 4×2)
const SHOW = 9
const PAGE = 24
const ALL_SUB = 'all'
const PANEL = 'sec-type-panel'

interface More {
  key: string
  items: SectorCompany[]
  total: number
  loading: boolean
}

export function SectorSection({ open, onOpen, unfold }: { open: string | null; onOpen: (slug: string) => void; unfold: () => ReactNode }) {
  const route = useRoute()
  const setQueries = useSetQueries()
  const [d, setD] = useState<HomeSectors | null>(null)
  const [failed, setFailed] = useState(false)
  const [rule, setRule] = useState(false)
  const [more, setMore] = useState<More | null>(null)

  useEffect(() => {
    const ctl = new AbortController()
    fetchSectors(FETCH, { signal: ctl.signal })
      .then(setD)
      .catch((e: Error) => e.name !== 'AbortError' && setFailed(true)) // 정적 배포 — 칸을 숨긴다
    return () => ctl.abort()
  }, [])

  const tops = d ? d.groups.filter((g) => g.parent === null) : []
  const alias = (k: string | null) => (k && d?.aliases?.[k]) || k
  const askedTop = alias(route.query.get('sector'))
  const top = tops.find((g) => g.key === askedTop) ?? tops.find((g) => g.key === d?.default_key) ?? tops[0]
  const subs = d && top ? d.groups.filter((g) => g.parent === top.key) : []
  const askedSub = alias(route.query.get('sub'))
  const sub = subs.find((g) => g.key === askedSub) ?? null
  const g: HomeSectorGroup | undefined = sub ?? top

  // 모르는 key(지운 유형·오타)는 기본 칩으로 바꿔 적는다 — 주소와 화면이 어긋나지 않게
  const badTop = !!d && !!top && route.query.has('sector') && route.query.get('sector') !== top.key
  const badSub = !!d && route.query.has('sub') && route.query.get('sub') !== sub?.key
  useEffect(() => {
    if (badTop || badSub) setQueries({ sector: top?.key ?? null, sub: sub?.key ?? null })
  }, [badTop, badSub, top?.key, sub?.key, setQueries])

  if (failed || (d && tops.length === 0)) return null

  const pick = (sector: string, subKey: string | null) => {
    setMore(null)
    // 유형을 바꾸면 펼쳐 둔 회사는 닫는다
    setQueries({ sector, sub: subKey, company: null, from: null })
  }

  const loadMore = (key: string, offset: number) => {
    setMore((m) => (m && m.key === key ? { ...m, loading: true } : { key, items: [], total: 0, loading: true }))
    fetchSector(key, offset, PAGE)
      .then((p) =>
        setMore((m) => (m && m.key === key ? { key, items: [...m.items.slice(0, offset), ...p.companies], total: p.total, loading: false } : m)),
      )
      .catch(() => setMore((m) => (m && m.key === key ? { ...m, loading: false } : m)))
  }

  const expanded = !!g && more?.key === g.key && more.items.length > 0
  const cards = !g ? [] : expanded ? more!.items : g.companies.slice(0, SHOW)
  const typeItems: ChipItem[] = tops.map((x) => ({ key: x.key, label: x.title, count: x.total.toLocaleString() }))
  const subItems: ChipItem[] = subs.length ? [{ key: ALL_SUB, label: '전체' }, ...subs.map((x) => ({ key: x.key, label: x.title }))] : []

  const pill = (cls: string) =>
    g && g.total > Math.min(SHOW, g.companies.length) ? (
      <button
        type="button"
        onClick={() => (expanded ? setMore(null) : loadMore(g.key, 0))}
        aria-expanded={expanded}
        aria-controls={PANEL}
        className={
          'home-press items-center gap-[7px] h-[26px] pl-[15px] pr-[11px] rounded-[13px] border border-[#d8d8d8] bg-white text-xs font-medium tracking-[-0.3px] text-[#272727] hover:border-[#272727] ' +
          cls
        }
      >
        {expanded ? '접기' : `${g.total.toLocaleString()}곳 모두 보기`}
        <svg width="14" height="14" viewBox="0 0 14 14" aria-hidden>
          <circle cx="7" cy="7" r="7" fill="#272727" />
          <path d="M5.5 4l3 3-3 3" fill="none" stroke="#fff" strokeWidth="1.4" strokeLinecap="round" transform={expanded ? 'rotate(-90 7 7)' : undefined} />
        </svg>
      </button>
    ) : null

  return (
    <section id="sec-sectors" aria-label="회사 유형별" className="scroll-mt-16 mt-[70px]">
      <div className="flex flex-wrap items-end justify-between gap-x-3 gap-y-2 pl-[10px]">
        <div>
          <p className="text-[13px] font-medium leading-[19px] text-(--color-accent)">› 회사 유형별</p>
          <h2 className="mt-[3px] text-[22px] font-bold leading-8 tracking-[-0.22px] text-[#272727]">가고 싶은 회사 유형부터 골라 보세요</h2>
          <p className="mt-0.5 text-base leading-6 tracking-[-0.16px] text-[#666]">
            {d
              ? `지금 개발자를 뽑는 회사 ${d.totals.companies.toLocaleString()}곳${d.totals.scope === 'all' ? '(상시 채용만 하는 회사 포함)' : ''}을 회사 유형으로 나눴어요.`
              : '지금 개발자를 뽑는 회사를 회사 유형으로 나눴어요.'}
          </p>
        </div>
        <button
          type="button"
          onClick={() => setRule((v) => !v)}
          aria-expanded={rule}
          className="shrink-0 text-[13px] text-[#666] underline underline-offset-4 hover:text-[#272727]"
        >
          나눈 기준 {rule ? '접기' : '보기'}
        </button>
      </div>
      {rule && d && (
        <ul className="mt-3 ml-[10px] rounded-xl bg-[#f7f9fa] px-5 py-4 text-[13px] leading-6 text-[#474747]">
          <li>· 회사 하나는 한 유형에만 들어가요. 회사 이름(방산·은행·SI·공기업…)을 먼저 보고, 다음에 공고 제목, 그다음 업종으로 갈랐어요.</li>
          <li>
            · 숫자는 {d.totals.scope === 'all' ? '모집중인 개발 공고를 낸 회사 수예요(상시 채용만 하는 회사 포함).' : '마감일이 있는 개발 공고를 하나 이상 낸 회사 수예요. 상시 채용만 하는 회사는 세지 않았어요.'}
          </li>
          <li>· 'IT 스타트업' 안의 하는 일은 공고 제목과 주요업무에 적힌 낱말로 나눴어요. 어느 하나로 가를 수 없는 곳은 '기타' 예요.</li>
          <li>· 회사가 8곳이 안 되는 유형은 칩으로 세우지 않아요. 외국계는 위 '해외 기업' 순위에, 헤드헌팅·채용대행은 넣지 않았어요.</li>
        </ul>
      )}

      {!d || !top || !g ? (
        <Skeleton />
      ) : (
        <div className="mt-4 lg:flex lg:items-start lg:gap-8">
          <ChipStrip
            variant="list"
            className="hidden lg:block w-[284px] shrink-0"
            label="회사 유형"
            idBase="sec-type-list"
            controls={PANEL}
            items={typeItems}
            value={top.key}
            onChange={(k) => pick(k, null)}
          />
          <ChipStrip
            className="lg:hidden"
            label="회사 유형"
            idBase="sec-type"
            controls={PANEL}
            items={typeItems}
            value={top.key}
            onChange={(k) => pick(k, null)}
          />
          <div className="min-w-0 flex-1">
            {subItems.length > 0 && (
              <div className="mt-3 lg:mt-0 flex items-center gap-4 border-b border-[#eeeeee]">
                <span className="shrink-0 text-[13px] font-bold leading-[28px] text-[#272727]">하는 일</span>
                <ChipStrip
                  variant="text"
                  className="flex-1"
                  label={`${top.title} 하는 일`}
                  idBase="sec-sub"
                  controls={PANEL}
                  items={subItems}
                  value={sub?.key ?? ALL_SUB}
                  onChange={(k) => pick(top.key, k === ALL_SUB ? null : k)}
                />
              </div>
            )}
            <div className={`mt-3 ${subItems.length ? 'lg:mt-2' : 'lg:mt-0'} flex items-center justify-between gap-3`}>
              <p aria-live="polite" className="min-w-0 pl-[10px] lg:pl-0 text-[13px] leading-5 text-[#666]">
                {g.lead} · 회사 {g.total.toLocaleString()}곳 · 모집 {g.jobs.toLocaleString()}건
              </p>
              {pill('hidden lg:inline-flex shrink-0')}
            </div>
            <div
              id={PANEL}
              role="tabpanel"
              aria-label={g.title}
              className="mt-3 lg:mt-2 grid grid-cols-2 md:grid-cols-4 lg:grid-cols-3 grid-flow-dense gap-2"
            >
              {cards.map((c, i) => (
                <Fragment key={c.slug}>
                  <MiniCompanyCard
                    wide
                    name={c.name}
                    logo={c.logo}
                    dday={c.soonest_dday}
                    title={c.title}
                    active={open === c.slug}
                    onOpen={() => onOpen(c.slug)}
                    // 9번째 칸은 데스크톱 3×3 에서만 — 폰 2×4 · 태블릿 4×2 는 8칸
                    className={!expanded && i === SHOW - 1 ? 'max-lg:hidden' : ''}
                  />
                  {open === c.slug && unfold()}
                </Fragment>
              ))}
              {/* 주소(?company=…&from=sectors)로 들어왔는데 그 회사가 지금 칸에 없으면 칸들 아래에 */}
              {open && !cards.some((c, i) => c.slug === open && (expanded || i < SHOW)) && unfold()}
            </div>
            {expanded && more!.items.length < more!.total && (
              <div className="mt-[14px] text-center">
                <button
                  type="button"
                  disabled={more!.loading}
                  onClick={() => loadMore(g.key, more!.items.length)}
                  className="home-press inline-flex items-center h-[26px] px-[15px] rounded-[13px] border border-[#d8d8d8] bg-white text-xs font-medium tracking-[-0.3px] text-[#272727] hover:border-[#272727] disabled:opacity-50"
                >
                  {more!.loading ? '불러오는 중…' : `더 보기 (${more!.items.length.toLocaleString()} / ${more!.total.toLocaleString()}곳)`}
                </button>
              </div>
            )}
            <div className="mt-6 text-center lg:hidden">{pill('inline-flex')}</div>
          </div>
        </div>
      )}
    </section>
  )
}

/** 불러오는 중 — 칩 줄과 칸 두 줄 자리를 먼저 잡는다(다 그린 뒤 아래 구역이 밀려 내려가지 않게) */
function Skeleton() {
  return (
    <div aria-hidden className="mt-4 lg:flex lg:gap-8">
      <div className="hidden lg:block w-[284px] shrink-0">
        {Array.from({ length: 10 }, (_, i) => (
          <div key={i} className="h-[44px] border-b border-[#eeeeee] flex items-center pl-4">
            <span className="h-3 w-24 rounded bg-[#f1f4f6]" />
          </div>
        ))}
      </div>
      <div className="lg:hidden flex gap-2 overflow-hidden">
        {[99, 115, 115, 115].map((w, i) => (
          <span key={i} style={{ width: w }} className="h-[30px] shrink-0 rounded-[15px] bg-[#f1f4f6]" />
        ))}
      </div>
      <div className="min-w-0 flex-1">
        <span className="mt-3 lg:mt-0 block h-5 w-[300px] max-w-full rounded bg-[#f1f4f6]" />
        <div className="mt-3 grid grid-cols-2 md:grid-cols-4 lg:grid-cols-3 gap-2">
          {Array.from({ length: 9 }, (_, i) => (
            <span key={i} className={'h-[130px] rounded-2xl bg-[#f1f4f6] ' + (i === 8 ? 'hidden lg:block' : '')} />
          ))}
        </div>
      </div>
    </div>
  )
}

