import { useCallback, useEffect, useLayoutEffect, useRef, useState, type FormEvent, type ReactNode } from 'react'
import { useJobBoardContext } from '../features/jobs/hooks/useJobBoard'
import { navigate, onLinkClick, useRoute } from '../utils/navigation'
import { paths } from '../utils/urls'
import { Providers } from './providers'
import { RouteView, tabOf, type Tab } from './router'
import { BrandLogo } from '../components/BrandLogo'
import { useAccount } from '../features/account/hooks/useAccount'
import { usePlan } from '../features/account/hooks/usePlan'
import { MessageToaster } from '../features/account/components/MessageToaster'
import { ReturnPrompt } from '../features/account/components/ApplyConfirm'

/** 앱 껍데기 — 위쪽 메뉴(두 단)와, 주소에 맞는 페이지(app/router.tsx). */
function App() {
  return (
    <Providers>
      {/* 오른쪽 아래 — 원문 지원 확인 · 새 메시지 팝업 */}
      <div className="pointer-events-none fixed right-4 bottom-[84px] z-[100] flex w-[min(360px,calc(100vw-32px))] flex-col gap-2">
        <ReturnPrompt />
        <MessageToaster />
      </div>
      <div className="flex flex-col h-screen">
        <TopNav />
        <RouteView />
      </div>
    </Providers>
  )
}

/**
 * 메뉴는 두 단이다(Penpot「JD Viewer」캐치형) — 위 막대는 묶음(채용공고·기업정보·커리어·
 * 학습·외주·프리·PC 하드웨어), 아래 막대는 지금 묶음 안의 화면들. 탭(Tab)과 주소는 그대로다.
 */
type Item = { tab: Tab; label: string; to: () => string; also?: Tab[] }
const GROUPS: { label: string; items: Item[] }[] = [
  {
    label: '채용공고',
    items: [
      { tab: 'home', label: '기업별 채용', to: paths.home, also: ['top'] },
      { tab: 'jobs', label: '잡 리스트', to: paths.jobs },
      { tab: 'calendar', label: '모집 캘린더', to: paths.calendar },
      { tab: 'reposts', label: '재공고', to: paths.reposts },
    ],
  },
  {
    label: '채용지도',
    items: [{ tab: 'jobMap', label: '근무지 찾기', to: paths.jobMap }],
  },
  {
    label: '기업정보',
    items: [
      { tab: 'companies', label: '기업 기술스택', to: paths.companies },
      { tab: 'radar', label: '기술 레이더', to: paths.radar },
      { tab: 'reveng', label: '기술 역설계', to: paths.reveng },
      { tab: 'lectures', label: '강의 노트', to: paths.lectures },
    ],
  },
  {
    label: '커리어',
    items: [
      { tab: 'mindmap', label: '커리어 마인드맵', to: paths.mindmap },
      { tab: 'trend', label: '개발 트렌드', to: () => paths.trend() },
    ],
  },
  {
    label: '학습',
    items: [
      { tab: 'blog', label: '기술 블로그', to: paths.blog },
      { tab: 'book', label: '기술도서', to: paths.wiki },
      { tab: 'careers', label: '취업후기', to: paths.careers },
      { tab: 'resumeClinic', label: '이력서 첨삭', to: paths.resumeClinic },
    ],
  },
  {
    label: '외주·프리',
    items: [
      { tab: 'freelance', label: '외주·프리', to: paths.freelance },
      { tab: 'alba', label: 'IT 알바', to: paths.alba },
      { tab: 'contests', label: 'IT·디자인 공모전', to: paths.contests },
    ],
  },
  { label: 'PC 하드웨어', items: [{ tab: 'hardware', label: 'PC 하드웨어', to: paths.hardware }] },
]

const isOn = (it: Item, tab: Tab) => it.tab === tab || !!it.also?.includes(tab)
// 로그인했을 때만 '채용공고' 아래 막대 맨 앞에 붙는다(시안 v4) — 위 막대는 1280~1920 에서 잘리지 않게 그대로 둔다.
const PLAN_ITEM: Item = { tab: 'plan', label: '내 합격 플랜', to: () => '/plan' }

function TopNav() {
  const tab = tabOf(useRoute())
  const { countsReady, totalCount, filteredCount, filter, setFilter } = useJobBoardContext()
  const group = GROUPS.find((g) => g.items.some((it) => isOn(it, tab))) ?? GROUPS[0]
  const { user } = useAccount()
  const badge = usePlan().plan?.badge ?? 0
  const subItems = user && group === GROUPS[0] ? [PLAN_ITEM, ...group.items] : group.items
  const [menu, setMenu] = useState(false)
  const [q, setQ] = useState(filter.query)
  // 잡 리스트 안에서 검색어가 바뀌면 머리의 검색칸도 따라간다.
  useEffect(() => setQ(filter.query), [filter.query])

  // 머리의 검색은 잡 리스트 검색이다 — 검색어를 걸고 잡 리스트로 간다.
  const onSearch = (e: FormEvent) => {
    e.preventDefault()
    const v = q.trim()
    setFilter((f) => ({ ...f, query: v }))
    navigate(paths.jobs() + (v ? `?q=${encodeURIComponent(v)}` : ''))
  }

  return (
    <header className="sticky top-0 z-30 bg-white">
      <nav className="relative z-10 h-[70px] border-b border-[#dcdcdc] shadow-[0_2px_8px_rgba(0,0,0,0.06)]">
        <div className="jd-container h-full flex items-center gap-2 min-[360px]:gap-3 sm:gap-5 lg:gap-0">
          <a
            href="/"
            onClick={onLinkClick('/')}
            aria-label="devgonggo 홈"
            className="flex items-center shrink-0 select-none"
          >
            <BrandLogo />
          </a>
          <button
            type="button"
            aria-label="전체 메뉴"
            aria-expanded={menu}
            onClick={() => setMenu((v) => !v)}
            // 누름 자리·hover 원은 9px 패딩으로 넓히고 같은 만큼 음수 여백 — 자리는 그대로(18×14)
            className="ix-icon box-content p-[9px] -m-[9px] rounded-md shrink-0 lg:ml-[20px] w-[18px] h-[14px] flex flex-col justify-between"
          >
            <span className="block h-[2px] w-[18px] bg-[#272727]" />
            <span className="block h-[2px] w-[18px] bg-[#272727]" />
            <span className="block h-[2px] w-[13px] bg-[#272727]" />
          </button>
          {/* 묶음 메뉴는 1024 이상에서만 — 그보다 좁으면 다 안 들어가 잘린다(햄버거가 전체 메뉴를 연다).
              위 막대 오른쪽(검색·건수·로그인)이 늘어서 채용지도를 포함해 메뉴 간격을 조정했다 — 줄이지 않으면 1280~1920 에서 'PC 하드웨어'가 잘린다. */}
          <NavGroups active={group} />
          <form
            onSubmit={onSearch}
            className="hidden xl:flex ml-auto shrink-0 items-center w-[190px] h-[30px] rounded-full border border-[#474747] pl-[15px] pr-[10px]"
          >
            <input
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="회사·직무·기술 검색"
              aria-label="회사·직무·기술 검색"
              className="flex-1 min-w-0 bg-transparent text-xs text-[#272727] placeholder:text-[#999] outline-none"
            />
            <button type="submit" aria-label="검색" className="ix-icon box-content p-1 -m-1 rounded-full shrink-0">
              <svg width="18" height="18" viewBox="0 0 18 18" fill="none" stroke="#272727" strokeWidth="2">
                <circle cx="8.5" cy="8.5" r="5.5" />
                <path d="M12.5 12.5 16 16" strokeLinecap="round" />
              </svg>
            </button>
          </form>
          {/* 첫 응답 전에는 0 이 아니라 '…' — 0건은 "공고가 없다" 로 읽힌다. */}
          <span className="hidden xl:inline-flex xl:ml-[10px] shrink-0 items-center h-[30px] px-[13px] rounded-2xl border border-[#272727] text-[13px] text-[#272727] tabular-nums whitespace-nowrap">
            공고 {countsReady ? totalCount.toLocaleString() : '…'}건
          </span>
          <span className="ml-auto xl:ml-[9px] shrink-0 inline-flex items-center h-[30px] px-[8px] min-[360px]:px-[10px] sm:px-[13px] rounded-2xl bg-(--color-navy) border border-(--color-navy) text-[13px] text-white tabular-nums whitespace-nowrap">
            <span className="max-[359px]:hidden">필터&nbsp;</span>{countsReady ? filteredCount.toLocaleString() : '…'}건
          </span>
          {/* 회원 링크는 위 막대 맨 오른쪽 — 사람들이 로그인을 찾는 자리. 좁은 화면은 아이콘만 그려 메뉴를 밀지 않는다. */}
          <AccountLink />
        </div>
        {menu && <AllMenu tab={tab} onClose={() => setMenu(false)} />}
      </nav>
      <div className="h-12 border-b border-[#eeeeee] bg-white">
        <div className="jd-container h-full flex items-center overflow-x-auto no-scrollbar">
          {/* 아래 막대는 햄버거 오른쪽 줄에서 시작한다(디자인의 x=490). */}
          <div className="flex items-center lg:ml-[158px]">
            {subItems.map((it, i) => (
              <span key={it.tab} className="flex items-center shrink-0">
                {i > 0 && <span aria-hidden className="mx-[12px] w-[3px] h-[3px] rounded-full bg-[#c4c4c4]" />}
                <SubLink active={isOn(it, tab)} to={it.to()}>
                  {it === PLAN_ITEM ? (
                    <span className={`inline-flex items-center gap-1.5 ${isOn(it, tab) ? '' : 'text-(--color-navy)'} font-bold`}>
                      {it.label}
                      {badge > 0 && (
                        <span className="min-w-[17px] rounded-full bg-(--color-accent) px-1.5 text-[11px] font-bold leading-[17px] text-white tabular-nums">{badge}</span>
                      )}
                    </span>
                  ) : (
                    it.label
                  )}
                </SubLink>
              </span>
            ))}
          </div>
        </div>
      </div>
    </header>
  )
}

/**
 * 위 막대의 묶음 메뉴(1024 이상). 글자 아래 2px 코랄 선이 가리킨 메뉴로 미끄러지고(12_references I-9),
 * 마우스가 떠나면 지금 묶음으로 돌아온다. 선은 transform 만 움직여 줄이 안 밀린다.
 * 위아래 6px 패딩은 선이 들어갈 자리 — 위아래가 같아서 글자의 세로 가운데는 그대로다.
 */
function NavGroups({ active }: { active: (typeof GROUPS)[number] }) {
  const box = useRef<HTMLDivElement>(null)
  const bar = useRef<HTMLSpanElement>(null)
  const place = useCallback((el: HTMLElement | null | undefined) => {
    const b = bar.current
    if (!b) return
    if (!el) {
      b.style.setProperty('--o', '0')
      return
    }
    b.style.setProperty('--x', `${el.offsetLeft}px`)
    b.style.setProperty('--w', `${el.offsetWidth}`)
    b.style.setProperty('--o', '1')
  }, [])
  const home = useCallback(() => place(box.current?.querySelector<HTMLElement>('[data-on]')), [place])
  useLayoutEffect(() => {
    home()
  }, [active, home])
  useEffect(() => {
    // 글꼴이 늦게 들어오면 글자 폭이 바뀐다 — 그때와 창 크기가 바뀔 때 다시 잰다
    window.addEventListener('resize', home)
    document.fonts?.ready.then(home).catch(() => {})
    return () => window.removeEventListener('resize', home)
  }, [home])
  return (
    <div
      ref={box}
      onMouseLeave={home}
      onBlur={home}
      className="relative hidden lg:flex items-center gap-[17px] lg:ml-[22px] py-[6px] min-w-0 overflow-x-auto no-scrollbar"
    >
      {GROUPS.map((g) => (
        <a
          key={g.label}
          href={g.items[0].to()}
          onClick={onLinkClick(g.items[0].to())}
          onMouseEnter={(e) => place(e.currentTarget)}
          onFocus={(e) => place(e.currentTarget)}
          data-on={g === active || undefined}
          className={`shrink-0 whitespace-nowrap text-base font-medium leading-6 ${
            g === active ? 'text-(--color-accent)' : 'text-[#272727] hover:text-(--color-accent)'
          }`}
        >
          {g.label}
        </a>
      ))}
      <span ref={bar} aria-hidden className="ix-nav-bar" />
    </div>
  )
}

/** 햄버거를 누르면 펼쳐지는 전체 메뉴 — 묶음별로 모든 화면을 한 번에 보인다(좁은 화면의 메뉴이기도 하다). */
function AllMenu({ tab, onClose }: { tab: Tab; onClose: () => void }) {
  return (
    <div className="absolute inset-x-0 top-full z-40 border-b border-[#dcdcdc] bg-white shadow-[0_8px_16px_rgba(0,0,0,0.06)]">
      <div className="jd-container grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-7 gap-6 py-6 max-h-[75vh] overflow-auto">
        {GROUPS.map((g) => (
          <div key={g.label}>
            <div className="text-[15px] font-bold text-[#272727] mb-2">{g.label}</div>
            <ul className="space-y-1.5">
              {g.items.map((it) => (
                <li key={it.tab}>
                  <a
                    href={it.to()}
                    onClick={(e) => {
                      onClose()
                      onLinkClick(it.to())(e)
                    }}
                    className={`text-sm ${isOn(it, tab) ? 'text-(--color-accent) font-medium' : 'text-[#666] hover:text-text'}`}
                  >
                    {it.label}
                  </a>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
    </div>
  )
}

const PersonIcon = () => (
  <svg width="14" height="14" viewBox="0 0 14 14" fill="none" stroke="currentColor" strokeWidth="1.4" aria-hidden>
    <circle cx="7" cy="4.5" r="2.6" />
    <path d="M1.8 13c.6-2.7 2.7-4.2 5.2-4.2s4.6 1.5 5.2 4.2" strokeLinecap="round" />
  </svg>
)

/**
 * 위 막대 맨 오른쪽 — 로그인 전엔 '로그인' 링크, 뒤엔 이름 단추. 단추를 누르면 그 아래로 계정 메뉴가 펼쳐진다
 * (내 지원 기록 · 계정 설정 · 로그아웃). 위 막대에는 이름 첫 글자 동그라미만 둔다 — '○○ 님 · 내 정보' 처럼
 * 이름을 쓰면 묶음 메뉴를 밀어내 1280~1920 에서 'PC 하드웨어'가 잘린다. 확인 전엔 그리지 않는다(깜박임).
 */
function AccountLink() {
  const { ready, user, logout } = useAccount()
  // 마감 임박 찜 + 연락 없는 지원 — 홈 플랜과 같은 응답(usePlan)
  const badge = usePlan().plan?.badge ?? 0
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement>(null)
  const { path } = useRoute()
  // 다른 화면으로 가면 닫는다
  const [lastPath, setLastPath] = useState(path)
  if (lastPath !== path) {
    setLastPath(path)
    setOpen(false)
  }
  useEffect(() => {
    if (!open) return
    const off = (e: MouseEvent) => ref.current && !ref.current.contains(e.target as Node) && setOpen(false)
    const esc = (e: KeyboardEvent) => e.key === 'Escape' && setOpen(false)
    document.addEventListener('mousedown', off)
    document.addEventListener('keydown', esc)
    return () => {
      document.removeEventListener('mousedown', off)
      document.removeEventListener('keydown', esc)
    }
  }, [open])
  if (!ready) return null
  const base = 'ml-[8px] sm:ml-[14px] shrink-0 inline-flex items-center gap-1.5 whitespace-nowrap text-sm font-medium leading-[21px] text-[#272727] hover:text-(--color-accent) transition'
  if (!user) {
    return (
      <a href="/login" onClick={onLinkClick('/login')} aria-label="로그인" className={base}>
        <PersonIcon />
        {/* 좁은 화면은 아이콘만 — 위 막대가 넘치지 않게 */}
        <span className="hidden sm:inline">로그인</span>
      </a>
    )
  }
  const item = 'flex w-full items-center px-4 h-10 text-sm text-[#272727] hover:bg-hover-bg active:bg-press-bg text-left'
  return (
    <div ref={ref} className="relative shrink-0 ml-[6px] sm:ml-[14px]">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        aria-haspopup="menu"
        aria-label={`${user.name} 님 계정 메뉴${badge > 0 ? ` · 챙길 일 ${badge}개` : ''}`}
        className="inline-flex items-center gap-1.5 whitespace-nowrap text-sm font-medium leading-[21px] text-[#272727] hover:text-(--color-accent) transition"
      >
        {/* 위 막대에는 이름 첫 글자 동그라미만 — 이름을 쓰면 묶음 메뉴가 잘린다. 이름·이메일은 펼친 메뉴 맨 위에. */}
        <span aria-hidden className="relative hidden sm:grid place-items-center w-[26px] h-[26px] rounded-full bg-(--color-navy) text-white text-xs font-bold">
          {user.name.slice(0, 1)}
          {badge > 0 && (
            <span className="absolute -top-1.5 -right-2 grid min-w-[17px] h-[17px] place-items-center rounded-full border-2 border-white bg-(--color-accent) px-1 text-[10.5px] font-bold leading-none tabular-nums">
              {badge > 9 ? '9+' : badge}
            </span>
          )}
        </span>
        {/* 폰은 로그인 전과 같은 크기의 아이콘 + 로그인 표시 점 */}
        <span aria-hidden className="relative sm:hidden">
          <PersonIcon />
          <span className={`absolute -right-[3px] -top-[2px] w-[6px] h-[6px] rounded-full ${badge > 0 ? 'bg-(--color-accent)' : 'bg-(--color-navy)'}`} />
        </span>
        <svg width="10" height="6" viewBox="0 0 10 6" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden className={'hidden sm:block transition-transform ' + (open ? 'rotate-180' : '')}>
          <path d="M1 1l4 4 4-4" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </button>
      {open && (
        <div role="menu" className="absolute right-0 top-[calc(100%+14px)] z-50 w-[232px] overflow-hidden rounded-xl border border-[#e2e2e2] bg-white py-1 shadow-[0_8px_24px_rgba(0,0,0,0.12)]">
          <div className="px-4 pt-3 pb-2 border-b border-[#eeeeee]">
            <p className="truncate text-sm font-bold text-[#272727]">{user.name} 님</p>
            {user.email && <p className="truncate text-xs text-[#666]">{user.email}</p>}
          </div>
          <a role="menuitem" href="/plan" onClick={onLinkClick('/plan')} className={item + ' justify-between font-bold text-(--color-navy)'}>
            내 합격 플랜
            {badge > 0 && <span className="text-xs font-bold text-(--color-accent)">챙길 일 {badge}</span>}
          </a>
          <a role="menuitem" href="/me" onClick={onLinkClick('/me')} className={item}>
            내 지원 기록
          </a>
          <a role="menuitem" href="/me?tab=resume" onClick={onLinkClick('/me?tab=resume')} className={item}>
            내 이력서
          </a>
          <a role="menuitem" href="/me?tab=account" onClick={onLinkClick('/me?tab=account')} className={item}>
            계정 설정
          </a>
          <div className="my-1 border-t border-[#eeeeee]" />
          <button
            type="button"
            role="menuitem"
            onClick={() => {
              setOpen(false)
              void logout().then(() => navigate('/'))
            }}
            className={item + ' text-[#666]'}
          >
            로그아웃
          </button>
        </div>
      )}
    </div>
  )
}

// 메뉴는 진짜 링크다. 크롤러는 onClick 을 따라가지 않는다 — href 가 있어야 다음 페이지를 본다.
function SubLink({ active, to, children }: { active: boolean; to: string; children: ReactNode }) {
  return (
    <a
      href={to}
      onClick={onLinkClick(to)}
      aria-current={active ? 'page' : undefined}
      className={`whitespace-nowrap text-sm font-medium leading-[21px] transition ${
        active ? 'text-(--color-accent)' : 'text-[#666] hover:text-text'
      }`}
    >
      {children}
    </a>
  )
}

export default App
