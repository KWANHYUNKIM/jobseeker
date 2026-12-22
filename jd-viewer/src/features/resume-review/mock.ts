/**
 * 개발 전용 목(mock) — 서버 없이 화면 상태를 눈으로 확인하려고 만든 **지어낸 예시**다.
 * `import.meta.env.DEV` 이고 주소에 `?mockReview=1` 이 있을 때만 `api.ts` 가 이 파일을 (그때) 불러온다.
 * 운영 빌드에는 들어가지 않는다. 기본은 꺼져 있다.
 *
 * 인물·회사·숫자는 전부 꾸민 것이다(시안의 '예시' 인물). 진짜 회원의 글은 한 글자도 없다.
 * 상태 고르기: `&mockState=` empty · queued · waiting · running · failed · refused · limit · partial · stale · narrowed · gated
 *   자동 저장: draft(이어 쓸 초안이 있다) · draftfail(자동 저장이 늘 실패) · draftconflict(첫 자동 저장이 409)
 *   빈칸 화면(&gap=job:wanted-123 · role:백엔드|1-2년 · company:501|백엔드): gapcoempty(회사의 그 직군 공고 없음) · gapnone(안 보이는 줄 없음) · gapclosed(마감한 공고) · gapfew(직무 공고 30건 미만) · gapwait(AI 초안 만드는 중)
 *     — 공고 키 wanted-404 는 '내려간 공고'.
 * 진행은 시간이 아니라 **묻는 횟수**로 한 칸씩 나아간다(서버가 단계를 알려 주는 것을 흉내 낸다).
 */
import {
  ReviewError,
  type Compose,
  type Consents,
  type Draft,
  type DraftTarget,
  type ItemKind,
  type JobStatus,
  type JobStep,
  type Quota,
  type Reaction,
  type ResumeDetail,
  type ReviewApi,
  type ReviewItem,
  type ReviewJob,
  type VersionBody,
} from './api'
import { josa } from './gap/utils'
import { charCount, totalChars, type SectionKey, type Sections } from './utils/sections'
import { mockAiCheck } from './mockAiCheck'

const state = typeof window === 'undefined' ? '' : (new URLSearchParams(window.location.search).get('mockState') ?? '')

// 새 입력 폼(칸 나눈 한 페이지)이 만드는 글 모양 — '새 버전 쓰기'를 열면 블록으로 다시 채워진다.
const SAMPLE: Sections = {
  intro: '2년 차 백엔드 개발자입니다.\n결제와 정산 서버를 Java와 Spring Boot로 개발했습니다.\n열정적으로 배우고 책임감 있게 일합니다.',
  career:
    "루프페이 · 결제플랫폼팀 · 백엔드 개발자 · 2024.03 ~ 재직 중\n- 결제 서버 개발을 담당했습니다.\n- Redis 캐시를 도입해 조회 속도를 개선했습니다.\n- 정산 배치 작업을 했습니다.\n- 가맹점 문의에 쓰는 관리자 화면 API를 만들었습니다.\n- 사이드 프로젝트 '모아장부' 백엔드 개발 (4인)",
  project: '가맹점 정산 조회 개편 · 2025.02 ~ 2025.06 · 4명 · 백엔드\n기술: Java, Spring Boot, MySQL\n- 가맹점 정산 조회 API를 개발했습니다.\n- MySQL 인덱스를 추가해 느린 쿼리를 개선했습니다.\n- 테스트 코드를 작성했습니다.',
  skill: '언어: Java\n프레임워크: Spring Boot, JPA\nDB·캐시: MySQL, Redis\n인프라·도구: Docker, Git\nAWS 사용 경험 있음',
  edu: '한빛대학교 · 컴퓨터공학과 · 2020.03 ~ 2024.02 · 졸업\n자격증: 정보처리기사 (2023.11)',
}
const CONTACT = '이름: 김서준(예시)\n전화: 010-0000-0000\n이메일: seojun.dev@example.com'

const WORDING: Record<string, string> = {
  resume_notice: '내 이력서와 AI 점검 안내 (목 화면의 예시 문구)\n· 적은 글은 저장해 두고 AI 점검에 써요.\n· 연락처 칸은 AI에 보내지 않아요.\n· 이력서를 지우면 글과 점검 결과가 함께 지워져요.',
  improve: '(선택) 내 반응을 AI 점검을 고치는 데 써도 좋습니다. (예시 문구)\n· 동의하지 않아도 기능은 똑같이 쓸 수 있습니다.',
  gold_text: '(선택) 내 이력서 글을 AI 점검의 품질 시험에 써도 좋습니다. (예시 문구)\n· 동의하지 않아도 기능은 똑같이 쓸 수 있습니다.',
}

type Version = VersionBody
type MockResume = { id: number; title: string; url: string | null; versions: Version[] }
type MockJob = ReviewJob & { resume_id: number; polls: number }

const iso = (d: string) => `${d}:00+09:00`
let nextVersionId = 100
let nextJobId = 500
let nextItemId = 1000
const active: Record<string, boolean> = { resume_notice: state !== 'empty', improve: false, gold_text: false }

function version(seq: number, sections: Sections, contact: string, at: string): Version {
  return { id: nextVersionId++, seq, char_count: totalChars(sections), created_at: iso(at), sections, contact }
}

function item(section: SectionKey, kind: ItemKind, quote: string, reason: string, suggestion: string, text = SAMPLE[section]): ReviewItem {
  const at = quote ? text.indexOf(quote) : -1
  const start = at < 0 ? 0 : charCount(text.slice(0, at))
  return { id: nextItemId++, seq: 0, section, kind, severity: null, span_start: start, span_end: at < 0 ? 0 : start + charCount(quote), quote, suggestion, reason }
}

function sampleItems(narrowed: boolean): ReviewItem[] {
  const all = [
    item('career', 'rewrite', '결제 서버 개발을 담당했습니다.', '무엇을 만들었고 무엇이 달라졌는지가 없어요.', '결제 서버에서 [맡은 기능]을 개발해 [달라진 점]을 만들었습니다.'),
    item('career', 'ask_fact', 'Redis 캐시를 도입해 조회 속도를 개선했습니다.', '얼마나 빨라졌는지 숫자가 없어요. 숫자는 지어내지 않고 여쭤봐요.', '도입 전 조회 응답 시간은 얼마였나요?\n도입 후에는 얼마가 됐나요?'),
    item('intro', 'remove', '열정적으로 배우고 책임감 있게 일합니다.', '누구나 쓸 수 있는 문장이에요. 같은 뜻을 아래 경력의 문장이 사실로 보여 줘요.', ''),
    item('career', 'rewrite', '정산 배치 작업을 했습니다.', '무슨 배치를 어떻게 했는지가 없어요.', '매일 도는 정산 배치를 [무엇으로] 만들고 운영했습니다.'),
    item('career', 'move', "사이드 프로젝트 '모아장부' 백엔드 개발 (4인)", '회사 일이 아니라 개인 프로젝트예요.', '프로젝트 칸으로 옮기기'),
    item('project', 'rewrite', '가맹점 정산 조회 API를 개발했습니다.', '맡은 범위가 안 보여요.', '가맹점 정산 조회 API의 설계와 구현을 맡았습니다.'),
    item('project', 'ask_fact', 'MySQL 인덱스를 추가해 느린 쿼리를 개선했습니다.', '얼마나 느렸고 얼마가 됐는지가 없어요.', '쿼리 시간이 얼마에서 얼마로 줄었나요?'),
    item('project', 'ask_fact', '테스트 코드를 작성했습니다.', '무엇을 얼마나 테스트했는지가 없어요.', '어떤 부분의 테스트를 몇 개쯤 썼나요?'),
    item('skill', 'rewrite', 'AWS 사용 경험 있음', '어떤 서비스를 썼는지가 없어요.', 'AWS [쓴 서비스]를 써 봤습니다.'),
    item('edu', 'check', '', "'학력' 칸의 날짜 적는 법이 다른 칸과 달라요.", '날짜를 2020.03 ~ 2024.02 꼴로 맞춰 주세요.'),
  ]
  const list = narrowed ? all.filter((x) => x.kind === 'ask_fact' || x.kind === 'check') : all
  return list.map((x, i) => ({ ...x, seq: i + 1 }))
}

function job(resumeId: number, v: Version, status: JobStatus, extra: Partial<MockJob> = {}): MockJob {
  return {
    id: nextJobId++,
    resume_id: resumeId,
    version_id: v.id,
    version_seq: v.seq,
    status,
    ahead: 0,
    step: null,
    sections_done: 0,
    sections_total: 0,
    model_ok: true,
    poll_after_s: status === 'queued' || status === 'running' ? 3 : null,
    stale: false,
    partial: false,
    narrowed: state === 'narrowed',
    error_code: null,
    created_at: status === 'queued' || status === 'running' ? new Date().toISOString() : iso('2026-12-09T10:40'),
    finished_at: status === 'done' ? iso('2026-12-09T10:42') : null,
    items: [],
    reactions: [],
    polls: 0,
    ...extra,
  }
}

// ── 지어낸 자료 ─────────────────────────────────────────────────────────────
const resumes: MockResume[] = []
const jobs: MockJob[] = []
let used = 1

if (state !== 'empty' && state !== 'gated') {
  const v1 = version(1, { ...SAMPLE, career: SAMPLE.career.split('\n').slice(0, 3).join('\n'), project: '' }, CONTACT, '2026-11-12T09:10')
  const v2 = version(2, { ...SAMPLE, project: SAMPLE.project.split('\n').slice(0, 2).join('\n') }, CONTACT, '2026-11-30T21:05')
  const v3 = version(3, SAMPLE, CONTACT, '2026-12-08T22:30')
  const r: MockResume = { id: 1, title: '백엔드', url: null, versions: [v3, v2, v1] }
  resumes.push(r, { id: 2, title: '프론트 지원용', url: 'https://example.com/resume', versions: [] })
  const short: Sections = { intro: '백엔드 개발자입니다.', career: '루프페이에서 결제 서버를 만들었습니다.', project: '', skill: 'Java', edu: '' }
  if (state === 'refused') {
    resumes.push({ id: 3, title: '짧은 글(예시)', url: null, versions: [version(1, short, '', '2026-12-09T09:00')] })
    jobs.push(job(3, resumes[2].versions[0], 'refused'))
  }
  if (state === 'queued') jobs.push(job(1, v3, 'queued', { ahead: 1 }))
  else if (state === 'waiting') jobs.push(job(1, v3, 'queued', { ahead: 0, model_ok: false }))
  else if (state === 'running') jobs.push(job(1, v3, 'running', { step: 'reading', sections_done: 1, sections_total: 4 }))
  else if (state === 'failed' || state === 'limit') jobs.push(job(1, v3, 'failed', { error_code: 'model_timeout' }))
  else if (state === 'stale') jobs.push(job(1, v2, 'done', { stale: true, items: sampleItems(false).filter((x) => v2.sections[x.section].includes(x.quote)) }))
  else {
    const items = sampleItems(state === 'narrowed')
    const reactions: Reaction[] =
      state === 'narrowed'
        ? []
        : [
            { item_id: items[5].id, action: 'accepted', reason_code: null },
            { item_id: items[2].id, action: 'accepted', reason_code: null },
            { item_id: items[7].id, action: 'rejected', reason_code: 'already_there' },
          ]
    jobs.push(job(1, v3, 'done', { items, reactions, partial: state === 'partial', sections_done: state === 'partial' ? 3 : 4, sections_total: 4 }))
  }
  if (state === 'limit') used = 3
}

// 자동 저장 초안 — 이 탭의 메모리에만(목). 열쇠: 이력서 번호, 'new' = 새 이력서.
const drafts = new Map<string, Draft>()
const draftKey = (t: DraftTarget) => (t == null ? 'new' : String(t))
let conflictOnce = state === 'draftconflict'
if (state === 'draft') {
  const form = {
    intro: SAMPLE.intro,
    career: [
      { company: '루프페이', team: '결제플랫폼팀', title: '백엔드 개발자', from: '2024.03', to: '', current: true, lines: ['정산 배치를 병렬 처리로 바꿔 실행 시간을 40분에서 12분으로 줄였습니다.', '(이어 쓰던 줄 — 예시)'] },
    ],
    careerExtra: '',
    project: [],
    projectExtra: SAMPLE.project,
    skill: [{ group: '언어', items: ['Java', 'Kotlin'] }],
    skillExtra: '',
    schools: [{ school: '한빛대학교', major: '컴퓨터공학과', from: '2020.03', to: '2024.02', status: '졸업' }],
    certs: [],
    langs: [],
    eduExtra: '',
    contact: { name: '김서준(예시)', phone: '010-0000-0000', email: '', link: '', address: '', extra: '' },
  }
  drafts.set('1', { form, title: '백엔드', base_seq: 3, rev: 4, updated_at: iso('2026-12-09T08:15') })
  drafts.set('new', { form: { ...form, career: [] }, title: '데이터 엔지니어(예시)', base_seq: null, rev: 2, updated_at: iso('2026-12-08T23:40') })
}

// ── 답 만들기 ───────────────────────────────────────────────────────────────
const wait = <T>(v: T): Promise<T> => new Promise((ok) => window.setTimeout(() => ok(v), 120))
const fail = (status: number, code: string, extra: { retryAfterS?: number; currentSeq?: number; currentRev?: number } = {}) => new ReviewError(status, code, '', extra)

function gate() {
  if (state === 'gated') throw fail(404, 'not_found')
}
function consents(): Consents {
  const out: Consents = {}
  for (const k of ['resume_notice', 'improve', 'gold_text'] as const) out[k] = { current_version: 'mock-1', wording: WORDING[k], active: active[k] }
  return out
}
function find(rid: number): MockResume {
  const r = resumes.find((x) => x.id === rid)
  if (!r) throw fail(404, 'not_found')
  return r
}
function view(j: MockJob, withItems: boolean): ReviewJob {
  const latest = find(j.resume_id).versions[0]
  const rest: ReviewJob & { polls?: number; resume_id?: number } = { ...j }
  delete rest.polls
  delete rest.resume_id
  return { ...rest, stale: latest ? latest.id !== j.version_id : false, items: withItems && j.status === 'done' ? j.items : [], reactions: withItems ? j.reactions : [] }
}
function quota(): Quota {
  return { limit: 3, used, left: Math.max(0, 3 - used), retry_after_s: used >= 3 ? 5 * 3600 + 20 * 60 : 0 }
}

/** 물을 때마다 한 칸 — 대기 → 기본 점검 → 글 읽기 1/4 … 4/4 → 확인 → 끝. 모델이 꺼진 상태는 나아가지 않는다. */
function advance(j: MockJob) {
  if (j.status !== 'queued' && j.status !== 'running') return
  if (!j.model_ok) return
  j.polls += 1
  const steps: { status: JobStatus; step: JobStep | null; done: number; ahead: number }[] = [
    { status: 'queued', step: null, done: 0, ahead: 0 },
    { status: 'running', step: 'checks', done: 0, ahead: 0 },
    { status: 'running', step: 'reading', done: 1, ahead: 0 },
    { status: 'running', step: 'reading', done: 2, ahead: 0 },
    { status: 'running', step: 'reading', done: 3, ahead: 0 },
    { status: 'running', step: 'reading', done: 4, ahead: 0 },
    { status: 'running', step: 'verifying', done: 4, ahead: 0 },
  ]
  const at = j.status === 'queued' ? (j.ahead > 0 ? -1 : 0) : steps.findIndex((s) => s.status === 'running' && s.step === j.step && s.done === j.sections_done)
  const next = steps[at + 1]
  if (at === -1) {
    j.ahead = 0
    return
  }
  if (!next) {
    const v = find(j.resume_id).versions.find((x) => x.id === j.version_id)
    j.status = 'done'
    j.step = null
    j.poll_after_s = null
    j.finished_at = new Date().toISOString()
    j.items = v ? sampleItems(j.narrowed).filter((x) => !x.quote || v.sections[x.section].includes(x.quote)).map((x) => item(x.section, x.kind, x.quote, x.reason, x.suggestion, v.sections[x.section])) : []
    j.items.forEach((x, i) => (x.seq = i + 1))
    return
  }
  j.status = next.status
  j.step = next.step
  j.sections_done = next.done
  j.sections_total = 4
}

// ── 빈칸 화면(gap) — 지어낸 공고 하나와 직무 숫자. 서버 응답과 같은 모양(snake_case)으로 답한다 ──────────────
const H = (n: number) => n.toString(16).padStart(16, 'a')
const gapMarks: Record<string, unknown>[] = []
const ideaGrades: Record<string, { verdict: string; reason: string | null } | null> = {}
const IDEA_SET = 'c'.repeat(32)

function gapLine(n: number, kind: 'required' | 'preferred', text: string, status: 'met' | 'missing' | 'unknown', extra: Record<string, unknown> = {}) {
  return { hash: H(n), kind, text, status, partial: false, stacks_met: [], stacks_missing: [], stacks_alt: [], evidence_only: false, tier: null, rank: null, quote: null, learn: [], project: null, no_material: false, ...extra }
}

// 줄 길잡이(서버 line_guide 모양) — 지어낸 예시. 가까운 내 줄은 위 예시 이력서와 상관없는 지어낸 글이다.
const NEAR_EX = { section: 'career', text: 'Docker 와 Nginx 로 정산 API 를 배포하고 운영했습니다(예시)' }
const LINE_AI_SET = 'd'.repeat(32)
const lineAiGrades: Record<string, { verdict: string; reason: string | null } | null> = {}
function withGuide<T extends { hash: string; text: string; status: string; evidence_only?: boolean; stacks_missing?: string[]; stacks_met?: string[]; quote?: unknown; learn?: unknown[] }>(l: T): T & { guide: unknown } {
  const miss = l.stacks_missing ?? []
  const met = l.status === 'met' && !l.evidence_only
  const s = (l.evidence_only ? l.stacks_met : miss)?.join('·') ?? ''
  const infra = /Linux|Kubernetes|AWS/.test(s)
  const near = !met && infra ? [{ ...NEAR_EX, hits: s.includes('Kubernetes') ? ['Docker', '배포'] : ['Docker', 'Nginx', '배포'] }] : []
  const soft = /협업|트래픽/.test(l.text) && !s
  const p = infra ? `${s} 에서` : `${s} 로`
  const need = met
    ? '이미 근거가 있어요 — 아래 내 이력서 줄이 이 공고 줄을 보여 줘요.'
    : l.evidence_only
      ? `${s} 를 실제로 쓴 일 한 줄 — 기술 칸에는 있지만 경력·프로젝트 줄에 쓴 곳이 안 보여요.`
      : l.status === 'unknown'
        ? "기술 이름이 없는 줄이라 이력서 글과 낱말이 겹치지 않았어요. 이력서에 '다룬 양(초당 요청·하루 데이터 크기)과 기간' 같은 사실이 있으면 견줄 수 있어요."
        : near.length
          ? `${s} 운영 경험 — 이력서에 ${near[0].hits.filter((h) => h !== '배포').join('·')} 는 보이지만 ${p} 직접 운영한 일이 안 보여요.`
          : `${p} 직접 개발한 일 — 이력서에 ${s} 가 안 보여요.`
  const questions = met
    ? []
    : soft || !s
      ? [{ id: 'where', q: '이 줄과 가장 가까운 일을 한 곳은 어디인가요?', hint: '예: 결제 서비스, 졸업 프로젝트', frame: '{a} 에서' }, { id: 'scope', q: '그때 다룬 양이나 범위는 어느 정도였나요?', hint: '예: 하루 요청 [측정값]건', frame: '{a}' }]
      : s.startsWith('Linux')
        ? [
            { id: 'near', q: '이력서의 Docker·Nginx 일을 할 때 Linux 도 같이 다뤘나요? 무엇을 했나요?', hint: '예: 그 서버에 직접 접속해 설정을 바꿈', frame: '{a}' },
            { id: 'os', q: '그 배포는 어느 OS 서버였나요?', hint: '예: Ubuntu, Amazon Linux', frame: '{a} 서버에서' },
            { id: 'access', q: '직접 접속해서 로그를 보거나 서비스를 재시작한 적이 있나요? 무엇으로 했나요?', hint: '예: SSH 접속 후 systemctl restart', frame: '{a}' },
            { id: 'incident', q: '장애가 났을 때 무엇으로 원인을 찾았나요?', hint: '예: journalctl, top, df', frame: '장애 때 {a} 로 원인 확인' },
          ]
        : [
            { id: 'where', q: `${s} 를 써 본 곳이 있나요? 어느 일·프로젝트에서, 무엇을 만들 때였나요?`, hint: '예: 정산 API 를 만들 때', frame: '{a}' },
            { id: 'did', q: `그때 ${s} 로 직접 한 일은 무엇이었나요? 설정·코드·운영 중 어디까지요?`, hint: '예: 설정 파일을 직접 쓰고 배포', frame: '{a}' },
          ]
  const model = `${s ? `${p} ` : ''}[무엇]을 운영했습니다 — 운영 기간 [측정값] · 장애 대응 [측정값]건.`
  const ai =
    l.hash === H(1)
      ? { id: `ai:${LINE_AI_SET}:0`, label: 'AI 초안 · 검토 전', questions: ['같은 메시지가 두 번 온 적이 있나요? 어떻게 막았나요?'], study: ['Quickstart 로 브로커 하나 띄우기', '소비자를 죽였다 살려 오프셋 확인하기'], sentence: 'Kafka 로 [무엇] 이벤트를 받아 처리하고, 중복 처리를 막아 [측정값]건을 다뤘습니다.', grade: lineAiGrades[`ai:${LINE_AI_SET}:0`] ?? null }
      : null
  return {
    ...l,
    guide: {
      ver: 'lg1',
      kind: soft ? 'plain' : 'stack',
      need,
      proof: met ? l.quote : null,
      draw: { lines: near, questions },
      write: met ? null : { model, rewrite: near.length ? `${NEAR_EX.text.replace(/\(예시\)$/, '')} — ${p} [무엇]을 직접 운영 · 운영 기간 [측정값] · 장애 대응 [측정값]건.` : null, from: near.length ? NEAR_EX : null, stacks: s ? s.split('·') : [] },
      study: met
        ? { soft: false, steps: [] }
        : {
            soft: false,
            steps: [
              { kind: 'basics', ref: `docs:${s.toLowerCase()}`, text: `${s || '이 줄'} 공식 문서부터 — 시작 안내를 직접 따라 하기`, links: s.startsWith('Linux') ? [{ title: 'Linux man-pages', url: 'https://man7.org/linux/man-pages/index.html' }] : [] },
              { kind: 'hands', text: `${s || '이 줄'} 로 공고 줄의 일을 하루 크기로 재현하기(예시)`, links: [] },
              { kind: 'check', text: `${s ? josa(s, '으로', '로') : '그 일로'} 한 일을 30초 안에 말로 설명할 수 있나요 — 무엇을, 왜, 결과는?`, links: [] },
            ],
          },
      ai,
    },
  }
}

// 지어낸 예시 — 실제 회사·공고가 아니다. 공식 문서 주소만 진짜(templates.OFFICIAL_DOCS 와 같은 것).
const docs = (key: string, title: string, check: string, links: [string, string][]) => ({ ref: `docs:${key}`, kind: 'docs', via: 'stack', title, check, drill: '', path: null, links: links.map(([t, u]) => ({ title: t, url: u })) })
const otherGuide = (slug: string, company: string, title: string, check: string) => ({ ref: `guide:${slug}#0`, kind: 'guide', via: 'stack', company, title, check, drill: '', path: null, links: [] })
const LINUX_LEARN = [
  otherGuide('ex-a', '가나다랩(예시)', '리눅스 프로세스·로그 읽기(예시)', 'journalctl 로 무엇을 먼저 보나요?'),
  docs('linux', 'Linux 공식 문서(man-pages·커널 문서)', 'ps·top·ss·journalctl·systemctl 의 man 페이지부터', [['Linux man-pages', 'https://man7.org/linux/man-pages/index.html']]),
  { ref: 'roles:ex-b#2', kind: 'roles', via: 'stack', company: '라마바(예시)', title: '서버를 켜고 끄고, 멈추면 원인을 찾는 일(예시)', check: '장애를 혼자 찾는 정도', drill: '', path: null, links: [] },
]
const AWS_LEARN = [docs('aws', 'AWS 공식 문서', 'EC2·VPC·IAM·RDS 순서로', [['AWS Documentation', 'https://docs.aws.amazon.com/']])]
const K8S_LEARN = [docs('kubernetes', 'Kubernetes 공식 문서', 'Kubernetes Basics 튜토리얼 → Concepts', [['Kubernetes Basics', 'https://kubernetes.io/docs/tutorials/kubernetes-basics/']]), { ref: 'book:kubernetes', kind: 'book', title: '쿠버네티스 입문', check: 'kubectl 이 돌려준 것', drill: '', path: '/wiki/kubernetes', links: [] }]
const skillHash = (key: string) => H(100 + ([...key].reduce((a, c) => (a * 31 + c.charCodeAt(0)) % 1_000_000_007, 7)))
const ideaOf = (idx: number, title: string, covers: number[], build: string[], evidence: string[], done: string, stacks: string[], size: number) => {
  const id = `ai:${IDEA_SET}:${idx}`
  return { id, title, covers: covers.map(H), build, evidence, done_when: done, stacks, size_days: size, grade: ideaGrades[id] ?? null }
}

export const mockGap = {
  entry: async () => wait({ resumeId: 1 }),
  applied: async () => wait({ id: 1, stage: 'applied', applied_on: new Date().toISOString().slice(0, 10), fit_band: 'mid' }),
  view: async (jobKey: string) => {
    gate()
    if (jobKey === 'wanted-404') return wait({ target_id: null, status: 'gone', posting: { key: jobKey, title: '내려간 공고(예시)' }, marks: [] })
    return wait({
      target_id: 77,
      status: state === 'gapnone' ? 'none_missing' : 'ok',
      posting: { key: jobKey, path: `/jobs/${jobKey}`, title: '서버 개발자(예시)', company: '모아페이(예시)', company_id: 501, deadline: '2026-12-20', open: state !== 'gapclosed' },
      version: { id: 102, seq: 3 },
      compared: '이력서 글과 공고 글을 줄마다 비교했어요. 합격을 뜻하지 않아요.',
      cold: [],
      counts: state === 'gapnone' ? { required: { total: 4, met: 3, missing: 0, unknown: 1 }, preferred: { total: 2, met: 2, missing: 0, unknown: 0 } } : { required: { total: 6, met: 3, missing: 2, unknown: 1 }, preferred: { total: 5, met: 2, missing: 3, unknown: 0 } },
      conditions: [{ hash: H(9), kind: 'years', text: '경력 3년 이상', status: 'missing', detail: '공고 3년 이상 · 이력서 기간 합 2년' }],
      lines: [
        gapLine(1, 'required', 'Kafka 기반 이벤트 처리 경험', 'missing', {
          stacks_missing: ['Kafka'],
          project: 'tpl:kafka:any',
          learn: [
            { ref: 'guide:moapay#0', kind: 'guide', title: 'Kafka 소비자 재처리(예시)', check: '오프셋은 언제 커밋하나요?', drill: '토픽 하나에 소비자 둘을 붙여 재처리를 시험한다.', path: null, links: [{ title: 'Kafka 문서', url: 'https://kafka.apache.org/documentation/' }] },
            { ref: 'book:kafka', kind: 'book', title: '아파치 카프카 애플리케이션 프로그래밍', check: '실제로 친 명령과 오간 레코드', drill: '', path: '/wiki/kafka', links: [] },
          ],
        }),
        gapLine(2, 'required', '대용량 트래픽 서비스 운영 경험', 'unknown'),
        gapLine(7, 'required', 'Linux 서버 운영 경험', 'missing', { stacks_missing: ['Linux'], project: 'tpl:linux:any', learn: LINUX_LEARN,
          market: { stack: 'Linux', n_req: 96, n: 380, companies: 71, role: '백엔드', career: '1-2년' } }),
        gapLine(8, 'required', 'Redis 캐시 설계 경험', 'met', { stacks_met: ['Redis'], evidence_only: true }),
        gapLine(3, 'preferred', 'Docker, Kubernetes 운영 경험', 'missing', { partial: true, stacks_met: ['Docker'], stacks_missing: ['Kubernetes'], project: 'tpl:kubernetes:any', learn: K8S_LEARN }),
        gapLine(4, 'preferred', 'AWS 또는 GCP 환경 배포 경험', 'missing', { stacks_missing: ['AWS'], stacks_alt: ['GCP'], learn: AWS_LEARN }),
        gapLine(10, 'preferred', 'Elasticsearch 검색 튜닝 경험', 'missing', { stacks_missing: ['Elasticsearch'], no_material: true }),
        gapLine(11, 'preferred', 'JPA, QueryDSL 활용 경험', 'met', { stacks_met: ['JPA', 'QueryDSL'], quote: { section: 'career', text: 'JPA 로 정산 도메인 엔티티를 설계했습니다.' } }),
        gapLine(12, 'preferred', '테스트 코드 작성 습관', 'met', { stacks_met: ['JUnit'], quote: { section: 'project', text: 'JUnit 5 로 정산 계산 테스트를 작성했습니다.' } }),
        gapLine(5, 'required', 'Java, Spring Boot 기반 API 개발 경험', 'met', { stacks_met: ['Java', 'Spring Boot'], quote: { section: 'project', text: '가맹점 정산 조회 API를 개발했습니다.' } }),
        gapLine(6, 'required', 'MySQL 쿼리 튜닝 경험', 'met', { stacks_met: ['MySQL'], quote: { section: 'project', text: 'MySQL 인덱스를 추가해 느린 쿼리를 개선했습니다.' } }),
      ]
        .filter((l) => state !== 'gapnone' || l.status !== 'missing')
        .map(withGuide),
      line_ai: { status: state === 'gapwait' ? 'queued' : 'done', label: 'AI 초안 · 검토 전' },
      projects:
        state === 'gapnone'
          ? []
          : [
              { id: 'tpl:kafka:any', source: 'template', title: '주문 이벤트를 Kafka 로 주고받는 생산자·소비자 만들기', build: ['토픽 하나, 생산자 하나, 소비자 그룹 하나', '소비자를 죽였다 살려 오프셋이 어디서 이어지는지 확인', '같은 메시지가 두 번 와도 결과가 같게(멱등) 처리'], done_when: 'README 에 재처리 시나리오와 결과 표 · 초당 처리 건수 [측정값]', stacks: ['Kafka'], covers: [H(1)] },
              { id: 'tpl:kubernetes:any', source: 'template', title: '작은 앱을 로컬 쿠버네티스(kind·minikube)에 배포하기', build: ['Deployment·Service·ConfigMap 을 직접 쓰기', 'readiness/liveness probe 를 넣고 일부러 실패시켜 보기'], done_when: '재배포 시간 [측정값]', stacks: ['Kubernetes'], covers: [H(3)] },
            ],
      chip_only: ['Redis'],
      marks: gapMarks,
      gaps: state === 'gapnone' ? [] : [[1, 'req'], [7, 'req'], [8, 'evidence'], [3, 'pref'], [4, 'pref'], [10, 'pref']].map(([n, tier], i) => ({ hash: H(n as number), tier, rank: i + 1 })),
      gaps_top: 5,
      market: { role: '백엔드', career: '1-2년', n: 380 },
      verdict: state === 'gapnone' ? null : {
        band: 'mid', label: '서류 통과 경계(예시)', score: 62, required: { total: 6, met: 2, thin: 1, weak: 1 }, excluded: [],
        roles: { posting: ['백엔드'], resume: ['백엔드'], match: true, guessed: false },
        reasons: [{ kind: 'risk', code: 'req_missing', text: '필수 요건 근거 없음: Kafka(예시)', hash: H(1) }],
        basis: '요건 대조 추정(예시)', ver: 'v-mock', model: null,
      },
      application: null,
      peers: state === 'gapnone' ? null : {
        scope: 'family_hire', label: 'IT·전산 · 경력', n: 12, min_n: 5, years: [2016, 2019], stages: [['서류', 8], ['합격', 3], ['필기', 1]],
        gpa: { p25: 3.45, p50: 3.71, p75: 3.95, n: 11 }, toeic: { p25: 760, p50: 830, p75: 885, n: 8 },
        certs: [['정보처리기사', 6, 50], ['SQLD', 3, 25], ['컴퓨터활용능력 1급', 2, 17]], intern: 38,
        mine: { gpa: 3.6, gpa_above: 37, toeic: 870, toeic_above: 71, certs: ['정보처리기사'] },
      },
      ideas:
        state === 'gapnone'
          ? { status: 'off', label: 'AI 초안 · 검토 전', items: [] }
          : state === 'gapwait'
            ? { status: 'queued', label: 'AI 초안 · 검토 전', items: [] }
            : {
                status: 'done',
                label: 'AI 초안 · 검토 전',
                items: [
                  ideaOf(0, '주문 이벤트를 Kafka 로 받아 리눅스 서버에서 도는 정산 소비자 만들기(예시)', [1, 7], ['Kafka 토픽 하나와 소비자 그룹 하나로 주문 이벤트 받기', '소비자를 systemd 서비스로 띄우고 일부러 죽여 다시 살아나는지 확인', '같은 이벤트가 두 번 와도 정산 결과가 같게 처리'], ['README 의 장애 재현 절과 journalctl 출력', '재처리 전·후 결과 표'], '소비자를 죽였다 살려도 빠진 이벤트 [측정값]건', ['Kafka', 'Linux'], 3),
                  ideaOf(1, 'Kubernetes 에 같은 소비자를 올리고 롤링 업데이트 중 끊김 재기(예시)', [3], ['Deployment 와 readiness probe 쓰기', '롤링 업데이트 중 요청을 계속 보내기', '끊긴 요청 수를 기록'], ['kubectl 출력과 끊긴 요청 표'], '롤링 업데이트 중 실패 요청 [측정값]건', ['Kubernetes'], 5),
                ],
              },
    })
  },
  gradeIdea: async (b: { idea_id: string; verdict: string | null; reason?: string | null }) => {
    ideaGrades[b.idea_id] = b.verdict ? { verdict: b.verdict, reason: b.reason ?? null } : null
    if (b.idea_id.startsWith(`ai:${LINE_AI_SET}:`)) lineAiGrades[b.idea_id] = ideaGrades[b.idea_id]
    const g = ideaGrades[b.idea_id]
    return wait(g ? { verdict: g.verdict as 'good' | 'bad', reason: (g.reason as 'vague' | null) ?? null } : null)
  },
  role: async (role: string, career: string) => {
    gate()
    const few = state === 'gapfew'
    const n = few ? 18 : 412
    const nLines = n - 30
    const nChips = n - 12
    const learnOf: Record<string, unknown[]> = { kafka: [docs('kafka', 'Apache Kafka 공식 문서', 'Quickstart 로 띄운 뒤 오프셋·컨슈머 그룹', [['Apache Kafka Quickstart', 'https://kafka.apache.org/quickstart']])], aws: AWS_LEARN, kubernetes: K8S_LEARN }
    const sk = (key: string, name: string, k: number, co: number, mine: boolean) => {
      const nReq = Math.round(k * 0.6)
      const nChip = Math.round(k * 0.9)
      return {
        key, name, n: k, n_req: nReq, n_pref: Math.round(k * 0.2), n_chip: nChip, companies: co,
        share: few ? null : Math.round((100 * k) / n), share_req: few ? null : Math.round((100 * nReq) / nLines), share_chip: few ? null : Math.round((100 * nChip) / nChips),
        mine, hash: skillHash(key),
        learn: mine ? undefined : (learnOf[key] ?? []),
        project: mine ? undefined : { id: `tpl:${key}:any`, source: 'template', title: `${name} 로 공고 줄의 일을 하루 크기로 재현하기(예시)`, build: ['입력과 결과 정하기', '공식 시작 안내대로 돌리기', '일부러 틀려 보고 고치기'], done_when: '걸린 시간 [측정값]', stacks: [name], covers: [skillHash(key)] },
      }
    }
    return wait({
      target_id: 78,
      role,
      career,
      status: few ? 'few' : 'ok',
      n,
      n_total: n + 7,
      n_unreadable: 7,
      n_unknown_career: 55,
      n_lines: nLines,
      n_chips: nChips,
      marks: gapMarks,
      my_career: '1-2년',
      role_default: '백엔드',
      as_of: '2026-12-09',
      compared: '이력서 글과 공고 글을 줄마다 비교했어요. 합격을 뜻하지 않아요.',
      // 지어낸 숫자 16개 — 앞 12개는 한눈에, 나머지 4개는 '나머지 N개'로 접힌다.
      skills: (
        [
          ['java', 'Java', 301, 188, true], ['springboot', 'Spring Boot', 266, 170, true], ['mysql', 'MySQL', 190, 140, true], ['jpa', 'JPA', 160, 120, true],
          ['kafka', 'Kafka', 121, 90, false], ['aws', 'AWS', 118, 97, false], ['redis', 'Redis', 110, 85, true], ['docker', 'Docker', 98, 80, true],
          ['kubernetes', 'Kubernetes', 87, 66, false], ['linux', 'Linux', 80, 70, false], ['git', 'Git', 75, 60, true], ['elasticsearch', 'Elasticsearch', 52, 44, false],
          ['graphql', 'GraphQL', 30, 26, false], ['kotlin', 'Kotlin', 28, 22, false], ['mongodb', 'MongoDB', 21, 19, false], ['grpc', 'gRPC', 12, 11, false],
        ] as [string, string, number, number, boolean][]
      ).map(([k, nm, c, co, mine]) => sk(k, nm, few ? Math.max(1, Math.round(c / 25)) : c, few ? Math.max(1, Math.round(co / 25)) : co, mine)),
    })
  },
  // 회사 한 곳 × 직군 — 지어낸 회사 '모아페이(예시)'(id 501): 백엔드 4건 · 데이터 2건(한 건은 둘 다). 'gapcoempty' = 그 직군 공고 없음.
  companies: async (by: { q: string } | { norm: string }) => {
    gate()
    const all = [
      { id: 501, name: '모아페이(예시)', slug: 'moapay-ex', norm: '모아페이(예시)', open: 5 },
      { id: 502, name: '모아랩스(예시)', slug: 'moalabs-ex', norm: '모아랩스(예시)', open: 2 },
      { id: 503, name: '가나다소프트(예시)', slug: 'ganada-ex', norm: '가나다소프트(예시)', open: 9 },
    ]
    const hit = 'norm' in by ? all.filter((c) => c.norm === by.norm) : all.filter((c) => by.q.trim() && c.name.includes(by.q.trim()))
    return wait({ companies: hit })
  },
  company: async (companyId: number, role: string) => {
    gate()
    if (companyId !== 501 && companyId !== 502 && companyId !== 503) throw fail(404, 'not_found')
    const name = companyId === 501 ? '모아페이(예시)' : companyId === 502 ? '모아랩스(예시)' : '가나다소프트(예시)'
    const roles = [{ role: '백엔드', n: 4 }, { role: '데이터', n: 2 }]
    const n = state === 'gapcoempty' ? 0 : role === '데이터' ? 2 : role === '백엔드' ? 4 : 5
    const postings = [
      { key: 'wanted-123', path: '/jobs/wanted-123', title: '서버 개발자(예시)', deadline: '2026-12-20', open: true },
      { key: 'jumpit-321', path: '/jobs/jumpit-321', title: '결제 백엔드 개발자(예시)', deadline: '2026-12-24', open: true },
      { key: 'saramin-555', path: '/jobs/saramin-555', title: '정산 플랫폼 개발(예시)', deadline: null, open: true },
      { key: 'wanted-777', path: '/jobs/wanted-777', title: '데이터 엔지니어(예시)', deadline: '2027-01-05', open: true },
      { key: 'jobkorea-888', path: '/jobs/jobkorea-888', title: '백엔드 신입(예시)', deadline: null, open: true },
    ].slice(0, n)
    const keys = postings.map((p) => p.key)
    const at = (...i: number[]) => ({ postings: i.map((x) => keys[x]).filter(Boolean), k: i.filter((x) => x < n).length })
    const cl = (h: number, kind: 'required' | 'preferred', text: string, status: 'met' | 'missing' | 'unknown', who: number[], kReq: number, extra: Record<string, unknown> = {}) => {
      const a = at(...who)
      return { ...gapLine(h, kind, text, status, extra), k: a.k, k_req: Math.min(kReq, a.k), k_pref: a.k - Math.min(kReq, a.k), postings: a.postings }
    }
    const lines = n
      ? [
          cl(1, 'required', 'Kafka 기반 이벤트 처리 경험', 'missing', [0, 1, 2], 3, { stacks_missing: ['Kafka'], project: 'tpl:kafka:any', learn: [{ ref: 'book:kafka', kind: 'book', title: '아파치 카프카 애플리케이션 프로그래밍', check: '실제로 친 명령과 오간 레코드', drill: '', path: '/wiki/kafka', links: [] }] }),
          cl(7, 'required', 'Linux 서버 운영 경험', 'missing', [0, 2], 2, { stacks_missing: ['Linux'], learn: LINUX_LEARN }),
          cl(8, 'required', 'Redis 캐시 설계 경험', 'met', [0, 1], 2, { stacks_met: ['Redis'], evidence_only: true }),
          cl(3, 'preferred', 'Docker, Kubernetes 운영 경험', 'missing', [0, 1, 3], 0, { partial: true, stacks_met: ['Docker'], stacks_missing: ['Kubernetes'], project: 'tpl:kubernetes:any', learn: K8S_LEARN }),
          cl(2, 'required', '대용량 트래픽 서비스 운영 경험', 'unknown', [1], 1),
          cl(5, 'required', 'Java, Spring Boot 기반 API 개발 경험', 'met', [0, 1, 2, 4], 4, { stacks_met: ['Java', 'Spring Boot'], quote: { section: 'project', text: '가맹점 정산 조회 API를 개발했습니다.' } }),
          cl(6, 'required', 'MySQL 쿼리 튜닝 경험', 'met', [0, 2], 2, { stacks_met: ['MySQL'], quote: { section: 'project', text: 'MySQL 인덱스를 추가해 느린 쿼리를 개선했습니다.' } }),
        ]
          .filter((l) => l.k > 0)
          .map(withGuide)
      : []
    const gapTiers: Record<string, string> = { [H(1)]: 'req', [H(7)]: 'req', [H(8)]: 'evidence', [H(3)]: 'pref' }
    const sk = (key: string, nm: string, k: number, kReq: number, mine: boolean) => ({
      key, name: nm, k: Math.min(k, n), k_req: Math.min(kReq, n), k_pref: 0, share: null, mine, hash: skillHash(key),
      learn: mine ? undefined : key === 'kubernetes' ? K8S_LEARN : key === 'aws' ? AWS_LEARN : [],
      project: mine ? undefined : { id: `tpl:${key}:any`, source: 'template', title: `${nm} 로 공고 줄의 일을 하루 크기로 재현하기(예시)`, build: ['입력과 결과 정하기', '공식 시작 안내대로 돌리기'], done_when: '걸린 시간 [측정값]', stacks: [nm], covers: [skillHash(key)] },
    })
    return wait({
      target_id: 90 + companyId - 500,
      kind: 'company',
      status: n ? 'ok' : 'no_postings',
      base_status: n ? 'ok' : null,
      company: { id: companyId, name, slug: 'moapay-ex' },
      role: role || null,
      roles,
      n,
      n_total: n,
      n_lines: n,
      n_read: n,
      as_of: '2026-12-09',
      postings,
      version: { id: 102, seq: 3 },
      compared: '이력서 글과 공고 글을 줄마다 비교했어요. 합격을 뜻하지 않아요.',
      cold: [],
      lines,
      conditions: n ? [{ hash: H(9), kind: 'years', line_kind: 'required', text: '경력 3년 이상', status: 'missing', detail: '공고 3년 이상 · 이력서 기간 합 2년', k: Math.min(2, n) }] : [],
      projects: n
        ? [{ id: 'tpl:kafka:any', source: 'template', title: '주문 이벤트를 Kafka 로 주고받는 생산자·소비자 만들기', build: ['토픽 하나, 생산자 하나, 소비자 그룹 하나', '소비자를 죽였다 살려 오프셋이 어디서 이어지는지 확인'], done_when: '초당 처리 건수 [측정값]', stacks: ['Kafka'], covers: [H(1)] }]
        : [],
      gaps: lines.filter((l) => gapTiers[l.hash]).map((l, i) => ({ hash: l.hash, tier: gapTiers[l.hash], rank: i + 1 })),
      gaps_top: 5,
      skills: n
        ? [sk('java', 'Java', 4, 4, true), sk('springboot', 'Spring Boot', 4, 3, true), sk('kafka', 'Kafka', 3, 3, false), sk('mysql', 'MySQL', 3, 2, true), sk('redis', 'Redis', 2, 2, true), sk('kubernetes', 'Kubernetes', 3, 0, false), sk('docker', 'Docker', 3, 0, true), sk('aws', 'AWS', 2, 1, false), sk('linux', 'Linux', 2, 2, false), sk('go', 'Go', 1, 0, false)]
        : [],
      ideas: { status: 'off', label: 'AI 초안 · 검토 전', items: [] },
      marks: gapMarks,
    })
  },
  // 내 목표 — 지금 공고(77)·직무(78) + 표시가 있는 다른 공고 2곳(지어낸 것).
  targets: async () =>
    wait({
      targets: [
        { id: 77, kind: 'job', ref: 'wanted-123', title: '서버 개발자(예시)', closed: false, doing: gapMarks.filter((m) => m.status === 'doing').length, done: gapMarks.filter((m) => m.status === 'done').length, marks: gapMarks.length },
        { id: 81, kind: 'job', ref: 'wanted-456', title: '라마바(예시) · 백엔드 개발자(예시)', closed: false, doing: 2, done: 1, marks: 3 },
        { id: 82, kind: 'job', ref: 'jumpit-789', title: '사아자(예시) · 정산 서버 개발(예시)', closed: true, doing: 1, done: 0, marks: 1 },
        { id: 78, kind: 'role', ref: '백엔드|1-2년', title: '백엔드 · 1-2년', closed: false, doing: 0, done: 0, marks: 0 },
        { id: 83, kind: 'company', ref: '502|*', title: '모아랩스(예시) · 전체', closed: false, doing: 1, done: 0, marks: 1 },
      ],
      max: 200,
    }),
  mark: async (b: { line_hash: string; line_kind: string; item_kind: string; item_ref: string; status: string; reason?: string | null; evidence_url?: string | null; note?: string | null }) => {
    const m = { line_hash: b.line_hash, line_kind: b.line_kind, item_kind: b.item_kind, item_ref: b.item_ref, status: b.status, reason: b.reason ?? null, evidence_url: b.evidence_url ?? null, note: b.note ?? null }
    const bag = gapMarks
    const i = bag.findIndex((x) => x.line_hash === m.line_hash && x.item_kind === m.item_kind && x.item_ref === m.item_ref)
    if (i >= 0) bag[i] = m
    else bag.push(m)
    return wait(m)
  },
}

const composes: (Compose & { ready: string | null })[] = []

export const mockApi: ReviewApi = {
  listResumes: async () => wait(resumes.map((r) => ({ id: r.id, title: r.title, url: r.url, note: null }))),
  createResume: async (title) => {
    gate()
    const id = Math.max(0, ...resumes.map((r) => r.id)) + 1
    resumes.unshift({ id, title, url: null, versions: [] })
    return wait({ id })
  },
  getResume: async (rid) => {
    gate()
    const r = find(rid)
    const d: ResumeDetail = {
      id: r.id,
      title: r.title,
      primary: null,
      latest: r.versions[0] ?? null,
      versions: r.versions.map(({ id, seq, char_count, created_at }) => ({ id, seq, char_count, created_at })),
      consents: consents(),
      narrowed: state === 'narrowed',
    }
    return wait(d)
  },
  saveBody: async (rid, b) => {
    gate()
    const r = find(rid)
    const latest = r.versions[0]
    if (b.base_seq != null && latest && latest.seq !== b.base_seq) throw fail(409, 'conflict', { currentSeq: latest.seq })
    r.versions.unshift(version((latest?.seq ?? 0) + 1, { ...b.sections }, b.contact, new Date().toISOString().slice(0, 16)))
    r.versions[0].created_at = new Date().toISOString()
    drafts.delete(String(rid))
    return wait(undefined)
  },
  startReview: async (versionId) => {
    gate()
    if (!active.resume_notice) throw fail(403, 'consent_required')
    const running = jobs.find((j) => j.status === 'queued' || j.status === 'running')
    if (running) return wait(view(running, false))
    const same = jobs.find((j) => j.version_id === versionId && j.status === 'done')
    if (same) return wait(view(same, true))
    if (used >= 3) throw fail(429, 'rate_limited', { retryAfterS: quota().retry_after_s })
    const r = resumes.find((x) => x.versions.some((v) => v.id === versionId))
    const v = r?.versions.find((x) => x.id === versionId)
    if (!r || !v) throw fail(404, 'not_found')
    const j = totalChars(v.sections) < 300 ? job(r.id, v, 'refused') : job(r.id, v, 'queued', { ahead: 1, created_at: new Date().toISOString() })
    if (j.status === 'queued') used += 1
    jobs.unshift(j)
    return wait(view(j, false))
  },
  getReview: async (jid) => {
    gate()
    const j = jobs.find((x) => x.id === jid)
    if (!j) throw fail(404, 'not_found')
    advance(j)
    return wait(view(j, true))
  },
  listReviews: async (rid) => {
    gate()
    find(rid)
    return wait({ jobs: jobs.filter((j) => j.resume_id === rid).map((j) => view(j, false)), quota: quota(), ready: true })
  },
  cancelReview: async (jid) => {
    const j = jobs.find((x) => x.id === jid)
    if (!j) throw fail(404, 'not_found')
    if (j.status !== 'queued') throw fail(409, 'conflict')
    j.status = 'cancelled'
    j.poll_after_s = null
    used = Math.max(0, used - 1)
    return wait(undefined)
  },
  markShown: async () => wait(undefined),
  react: async (b) => {
    const j = jobs.find((x) => x.id === b.job_id)
    if (!j) throw fail(404, 'not_found')
    j.reactions = [...j.reactions.filter((r) => r.item_id !== b.item_id), { item_id: b.item_id, action: b.action, reason_code: b.reason_code ?? null }]
    return wait(undefined)
  },
  // 목의 AI 문장은 한 번 다시 물으면 끝난다. 답에 '모르' 가 있으면 서버가 버린 것처럼(dropped) 돌려준다.
  startCompose: async (itemId, answers) => {
    const item = jobs.flatMap((j) => j.items).find((i) => i.id === itemId)
    if (!item) throw fail(404, 'not_found')
    const id = composes.length + 1
    const dropped = answers.some((a) => a.includes('모르'))
    composes.push({ id, status: 'queued', sentence: null, dropped: false, reason: null, poll_after_s: 1,
      ready: dropped ? null : `${item.quote.replace(/\s*(크게|대폭|눈에 띄게)\s*/, ' ').replace(/[.]\s*$/, '')} — ${answers.join(', ')}.` })
    return wait({ ...composes[id - 1] })
  },
  getCompose: async (cid) => {
    const c = composes[cid - 1]
    if (!c) throw fail(404, 'not_found')
    Object.assign(c, { status: 'done', sentence: c.ready, dropped: c.ready == null, reason: c.ready == null ? 'c5_empty' : null, poll_after_s: null })
    return wait({ id: c.id, status: c.status, sentence: c.sentence, dropped: c.dropped, reason: c.reason, poll_after_s: c.poll_after_s })
  },
  composeOutcome: async () => wait(undefined),
  getConsents: async () => {
    gate()
    return wait(consents())
  },
  putConsent: async (kind) => {
    active[kind] = true
    return wait(undefined)
  },
  deleteConsent: async (kind) => {
    active[kind] = false
    return wait(undefined)
  },
  getDraft: async (t) => {
    gate()
    if (t != null) find(t)
    return wait(drafts.get(draftKey(t)) ?? null)
  },
  putDraft: async (t, b) => {
    gate()
    if (t != null) find(t)
    await wait(undefined)
    if (state === 'draftfail') throw fail(0, 'network')
    if (conflictOnce) {
      // 다른 창이 그 사이에 세 번 썼다고 친다.
      conflictOnce = false
      const was = drafts.get(draftKey(t))
      drafts.set(draftKey(t), { form: was?.form ?? b.form, title: was?.title ?? '', base_seq: was?.base_seq ?? null, rev: (was?.rev ?? 0) + 3, updated_at: new Date().toISOString() })
    }
    const cur = drafts.get(draftKey(t))
    if (b.rev != null && b.rev !== (cur?.rev ?? 0)) throw fail(409, 'conflict', { currentRev: cur?.rev ?? 0 })
    const next: Draft = { form: JSON.parse(JSON.stringify(b.form)) as unknown, title: b.title ?? '', base_seq: b.base_seq ?? null, rev: (cur?.rev ?? 0) + 1, updated_at: new Date().toISOString() }
    drafts.set(draftKey(t), next)
    return { rev: next.rev, title: next.title, base_seq: next.base_seq, updated_at: next.updated_at }
  },
  deleteDraft: async (t) => {
    drafts.delete(draftKey(t))
    return wait(undefined)
  },
  aiCheckResume: async (rid) => {
    gate()
    const v = find(rid).versions[0]
    if (!v) throw fail(400, 'empty')
    return wait(mockAiCheck(v.sections, v.seq))
  },
  aiCheckText: async (sections) => {
    gate()
    if (totalChars(sections) > 20000) throw fail(400, 'too_long')
    return wait(mockAiCheck(sections))
  },
  readFile: async (name) => {
    gate()
    if (!/\.(pdf|docx|hwpx?|txt|md|png|jpe?g|webp)$/i.test(name)) throw fail(400, 'unsupported')
    const text = ['김목업 · 010-0000-0000 · mock@example.com', '자기소개', 'Java·Spring Boot 백엔드 개발자입니다.', '경력사항',
      '목업회사 · 백엔드 · 2024.03 ~ 재직 중', '- 주문 API 응답 800ms → 120ms', '보유기술', 'Java, Spring Boot, MySQL', '학력', '목업대학교 컴퓨터공학'].join('\n')
    return wait({ kind: 'pdf' as const, text, pages: 1, ocr: false, lines: text.split('\n').length, notes: [] })
  },
}
