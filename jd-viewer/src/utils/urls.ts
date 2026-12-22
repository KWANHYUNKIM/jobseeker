import type { Job } from '../types'
import { clip, SITE_DESC, SITE_NAME } from './seo'

// 주소 규칙을 한곳에 모은다. 빌드 때 scripts/prerender.mjs 가 같은 규칙으로
// 정적 HTML 과 sitemap.xml 을 찍으므로, 여기를 고치면 그쪽도 같이 고쳐야 한다.

/** 공고 하나를 가리키는 안정적인 키. 사이트 + 사이트 내 공고 번호. */
export function jobKey(j: Pick<Job, 'site' | 'pid'>): string {
  return `${j.site}-${j.pid}`
}

export const paths = {
  /** 메인 — 회사별로 묶은 화면. */
  home: () => '/',
  /** 공고 하나가 한 줄인 목록(필터·검색). 예전에는 `/` 였다. */
  jobs: () => '/jobs',
  jobMap: () => '/job-map',
  /** 메인 배너 한 장이 여는 구역 인기 TOP 50 — `/top/entry`, `/top/ind%3A금융`. */
  top: (key: string) => `/top/${encodeURIComponent(key)}`,
  /** 번호는 인코딩한다(ats 의 쌍점 등). 사이트 이름에는 '-' 도 특수문자도 없다. 화면은 세그먼트를 디코딩해 읽는다. */
  job: (j: Pick<Job, 'site' | 'pid'>) => `/jobs/${j.site}-${encodeURIComponent(j.pid)}`,
  companies: () => '/companies',
  /** @param slug companySlug.js 가 만든 ASCII 슬러그(`coupang`). 한글 norm 이 아니다. */
  company: (slug: string) => `/companies/${encodeURIComponent(slug)}`,
  mindmap: () => '/mindmap',
  blog: () => '/blog',
  blogPost: (id: string) => `/blog/${encodeURIComponent(id)}`,
  radar: () => '/radar',
  radarCompany: (key: string) => `/radar/${encodeURIComponent(key)}`,
  calendar: () => '/calendar',
  reposts: () => '/reposts',
  freelance: () => '/freelance',
  freelanceRates: () => '/freelance/rates',
  /** 외주 프로젝트 한 건 — `/freelance/jobkorea-50346332`. 사이트 이름에는 '-' 가 없다. */
  freelanceProject: (site: string, pid: string) => `/freelance/${site}-${encodeURIComponent(pid)}`,
  /** 당근알바 IT 공고 — 요약·링크만 싣는 목록(상세 없음, 색인 안 함). */
  alba: () => '/alba',
  /** IT·디자인 공모전 — 요약·링크만 싣는 목록(상세 없음, 색인 안 함). */
  contests: () => '/contests',
  trend: (tech?: string) => (tech ? `/trend?tech=${encodeURIComponent(tech)}` : '/trend'),
  /** 책장. 예전 기술 백과사전이 쓰던 경로를 그대로 물려받았다(북마크가 안 깨지게). */
  wiki: () => '/wiki',
  /** @param id 책 id(`jpa-basic`). 한 번 정하면 안 바뀐다. */
  book: (id: string) => `/wiki/${encodeURIComponent(id)}`,
  /** @param pageId 절 id(`sql-pain`). 차례의 no(`2.1`)가 아니라 슬러그다 — 순서가 바뀌어도 주소는 안 바뀐다. */
  bookPage: (id: string, pageId: string) => `/wiki/${encodeURIComponent(id)}/${encodeURIComponent(pageId)}`,
  /** 학습 › 취업후기 — 합격·이직 후기(정본 DB career_*). 예전 주소 `/wiki/careers` 는 여기로 넘어온다. */
  careers: () => '/careers',
  /** 학습 › 이력서 첨삭 — 개발 직군 이력서·포트폴리오 조언 영상·게시물 모음과 연도판(catch_capture/resume_clinic). */
  resumeClinic: () => '/resume-clinic',
  careersStory: (id: string) => `/careers/${encodeURIComponent(id)}`,
  /** 취업후기 › 전형별 준비 — 갈래(coding·culture…)를 주면 그 갈래가 열린 채로 */
  careersPrep: (stage?: string) => `/careers?tab=prep${stage ? `&stage=${encodeURIComponent(stage)}` : ''}`,
  reveng: () => '/reveng',
  revengCompany: (slug: string) => `/reveng/${encodeURIComponent(slug)}`,
  /** 회사 개요의 '기능별 상세' 카드가 여는 한 기능 — `/reveng/jxpress/f/cloud-cost-program` */
  revengFeature: (slug: string, key: string) => `/reveng/${encodeURIComponent(slug)}/f/${encodeURIComponent(key)}`,
  revengDoc: (slug: string) => `/reveng/docs/${encodeURIComponent(slug)}`,
  /** 강의 노트 — 공개 강의 영상을 읽고 다시 쓴 요약·공부 순서. `/lectures/9vM4p9NN0Ts` */
  lectures: () => '/lectures',
  lecture: (id: string) => `/lectures/${encodeURIComponent(id)}`,
  /** 과목 하나의 1강~N강 차례 — `/lectures/course/cs229-2026` */
  lectureSeries: (key: string) => `/lectures/course/${encodeURIComponent(key)}`,
  hardware: () => '/hardware',
  hardwareParts: () => '/hardware/parts',
  hardwarePart: (id: string) => `/hardware/parts/${encodeURIComponent(id)}`,
  hardwarePrices: () => '/hardware/prices',
  hardwarePrebuilt: () => '/hardware/prebuilt',
  hardwareDatacenter: () => '/hardware/datacenter',
  hardwarePrebuiltItem: (key: string) => `/hardware/prebuilt/${encodeURIComponent(key)}`,
}

/** 블로그 글의 주소 키 — 본문 id 가 있으면 그걸, 없으면 원문 URL 로 만든 짧은 해시. */
export function blogKey(p: { content_id?: string; url: string }): string {
  if (p.content_id) return p.content_id
  let h = 0
  for (let i = 0; i < p.url.length; i++) h = (h * 31 + p.url.charCodeAt(i)) | 0
  return `u${(h >>> 0).toString(36)}`
}

// ── 화면별 제목·설명 ────────────────────────────────────────────────────
// 검색결과에 그대로 뜨는 문장이다. 회사·직무·기술처럼 사람들이 실제로 검색하는
// 단어가 앞에 오도록 쓴다("JD Viewer - 페이지" 같은 제목은 아무도 검색하지 않는다).

export const TAB_SEO: Record<string, { title: string; desc: string }> = {
  home: {
    title: '기업별 IT 채용 — 대기업·중견·중소, 신입·경력 개발자 공고',
    desc: `지금 모집중인 국내 IT·개발자 공고를 회사별로 묶어 규모(대기업·중견·중소)와 업종(금융·게임·제조…), 신입·경력 구간으로 나눠 봅니다. ${SITE_NAME}`,
  },
  jobMap: { title: '채용지도', desc: '채용 중인 공고를 지역별로 찾고 근무지와 회사 주소를 확인하세요.' },
  jobs: {
    title: '개발자 채용공고 모아보기',
    desc: `원티드·점핏·잡코리아·사람인·데보션과 해외 원격 보드의 개발자 채용공고를 한곳에서 기술스택·경력·직무로 걸러 봅니다. ${SITE_NAME}`,
  },
  companies: {
    title: '기업 기술스택 분석',
    desc: '채용공고에서 뽑아낸 회사별 기술스택·도메인·아키텍처 분석. 어떤 회사가 무엇으로 개발하는지 공고 데이터로 확인합니다.',
  },
  mindmap: {
    title: '개발자 커리어 마인드맵',
    desc: '직무·기술·경력 단계를 하나의 지도로 이은 개발자 커리어 마인드맵.',
  },
  blog: {
    title: '기업 기술블로그 모아보기',
    desc: '국내외 기업 기술블로그 글을 기술스택·카테고리로 모으고 한국어 요약과 번역을 붙였습니다.',
  },
  radar: {
    title: '글로벌 IT 기업 100곳 기술 레이더',
    desc: '글로벌 IT 기업 100곳의 언어·기술스택·아키텍처·채용 전형을 정리한 기술 레이더.',
  },
  calendar: {
    title: '개발자 채용 모집 캘린더',
    desc: '공고 마감일과 모집 시작일을 달력으로. 언제 열리고 언제 닫히는지 한눈에 봅니다.',
  },
  reposts: {
    title: '재공고 추적',
    desc: '같은 포지션이 반복해서 다시 올라오는 공고를 추적합니다. 자주 다시 뜨는 자리가 보입니다.',
  },
  freelanceRates: {
    title: '외주·프리 단가 분석',
    desc: '초급·중급·고급·특급 등급별 월 단가와, SI/SM·분야·직무에 따라 몸값이 어떻게 갈리는지 정리했습니다.',
  },
  freelance: {
    title: '외주·프리랜서 프로젝트',
    desc: 'SI/SM 상주, 외주 도급, 부업으로 할 만한 IT 프로젝트를 단가·기간·상주 여부로 모아 봅니다.',
  },
  alba: {
    title: '컴퓨터 알바 모음',
    desc: '당근·알바천국·알바몬·사람인·잡코리아에 올라온 컴퓨터 일 알바 — 웹·앱 제작, 개발, 코딩 강사, 디자인·영상 편집, 엑셀·데이터 작업, PC 설치를 출처·분류·지역·급여로 모아 봅니다.',
  },
  resumeClinic: {
    title: '이력서 첨삭 — 회사가 찾은 개발자',
    desc: '개발 직군 이력서·포트폴리오·자소서 조언 영상과 게시물을 직군별로 모으고, 그해 회사가 찾은 개발자를 취업후기·공고와 함께 정리합니다.',
  },
  contests: {
    title: 'IT·디자인 공모전',
    desc: '개발·AI·데이터, 해커톤, 앱·게임, UI·웹툰·포스터 디자인, 영상 공모전을 분류·마감일·상금으로 모아 봅니다.',
  },
  trend: {
    title: '개발 기술 트렌드',
    desc: '채용공고에서 언급된 기술의 비중 변화로 보는 개발 기술 트렌드와 학습 경로.',
  },
  // 책은 색인시키지 않는다(BookView 가 전부 noindex 를 건다). 그래도 탭 제목은 필요하다.
  wiki: {
    title: '기술도서',
    desc: '혼자 읽으려고 쓰는 책.',
  },
  hardware: {
    title: 'PC 조립 · 성능 예측',
    desc: '용도와 예산을 고르면 부품 조합과 게임 fps·로컬 AI 속도·빌드 시간 예상치를 보여 줍니다. 부품은 성능이 같으면 같은 등급으로 묶었습니다.',
  },
  hardwareParts: {
    title: 'PC 부품 등급·스펙 비교',
    desc: '그래픽카드·CPU·메모리·SSD·메인보드·파워·쿨러·케이스를 성능 지수로 등급을 매기고, 같은 등급 안에서 성능 1점당 가격으로 줄 세웠습니다.',
  },
  lectures: {
    title: 'AI·개발 강의 노트',
    desc: 'Stanford CS229·CS336·CS25 같은 공개 강의를 끝까지 보고 정리한 노트 — 핵심 개념, 업계 흐름, 공부 순서.',
  },
  reveng: {
    title: '기업 기술 역설계',
    desc: '공개 자료만으로 재구성한 기업의 비즈니스 모델 → 도메인 → 기능 구현 → 시스템 연결.',
  },
}

export function jobTitle(j: Job): string {
  return `${j.company} ${j.title}`
}

export function jobDescription(j: Job): string {
  const stack = (j.tech_stack || []).slice(0, 6).join(', ')
  const head = [j.company, j.career, j.location].filter(Boolean).join(' · ')
  const body = j.main_tasks || j.qualifications || j.full_jd || SITE_DESC
  return clip(`${head}${stack ? ` · ${stack}` : ''} — ${body}`)
}

/**
 * schema.org JobPosting. 구글 채용 검색이 읽는 형식.
 * datePosted 는 원본 사이트가 안 주는 공고가 대부분이라 넣지 않는다(없는 날짜를
 * 지어내면 그게 곧 잘못된 구조화 데이터다). 마감일은 ISO 로 확인될 때만 넣는다.
 */
export function jobJsonLd(j: Job, url: string): object {
  const iso = j.deadline_date && /^\d{4}-\d{2}-\d{2}/.test(j.deadline_date) ? j.deadline_date : null
  return {
    '@context': 'https://schema.org',
    '@type': 'JobPosting',
    title: j.title,
    description: clip([j.main_tasks, j.qualifications, j.preferences].filter(Boolean).join('\n'), 4000),
    identifier: { '@type': 'PropertyValue', name: j.site, value: j.pid },
    hiringOrganization: { '@type': 'Organization', name: j.company },
    ...(j.location
      ? { jobLocation: { '@type': 'Place', address: { '@type': 'PostalAddress', addressLocality: j.location, addressCountry: j.overseas ? undefined : 'KR' } } }
      : j.overseas
        ? { jobLocationType: 'TELECOMMUTE' }
        : {}),
    ...(iso ? { validThrough: iso } : {}),
    ...(j.tech_stack?.length ? { skills: j.tech_stack.join(', ') } : {}),
    ...(j.career ? { experienceRequirements: j.career } : {}),
    url,
    sameAs: j.url,
    directApply: false,
  }
}

export function breadcrumbJsonLd(items: { name: string; url: string }[]): object {
  return {
    '@context': 'https://schema.org',
    '@type': 'BreadcrumbList',
    itemListElement: items.map((it, i) => ({
      '@type': 'ListItem',
      position: i + 1,
      name: it.name,
      item: it.url,
    })),
  }
}
