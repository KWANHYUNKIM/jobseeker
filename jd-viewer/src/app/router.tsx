import { lazy, Suspense, useEffect, type ReactNode } from 'react'
import { HomePage } from '../pages/home/HomePage'
import { JobsPage } from '../pages/jobs/JobsPage'
import { mapFilter, mapQsOf, prefetchMap } from '../pages/jobs/mapData'
import { clientId, loadMaps } from '../pages/jobs/naverMaps'
import { navigate, useRoute, type Route } from '../utils/navigation'
import { useSeo, absUrl } from '../utils/seo'
import { paths, TAB_SEO } from '../utils/urls'

// 첫 화면(회사별 메인·잡 리스트)만 바로 싣고, 나머지 탭은 들어갈 때 불러온다 — 예전에는 사이트 전체(3D 하드웨어의
// three.js 까지)가 한 덩어리(약 2.5 MB)라 어떤 화면을 열어도 전부 받아 실행해야 해서 느린 PC 에서 첫 화면이 늦었다
const AccountPage = lazy(() => import('../pages/account/AccountPage').then(m => ({ default: m.AccountPage })))
const AlbaPage = lazy(() => import('../pages/alba/AlbaPage').then(m => ({ default: m.AlbaPage })))
const BlogPage = lazy(() => import('../pages/blog/BlogPage').then(m => ({ default: m.BlogPage })))
const BookPage = lazy(() => import('../pages/book/BookPage').then(m => ({ default: m.BookPage })))
const CalendarPage = lazy(() => import('../pages/calendar/CalendarPage').then(m => ({ default: m.CalendarPage })))
const CareersPage = lazy(() => import('../pages/careers/CareersPage').then(m => ({ default: m.CareersPage })))
const CompaniesPage = lazy(() => import('../pages/companies/CompaniesPage').then(m => ({ default: m.CompaniesPage })))
const ContestsPage = lazy(() => import('../pages/contests/ContestsPage').then(m => ({ default: m.ContestsPage })))
const FreelancePage = lazy(() => import('../pages/freelance/FreelancePage').then(m => ({ default: m.FreelancePage })))
const HardwarePage = lazy(() => import('../pages/hardware/HardwarePage').then(m => ({ default: m.HardwarePage })))
const JobMapPage = lazy(() => import('../pages/jobs/JobMapPage').then(m => ({ default: m.JobMapPage })))
const PlanPage = lazy(() => import('../pages/plan/PlanPage').then(m => ({ default: m.PlanPage })))
const MindmapPage = lazy(() => import('../pages/mindmap/MindmapPage').then(m => ({ default: m.MindmapPage })))
const RepostsPage = lazy(() => import('../pages/reposts/RepostsPage').then(m => ({ default: m.RepostsPage })))
const RevengPage = lazy(() => import('../pages/reveng/RevengPage').then(m => ({ default: m.RevengPage })))
const LecturesPage = lazy(() => import('../pages/lectures/LecturesPage').then(m => ({ default: m.LecturesPage })))
const ResumeClinicPage = lazy(() => import('../pages/resume-clinic/ResumeClinicPage').then(m => ({ default: m.ResumeClinicPage })))
const TopPage = lazy(() => import('../pages/top/TopPage').then(m => ({ default: m.TopPage })))
const TrendPage = lazy(() => import('../pages/trend/TrendPage').then(m => ({ default: m.TrendPage })))

/** 페이지 경로 설정 — 경로 첫 세그먼트 → 탭 → 페이지. 루트(`/`)는 회사별 메인, `/jobs` 가 잡 리스트다. */
export type Tab =
  | 'home' | 'jobMap' | 'jobs' | 'companies' | 'mindmap' | 'blog' | 'radar' | 'calendar' | 'trend'
  | 'book' | 'careers' | 'resumeClinic' | 'reveng' | 'lectures' | 'reposts' | 'freelance' | 'alba' | 'contests' | 'hardware' | 'top'
  | 'account' | 'plan'

const TAB_BY_SEG: Record<string, Tab> = {
  '': 'home',
  jobs: 'jobs',
  'job-map': 'jobMap',
  companies: 'companies',
  mindmap: 'mindmap',
  blog: 'blog',
  radar: 'radar',
  calendar: 'calendar',
  trend: 'trend',
  // `/wiki` 는 예전에 기술 백과사전(낱말 단위)이었고 지금은 책장이다. 경로를 그대로
  // 물려받은 이유는 북마크·기록이 이미 그 주소를 가리키고 있어서다.
  wiki: 'book',
  // 학습 › 취업후기 — 합격·이직 후기(정본 DB career_*)
  careers: 'careers',
  // 학습 › 이력서 첨삭 — 남의 글을 옮기지 않는 링크 카드라도 처음엔 noindex(ResumeClinicView 가 단다)
  'resume-clinic': 'resumeClinic',
  reveng: 'reveng',
  lectures: 'lectures',
  reposts: 'reposts',
  freelance: 'freelance',
  alba: 'alba',
  contests: 'contests',
  hardware: 'hardware',
  // 메인 배너 한 장이 여는 구역 TOP 50 — `/top/entry`
  top: 'top',
  // 회원 — 로그인·가입·내 정보(지원 기록). 혼자 보는 화면이라 색인하지 않는다.
  login: 'account',
  signup: 'account',
  me: 'account',
  // 로그인한 사람의 '이번 주 서류 합격 플랜' — 홈에서 따로 뺀 화면(시안 v4). 혼자 보는 화면이라 색인하지 않는다.
  plan: 'plan',
}

export function tabOf(route: Route): Tab {
  return TAB_BY_SEG[route.seg[0] ?? ''] ?? 'home'
}

/**
 * 옛 주소를 새 주소로 넘긴다. `/jobs` 와 `/` 는 같은 화면이라 목록의 주소는 `/` 하나로
 * 모은다(주소 두 개로 색인되면 서로의 순위를 갉아먹는다). 경로에 쓰던 한글 낱말
 * (`/reveng/문서/...`)은 영어로 바꿨다 — 이미 나간 링크는 새 주소로 넘긴다.
 */
function useLegacyRedirects(route: Route) {
  useEffect(() => {
    if (route.seg[0] === 'reveng' && route.seg[1] === '문서') {
      navigate(route.seg[2] ? paths.revengDoc(route.seg[2]) : paths.reveng(), { replace: true })
    }
    // 취업후기는 처음에 책장 안(`/wiki/careers`)에 있었다 — 메뉴로 올라가며 `/careers` 로 옮겼다.
    if (route.seg[0] === 'wiki' && route.seg[1] === 'careers') {
      navigate(route.seg[2] ? paths.careersStory(route.seg[2]) : paths.careers() + window.location.search, { replace: true })
    }
  }, [route.path, route.seg])
}

/**
 * 탭 단위 제목·설명. 상세 화면(공고·회사·레이더·역설계·블로그 글)과 책·부품 화면은
 * 그 데이터를 들고 있는 페이지가 직접 단다 — 여기서 탭 제목을 달면 모든 회사 페이지가
 * "기업 기술스택 분석" 한 줄로 색인된다.
 */
function useTabSeo(route: Route, tab: Tab) {
  const detail = route.seg[1] ?? null
  const own =
    (tab === 'jobs' && !!detail) ||
    (!!detail && (tab === 'companies' || tab === 'radar' || tab === 'reveng' || tab === 'lectures' || tab === 'blog')) ||
    tab === 'book' ||
    // 취업후기는 혼자 보는 화면이라 CareersView 가 noindex 를 단다.
    tab === 'careers' ||
    tab === 'resumeClinic' ||
    tab === 'hardware' ||
    tab === 'home' ||
    // 구역 TOP 50 은 구역 이름이 제목에 들어간다 — TopBoard 가 단다.
    tab === 'top' ||
    // 회원 화면은 AuthView·MyView 가 noindex 를 단다.
    tab === 'account' ||
    tab === 'plan' ||
    // 외주 프로젝트 한 건은 상세 화면이 제 제목·noindex 를 단다(남의 글을 옮긴 화면이다).
    (tab === 'freelance' && !!detail && detail !== 'rates') ||
    // 당근알바 IT 공고는 남의 목록을 다시 보여 주는 화면이라 AlbaView 가 noindex 를 단다.
    tab === 'alba' ||
    // IT·디자인 공모전도 남의 목록을 옮긴 화면이라 ContestsView 가 noindex 를 단다.
    tab === 'contests' ||
    // 잡 리스트는 검색어가 걸렸을 때 noindex 를 다는 일까지 JobsPage 가 한다.
    tab === 'jobs'
  const t = TAB_SEO[tab === 'freelance' && detail === 'rates' ? 'freelanceRates' : tab] ?? TAB_SEO.jobs
  useSeo(own ? null : { title: t.title, description: t.desc, canonical: absUrl(route.path) })
}

/** 탭을 불러오는 동안 자리를 잡아 둔다 — 아래 바닥글이 위로 튀어 올라오지 않게 */
const LOADING = <div aria-busy="true" style={{ minHeight: '70vh' }} />

/**
 * 채용 지도는 화면 코드(따로 내려받는 묶음)가 도착한 뒤에야 자료(전국이면 회사 5천 곳 가까이)와 네이버 지도 SDK 를
 * 부르면 그만큼 늦게 뜬다. 주소가 /job-map 이 되는 순간 셔을 같이 받기 시작한다(화면은 같은 요청을 이어받는다).
 */
function useJobMapPrefetch(route: Route, tab: Tab) {
  const qs = tab === 'jobMap' ? mapQsOf(mapFilter(route.query)) : null
  useEffect(() => {
    if (qs === null) return
    prefetchMap(qs)
    if (clientId) loadMaps().catch(() => undefined)  // 실패는 지도(JobsMap)가 다시 불러 화면에 알린다
  }, [qs])
}

export function RouteView() {
  const route = useRoute()
  const tab = tabOf(route)
  useLegacyRedirects(route)
  useTabSeo(route, tab)
  useJobMapPrefetch(route, tab)
  return <Suspense fallback={LOADING}>{pageOf(route, tab)}</Suspense>
}

function pageOf(route: Route, tab: Tab): ReactNode {
  const detail = route.seg[1] ?? null
  switch (tab) {
    case 'companies':
      return <CompaniesPage slug={detail} />
    case 'blog':
    case 'radar':
      return <BlogPage mode={tab} detail={detail} />
    case 'calendar':
      return <CalendarPage />
    case 'reposts':
      return <RepostsPage />
    case 'freelance':
      return <FreelancePage sub={detail} />
    case 'alba':
      return <AlbaPage />
    case 'contests':
      return <ContestsPage />
    case 'trend':
      return <TrendPage focusTech={route.query.get('tech')} />
    case 'book':
      return <BookPage seg={route.seg.slice(1)} />
    case 'careers':
      return <CareersPage seg={route.seg.slice(1)} />
    case 'resumeClinic':
      return <ResumeClinicPage />
    case 'reveng':
      return <RevengPage seg={route.seg.slice(1)} />
    case 'lectures':
      return <LecturesPage seg={route.seg.slice(1)} />
    case 'hardware':
      return <HardwarePage seg={route.seg.slice(1)} />
    case 'mindmap':
      return <MindmapPage />
    case 'jobMap':
      return <JobMapPage />
    case 'jobs':
      return <JobsPage />
    case 'top':
      return <TopPage sectionKey={detail} />
    case 'account':
      return <AccountPage seg={route.seg[0] ?? ''} />
    case 'plan':
      return <PlanPage />
    case 'home':
      return <HomePage />
  }
}
