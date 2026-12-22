import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import { toCompanyHits, toCompanyView, toTargets } from './api'
import { GapCompanyView, TargetPicker } from './GapView'
import { COMPANY_COMPARED, COMPANY_TITLE, companyCountText, companyLineText, companyOverview, companyPillTarget, companySummary, GAP_BANNED, gapHref, gapParam, parseGap, targetOf } from './utils'

const H = (c: string) => c.repeat(16)
/** 지어낸 회사 — 백엔드 모집 중 4건(줄은 합친 것, k = 그 줄을 적은 공고 수). */
const raw = (over: Record<string, unknown> = {}) => ({
  target_id: 9,
  kind: 'company',
  status: 'ok',
  base_status: 'ok',
  company: { id: 501, name: '가나다(예시)', slug: 'ganada' },
  role: '백엔드',
  roles: [{ role: '백엔드', n: 4 }, { role: '데이터', n: 2 }, { role: '요리', n: 1 }],
  n: 4,
  n_total: 4,
  n_lines: 4,
  n_read: 4,
  as_of: '2026-12-09',
  postings: [
    { key: 'wanted-1', path: '/jobs/wanted-1', title: '서버 개발자', deadline: '2026-12-20', open: true },
    { key: 'wanted-2', path: 'https://evil.example/x', title: '바깥 주소', open: true },
  ],
  version: { id: 3, seq: 2 },
  compared: '이력서 글과 공고 글을 줄마다 비교했어요. 합격을 뜻하지 않아요.',
  lines: [
    { hash: H('a'), kind: 'required', text: 'Kafka 기반 이벤트 처리', status: 'missing', stacks_missing: ['Kafka'], k: 3, k_req: 3, k_pref: 0, postings: ['wanted-1'], learn: [{ ref: 'book:kafka', kind: 'book', title: '카프카 책', check: '명령', path: '/wiki/kafka', links: [] }],
      guide: { kind: 'stack', need: 'Kafka 개발 경험 — 이력서에 RabbitMQ 는 보이지만 Kafka 로 직접 개발한 일이 안 보여요.', draw: { lines: [{ section: 'project', text: 'RabbitMQ 로 주문 알림 큐를 만들었습니다', hits: ['RabbitMQ', '큐'] }], questions: [{ id: 'role', q: '생산자·소비자 중 어느 쪽 코드를 썼나요?', hint: '예: 주문 이벤트 소비자', frame: '{a} 구현' }] }, write: { model: 'Kafka 로 [무엇]을 개발했습니다 — 결과 [측정값].', rewrite: 'RabbitMQ 로 주문 알림 큐를 만들었습니다 — Kafka 로 [무엇]을 직접 개발 · 결과 [측정값].', from: { section: 'project', text: 'RabbitMQ 로 주문 알림 큐를 만들었습니다' }, stacks: ['Kafka'] }, study: { soft: false, steps: [{ kind: 'basics', text: 'Kafka 공식 문서', links: [] }] } } },
    { hash: H('b'), kind: 'required', text: 'Java 개발 경험', status: 'met', stacks_met: ['Java'], k: 4, k_req: 4 },
    { hash: H('c'), kind: 'preferred', text: 'Kubernetes 운영', status: 'missing', stacks_missing: ['Kubernetes'], k: 2, k_req: 0, k_pref: 2 },
  ],
  conditions: [{ hash: H('d'), kind: 'years', text: '경력 3년 이상', status: 'missing', detail: '', k: 2 }],
  gaps: [{ hash: H('a'), tier: 'req', rank: 1 }, { hash: H('c'), tier: 'pref', rank: 2 }],
  gaps_top: 5,
  projects: [{ id: 'tpl:kafka:any', source: 'template', title: 'Kafka 생산자·소비자', build: ['토픽 하나'], done_when: '결과 [측정값]', stacks: ['Kafka'], covers: [H('a')] }],
  skills: [
    { key: 'java', name: 'Java', k: 4, k_req: 4, mine: true, hash: H('1'), share: 100 },
    { key: 'kafka', name: 'Kafka', k: 3, k_req: 3, mine: false, hash: H('2'), learn: [], project: null },
    { key: 'kubernetes', name: 'Kubernetes', k: 2, k_req: 0, mine: false, hash: H('3') },
    { key: 'go', name: 'Go', k: 1, k_req: 0, mine: false, hash: H('4') },
  ],
  ideas: { status: 'off', label: 'AI 초안 · 검토 전', items: [] },
  marks: [],
  ...over,
})

describe('회사 목표 주소', () => {
  it('company:<id>|<직군> 을 읽고, 직군 전체는 비어 있거나 * 이다', () => {
    expect(parseGap('company:501|백엔드')).toEqual({ kind: 'company', companyId: 501, role: '백엔드' })
    expect(parseGap('company:501|')).toEqual({ kind: 'company', companyId: 501, role: '' })
    expect(targetOf({ kind: 'company', ref: '501|*' })).toEqual({ kind: 'company', companyId: 501, role: '' })
    for (const bad of ['company:0|백엔드', 'company:abc|', 'company:5|요리사', 'company:5', 'company:-1|']) expect(parseGap(bad)).toBeNull()
    expect(gapParam({ kind: 'company', companyId: 7, role: '데이터' })).toBe('company:7|데이터')
    expect(gapHref(3, { kind: 'company', companyId: 7, role: '' })).toBe(`/me?tab=resume&id=3&gap=${encodeURIComponent('company:7|')}`)
    expect(companyPillTarget(3, 7).href).toContain('company%3A7%7C')
    expect(companyPillTarget(null, 7).label).toBe('이력서 먼저 적기')
  })
})

describe('회사 응답 읽기', () => {
  const v = toCompanyView(raw())
  it('바깥 주소 공고·모르는 직군을 버리고 k 를 줄에 붙인다', () => {
    expect(v.postings.map((p) => p.key)).toEqual(['wanted-1'])
    expect(v.roles.map((r) => r.role)).toEqual(['백엔드', '데이터'])
    expect(v.lines.find((l) => l.hash === H('a'))).toMatchObject({ k: 3, kReq: 3, status: 'missing' })
    expect(v.conditions[0].k).toBe(2)
    expect(v.skills[0]).toMatchObject({ key: 'java', mine: true, learn: [], project: null })
  })
  it('목표 목록·회사 찾기 결과', () => {
    expect(toTargets({ targets: [{ id: 1, kind: 'company', ref: '501|*', title: 't' }] })[0].kind).toBe('company')
    expect(toCompanyHits({ companies: [{ id: 5, name: '가', open: 3 }, { id: 0, name: '나' }, { name: '다' }] })).toEqual([{ id: 5, name: '가', slug: '', norm: '', open: 3 }])
  })
})

describe('회사 숫자는 "공고 N건 중 k건" 만 — 비율 없음', () => {
  const v = toCompanyView(raw())
  it('한 문장·한눈에·줄 옆 숫자', () => {
    expect(companySummary(v)).toEqual({ lead: '가나다(예시) · 백엔드 모집 중 4건 기준 · ', strong: '자주 요구하는 것 3개 중 1개가 이력서에 보여요.' })
    const ov = companyOverview(v)
    expect(ov.open.map((s) => s.key)).toEqual(['kafka', 'kubernetes'])
    expect(ov.rest.map((s) => s.key)).toEqual(['go'])                               // 한 건만 적은 것은 접힌다
    expect(companyCountText(3, 4)).toBe('공고 4건 중 3건')
    expect(companyLineText({ k: 2, kReq: 1 }, 4)).toBe('공고 4건 중 2건 · 자격요건 1건')
    expect(companySummary({ ...v, role: null }).lead).toContain('개발 직군 모집 중')
  })
  it('그린 화면 — 직군 칩·3가지·회사 공고·접은 줄, 금지 낱말과 % 없음', () => {
    const html = renderToStaticMarkup(<GapCompanyView view={v} marks={[]} />)
    expect(html).toContain('aria-label="이 회사의 모집 중 직군"')
    expect(html).toContain('aria-pressed="true"')
    expect(html).toContain('자주 요구하는 것 3개 중 1개가 이력서에 보여요.')
    expect(html).toContain('>자격요건 2줄<')
    expect(html).toContain('>우대 1줄<')
    expect(html).toContain('이번 주 먼저 할 것 1')
    expect(html).toContain('RabbitMQ·큐 경험에서 Kafka 끄집어내기')
    expect(html).toContain('이 줄을 이렇게 바꿔 보세요')
    expect(html).toContain('RabbitMQ 로 주문 알림 큐를 만들었습니다')
    expect(html).toContain('이 회사 공고 1')
    expect(html).toContain('공고 4건 중 3건')
    expect(html).toContain('공고 4건 중 2건')                                       // 조건·기술
    expect(html).toContain(COMPANY_COMPARED)
    expect(html).not.toMatch(/\d+%/)
    expect(GAP_BANNED.test(html.replace(/합격을 뜻하지 않아요/g, ''))).toBe(false)
  })
  it('그 직군 공고가 없으면 다른 직군을 권한다', () => {
    const html = renderToStaticMarkup(<GapCompanyView view={toCompanyView(raw({ status: 'no_postings', n: 0, lines: [], skills: [], postings: [] }))} marks={[]} />)
    expect(html).toContain('지금 가나다(예시) · 백엔드 모집 중 공고가 없어요. 다른 직군을 골라 보세요.')
  })
  it('문구에 금지 낱말 없음', () => {
    for (const t of [COMPANY_TITLE, COMPANY_COMPARED, companyPillTarget(1, 1).hint, companyPillTarget(null, 1).hint]) expect(GAP_BANNED.test(t.replace(/합격을 뜻하지 않아요/g, ''))).toBe(false)
  })
})

describe('기준 고르기', () => {
  it('[이 공고 | 회사 | 직무 전체] 셋, 회사면 "다른 회사 찾기"', () => {
    const html = renderToStaticMarkup(<TargetPicker target={{ kind: 'company', companyId: 5, role: '' }} lastJob={null} onPick={() => {}} />)
    expect(html.indexOf('이 공고')).toBeLessThan(html.indexOf('회사'))
    expect(html).toContain('직무 전체')
    expect(html).toContain('다른 회사 찾기')
    expect(html).toMatch(/aria-pressed="true"[^>]*>회사</)
  })
})
