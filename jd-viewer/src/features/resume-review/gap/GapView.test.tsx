import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it, vi } from 'vitest'
import { toGapView, toMark, toRoleView, toTargets, toVerdict } from './api'
import { GapJobView, GapRoleView } from './GapView'
import { VerdictCard } from './Verdict'
import { GAP_BANNED } from './utils'

const H = (c: string) => c.repeat(16)
const IDEA = `ai:${'c'.repeat(32)}:0`
const K8S_LEARN = [
  { ref: 'docs:kubernetes', kind: 'docs', via: 'stack', title: 'Kubernetes 공식 문서', check: 'Basics 튜토리얼', links: [{ title: 'Kubernetes Basics', url: 'https://kubernetes.io/docs/tutorials/kubernetes-basics/' }] },
  { ref: 'book:kubernetes', kind: 'book', title: '쿠버네티스 입문', check: 'kubectl 이 돌려준 것', path: '/wiki/kubernetes', links: [] },
]
/** 시안 A 와 같은 모양 — 자격요건 ✓2 △1 ○2 ?1, 우대 ✓1 ○2 (지어낸 것). */
const view = (over: Record<string, unknown> = {}) =>
  toGapView({
    target_id: 5,
    status: 'ok',
    posting: { key: 'wanted-1', path: '/jobs/wanted-1', title: '서버 개발자', company: '가나다', open: true },
    version: { id: 9, seq: 3 },
    compared: '이력서 글과 공고 글을 줄마다 비교했어요. 합격을 뜻하지 않아요.',
    counts: { required: { total: 6, met: 3, missing: 2, unknown: 1 }, preferred: { total: 3, met: 1, missing: 2, unknown: 0 } },
    conditions: [{ hash: H('c'), kind: 'years', text: '경력 3년 이상', status: 'missing', detail: '공고 3년 이상 · 이력서 기간 합 2년' }],
    lines: [
      { hash: H('a'), kind: 'required', text: 'Kafka 기반 이벤트 처리', status: 'missing', stacks_missing: ['Kafka'], project: 'tpl:kafka:any', learn: [{ ref: 'book:kafka', kind: 'book', title: '카프카 책', check: '명령과 레코드', path: '/wiki/kafka', links: [] }] },
      { hash: H('1'), kind: 'required', text: 'Linux 서버 운영', status: 'missing', stacks_missing: ['Linux'] },
      { hash: H('b'), kind: 'required', text: '대용량 트래픽 경험', status: 'unknown' },
      { hash: H('7'), kind: 'required', text: 'Redis 캐시 설계', status: 'met', stacks_met: ['Redis'], evidence_only: true },
      { hash: H('e'), kind: 'required', text: 'Java 개발 경험', status: 'met', stacks_met: ['Java'], quote: { section: 'project', text: '정산 API 를 Java 로 만들었습니다' } },
      { hash: H('f'), kind: 'required', text: 'MySQL 튜닝', status: 'met', stacks_met: ['MySQL'] },
      { hash: H('d'), kind: 'preferred', text: 'Docker, Kubernetes 운영', status: 'missing', partial: true, stacks_met: ['Docker'], stacks_missing: ['Kubernetes'], learn: K8S_LEARN },
      { hash: H('2'), kind: 'preferred', text: 'Elasticsearch 튜닝', status: 'missing', stacks_missing: ['Elasticsearch'], no_material: true },
      { hash: H('3'), kind: 'preferred', text: 'JPA 활용', status: 'met', stacks_met: ['JPA'] },
    ],
    gaps: [
      { hash: H('a'), tier: 'req', rank: 1 },
      { hash: H('1'), tier: 'req', rank: 2 },
      { hash: H('7'), tier: 'evidence', rank: 3 },
      { hash: H('d'), tier: 'pref', rank: 4 },
      { hash: H('2'), tier: 'pref', rank: 5 },
    ],
    projects: [{ id: 'tpl:kafka:any', source: 'template', title: 'Kafka 생산자·소비자', build: ['토픽 하나'], done_when: '결과 [측정값]', stacks: ['Kafka'], covers: [H('a')] }],
    ideas: { status: 'done', label: 'AI 초안 · 검토 전', items: [{ id: IDEA, title: 'Kafka 로 받아 리눅스에서 도는 정산 소비자', covers: [H('a'), H('1')], build: ['토픽 하나', 'systemd 로 띄우기'], evidence: ['README 장애 절'], done_when: '빠진 이벤트 [측정값]건', stacks: ['Kafka', 'Linux'], size_days: 3, grade: null }] },
    chip_only: ['Redis'],
    marks: [],
    ...over,
  })

const strip = (html: string) => html.replace(/합격을 뜻하지 않아요/g, '')
  .replace(/(<strong data-coverage="(?:필수 요건|우대 사항)"[^>]*>)\d+%<\/strong>/g, '$1</strong>')
const count = (html: string, s: string) => html.split(s).length - 1

/** 줄 길잡이(서버 line_guide 모양) — 지어낸 것. */
const gd = (over: Record<string, unknown> = {}) => ({
  ver: 'lg1',
  kind: 'stack',
  need: 'Linux 운영 경험 — 이력서에 Docker·Nginx 는 보이지만 Linux 에서 직접 운영한 일이 안 보여요.',
  proof: null,
  draw: {
    lines: [{ section: 'career', text: 'Docker 와 Nginx 로 결제 서버를 배포하고 운영했습니다', hits: ['Docker', 'Nginx', '배포'] }],
    questions: [
      { id: 'os', q: '그 배포는 어느 OS 서버였나요?', hint: '예: Ubuntu, Amazon Linux', frame: '{a} 서버에서' },
      { id: 'incident', q: '장애가 났을 때 무엇으로 원인을 찾았나요?', hint: '예: journalctl, top', frame: '장애 때 {a} 로 원인 확인' },
    ],
  },
  write: {
    model: 'Linux 에서 [무엇]을 운영했습니다 — 운영 기간 [측정값] · 장애 대응 [측정값]건.',
    rewrite: 'Docker 와 Nginx 로 결제 서버를 배포하고 운영했습니다 — Linux 에서 [무엇]을 직접 운영 · 운영 기간 [측정값] · 장애 대응 [측정값]건.',
    from: { section: 'career', text: 'Docker 와 Nginx 로 결제 서버를 배포하고 운영했습니다' },
    stacks: ['Linux'],
  },
  study: {
    soft: false,
    steps: [
      { kind: 'basics', ref: 'docs:linux', text: 'Linux 공식 문서 — man 페이지부터', links: [{ title: 'Linux man-pages', url: 'https://man7.org/linux/man-pages/index.html' }, { title: 'bad', url: 'javascript:alert(1)' }] },
      { kind: 'hands', ref: 'tpl:linux', text: '리눅스 서버 한 대에 서비스를 올리고 장애 하나를 직접 찾아 고치기', links: [] },
      { kind: 'check', text: '서비스가 멈췄을 때 어디부터 보나요?', links: [] },
    ],
  },
  ai: null,
  ...over,
})
const LINE_AI = `ai:${'d'.repeat(32)}:1`
const guidedView = (over: Record<string, unknown> = {}) => {
  const v = view(over)
  return v
}
const gv = () =>
  guidedView({
    lines: [
      { hash: H('a'), kind: 'required', text: 'Kafka 기반 이벤트 처리', status: 'missing', stacks_missing: ['Kafka'], project: 'tpl:kafka:any', learn: [{ ref: 'book:kafka', kind: 'book', title: '카프카 책', check: '명령과 레코드', path: '/wiki/kafka', links: [] }],
        guide: gd({ need: 'Kafka 로 직접 개발한 일 — 이력서에 Kafka 가 안 보여요.', draw: { lines: [], questions: [{ id: 'role', q: '생산자·소비자 중 어느 쪽 코드를 썼나요?', hint: '예: 주문 이벤트 소비자', frame: '{a} 구현' }] }, write: { model: 'Kafka 로 [무엇]을 개발했습니다 — 결과 [측정값].', rewrite: null, from: null, stacks: ['Kafka'] },
          ai: { id: LINE_AI, label: 'AI 초안 · 검토 전', questions: ['메시지가 두 번 온 적이 있나요?'], study: ['Quickstart 로 띄워 보기', '소비자 다시 띄워 오프셋 보기'], sentence: 'Kafka 로 [무엇] 이벤트를 처리해 [측정값]건을 다뤘습니다.', grade: null } }) },
      { hash: H('1'), kind: 'required', text: 'Linux 서버 운영', status: 'missing', stacks_missing: ['Linux'], guide: gd() },
      { hash: H('b'), kind: 'required', text: '대용량 트래픽 경험', status: 'unknown', guide: gd({ kind: 'plain', need: "기술 이름이 없는 줄이라 이력서 글과 낱말이 겹치지 않았어요. 이력서에 '다룬 양(초당 요청·하루 데이터 크기)과 기간' 같은 사실이 있으면 견줄 수 있어요.", draw: { lines: [], questions: [{ id: 'scope', q: '그때 다룬 양이나 범위는 어느 정도였나요?', hint: '예: 하루 요청 [측정값]건', frame: '{a}' }] } }) },
      { hash: H('7'), kind: 'required', text: 'Redis 캐시 설계', status: 'met', stacks_met: ['Redis'], evidence_only: true, guide: gd({ need: 'Redis 를 실제로 쓴 일 한 줄 — 기술 칸에는 있지만 경력·프로젝트 줄에 쓴 곳이 안 보여요.', draw: { lines: [], questions: [{ id: 'use', q: '무엇을 Redis 에 두었나요?', hint: '예: 조회 캐시', frame: '{a}' }] } }) },
      { hash: H('e'), kind: 'required', text: 'Java 개발 경험', status: 'met', stacks_met: ['Java'], quote: { section: 'project', text: '정산 API 를 Java 로 만들었습니다' }, guide: gd({ need: '이미 근거가 있어요 — 아래 내 이력서 줄이 이 공고 줄을 보여 줘요.', proof: { section: 'project', text: '정산 API 를 Java 로 만들었습니다' }, draw: { lines: [], questions: [] }, write: null, study: { soft: false, steps: [] } }) },
      { hash: H('f'), kind: 'required', text: 'MySQL 튜닝', status: 'met', stacks_met: ['MySQL'] },
      { hash: H('d'), kind: 'preferred', text: 'Docker, Kubernetes 운영', status: 'missing', partial: true, stacks_met: ['Docker'], stacks_missing: ['Kubernetes'], learn: K8S_LEARN, guide: gd({ need: 'Kubernetes 를 실제로 다룬 일 한 줄 — Docker 는 보이지만 Kubernetes 는 이력서에 안 보여요.', draw: { lines: [], questions: [] } }) },
      { hash: H('2'), kind: 'preferred', text: 'Elasticsearch 튜닝', status: 'missing', stacks_missing: ['Elasticsearch'], no_material: true },
      { hash: H('3'), kind: 'preferred', text: 'JPA 활용', status: 'met', stacks_met: ['JPA'] },
    ],
    line_ai: { status: 'done', label: 'AI 초안 · 검토 전' },
  })

const at = (html: string, s: string) => {
  const i = html.indexOf(s)
  expect(i, s).toBeGreaterThanOrEqual(0)
  return i
}
const rowOf = (html: string, hash: string) => {
  const i = at(html, `id="gap-line-${hash}"`)
  const j = html.indexOf('id="gap-line-', i + 10)
  return html.slice(i, j < 0 ? undefined : j)
}

describe('VerdictCard · 판정 보류', () => {
  it('사유가 하나도 없으면 자격요건과 기술을 모두 못 읽었다고 분명히 쓰고 원문 대조로 보낸다', () => {
    const v = toVerdict({ band: 'none', label: '판정 보류', score: null, required: { total: 0, met: 0, thin: 0, weak: 0 }, roles: {}, reasons: [], excluded: [], basis: '', ver: 'v3' })!
    const h = renderToStaticMarkup(<VerdictCard verdict={v} />)
    expect(h).toContain('이 공고는 자격요건과 기술 목록을 모두 읽지 못했어요.')
    expect(h).toContain('공고 보기')
    expect(h).toContain('읽은 필수 요건 없음')
    expect(h).not.toContain('서류 준비 점수')
  })
})

describe('GapJobView · 자격요건·우대 줄이 뼈대(줄 길잡이)', () => {
  const html = renderToStaticMarkup(<GapJobView view={gv()} marks={[]} />)
  it('첫 화면: 분모가 있는 한 문장 + 줄 상태 막대, 둘째 줄은 줄 길잡이 안내', () => {
    expect(html).toContain('자격요건 6줄 중 ')
    expect(html).toContain('2줄은 근거가 이미 보여요.')
    expect(html).toContain('아래 줄마다 필요한 것과 끄집어낼 것을 짚었어요 · 이번 주에는 3가지부터.')
    expect(html).toContain('aria-label="자격요건 6줄: 근거 있음 2, 근거 약함 1, 안 보임 2, 확인 못함 1"')
    expect(count(html, '합격을 뜻하지 않아요')).toBe(1)
  })
  it('두 칸 — 자격요건 N줄 → 우대 N줄, 칸 안은 ○·△ → ? → ✓', () => {
    const req = at(html, '>자격요건 6줄<')
    const pref = at(html, '>우대 3줄<')
    expect(pref).toBeGreaterThan(req)
    expect(html).toContain('○ 안 보임 2 · △ 근거 약함 1 · ? 확인 못함 1 · ✓ 근거 있음 2')
    expect(at(html, 'Linux 서버 운영')).toBeLessThan(at(html, '대용량 트래픽 경험'))
    expect(at(html, '대용량 트래픽 경험')).toBeLessThan(at(html, 'Java 개발 경험'))
    expect(at(html, 'Java 개발 경험')).toBeLessThan(pref)
  })
  it('할 일이 있는 첫 줄만 펼친 채, 나머지는 접힌 채, ✓ 는 증명하는 내 줄을 바로 보인다', () => {
    expect(rowOf(html, H('a'))).toContain('<details open=""')
    expect(rowOf(html, H('1'))).not.toContain('<details open=""')
    expect(rowOf(html, H('7'))).not.toContain('<details open=""')
    expect(rowOf(html, H('b'))).not.toContain('<details open=""')
    const met = rowOf(html, H('e'))
    expect(met).not.toContain('<details open')
    expect(met).toContain('근거 문장 보기')                                        // 폰에서는 인용을 접는다
    expect(met).toContain('정산 API 를 Java 로 만들었습니다')
    expect(met).toContain('이미 근거가 있어요')
  })
  it('인용이 안 보이는 △ 줄과 같은 문장이어도 ✓ 줄은 인용을 그대로 보인다', () => {
    const v = gv()
    const e = v.lines.find((l) => l.hash === H('e'))!
    const lines = v.lines.map((l) => (l.hash === H('b') ? { ...l, status: 'met' as const, evidenceOnly: true, quote: e.quote } : l))
    const h = renderToStaticMarkup(<GapJobView view={{ ...v, lines }} marks={[]} />)
    expect(rowOf(h, H('e'))).toContain('정산 API 를 Java 로 만들었습니다')
    expect(rowOf(h, H('e'))).not.toContain('위와 같은 경력 문장')
  })
  it("'↑ 위와 같은' 은 바로 위 ✓ 줄이 같은 인용일 때만 — A(X)·B(Y)·C(X) 의 C 는 문장을 다시 보인다", () => {
    const v = gv()
    const e = v.lines.find((l) => l.hash === H('e'))!
    const met = (h: string, text: string) => ({ ...e, hash: H(h), text: `요건 ${h}`, quote: { section: 'career' as const, text } })
    const lines = [...v.lines.filter((l) => l.kind !== 'required'), met('x', '문장 X'), met('y', '문장 Y'), met('z', '문장 X'), met('w', '문장 X')]
    const h = renderToStaticMarkup(<GapJobView view={{ ...v, lines }} marks={[]} />)
    expect(rowOf(h, H('z'))).not.toContain('위와 같은 경력 문장')
    expect(rowOf(h, H('z'))).toContain('문장 X')
    expect(rowOf(h, H('w'))).toContain('위와 같은 경력 문장')
    expect(rowOf(h, H('w'))).toContain('근거 문장 보기')                              // 폰에서는 자기 인용을 접어서 보인다
  })
  it('○ 줄의 블록 순서: 필요한 것 → 내 경험에서 끄집어내기 → 이력서에 쓰는 법 → 경험이 없다면(접힘)', () => {
    const r = rowOf(html, H('1'))
    const a = at(r, '>필요한 것<')
    const b = at(r, '>내 경험에서 끄집어내기<')
    const c = at(r, '>이력서에 쓰는 법<')
    const d = at(r, '경험이 없다면')
    expect(a < b && b < c && c < d).toBe(true)
    expect(r).toContain('이력서에 Docker·Nginx 는 보이지만 Linux 에서 직접 운영한 일이 안 보여요.')
    expect(r).toContain('Docker 와 Nginx 로 결제 서버를 배포하고 운영했습니다')                 // 가까운 내 줄(인용)
    expect(r).toContain('겹친 것: Docker · Nginx · 배포')
    expect(r).toContain('그 배포는 어느 OS 서버였나요?')
    expect(r).toContain('placeholder="예: Ubuntu, Amazon Linux"')
    expect(r).toContain('이 줄을 이렇게 바꿔 보세요')
    expect(r).toContain('— Linux 에서 [무엇]을 직접 운영 · 운영 기간 [측정값] · 장애 대응 [측정값]건.')
    expect(r).toContain('>이력서에 넣기<')
    expect(r).toContain('답은 이 화면과 이력서 쓰기 폼에만 있어요')
    expect(r).toMatch(/<details class="group"><summary[^>]*>.*경험이 없다면/)                    // 공부는 접혀 있다
    expect(r).toContain('손으로 해 보기')
    expect(r).toContain('href="https://man7.org/linux/man-pages/index.html"')
    expect(r).not.toContain('javascript:')
  })
  it('가까운 줄이 없는 줄은 본보기 문장, AI 초안은 라벨·판정과 함께', () => {
    const r = rowOf(html, H('a'))
    expect(r).toContain('가까운 줄이 아직 안 보여요')
    expect(r).toContain('이렇게 써 볼 수 있어요')
    expect(r).toContain('Kafka 로 [무엇]을 개발했습니다 — 결과 [측정값].')
    expect(r).toContain('AI 초안 · 검토 전')
    expect(r).toContain('메시지가 두 번 온 적이 있나요?')
    expect(r).toContain('Kafka 로 [무엇] 이벤트를 처리해 [측정값]건을 다뤘습니다.')
    expect(r).toContain('Kafka 로 받아 리눅스에서 도는 정산 소비자')                             // 그 줄을 덮는 프로젝트(경험이 없다면 칸)
    expect(r).toMatch(/aria-pressed="false"[^>]*>쓸만해요/)
  })
  it('이번 주 먼저 할 것 — 끄집어내기 줄 먼저, 줄로 가는 링크만(내용은 줄에)', () => {
    const w = html.slice(at(html, 'id="gap-week"'), at(html, 'id="gap-sec-required"'))
    expect(w).toContain('이번 주 먼저 할 것 3')
    const items = [...w.matchAll(/href="#gap-line-([0-9a-f]{16})"/g)].map((m) => m[1])
    expect(items).toEqual([H('1'), H('7'), H('a')])
    expect(w).toContain('Docker·Nginx 경험에서 Linux 끄집어내기')
    expect(w).toContain('Redis로 한 일을 경력·프로젝트 줄에 한 줄로')
    expect(w).toContain('>만들기<')
    expect(w).not.toContain('그 배포는 어느 OS 서버였나요?')                                       // 요약에는 내용이 없다
  })
  it('옆 칸: 지원 조건 · 내 표시(다른 공고)', () => {
    const others = toTargets({ targets: [{ id: 9, kind: 'job', ref: 'wanted-9', title: '라마바 · 백엔드', doing: 2, done: 1, marks: 3 }] })
    const h = renderToStaticMarkup(<GapJobView view={gv()} marks={[]} others={others} onOther={() => {}} />)
    expect(h).toContain('지원 조건')
    expect(h).toContain('공고 3년 이상 · 이력서 기간 합 2년')
    expect(h).toContain('<span class="sr-only">이력서에 안 보임: </span>경력 3년 이상')
    expect(h).toContain('하는 중 0 · 끝냄 0 · 다른 공고 1곳에도 표시가 있어요')
    expect(h).toContain('공고 기술 목록에만 있어요: Redis')
  })
  it('옛 응답(길잡이 없음)도 줄을 그린다', () => {
    const h = renderToStaticMarkup(<GapJobView view={view()} marks={[]} />)
    expect(rowOf(h, H('2'))).toContain('Elasticsearch — 이력서에 안 보여요')
    expect(h).toContain('>자격요건 6줄<')
  })
  it('요건별 근거 비율 외에 점수·%와 금지 낱말 없음', () => {
    expect(html.replaceAll('aria-[invalid=true]:border-[#c0392b]', '')).not.toMatch(/#c0392b|text-red|bg-red/)    // 입력 칸의 오류 테두리(쓰기 폼과 같은 칸)만 빼고
    expect(GAP_BANNED.test(strip(html))).toBe(false)
  })
})

describe('줄 표시(할 것·하는 중·끝냄)는 줄에', () => {
  it('하는 중이면 줄 머리에 보이고 단추는 끝냈어요', () => {
    const m = toMark({ line_hash: H('1'), line_kind: 'required', item_kind: 'line', item_ref: 'guide', status: 'doing' })!
    const html = renderToStaticMarkup(<GapJobView view={gv()} marks={[m]} />)
    const r = rowOf(html, H('1'))
    expect(r).toContain('>안 보임<')
    expect(r).toContain('>하는 중<')
    expect(r).toContain('>끝냈어요<')
  })
  it('끝냄이면 이번 주 요약에서 빠지고 되돌리기가 보인다', () => {
    const m = toMark({ line_hash: H('1'), line_kind: 'required', item_kind: 'line', item_ref: 'guide', status: 'done' })!
    const html = renderToStaticMarkup(<GapJobView view={gv()} marks={[m]} />)
    const w = html.slice(at(html, 'id="gap-week"'), at(html, 'id="gap-sec-required"'))
    expect(w).not.toContain(`#gap-line-${H('1')}`)
    expect(rowOf(html, H('1'))).toContain('할 것으로 되돌리기')
  })
})

describe('이 공고에 지원했어요', () => {
  it('판정 밑 단추 — 기록이 없으면 단추, 있으면 남긴 날과 지원 기록 안내', () => {
    const v = gv()
    if (!v.verdict) return
    const none = renderToStaticMarkup(<GapJobView view={v} marks={[]} onApply={async () => null} />)
    expect(none).toContain('이 공고에 지원했어요')
    expect(renderToStaticMarkup(<GapJobView view={v} marks={[]} />)).not.toContain('이 공고에 지원했어요')   // 누를 길이 없으면 안 보인다
    const done = renderToStaticMarkup(<GapJobView view={{ ...v, application: { id: 3, stage: 'applied', appliedOn: '2026-12-16', fitBand: 'mid' } }} marks={[]} onApply={async () => null} />)
    expect(done).toContain('지원 기록에 남겼어요 (2026-12-16)')
    expect(done).not.toContain('이 공고에 지원했어요')
    expect(GAP_BANNED.test(strip(none + done))).toBe(false)
  })
})

describe('그 밖의 상태', () => {
  it('내려간 공고는 남은 표시 개수만', () => {
    const v = toGapView({ status: 'gone', posting: { key: 'wanted-1', title: '옛 공고' } })
    const m = toMark({ line_hash: H('a'), item_kind: 'learn', item_ref: 'book:kafka', status: 'doing' })!
    const html = renderToStaticMarkup(<GapJobView view={v} marks={[m]} />)
    expect(html).toContain('내려갔어요')
    expect(html).toContain('1개')
  })
  it('안 보이는 줄이 없으면 합격 낱말 없이 말하고 이번 주 요약이 없다', () => {
    const v = view({ status: 'none_missing', lines: [{ hash: H('e'), kind: 'required', text: 'Java', status: 'met' }, { hash: H('b'), kind: 'required', text: '협업', status: 'unknown' }], projects: [], gaps: [], ideas: { status: 'off', items: [] } })
    const html = renderToStaticMarkup(<GapJobView view={v} marks={[]} />)
    expect(html).toContain('확인할 수 있는 줄은 모두 이력서에 보여요 · 확인 못한 줄 1개')
    expect(html).not.toContain('이번 주 먼저 할 것')
    expect(GAP_BANNED.test(strip(html))).toBe(false)
  })
  it('공고 글·내 이력서 줄의 마크업은 글자로만 그린다', () => {
    const v = view({ lines: [{ hash: H('a'), kind: 'required', text: '<img src=x onerror=alert(1)>', status: 'missing', guide: gd({ draw: { lines: [{ section: 'career', text: '<script>x</script>', hits: [] }], questions: [] } }) }] })
    const h = renderToStaticMarkup(<GapJobView view={v} marks={[]} />)
    expect(h).not.toContain('<img')
    expect(h).not.toContain('<script>')
  })
})

describe('GapRoleView · 같은 A 언어', () => {
  const sk = (key: string, n: number, mine: boolean, extra: Record<string, unknown> = {}) => ({ key, name: key.toUpperCase(), n, n_req: Math.round(n / 2), n_chip: n, companies: n - 5, share: Math.round((100 * n) / 412), share_req: 10, share_chip: 20, mine, hash: mine ? '' : (key + 'x'.repeat(16)).slice(0, 16).replace(/[^0-9a-f]/g, 'b'), ...extra })
  const kHash = 'kafka'.padEnd(16, 'x').replace(/[^0-9a-f]/g, 'b')
  const skills = [
    sk('java', 301, true),
    sk('kafka', 121, false, { learn: [{ ref: 'docs:kafka', kind: 'docs', title: 'Apache Kafka 공식 문서', check: 'Quickstart', links: [] }], project: { id: 'tpl:kafka:any', source: 'template', title: 'Kafka 생산자·소비자', build: ['토픽 하나'], done_when: '[측정값]', stacks: ['Kafka'], covers: [kHash] } }),
    sk('aws', 118, false, { learn: [{ ref: 'docs:aws', kind: 'docs', title: 'AWS 공식 문서', check: 'EC2', links: [] }] }),
    ...Array.from({ length: 13 }, (_, i) => sk(`s${i}`, 100 - i, i % 2 === 0)),
  ]
  const rv = toRoleView({ role: '백엔드', career: '1-2년', status: 'ok', n: 412, n_lines: 380, n_chips: 400, n_unknown_career: 55, as_of: '2026-12-09', skills })
  it('한 문장 요약 + 3가지 계획 + 짧은 한눈에(앞 12개, 나머지 접힘)', () => {
    const html = renderToStaticMarkup(<GapRoleView view={rv} />)
    expect(html).toContain('백엔드 · 1-2년 모집 중 412건 기준 · 자주 찾는 기술 12개 중')
    expect(html).toContain('12-09 기준')
    expect(html).toContain('먼저 하면 좋은 2가지')
    expect(html).toContain('Kafka 생산자·소비자')
    expect(html).toContain('AWS 익히기')
    expect(html).toContain('나머지 4개')
    expect(html).toContain('121건(29%)')
    expect(html).toContain('경력 구간을 모르는 공고 55건은 뺐어요')
    expect(html).not.toContain('width:')                                         // 막대 길이는 비율 글자 없이
    expect(GAP_BANNED.test(strip(html).replace(/\(\d+%\)/g, ''))).toBe(false)   // %는 직무 숫자에만
  })
  it('○ 기술을 누르면 그 밑에 숫자와 다음 한 걸음이 열린다', () => {
    const html = renderToStaticMarkup(<GapRoleView view={rv} selected={kHash} />)
    expect(html).toContain(`id="gap-skill-${kHash}"`)
    expect(html).toContain('모집 중 412건 중 121건(29%) · 회사 116곳')
    expect(html).toContain('자격요건 줄에 적은 공고: 줄을 읽은 380건 중 61건(10%)')
    expect(html).toContain('먼저 하면 좋은 1번 카드에 있어요')
  })
  it('30건 미만: 비율 없이, 10건 미만: 숨김', () => {
    const few = renderToStaticMarkup(<GapRoleView view={toRoleView({ role: '백엔드', career: '8년+', status: 'few', n: 18, skills })} />)
    expect(few).not.toContain('%')
    expect(few).toContain('비율은 빼고 건수만')
    const hid = renderToStaticMarkup(<GapRoleView view={toRoleView({ role: '게임', career: '8년+', status: 'hidden', n: 4, skills })} />)
    expect(hid).toContain('공고가 적어 견주지 않아요')
    expect(hid).not.toContain('JAVA')
  })
})

describe('불러오기 실패', () => {
  it('404·401·403 은 꺼짐, 그 밖(200 인데 JSON 아님 포함)은 다시 견주기', async () => {
    const { GapError } = await import('./api')
    const { loadFailure, markErrorText } = await import('./utils')
    expect(loadFailure(new GapError(404, 'not_found')).off).toBe(true)
    expect(loadFailure(new GapError(502, 'bad_response'))).toEqual({ error: '불러오지 못했어요.', off: false })
    expect(markErrorText(new GapError(400, 'mark_limit'))).toContain('100개')
  })
})

describe('실험실 예시(mock) — 줄 길잡이가 그려진다', () => {
  it('지어낸 공고·회사 응답에 길잡이가 있고 금지 낱말이 없다', async () => {
    vi.stubGlobal('window', { setTimeout: (f: () => void) => setTimeout(f, 0), location: { search: '' } })
    const { mockGap } = await import('../mock')
    const job = toGapView(await mockGap.view('wanted-123'))
    vi.unstubAllGlobals()
    const linux = job.lines.find((l) => l.text === 'Linux 서버 운영 경험')!
    expect(linux.guide?.near[0].text).toContain('Docker 와 Nginx')
    expect(job.lines.find((l) => l.hash === linux.hash)?.guide?.questions.some((q) => q.q === '그 배포는 어느 OS 서버였나요?')).toBe(true)
    expect(job.lines.some((l) => l.guide?.ai)).toBe(true)
    expect(job.verdict?.band).toBe('mid')                                 // 실험실에서 '지원했어요' 단추까지 보이게
    // 판정 카드는 '통과·탈락 가능성' 같은 서버 판정 말을 일부러 쓴다 — 금지 낱말은 줄 길잡이 화면에만 건다
    const html = renderToStaticMarkup(<GapJobView view={{ ...job, verdict: null }} marks={[]} />)
    expect(html).toContain('이번 주 먼저 할 것')
    expect(GAP_BANNED.test(strip(html))).toBe(false)
  })
})
