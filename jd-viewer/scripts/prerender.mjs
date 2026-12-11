#!/usr/bin/env node
/**
 * 빌드 후 주소별 정적 HTML + sitemap.xml + robots.txt 를 찍는다.
 *
 * 왜 필요한가
 *  SPA 는 서버가 어떤 주소로 요청받든 같은 index.html 한 장을 돌려준다. 크롤러가
 *  자바스크립트를 실행해 주기도 하지만, (1) 실행은 늦고 예산이 있고, (2) 카카오톡·
 *  슬랙·X 같은 미리보기 봇은 아예 실행하지 않는다. 그래서 공고·회사처럼 "이건 한 장의
 *  문서다" 싶은 주소는 제목·설명·본문 요약·구조화 데이터를 미리 박아 둔 HTML 을 깐다.
 *  브라우저로 들어오면 그 HTML 위에서 React 가 마운트하며 평소 화면으로 바뀐다.
 *
 * 문구 규칙은 src/utils/urls.ts, 태그 조립 규칙은 src/utils/seo.ts 와 짝이다. 한쪽만
 * 고치면 크롤러가 보는 메타와 사람이 보는 메타가 갈라진다.
 *
 * 실행: node scripts/prerender.mjs   (npm run build 끝에 자동 실행)
 * 환경변수:
 *   VITE_SITE_URL   정규 URL 의 기준 오리진(.env). 앱(seo.ts)과 같은 값을 쓴다.
 *   SITE_URL        위를 한 번만 덮고 싶을 때(CI 등). 없으면 .env 를 따른다.
 *   PRERENDER_JOBS  공고 페이지 최대 개수(기본: 전부). 디스크를 아끼고 싶을 때만.
 */
import { mkdirSync, readFileSync, writeFileSync, statSync, existsSync, readdirSync, rmSync } from 'node:fs'
import { loadEnv } from 'vite'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
// 주소 슬러그 규칙은 앱과 공유한다 — 여기서만 다르게 만들면 프리렌더한 파일을
// 앱이 만든 주소가 못 찾는다.
import { buildCompanySlugs } from '../src/utils/companySlug.js'

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..')
const DIST = join(ROOT, 'dist')
const PUBLIC = join(ROOT, 'public')

// 오리진은 배포마다 다르다. 이름을 하나로 묶어 둔다 — 예전에는 여기(SITE_URL)와
// 앱(VITE_SITE_URL)이 서로 다른 이름을 봐서, .env 한쪽만 고치면 화면은 새 도메인인데
// sitemap·canonical 은 옛 도메인을 가리키는 상태가 조용히 만들어졌다.
// vite 의 loadEnv 로 앱과 같은 .env 를 읽고, CI 에서 한 번만 덮고 싶을 때만 SITE_URL 을 쓴다.
const SITE_URL = (
  process.env.SITE_URL ||
  loadEnv(process.env.NODE_ENV || 'production', ROOT, 'VITE_').VITE_SITE_URL ||
  ''
).replace(/\/$/, '')

// 오리진을 모르면 절대 URL 을 지어내지 않는다. 틀린 도메인이 박힌 canonical 은
// 없는 것보다 나쁘다 — 검색엔진에 "정본은 저기"라고 잘못 알려주는 값이기 때문이다.
// canonical 은 상대경로로 두고(문서 주소 기준으로 해석된다), 절대 URL 이 필수인
// og:url·sitemap·robots 는 아예 만들지 않는다.
const abs = (path) => (SITE_URL ? SITE_URL + path : path)
const SITE_NAME = 'devgonggo'
const JOB_LIMIT = Number(process.env.PRERENDER_JOBS || 0) || Infinity

// ── 유틸 ────────────────────────────────────────────────────────────────
const esc = (s) =>
  String(s ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')

/** 검색결과 스니펫에 그대로 나가는 문장 — 한 줄로 눌러 담고 자른다(seo.ts 의 clip 과 같은 규칙). */
function clip(text, max = 155) {
  if (!text) return ''
  const flat = String(text).replace(/\s+/g, ' ').trim()
  return flat.length <= max ? flat : `${flat.slice(0, max - 1).trimEnd()}…`
}

function readJson(rel) {
  const p = join(PUBLIC, rel)
  if (!existsSync(p)) return null
  return JSON.parse(readFileSync(p, 'utf8'))
}

function mtime(rel) {
  const p = join(PUBLIC, rel)
  return existsSync(p) ? statSync(p).mtime.toISOString().slice(0, 10) : today
}

const today = new Date().toISOString().slice(0, 10)

// ── HTML 셸 ─────────────────────────────────────────────────────────────
const shellPath = join(DIST, 'index.html')
if (!existsSync(shellPath)) {
  console.error('[prerender] dist/index.html 이 없습니다. vite build 를 먼저 도세요.')
  process.exit(1)
}
// 첫 페이지로 dist/index.html 자신을 덮어쓰므로, 손 안 댄 셸을 따로 남겨 둔다.
// vite build 는 dist 를 통째로 비우고 다시 만들기 때문에 이 사본이 낡을 일은 없다
// (그래서 프리렌더만 다시 돌려도 항상 이번 빌드의 셸을 쓴다).
const cachePath = join(DIST, '.shell.html')
const shell = existsSync(cachePath) ? readFileSync(cachePath, 'utf8') : readFileSync(shellPath, 'utf8')
const ROOT_DIV = '<div id="root"></div>'
if (!shell.includes(ROOT_DIV)) {
  console.error('[prerender] index.html 에서 #root 를 못 찾았습니다. vite build 를 다시 도세요.')
  process.exit(1)
}
if (!existsSync(cachePath)) writeFileSync(cachePath, shell)

/**
 * 한 장을 찍는다.
 * head 태그에 data-seo 를 붙이는 이유: 브라우저에서 React 가 뜨면 seo.ts 가
 * `[data-seo]` 를 걷어내고 자기 것으로 다시 단다. 표식이 없으면 정적 메타와
 * 런타임 메타가 겹쳐 같은 태그가 두 벌씩 남는다.
 */
function page({ path, title, description, body, jsonLd, robots }) {
  const url = abs(path)
  const full = `${title} | ${SITE_NAME}`
  const desc = clip(description)
  const head = [
    `<title>${esc(full)}</title>`,
    `<link rel="canonical" href="${esc(url)}" data-seo>`,
    `<meta name="description" content="${esc(desc)}" data-seo>`,
    robots ? `<meta name="robots" content="${esc(robots)}" data-seo>` : '',
    `<meta property="og:type" content="website" data-seo>`,
    `<meta property="og:site_name" content="${SITE_NAME}" data-seo>`,
    `<meta property="og:title" content="${esc(full)}" data-seo>`,
    `<meta property="og:description" content="${esc(desc)}" data-seo>`,
    SITE_URL ? `<meta property="og:url" content="${esc(url)}" data-seo>` : '',
    `<meta property="og:locale" content="ko_KR" data-seo>`,
    `<meta name="twitter:card" content="summary" data-seo>`,
    `<meta name="twitter:title" content="${esc(full)}" data-seo>`,
    `<meta name="twitter:description" content="${esc(desc)}" data-seo>`,
    jsonLd
      ? `<script type="application/ld+json" data-seo>${JSON.stringify(jsonLd).replace(/</g, '\\u003c')}</script>`
      : '',
  ]
    .filter(Boolean)
    .join('\n    ')

  let html = shell
  // 셸의 기본 title/description 은 페이지별 것으로 대체한다(둘이 겹치면 안 된다).
  html = html.replace(/<title>[\s\S]*?<\/title>\s*/, '')
  html = html.replace(/<meta\s+name="description"[\s\S]*?\/>\s*/, '')
  // 셸에 박혀 있는 `robots: index, follow` 는 색인 제외 페이지에서 지운다.
  // 남겨 두면 한 문서에 robots 가 두 벌 생긴다 — 크롤러가 더 엄격한 쪽을 따르긴
  // 하지만, 색인 여부를 남의 우선순위 규칙에 맡길 이유가 없다.
  if (robots) html = html.replace(/<meta\s+name="robots"[\s\S]*?\/>\s*/, '')
  html = html.replace('</head>', `  ${head}\n  </head>`)
  // 정적 본문은 #root 안에 넣는다. 브라우저에서는 React 가 마운트하며 이 자리를
  // 통째로 갈아끼우므로 화면에는 영향이 없고, JS 를 안 도는 크롤러만 이걸 읽는다.
  html = html.replace(ROOT_DIV, `<div id="root">${body}</div>`)
  return html
}

let written = 0
let skipped = 0
const skippedSamples = []

// 파일 이름으로 못 쓰는 글자. 해외 보드·ATS 의 공고 번호에는 콜론이 들어간다
// (`remoteok:1135014`, `ashby:Perplexity:598e…`) — 484건. macOS·리눅스는 콜론을
// 파일 이름에 허용하지만 Windows 는 못 쓴다.
const UNSAFE_PATH = /[:*?"<>|]/

function write(path, html) {
  // 주소는 퍼센트 인코딩된 형태(/companies/%EC%BF%A0%ED%8C%A1)지만 파일은 원문 이름으로
  // 깐다 — nginx 는 요청 URI 를 디코딩한 뒤 파일을 찾기 때문이다. 인코딩된 이름으로
  // 깔면 nginx 에서만 조용히 안 잡혀 SPA 폴백으로 새고, 프리렌더가 무용지물이 된다.
  const decoded = path === '/' ? '' : decodeURIComponent(path)

  // 이름을 바꿔서 깔면 안 된다 — 파일 이름이 곧 주소라, 다듬는 순간 앱이 만드는
  // 주소와 어긋나 어차피 안 잡힌다. 그래서 그 주소만 건너뛴다. 프리렌더가 없어도
  // SPA 폴백으로 화면은 정상이고, 잃는 것은 미리보기 봇용 메타뿐이다.
  if (process.platform === 'win32' && UNSAFE_PATH.test(decoded)) {
    skipped += 1
    if (skippedSamples.length < 3) skippedSamples.push(path)
    return
  }

  const dir = join(DIST, decoded)
  mkdirSync(dir, { recursive: true })
  writeFileSync(join(dir, 'index.html'), html)
  written += 1
}

// 모든 정적 본문에 공통으로 붙는 머리 — 크롤러가 여기서 다른 탭으로 건너간다.
const NAV = `<nav><a href="/">기업별 IT 채용</a> · <a href="/jobs">개발자 채용공고</a> · <a href="/companies">기업 기술스택</a> · <a href="/blog">기술블로그</a> · <a href="/radar">기술 레이더</a> · <a href="/calendar">모집 캘린더</a> · <a href="/trend">기술 트렌드</a> · <a href="/reveng">기술 역설계</a> · <a href="/lectures">강의 노트</a> · <a href="/mindmap">커리어 마인드맵</a> · <a href="/reposts">재공고</a> · <a href="/freelance">외주·프리</a> · <a href="/hardware">PC 하드웨어</a></nav>`

const section = (h, text, max = 1200) =>
  text ? `<section><h2>${esc(h)}</h2><p>${esc(clip(text, max))}</p></section>` : ''

// ── 데이터 ──────────────────────────────────────────────────────────────
const jobs = readJson('all_jobs_enriched.json') ?? []
const stacks = readJson('company_stacks.json')
const radar = readJson('company_tech_radar.json')
const revengIndex = readJson('reveng/index.json')
const lectureIndex = readJson('lectures/index.json')
const blogs = readJson('tech_blogs.json')

const jobKey = (j) => `${j.site}-${j.pid}` // src/utils/urls.ts 의 jobKey 와 같은 규칙
// src/utils/urls.ts 의 paths.job 과 같은 규칙 — 번호를 인코딩한다. 파일은 write() 가 디코딩한 이름으로 깐다.
const jobPath = (j) => `/jobs/${j.site}-${encodeURIComponent(j.pid)}`
const openJobs = jobs.filter((j) => j.status !== 'closed')
// 같은 site-pid 가 두 번 들어오는 공고가 드물게 있다(원본 사이트의 중복 등록).
// 주소는 하나여야 하므로 먼저 나온 것만 남긴다.
const byKey = new Map()
for (const j of openJobs) if (!byKey.has(jobKey(j))) byKey.set(jobKey(j), j)
const jobPages = [...byKey.values()].slice(0, JOB_LIMIT)

// 회사 페이지에서 공고로 이어 주려면 원본 URL → 내부 주소 map 이 필요하다.
const pathByUrl = new Map(jobs.map((j) => [j.url, jobPath(j)]))

const urls = [] // sitemap 재료: { loc, lastmod, changefreq, priority }
const add = (loc, lastmod, changefreq, priority) => urls.push({ loc, lastmod, changefreq, priority })

// ── 탭(허브) 페이지 ─────────────────────────────────────────────────────
// 문구는 src/utils/urls.ts 의 TAB_SEO 와 같아야 한다.
const TAB_SEO = {
  '/': {
    title: '기업별 IT 채용 — 대기업·중견·중소, 신입·경력 개발자 공고',
    desc: '지금 모집중인 국내 IT·개발자 공고를 회사별로 묶어 규모(대기업·중견·중소)와 업종(금융·게임·제조…), 신입·경력 구간으로 나눠 봅니다.',
  },
  '/jobs': {
    title: '개발자 채용공고 모아보기',
    desc: '원티드·점핏·잡코리아·사람인·데보션과 해외 원격 보드의 개발자 채용공고를 한곳에서 기술스택·경력·직무로 걸러 봅니다.',
  },
  '/companies': {
    title: '기업 기술스택 분석',
    desc: '채용공고에서 뽑아낸 회사별 기술스택·도메인·아키텍처 분석. 어떤 회사가 무엇으로 개발하는지 공고 데이터로 확인합니다.',
  },
  '/mindmap': {
    title: '개발자 커리어 마인드맵',
    desc: '직무·기술·경력 단계를 하나의 지도로 이은 개발자 커리어 마인드맵.',
  },
  '/blog': {
    title: '기업 기술블로그 모아보기',
    desc: '국내외 기업 기술블로그 글을 기술스택·카테고리로 모으고 한국어 요약과 번역을 붙였습니다.',
  },
  '/radar': {
    title: '글로벌 IT 기업 100곳 기술 레이더',
    desc: '글로벌 IT 기업 100곳의 언어·기술스택·아키텍처·채용 전형을 정리한 기술 레이더.',
  },
  '/calendar': {
    title: '개발자 채용 모집 캘린더',
    desc: '공고 마감일과 모집 시작일을 달력으로. 언제 열리고 언제 닫히는지 한눈에 봅니다.',
  },
  '/freelance': {
    title: '외주·프리랜서 프로젝트',
    desc: 'SI/SM 상주, 외주 도급, 부업으로 할 만한 IT 프로젝트를 단가·기간·상주 여부로 모아 봅니다.',
  },
  '/freelance/rates': {
    title: '외주·프리 단가 분석',
    desc: '초급·중급·고급·특급 등급별 월 단가와, SI/SM·분야·직무에 따라 몸값이 어떻게 갈리는지 정리했습니다.',
  },
  '/reposts': {
    title: '재공고 추적',
    desc: '같은 포지션이 반복해서 다시 올라오는 공고를 추적합니다. 자주 다시 뜨는 자리가 보입니다.',
  },
  '/trend': {
    title: '개발 기술 트렌드',
    desc: '채용공고에서 언급된 기술의 비중 변화로 보는 개발 기술 트렌드와 학습 경로.',
  },
  '/lectures': {
    title: 'AI·개발 강의 노트',
    desc: 'Stanford CS229·CS336·CS25 같은 공개 강의를 끝까지 보고 정리한 노트 — 핵심 개념, 업계 흐름, 공부 순서.',
  },
  '/reveng': {
    title: '기업 기술 역설계',
    desc: '공개 자료만으로 재구성한 기업의 비즈니스 모델 → 도메인 → 기능 구현 → 시스템 연결.',
  },
  // 부품 화면은 조립·비교만 싣는다. 가격 추이(/hardware/prices)와 부품 상세는 다나와 가격을
  // 다시 싣는 화면이라 정적 HTML·sitemap 에 넣지 않고, 앱이 noindex 를 단다.
  '/hardware': {
    title: 'PC 조립 · 성능 예측',
    desc: '용도와 예산을 고르면 부품 조합과 게임 fps·로컬 AI 속도·빌드 시간 예상치를 보여 줍니다. 부품은 성능이 같으면 같은 등급으로 묶었습니다.',
  },
  '/hardware/parts': {
    title: 'PC 부품 등급·스펙 비교',
    desc: '그래픽카드·CPU·메모리·SSD·메인보드·파워·쿨러·케이스를 성능 지수로 등급을 매기고, 같은 등급 안에서 성능 1점당 가격으로 줄 세웠습니다.',
  },
  // `/wiki` 는 혼자 읽으려고 쓰는 책이다. 정적 HTML 은 만들되(직접 열었을 때
  // 빈 껍데기가 아니게) 색인은 막고 sitemap 에도 넣지 않는다. NOINDEX 목록이
  // 그 판단을 한 곳에서 한다.
  '/wiki': {
    title: '기술도서',
    desc: '혼자 읽으려고 쓰는 책.',
  },
}

/** 색인시키지 않는 허브. 링크 목록도 깔지 않는다 — 크롤러가 탈 길 자체를 안 만든다. */
const NOINDEX = new Set(['/wiki'])

// 목록 페이지의 정적 본문에는 실제 링크를 깐다. 크롤러는 이 링크를 타고 상세로
// 들어가고, 사이트맵에만 있는 주소보다 훨씬 빨리 발견된다.
const jobLinks = jobPages
  .slice(0, 300)
  .map((j) => `<li><a href="${jobPath(j)}">${esc(j.company)} — ${esc(j.title)}</a></li>`)
  .join('')

const companyList = (stacks?.companies ?? []).filter((c) => c.posting_count >= 2)
// 슬러그는 파일 전체를 넣어 만든다(앱도 같은 입력을 쓴다 — 한쪽만 걸러 넣으면 이름이
// 겹칠 때 붙는 번호가 어긋나 주소가 갈라진다).
const { byNorm: companySlug } = buildCompanySlugs((stacks?.companies ?? []).map((c) => c.norm))
const companyLinks = companyList
  .slice(0, 300)
  .map((c) => `<li><a href="/companies/${companySlug.get(c.norm)}">${esc(c.name)} 기술스택</a></li>`)
  .join('')

const radarList = radar?.companies ?? []
const radarLinks = radarList
  .map((c) => `<li><a href="/radar/${encodeURIComponent(c.key)}">${esc(c.name)} 기술스택·아키텍처</a></li>`)
  .join('')

const lectureList = lectureIndex?.items ?? []
const lectureLinks = lectureList
  .map((c) => `<li><a href="/lectures/${encodeURIComponent(c.id)}">${esc(c.title_ko)} (${esc([c.school, c.code].filter(Boolean).join(' '))})</a></li>`)
  .join('')
const revengList = revengIndex?.companies ?? []
const revengLinks = revengList
  .map((c) => `<li><a href="/reveng/${encodeURIComponent(c.slug)}">${esc(c.name)} 기술 역설계</a></li>`)
  .join('')

// 부품 허브에는 등급 설명과 분류 링크만 깐다 — 가격 숫자는 정적 HTML 에 넣지 않는다.
const hwIndex = readJson('hardware/index.json')
const hwParts = readJson('hardware/parts.json')?.parts ?? []
const hwHub = (hwIndex?.categories ?? [])
  .map((c) => {
    const names = hwParts.filter((p) => p.category === c.key).map((p) => esc(p.name)).join(', ')
    const tiers = c.tiers.map((t) => `<li>${esc(t.tier)} 등급 — ${esc(t.plain)}</li>`).join('')
    return `<section><h2><a href="/hardware/parts?cat=${c.key}">${esc(c.name)}</a></h2><p>${esc(c.why)}</p><ul>${tiers}</ul><p>${names}</p></section>`
  })
  .join('')

const HUB_LINKS = {
  '/hardware': hwHub,
  '/hardware/parts': hwHub,
  '/': `<h2>최근 채용공고</h2><ul>${jobLinks}</ul><p><a href="/jobs">전체 채용공고 목록</a></p>`,
  '/jobs': `<h2>최근 채용공고</h2><ul>${jobLinks}</ul>`,
  '/companies': `<h2>회사 목록</h2><ul>${companyLinks}</ul>`,
  '/radar': `<h2>기업 목록</h2><ul>${radarLinks}</ul>`,
  '/reveng': `<h2>역설계한 회사</h2><ul>${revengLinks}</ul>`,
  '/lectures': `<h2>정리한 강의</h2><ul>${lectureLinks}</ul>`,
}

const jobsMtime = mtime('all_jobs_enriched.json')

for (const [path, seo] of Object.entries(TAB_SEO)) {
  write(
    path,
    page({
      path,
      title: seo.title,
      description: seo.desc,
      robots: NOINDEX.has(path) ? 'noindex, nofollow' : undefined,
      body: `${NAV}<main><h1>${esc(seo.title)}</h1><p>${esc(seo.desc)}</p>${HUB_LINKS[path] ?? ''}</main>`,
      jsonLd:
        path === '/'
          ? {
              '@context': 'https://schema.org',
              '@type': 'WebSite',
              name: SITE_NAME,
              url: abs('/'),
              description: seo.desc,
            }
          : null,
    }),
  )
  if (!NOINDEX.has(path)) add(abs(path), jobsMtime, 'daily', path === '/' ? '1.0' : '0.8')
}

// ── 공고 상세 ───────────────────────────────────────────────────────────
for (const j of jobPages) {
  const path = jobPath(j)
  const url = abs(path)
  const stack = (j.tech_stack ?? []).slice(0, 12)
  const head = [j.company, j.career, j.location].filter(Boolean).join(' · ')
  const description = clip(
    `${head}${stack.length ? ` · ${stack.slice(0, 6).join(', ')}` : ''} — ${
      j.main_tasks || j.qualifications || j.full_jd || ''
    }`,
  )
  const iso = j.deadline_date && /^\d{4}-\d{2}-\d{2}/.test(j.deadline_date) ? j.deadline_date : null

  // schema.org JobPosting — 구글 채용 검색이 읽는 형식(src/utils/urls.ts 의 jobJsonLd 와 같은 모양).
  // datePosted 는 원본이 주지 않는 공고가 대부분이라 넣지 않는다. 없는 날짜를 지어내는
  // 순간 그게 곧 잘못된 구조화 데이터다.
  const posting = {
    '@type': 'JobPosting',
    title: j.title,
    description: clip([j.main_tasks, j.qualifications, j.preferences].filter(Boolean).join('\n'), 4000),
    identifier: { '@type': 'PropertyValue', name: j.site, value: j.pid },
    hiringOrganization: { '@type': 'Organization', name: j.company },
    ...(j.location
      ? {
          jobLocation: {
            '@type': 'Place',
            address: { '@type': 'PostalAddress', addressLocality: j.location, ...(j.overseas ? {} : { addressCountry: 'KR' }) },
          },
        }
      : j.overseas
        ? { jobLocationType: 'TELECOMMUTE' }
        : {}),
    ...(iso ? { validThrough: iso } : {}),
    ...(stack.length ? { skills: (j.tech_stack ?? []).join(', ') } : {}),
    ...(j.career ? { experienceRequirements: j.career } : {}),
    url,
    sameAs: j.url,
    directApply: false,
  }
  const breadcrumb = {
    '@type': 'BreadcrumbList',
    itemListElement: [
      { '@type': 'ListItem', position: 1, name: SITE_NAME, item: abs('/') },
      { '@type': 'ListItem', position: 2, name: j.company, item: url },
    ],
  }

  const body =
    `${NAV}<main><article>` +
    `<h1>${esc(j.company)} ${esc(j.title)}</h1>` +
    `<p>${esc([j.site, j.career, j.location].filter(Boolean).join(' · '))}</p>` +
    (stack.length ? `<ul>${stack.map((t) => `<li>${esc(t)}</li>`).join('')}</ul>` : '') +
    section('주요 업무', j.main_tasks) +
    section('자격 요건', j.qualifications) +
    section('우대 사항', j.preferences) +
    section('복지', j.benefits, 600) +
    (j.url ? `<p><a href="${esc(j.url)}" rel="nofollow noopener">원본 공고 보기</a></p>` : '') +
    `<p><a href="/jobs">전체 개발자 채용공고</a></p>` +
    `</article></main>`

  write(
    path,
    page({
      path,
      title: `${j.company} ${j.title}`,
      description,
      body,
      jsonLd: { '@context': 'https://schema.org', '@graph': [posting, breadcrumb] },
    }),
  )
  add(url, jobsMtime, 'weekly', '0.7')
}

// ── 회사 기술스택 ───────────────────────────────────────────────────────
const stacksMtime = mtime('company_stacks.json')
for (const c of companyList) {
  const path = `/companies/${companySlug.get(c.norm)}`
  const tech = (c.top_tech ?? []).slice(0, 15).map((t) => t.name)
  const description = clip(
    `${c.name}의 채용공고 ${c.posting_count}건에서 뽑은 기술스택: ${tech.slice(0, 8).join(', ')}. ${c.summary ?? ''}`,
  )
  const postings = (c.postings ?? [])
    .slice(0, 30)
    .map((p) => {
      const to = pathByUrl.get(p.url)
      return to ? `<li><a href="${esc(to)}">${esc(p.title)}</a></li>` : `<li>${esc(p.title)}</li>`
    })
    .join('')
  const body =
    `${NAV}<main><article>` +
    `<h1>${esc(c.name)} 기술스택</h1>` +
    `<p>${esc(clip(c.summary, 500))}</p>` +
    (tech.length ? `<h2>주요 기술</h2><ul>${tech.map((t) => `<li>${esc(t)}</li>`).join('')}</ul>` : '') +
    ((c.domains ?? []).length
      ? `<h2>도메인</h2><ul>${c.domains.slice(0, 6).map((d) => `<li>${esc(d.name)}</li>`).join('')}</ul>`
      : '') +
    (postings ? `<h2>채용공고</h2><ul>${postings}</ul>` : '') +
    `<p><a href="/companies">전체 기업 기술스택</a></p>` +
    `</article></main>`
  write(
    path,
    page({
      path,
      title: `${c.name} 기술스택·채용공고`,
      description,
      body,
      jsonLd: {
        '@context': 'https://schema.org',
        '@type': 'Organization',
        name: c.name,
        ...(c.homepage ? { url: c.homepage } : {}),
        description: clip(c.summary, 300),
        knowsAbout: tech,
      },
    }),
  )
  add(abs(path), stacksMtime, 'weekly', '0.6')
}

// ── 기술 레이더(글로벌 100곳) ───────────────────────────────────────────
const radarMtime = mtime('company_tech_radar.json')
for (const c of radarList) {
  const path = `/radar/${encodeURIComponent(c.key)}`
  const langs = (c.languages ?? []).join(', ')
  const description = clip(`${c.name}(${c.domain})의 기술스택과 아키텍처. 언어: ${langs}. ${c.summary ?? ''}`)
  const stackAll = ['backend', 'frontend', 'data', 'infra']
    .flatMap((k) => c.stack?.[k] ?? [])
    .slice(0, 30)
  const body =
    `${NAV}<main><article>` +
    `<h1>${esc(c.name)} 기술스택·아키텍처</h1>` +
    `<p>${esc(clip(c.summary, 600))}</p>` +
    (langs ? `<h2>주요 언어</h2><p>${esc(langs)}</p>` : '') +
    (stackAll.length ? `<h2>기술스택</h2><ul>${stackAll.map((t) => `<li>${esc(t)}</li>`).join('')}</ul>` : '') +
    ((c.architecture ?? []).length
      ? `<h2>아키텍처</h2><ul>${c.architecture.map((a) => `<li>${esc(a)}</li>`).join('')}</ul>`
      : '') +
    section('왜 이 언어인가', c.why_language, 800) +
    section('왜 이 아키텍처인가', c.why_architecture, 800) +
    `<p><a href="/radar">기업 100곳 기술 레이더</a></p>` +
    `</article></main>`
  write(path, page({ path, title: `${c.name} 기술스택·아키텍처`, description, body }))
  add(abs(path), radarMtime, 'monthly', '0.6')
}

// ── 기술 역설계 ─────────────────────────────────────────────────────────
for (const c of revengList) {
  const path = `/reveng/${encodeURIComponent(c.slug)}`
  const detail = readJson(`reveng/companies/${c.slug}.json`)
  const features = (detail?.features ?? []).slice(0, 20).map((f) => f.title ?? f.name).filter(Boolean)
  const description = clip(`${c.name}(${c.name_en ?? ''}) 기술 역설계 — ${c.one_liner ?? ''}`)
  const body =
    `${NAV}<main><article>` +
    `<h1>${esc(c.name)} 기술 역설계</h1>` +
    `<p>${esc(c.one_liner ?? '')}</p>` +
    section('비즈니스 모델', detail?.business_model?.summary ?? detail?.summary, 800) +
    (features.length ? `<h2>재구성한 기능</h2><ul>${features.map((f) => `<li>${esc(f)}</li>`).join('')}</ul>` : '') +
    `<p><a href="/reveng">전체 역설계 목록</a></p>` +
    `</article></main>`
  write(path, page({ path, title: `${c.name} 기술 역설계`, description, body }))
  add(abs(path), c.updated_at ?? today, 'monthly', '0.6')
}

// ── 강의 노트 ───────────────────────────────────────────────────────────
// 영상을 읽고 우리 말로 다시 쓴 노트다(대본·장면은 싣지 않는다). 요약과 챕터 제목만 정적으로 깐다.
for (const c of lectureList) {
  const path = `/lectures/${encodeURIComponent(c.id)}`
  const d = readJson(`lectures/items/${c.id}.json`)
  const who = [c.school, c.code].filter(Boolean).join(' ')
  const title = `${c.title_ko} — ${who} 강의 노트`
  const body =
    `${NAV}<main><article>` +
    `<h1>${esc(c.title_ko)}</h1><p>${esc(c.title)} · ${esc(who)}</p>` +
    `<p>${esc(c.one_line)}</p>` +
    section('요약', (d?.summary ?? []).join(' '), 1200) +
    (d?.chapters?.length ? `<h2>챕터</h2><ol>${d.chapters.map((h) => `<li>${esc(h.title)}</li>`).join('')}</ol>` : '') +
    `<p><a href="${esc(c.url)}">원본 영상</a> · <a href="/lectures">전체 강의 노트</a></p>` +
    `</article></main>`
  write(path, page({ path, title, description: clip(c.one_line), body }))
  add(abs(path), c.written_at ?? today, 'monthly', '0.6')
}

// 과목 차례(1강~N강) — 정리된 강의는 노트로, 아직인 강의는 제목만.
for (const sr of lectureIndex?.series ?? []) {
  const path = `/lectures/course/${encodeURIComponent(sr.key)}`
  const items = sr.lectures
    .map((l) => (l.done ? `<li><a href="/lectures/${encodeURIComponent(l.id)}">${l.no}. ${esc(l.title)}</a></li>` : `<li>${l.no}. ${esc(l.title)}</li>`))
    .join('')
  const body = `${NAV}<main><article><h1>${esc(sr.title)}</h1><p>${sr.total}강 중 ${sr.done}강 정리</p><ol>${items}</ol><p><a href="/lectures">전체 강의 노트</a></p></article></main>`
  write(path, page({ path, title: `${sr.title} — 강의 노트`, description: clip(`${sr.title} ${sr.total}강을 1강부터 차례대로 정리한 노트.`), body }))
  add(abs(path), today, 'weekly', '0.6')
}

// ── 책(/wiki) ───────────────────────────────────────────────────────────
// 정적 HTML 을 만들지 않는다. 혼자 읽으려고 쓰는 책이라 색인될 이유가 없고,
// 절 하나가 30KB 라 정적 본문을 두 벌로 두는 비용도 크다. 허브(`/wiki`)만
// noindex 로 찍고 나머지는 SPA 폴백에 맡긴다.

// ── 기술 역설계: 도메인 비교 문서 ──────────────────────────────────────
// 우리가 직접 쓴 글이라(남의 글 요약이 아니다) 색인 대상이다. 마크다운을 그대로
// 옮기지 않고 표식만 걷어낸 본문을 싣는다 — 크롤러가 읽는 건 글의 내용이지 서식이 아니다.
const domainDocs = readJson('reveng/domains/index.json')
for (const doc of domainDocs?.docs ?? []) {
  const md = existsSync(join(PUBLIC, `reveng/domains/${doc.file}`))
    ? readFileSync(join(PUBLIC, `reveng/domains/${doc.file}`), 'utf8')
    : ''
  const plain = md
    .replace(/^#.*$/gm, '')
    .replace(/^>\s?/gm, '')
    .replace(/[*`_#|]/g, '')
    .replace(/\[([^\]]*)\]\([^)]*\)/g, '$1')
  const path = `/reveng/docs/${encodeURIComponent(doc.slug)}`
  const body =
    `${NAV}<main><article>` +
    `<h1>${esc(doc.title)}</h1>` +
    (doc.question ? `<p>${esc(doc.question)}</p>` : '') +
    section('비교', plain, 3000) +
    `<p><a href="/reveng">기술 역설계 목록</a></p>` +
    `</article></main>`
  write(
    path,
    page({
      path,
      title: doc.title,
      description: clip(doc.question || doc.title),
      body,
      jsonLd: {
        '@context': 'https://schema.org',
        '@type': 'Article',
        headline: doc.title,
        description: clip(doc.question || doc.title),
        inLanguage: 'ko',
        isPartOf: { '@type': 'WebSite', name: SITE_NAME, url: SITE_URL },
      },
    }),
  )
  add(SITE_URL + path, domainDocs?.updated_at ?? today, 'monthly', '0.6')
}

// 기술블로그 글 상세는 남의 글을 옮겨 놓은 화면이다. 주소는 있어야 하지만(공유·뒤로가기)
// 색인은 원문이 가져가는 게 맞으므로 사이트맵에 넣지 않고 프리렌더도 하지 않는다.
// 런타임 메타는 seo.ts 가 붙인다.
const blogCount = blogs?.posts?.length ?? 0

// ── sitemap ─────────────────────────────────────────────────────────────
// sitemap 의 <loc> 과 robots 의 Sitemap: 은 규격상 절대 URL 이어야 한다. 오리진을
// 모르는 채로 찍으면 어느 도메인을 가리키는지 알 수 없는 파일이 나오므로 만들지 않는다.
// 정적 HTML 은 이미 다 찍혔고 canonical 도 상대경로로 붙어 있어, 도메인이 정해지고
// 다시 빌드하면 그때 색인 준비가 끝난다.
// 한 파일 5만 URL·10MB 제한이 있어 2만 개씩 쪼개고 인덱스로 묶는다.
const CHUNK = 20000
const chunks = []
for (let i = 0; i < urls.length; i += CHUNK) chunks.push(urls.slice(i, i + CHUNK))

// dist 는 빌드마다 지워지지 않는다. 지난 빌드의 sitemap 을 남겨 두면 도메인을 바꾼
// 뒤에도 옛 도메인을 가리키는 파일이 그대로 배포되고(조각 수가 줄면 꼬리도 남는다),
// 오리진을 지운 빌드에서는 "안 만들었다"는 말과 달리 파일이 버젓이 서빙된다.
for (const name of readdirSync(DIST)) {
  if (/^sitemap(-\d+)?\.xml$/.test(name)) rmSync(join(DIST, name))
}
if (!SITE_URL && existsSync(join(DIST, 'robots.txt'))) rmSync(join(DIST, 'robots.txt'))

const chunkFiles = SITE_URL ? chunks : []
chunkFiles.forEach((chunk, i) => {
  const xml =
    `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n` +
    chunk
      .map(
        (u) =>
          `  <url><loc>${esc(u.loc)}</loc><lastmod>${u.lastmod}</lastmod>` +
          `<changefreq>${u.changefreq}</changefreq><priority>${u.priority}</priority></url>`,
      )
      .join('\n') +
    `\n</urlset>\n`
  writeFileSync(join(DIST, `sitemap-${i + 1}.xml`), xml)
})

if (SITE_URL) {
  const index =
    `<?xml version="1.0" encoding="UTF-8"?>\n<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n` +
    chunks
      .map((_, i) => `  <sitemap><loc>${SITE_URL}/sitemap-${i + 1}.xml</loc><lastmod>${today}</lastmod></sitemap>`)
      .join('\n') +
    `\n</sitemapindex>\n`
  writeFileSync(join(DIST, 'sitemap.xml'), index)

  // robots.txt — 검색어가 붙은 목록은 같은 목록의 무한 변형이라 크롤 예산만 태운다.
  writeFileSync(
    join(DIST, 'robots.txt'),
    `User-agent: *\nAllow: /\nDisallow: /api/\nDisallow: /wiki\nDisallow: /careers\nDisallow: /me\nDisallow: /login\nDisallow: /signup\nDisallow: /*?q=\n\nSitemap: ${SITE_URL}/sitemap.xml\n`,
  )
}

if (skipped) {
  console.log(
    `[prerender] ⚠ Windows 에서 파일 이름으로 못 쓰는 주소 ${skipped}개를 건너뜁니다 ` +
      `(예: ${skippedSamples.join(', ')}).\n` +
      `[prerender]   화면은 SPA 폴백으로 정상이고, 미리보기 봇용 정적 메타만 빠집니다. ` +
      `배포용 빌드는 macOS·리눅스에서 하세요.`,
  )
}

console.log(
  `[prerender] ${written}쪽 (공고 ${jobPages.length} · 회사 ${companyList.length} · 레이더 ${radarList.length} · 역설계 ${revengList.length})\n` +
    (SITE_URL
      ? `[prerender] sitemap ${chunks.length}개 · URL ${urls.length}개 · 블로그 글 ${blogCount}건은 색인 제외\n` +
        `[prerender] 오리진 ${SITE_URL}`
      : `[prerender] 블로그 글 ${blogCount}건은 색인 제외\n` +
        `[prerender] ⚠ VITE_SITE_URL 이 없어 sitemap.xml·robots.txt 를 만들지 않았습니다.\n` +
        `[prerender]   jd-viewer/.env 에 VITE_SITE_URL=https://내도메인 을 적고 다시 빌드하세요` +
        ` (.env.example 참고).`),
)
