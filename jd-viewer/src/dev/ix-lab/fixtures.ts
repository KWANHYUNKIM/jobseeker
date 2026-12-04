import type { Job } from '../../types'
import type { HomeCompany } from '../../features/home/api'
import { apiGet } from '../../api/client'
import { fetchJobPage, toParams, EMPTY_FACETS } from '../../features/jobs/api'
import { emptyFilter, type Facets } from '../../features/jobs/utils/filter'
import { fetchHome } from '../../features/home/api'
import { daysUntil } from '../../features/jobs/utils/recruit'

/**
 * 실험실 데이터 — 뷰어 API(8771)의 진짜 공고·회사를 먼저 받고, 안 되면 아래 작은 사본으로 그린다.
 * 첫 쪽 20줄은 '마감 임박 5 · 마감 2 · 보통 13' 으로 고른다(10_plan §6 a). 뒤 40줄은 쪽 번호를 살리려고 붙인다.
 */

export interface LabData {
  jobs: Job[]
  facets: Facets
  companies: HomeCompany[]
  sizes: { name: string; n: number }[]
  source: 'api' | 'fixture'
}

const HURRY_DAYS = 14

function isHurry(j: Job): boolean {
  if (j.status === 'closed') return false
  const left = daysUntil(j.deadline_date)
  return left != null && left >= 0 && left <= HURRY_DAYS
}

/** 첫 쪽 순서 — 보통·임박·마감을 섞어 둔다(n=보통, h=임박, c=마감). */
const ORDER = 'nhnncnhnnhnnhncnhnnn'

export function pickRows(open: Job[], closed: Job[]): Job[] {
  const hurry = open.filter(isHurry)
  const normal = open.filter((j) => !isHurry(j))
  const used = new Set<Job>()
  const take = (pool: Job[]) => {
    const j = pool.find((x) => !used.has(x))
    if (j) used.add(j)
    return j
  }
  const first: Job[] = []
  for (const k of ORDER) {
    const j = k === 'h' ? take(hurry) ?? take(normal) : k === 'c' ? take(closed) ?? take(normal) : take(normal) ?? take(hurry)
    if (j) first.push(j)
  }
  const rest = open.filter((j) => !used.has(j)).slice(0, 40)
  return [...first, ...rest]
}

export async function loadLabData(): Promise<LabData> {
  try {
    const [open, closed, page, home] = await Promise.all([
      apiGet<{ items: Job[] }>('/api/jobs?limit=100&closed=hide&unverified=show'),
      apiGet<{ items: Job[] }>('/api/jobs?limit=4&closed=only&unverified=show'),
      fetchJobPage(toParams(emptyFilter(), false, 0).toString()),
      fetchHome({ size: '', industry: '', sort: 'popular', limit: 12, always: 'exclude' }),
    ])
    return {
      jobs: pickRows(open.items, closed.items),
      facets: page.facets,
      companies: home.companies,
      sizes: home.facets.sizes,
      source: 'api',
    }
  } catch {
    return { jobs: pickRows(FIX_JOBS.filter((j) => j.status !== 'closed'), FIX_JOBS.filter((j) => j.status === 'closed')), facets: FIX_FACETS, companies: FIX_COMPANIES, sizes: FIX_SIZES, source: 'fixture' }
  }
}

// ── API 가 없을 때의 작은 사본(실제 공고에서 옮긴 모양) ──────────────
function iso(daysFromToday: number): string {
  const d = new Date()
  d.setDate(d.getDate() + daysFromToday)
  return d.toISOString().slice(0, 10)
}

const base = { main_tasks: '', qualifications: '', preferences: '', benefits: '', full_jd: '', location: '서울', url: '#' }
const FIX_JOBS: Job[] = [
  { ...base, site: 'wanted', idx: 0, pid: '900001', company: '에이베러', title: '풀스택 개발자 (디스터)', career: '경력 4년 이상', tech_stack: ['React', 'NestJS', 'PostgreSQL'], status: 'active', deadline_date: iso(30), company_size: '중소기업', roles: ['백엔드', '프론트엔드'] },
  { ...base, site: 'jumpit', idx: 0, pid: '900002', company: 'DS투자증권', title: '리서치센터 내부시스템 인프라 개발자', career: '경력 3년 이상', tech_stack: ['AWS', 'Kubernetes', 'Python'], status: 'active', deadline_date: iso(9), company_size: '중견기업', roles: ['DevOps/인프라'] },
  { ...base, site: 'saramin', idx: 0, pid: '900003', company: '부경대학교', title: '한시임기제 공무원(전산) 경력경쟁채용', career: '', tech_stack: [], status: 'active', deadline_date: iso(5), company_size: '중소기업', roles: ['기타'] },
  { ...base, site: 'jobkorea', idx: 0, pid: '900004', company: '카카오페이', title: '결제 서버 개발자', career: '경력 5년 이상', tech_stack: ['Java', 'Kotlin', 'Spring'], status: 'active', company_size: '대기업', roles: ['백엔드'] },
  { ...base, site: 'wanted', idx: 0, pid: '900005', company: '토스', title: 'Frontend Developer (Platform)', career: '경력 무관', tech_stack: ['TypeScript', 'React'], status: 'active', deadline_date: iso(2), company_size: '대기업', roles: ['프론트엔드'] },
  { ...base, site: 'wanted', idx: 0, pid: '900006', company: '당근', title: 'ML Engineer — 추천', career: '경력 3년 이상', tech_stack: ['Python', 'PyTorch'], status: 'active', company_size: '중견기업', roles: ['AI/ML'] },
  { ...base, site: 'jumpit', idx: 0, pid: '900007', company: '컬리', title: '데이터 엔지니어', career: '경력 2년 이상', tech_stack: ['Spark', 'Airflow'], status: 'closed', company_size: '중견기업', roles: ['데이터'] },
]
const FIX_FACETS: Facets = {
  ...EMPTY_FACETS,
  roles: [{ name: '백엔드', count: 3120 }, { name: '프론트엔드', count: 1840 }, { name: 'AI/ML', count: 960 }, { name: '데이터', count: 0 }],
  sizes: [{ name: '대기업', count: 2100 }, { name: '중견기업', count: 1500 }],
}
const company = (name: string, slug: string, size: HomeCompany['size'], industry: string, title: string, dday: number | null): HomeCompany => ({
  name, slug, logo: null, size, industry, active: 12, entry: 3, experienced: 9, career_from: null, career_to: null, new_7d: 4,
  latest_at: iso(0), soonest_dday: dday, roles: ['백엔드'], titles: [{ title, site: 'wanted', pid: '1', career_bucket: '3-4년', dday }],
})
const FIX_COMPANIES: HomeCompany[] = [
  company('네이버', 'naver', '대기업', 'IT', '검색 백엔드 개발자', 6),
  company('카카오', 'kakao', '대기업', 'IT', '카카오톡 서버 개발', 2),
  company('토스', 'toss', '대기업', '금융', 'Frontend Developer', 14),
  company('당근', 'daangn', '중견기업', 'IT', 'ML Engineer — 추천', null),
  company('컬리', 'kurly', '중견기업', '커머스', '데이터 엔지니어', 21),
  company('무신사', 'musinsa', '중견기업', '커머스', '주문 플랫폼 백엔드', 3),
]
const FIX_SIZES = [{ name: '대기업', n: 2100 }, { name: '중견기업', n: 1500 }, { name: '중소기업', n: 6200 }, { name: '해외 기업', n: 700 }]
