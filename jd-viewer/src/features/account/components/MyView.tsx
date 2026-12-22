import { accountTab, accountTabs, tabQuery } from '../utils/accountTabs'
import { useCallback, useEffect, useState, type ReactNode } from 'react'
import { navigate, useRoute, useSetQueries } from '../../../utils/navigation'
import { absUrl, useSeo } from '../../../utils/seo'
import { fetchAlba } from '../../alba/api'
import type { AlbaPost } from '../../alba/utils/alba'
import { accountApi, AccountError, type MyPage } from '../api'
import { useAccount } from '../hooks/useAccount'
import { NO_FILTER, type ListFilter } from '../utils/myFormat'
import { AccountSettings } from './AccountSettings'
import { PreferencesPanel } from './PreferencesPanel'
import { ResumeTab } from '../../resume-review/components/ResumeTab'
import { APPS_EVENT, fetchUnread, MESSAGES_EVENT } from '../utils/messages'
import { PendingApplies } from './ApplyConfirm'
import { MessageInbox } from './MessageInbox'
import { MyAppList } from './MyAppList'
import { ResumeSection } from './MyForms'
import { FunnelLine, MySummaryLine, ResumeResults } from './MySummary'
import { AutoApplySection } from '../../home/components/plan/AutoApply'
import { AUTO_APPLY } from '../utils/autoApply'

/**
 * `/me` — 내 정보. 내가 지원한 공고·IT 알바·공모전·외주를 한곳에 모으고
 * ① 어디까지 도달했나(지원 → 서류 → 과제·코테 → 면접 → 최종) ② 어떤 이력서로 성과가 났나를 센다.
 * 지원 기록은 각 화면의 '내 지원에 담기' 로 들어오거나, 여기서 직접 적는다.
 * `?tab=account` 는 계정 — 로그인 방법·연동 관리·내 기기·회원탈퇴(AccountSettings).
 *
 * 지원 기록 탭 배치(2026-11-29 회의 `_meetings/my-applications-readability/10_plan.md`):
 * 요약 한 줄(누르면 필터) → 지원 목록(주인공, 한 건 3줄, 행 안 select 없음) | 이력서별 결과 · 단계별 도달 · 내 이력서.
 * 1280 이상은 2단(오른쪽 392), 그 아래는 1단. 글자 24·16·14, 글자색 #272727·#666.
 */
/** 선택한 탭이 보이게 하되, 왼쪽은 탭 경계에 맞춘다 — 앞 탭이 반쯤 잘려 '·야' 같은 조각이 남지 않게. */
function alignTab(el: HTMLButtonElement | null) {
  const box = el?.parentElement
  if (!el || !box) return
  const tabs = [...box.children] as HTMLElement[]
  const base = tabs[0].offsetLeft
  const end = el.offsetLeft + el.offsetWidth - base
  const first = tabs.find((t) => end - (t.offsetLeft - base) <= box.clientWidth) ?? el
  const target = first.offsetLeft - base
  box.style.paddingInlineEnd = ''
  box.style.paddingInlineEnd = `${Math.max(0, target + box.clientWidth - box.scrollWidth)}px`
  box.scrollLeft = target
}

export function MyView() {
  const { user, ready, logout } = useAccount()
  const route = useRoute()
  const setQueries = useSetQueries()
  const [tab, tabTitle] = accountTab(route.query.get('tab'))
  const [unread, setUnread] = useState(0)
  const [data, setData] = useState<MyPage | null>(null)
  const [error, setError] = useState('')
  const [filter, setFilter] = useState<ListFilter>(NO_FILTER)
  const [resumeOpen, setResumeOpen] = useState(false)
  const [albaPosts, setAlbaPosts] = useState<AlbaPost[] | null>(null)
  useSeo({ title: '내 정보', description: '내 지원 기록과 이력서별 성과', robots: 'noindex, nofollow', canonical: absUrl('/me') })

  const reload = useCallback(
    () =>
      accountApi.my().then(
        (d) => {
          setData(d)
          setError('')
        },
        (e: AccountError) => {
          if (e.status === 401) navigate('/login?next=/me', { replace: true })
          else setError('지원 기록을 불러오지 못했어요.')
        },
      ),
    [],
  )

  useEffect(() => {
    if (!ready) return
    if (!user) {
      navigate('/login?next=/me', { replace: true })
      return
    }
    void reload()
    fetchUnread().then(setUnread, () => setUnread(0))
  }, [ready, user, reload])

  useEffect(() => {
    const on = () => void reload()
    window.addEventListener(APPS_EVENT, on)
    return () => window.removeEventListener(APPS_EVENT, on)
  }, [reload])

  useEffect(() => {
    const on = (e: Event) => setUnread((e as CustomEvent<{ unread: number }>).detail.unread)
    window.addEventListener(MESSAGES_EVENT, on)
    return () => window.removeEventListener(MESSAGES_EVENT, on)
  }, [])

  // '왜 연락이 없을까?' 점검에 쓰는 알바 공고(올라온 날·마감·급여) — 알바 지원이 있을 때만 한 번 받는다.
  const hasAlba = !!data?.applications.some((a) => a.ref_kind === 'alba')
  useEffect(() => {
    if (!hasAlba || albaPosts) return
    let live = true
    fetchAlba().then(
      (d) => live && setAlbaPosts(d.posts),
      () => live && setAlbaPosts([]),
    )
    return () => {
      live = false
    }
  }, [hasAlba, albaPosts])

  const white = tab !== 'account'
  if (!ready || (!data && !error)) return <Shell white={white}><p className="py-16 text-center text-sm text-[#666]">불러오는 중…</p></Shell>
  if (error && !data)
    return (
      <Shell white={white}>
        <p className="py-16 text-center text-sm text-[#c0392b]">
          {error}{' '}
          <button type="button" onClick={() => void reload()} className="text-(--color-navy) underline underline-offset-2">
            다시 시도
          </button>
        </p>
      </Shell>
    )
  if (!data || !user) return null

  const toResume = (r: ListFilter['resume']) => {
    setFilter({ ...filter, resume: r })
    document.getElementById('my-apps')?.scrollIntoView({ block: 'start', behavior: 'smooth' })
  }
  const openResumeForm = () => {
    setResumeOpen(true)
    requestAnimationFrame(() => document.getElementById('my-resumes')?.scrollIntoView({ block: 'start', behavior: 'smooth' }))
  }

  return (
    <Shell white={white}>
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div className="min-w-0">
          <h1 className="break-keep text-2xl font-bold text-[#272727]">{user.name} 님의 {tabTitle}</h1>
          {user.email && <p className="mt-1 truncate text-sm text-[#666]">{user.email}</p>}
        </div>
        <button
          type="button"
          onClick={() => void logout().then(() => navigate('/'))}
          className="h-9 shrink-0 rounded-[18px] border border-[#272727] px-4 text-sm text-[#272727]"
        >
          로그아웃
        </button>
      </div>

      {/* 탭이 여섯이라 360px 에서는 한 줄에 안 들어간다 — 탭 모양은 그대로 두고 줄만 옆으로 민다(이력서 탭 추가, 2026-12-09). */}
      <div role="tablist" className="flex gap-1 overflow-x-auto overflow-y-hidden border-b border-[#e4e4e4] text-base font-medium [scrollbar-width:none] max-sm:[mask-image:linear-gradient(to_right,#000_calc(100%-24px),transparent)]">
        {accountTabs.map(([k, label]) => (
          <button
            key={k}
            role="tab"
            type="button"
            aria-selected={tab === k}
            ref={tab === k ? alignTab : undefined}
            onClick={() => setQueries(tabQuery(tab, k, route.query.get('id')), { push: true })}
            className={`-mb-px shrink-0 whitespace-nowrap border-b-2 px-4 py-2 ${tab === k ? 'border-(--color-navy) text-(--color-navy)' : 'border-transparent text-[#666]'}`}
          >
            {label}
            {k === 'inbox' && unread > 0 && (
              <span className="ml-1.5 inline-grid h-5 min-w-5 place-items-center rounded-full bg-(--color-navy) px-1.5 text-xs font-bold text-white">
                {unread > 99 ? '99+' : unread}
              </span>
            )}
          </button>
        ))}
      </div>

      {tab === 'account' ? (
        <AccountSettings />
      ) : tab === 'prefs' ? (
        <PreferencesPanel />
      ) : tab === 'resume' || tab === 'ai-check' ? (
        <ResumeTab key={tab} aiCheck={tab === 'ai-check'} onChanged={() => void reload()} />
      ) : tab === 'inbox' ? (
        <MessageInbox apps={data.applications} onUnread={setUnread} />
      ) : tab === 'auto' && AUTO_APPLY ? (
        <AutoApplySection heading={false} />
      ) : (
        <div className="space-y-10 xl:grid xl:grid-cols-[minmax(0,1fr)_392px] xl:items-start xl:gap-x-12 xl:space-y-0">
          <div className="min-w-0 space-y-8">
            <PendingApplies />
            <MySummaryLine data={data} filter={filter} onFilter={(status) => setFilter({ ...filter, status })} />
            <MyAppList data={data} filter={filter} setFilter={setFilter} reload={reload} albaPosts={albaPosts} userName={user.name} />
          </div>
          <aside className="min-w-0 space-y-10">
            <ResumeResults data={data} resume={filter.resume} onResume={toResume} onAddResume={openResumeForm} />
            <FunnelLine data={data} />
            <ResumeSection resumes={data.resumes} open={resumeOpen} setOpen={setResumeOpen} reload={reload} />
          </aside>
        </div>
      )}
    </Shell>
  )
}

/** 지원 기록 탭은 흰 바탕(카드 없음), 계정 탭은 지금처럼 회색 바탕 + 카드(대표 결정 D-7). */
function Shell({ children, white }: { children: ReactNode; white: boolean }) {
  return (
    <main className={`flex-1 overflow-y-auto ${white ? 'bg-white' : 'bg-[#f7f7f7]'}`}>
      <div className="jd-container space-y-6 py-8">{children}</div>
    </main>
  )
}
