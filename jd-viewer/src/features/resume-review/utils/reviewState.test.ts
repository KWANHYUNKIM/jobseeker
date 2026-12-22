import { describe, expect, it } from 'vitest'
import { toJob, toResumeDetail, toReviewList, type ReviewItem, type ReviewJob } from '../api'
import { announce, counts, failText, isActive, itemLabel, jobUi, pickJobs, requestText, requestUi, stepRows, waitText } from './reviewState'

const job = (p: Partial<ReviewJob> = {}): ReviewJob => ({
  id: 1, version_id: 10, version_seq: 3, status: 'queued', ahead: 0, step: null, sections_done: 0, sections_total: 0, model_ok: true,
  poll_after_s: 3, stale: false, partial: false, narrowed: false, error_code: null, created_at: null, finished_at: null, items: [], reactions: [], ...p,
})
const err = (status: number, code = '', extra: { retryAfterS?: number | null; currentSeq?: number | null } = {}) => ({
  status, code, message: '', retryAfterS: extra.retryAfterS ?? null, currentSeq: extra.currentSeq ?? null,
})
const item = (id: number, kind: ReviewItem['kind']): ReviewItem => ({
  id, seq: id, section: 'career', kind, severity: null, span_start: 0, span_end: 0, quote: '', suggestion: '', reason: '',
})

describe('jobUi — 서버 상태 → 화면 상태 이름', () => {
  it('대기: 순서를 그대로, 모델이 꺼져 있으면 waiting_model(저장된 상태가 아니라 계산)', () => {
    expect(jobUi(job({ ahead: 2 }))).toEqual({ name: 'queued', ahead: 2 })
    expect(jobUi(job({ ahead: 1, model_ok: false }))).toEqual({ name: 'waiting_model', ahead: 1 })
  })
  it('진행: 단계와 읽은 칸 수', () => {
    expect(jobUi(job({ status: 'running', step: 'reading', sections_done: 2, sections_total: 4 }))).toEqual({ name: 'running', step: 'reading', sections_done: 2, sections_total: 4 })
    expect(jobUi(job({ status: 'running' }))).toMatchObject({ name: 'running', step: 'checks' })
  })
  it('끝: done / partial / stale(새 버전이 생김)', () => {
    expect(jobUi(job({ status: 'done' }))).toEqual({ name: 'done' })
    expect(jobUi(job({ status: 'done', partial: true }))).toEqual({ name: 'partial' })
    expect(jobUi(job({ status: 'done', stale: true, partial: true }))).toEqual({ name: 'stale', partial: true })
  })
  it('실패·거절·취소', () => {
    expect(jobUi(job({ status: 'failed', error_code: 'model_timeout' }))).toEqual({ name: 'failed', error_code: 'model_timeout' })
    expect(jobUi(job({ status: 'refused' }))).toEqual({ name: 'refused' })
    expect(jobUi(job({ status: 'cancelled' }))).toEqual({ name: 'cancelled' })
  })
  it('다시 물어야 하는 것은 queued·running 뿐', () => {
    expect(isActive(job())).toBe(true)
    expect(isActive(job({ status: 'running' }))).toBe(true)
    expect((['done', 'failed', 'refused', 'cancelled'] as const).map((s) => isActive(job({ status: s })))).toEqual([false, false, false, false])
    expect(isActive(null)).toBe(false)
  })
})

describe('requestUi — 요청 실패 → 화면 상태', () => {
  it('401 은 로그인, 404 는 이 계정에 안 켜짐', () => {
    expect(requestUi(err(401))).toEqual({ name: 'login' })
    expect(requestUi(err(404, 'not_found'))).toEqual({ name: 'not_enabled' })
  })
  it('403 consent_required · 429 · 503 · 409', () => {
    expect(requestUi(err(403, 'consent_required'))).toEqual({ name: 'consent_required' })
    expect(requestUi(err(429, 'rate_limited', { retryAfterS: 7200 }))).toEqual({ name: 'rate_limited', retry_after: 7200 })
    expect(requestUi(err(503, 'not_ready'))).toEqual({ name: 'not_ready' })
    expect(requestUi(err(409, 'conflict', { currentSeq: 4 }))).toEqual({ name: 'conflict', currentSeq: 4 })
    expect(requestUi(err(409))).toEqual({ name: 'already_running' })
  })
  it('연결 실패와 그 밖', () => {
    expect(requestUi(err(0, 'network'))).toEqual({ name: 'network' })
    expect(requestUi(err(403, 'csrf'))).toEqual({ name: 'error' })
    expect(requestUi(err(500))).toEqual({ name: 'error' })
  })
  it('한도 문구는 "24시간에 3회" — "내일 00:00" 이라고 하지 않는다', () => {
    const t = requestText({ name: 'rate_limited', retry_after: 5 * 3600 + 20 * 60 })
    expect(t).toContain('24시간에 3회')
    expect(t).toContain('약 5시간 20분 뒤')
    expect(t).not.toMatch(/내일|00:00|오늘/)
    expect(requestText({ name: 'rate_limited', retry_after: null })).toContain('24시간에 3회')
  })
  it('waitText', () => {
    expect(waitText(null)).toBe('')
    expect(waitText(90)).toBe('약 2분 뒤')
    expect(waitText(3600)).toBe('약 1시간 뒤')
    expect(waitText(3600 + 120)).toBe('약 1시간 뒤')
  })
})

describe('stepRows — 접수 → 대기 → 기본 점검 → 글 읽기 → 확인 → 끝', () => {
  const states = (j: ReviewJob) => stepRows(j).map((r) => r.state)
  const labels = (j: ReviewJob) => stepRows(j).map((r) => r.label)
  it('대기 중: 앞에 1건이면 "대기 2번째"', () => {
    const j = job({ ahead: 1 })
    expect(states(j)).toEqual(['done', 'now', 'todo', 'todo', 'todo', 'todo'])
    expect(labels(j)[1]).toBe('대기 2번째')
    expect(stepRows(job({ ahead: 0 }))[1]).toMatchObject({ label: '대기', note: '곧 시작해요' })
  })
  it('모델이 꺼져 있으면 대기 줄에 그 말을 적는다', () => {
    expect(stepRows(job({ model_ok: false }))[1].note).toBe('AI 서버가 꺼져 있어 기다리는 중이에요')
  })
  it('글 읽기는 서버가 준 칸 수만 보인다', () => {
    const j = job({ status: 'running', step: 'reading', sections_done: 2, sections_total: 4 })
    expect(states(j)).toEqual(['done', 'done', 'done', 'now', 'todo', 'todo'])
    expect(labels(j)[3]).toBe('글 읽기 2/4')
    expect(labels(job({ status: 'running', step: 'checks', sections_total: 4 }))[3]).toBe('글 읽기')
  })
  it('확인 단계와 끝', () => {
    expect(states(job({ status: 'running', step: 'verifying', sections_done: 4, sections_total: 4 }))).toEqual(['done', 'done', 'done', 'done', 'now', 'todo'])
    expect(states(job({ status: 'done' }))).toEqual(['done', 'done', 'done', 'done', 'done', 'done'])
  })
  it('문장 수·%·시간은 어디에도 없다', () => {
    for (const j of [job({ ahead: 3 }), job({ status: 'running', step: 'reading', sections_done: 1, sections_total: 5 }), job({ status: 'running', step: 'verifying' })]) {
      const all = stepRows(j).map((r) => `${r.label} ${r.note}`).join(' ') + announce(j).text
      expect(all).not.toMatch(/%|문장|초|분 남/)
    }
  })
})

describe('announce — 단계가 바뀔 때만 키가 바뀐다', () => {
  it('같은 단계에서 다시 물어도 같은 키', () => {
    const a = announce(job({ status: 'running', step: 'checks', poll_after_s: 3 }))
    const b = announce(job({ status: 'running', step: 'checks', poll_after_s: 5 }))
    expect(a.key).toBe(b.key)
  })
  it('단계·대기 순서·읽은 칸이 바뀌면 다른 키', () => {
    const keys = [
      job({ ahead: 2 }), job({ ahead: 1 }), job({ model_ok: false }), job({ status: 'running', step: 'checks' }),
      job({ status: 'running', step: 'reading', sections_done: 1, sections_total: 4 }), job({ status: 'running', step: 'reading', sections_done: 2, sections_total: 4 }),
      job({ status: 'running', step: 'verifying' }), job({ status: 'done' }), job({ status: 'failed' }),
    ].map((j) => announce(j).key)
    expect(new Set(keys).size).toBe(keys.length)
  })
  it('실패 이유는 정해진 문장', () => {
    expect(failText('model_timeout')).toBe('AI 서버가 제때 답하지 않았어요.')
    expect(failText('모르는 코드')).toBe('점검 도중에 멈췄어요.')
    expect(failText(null)).toBe('점검 도중에 멈췄어요.')
  })
})

describe('counts — 종류별 건수만', () => {
  it('처리·남음과 종류별 개수', () => {
    const items = [item(1, 'rewrite'), item(2, 'rewrite'), item(3, 'ask_fact'), item(4, 'remove')]
    const c = counts(items, { 1: { action: 'accepted' }, 4: { action: 'rejected' } })
    expect(c).toMatchObject({ total: 4, handled: 2, left: 2 })
    expect(c.byKind.map((k) => `${k.label} ${k.n}`)).toEqual(['고쳐쓰기 2', '사실 확인 1', '빼기 1'])
  })
})

describe('pickJobs — 지금 글의 점검과 앞 버전의 점검', () => {
  it('지금 글의 진행 중인 점검이 먼저', () => {
    const jobs = [job({ id: 3, status: 'failed' }), job({ id: 2, status: 'running' }), job({ id: 1, status: 'done', version_id: 9 })]
    expect(pickJobs(jobs, 10).current?.id).toBe(2)
    expect(pickJobs(jobs, 10).previous).toBeNull()
  })
  it('지금 글을 점검한 적이 없으면 앞 버전의 끝난 점검을 읽기용으로', () => {
    const jobs = [job({ id: 5, status: 'done', version_id: 9, stale: true })]
    expect(pickJobs(jobs, 10)).toMatchObject({ current: null, previous: { id: 5 } })
  })
  it('지금 글의 점검이 실패했으면 그것을 보이고, 앞 버전 결과도 같이', () => {
    const jobs = [job({ id: 6, status: 'failed' }), job({ id: 5, status: 'done', version_id: 9 })]
    expect(pickJobs(jobs, 10)).toMatchObject({ current: { id: 6 }, previous: { id: 5 } })
  })
})

describe('서버 응답 읽기(backend service 가 내는 모양)', () => {
  it('점검 한 건 — 대기 중에는 step·칸 수가 null 로 온다', () => {
    const j = toJob({ job: { id: 7, version_id: 3, version_seq: 2, status: 'queued', ahead: 1, step: null, sections_done: null, sections_total: null, model_ok: false, waiting_model: true, poll_after_s: 3, stale: false, partial: false, narrowed: true } })
    expect(j).toMatchObject({ id: 7, status: 'queued', ahead: 1, step: null, sections_done: 0, sections_total: 0, model_ok: false, narrowed: true, items: [] })
  })
  it('끝난 점검 — 제안은 rank_shown 순서, 내 반응은 항목에 붙어 온다', () => {
    const j = toJob({
      job: {
        id: 8, version_id: 3, status: 'done', ahead: null, partial: true, poll_after_s: null,
        items: [
          { id: 21, section: 'career', kind: 'ask_fact', severity: 'high', span_start: 4, span_end: 9, quote: '인용', suggestion: '물음', reason: '왜', rank_shown: 2, reaction: null },
          { id: 20, section: 'intro', kind: 'check', severity: 'low', span_start: 0, span_end: 0, quote: '', suggestion: null, reason: '왜', rank_shown: 1, reaction: { action: 'rejected', reason_code: 'already_there', at: 'x' } },
          { id: 22, section: '없는 칸', kind: 'rewrite' },
        ],
      },
    })
    expect(j?.partial).toBe(true)
    expect(j?.items.map((x) => x.id)).toEqual([20, 21])
    expect(j?.items[0].suggestion).toBe('')
    expect(j?.reactions).toEqual([{ item_id: 20, action: 'rejected', reason_code: 'already_there' }])
  })
  it('모르는 상태는 버린다', () => {
    expect(toJob({ job: { id: 1, status: 'waiting_model' } })).toBeNull()
    expect(toJob(null)).toBeNull()
  })
  it('점검 목록 — 새것 먼저 + 횟수', () => {
    const l = toReviewList({ jobs: [{ id: 1, status: 'done' }, { id: 4, status: 'queued', ahead: 0 }], quota: { limit: 3, used: 3, left: 0, retry_after_s: 600 }, ready: false })
    expect(l.jobs.map((j) => j.id)).toEqual([4, 1])
    expect(l.quota).toEqual({ limit: 3, used: 3, left: 0, retry_after_s: 600 })
    expect(l.ready).toBe(false)
  })
  it('이력서 한 건 — 글이 없는 이력서, 안내 문구와 판', () => {
    const d = toResumeDetail({
      resume: { id: 2, title: '프론트' }, version: null, versions: [],
      consents: { resume_notice: { current_version: '2026-12-09', wording: '안내', active: false } }, review_mode: 'narrowed',
    })
    expect(d).toMatchObject({ id: 2, title: '프론트', latest: null, versions: [], primary: null, narrowed: true })
    expect(d.consents.resume_notice).toEqual({ current_version: '2026-12-09', wording: '안내', active: false })
    const full = toResumeDetail({ resume: { id: 1, title: '백엔드' }, version: { id: 9, seq: 2, char_count: 5, created_at: 't', sections: { career: '가나다라마' }, contact: 'c' }, versions: [{ id: 8, seq: 1 }, { id: 9, seq: 2 }] })
    expect(full.latest).toMatchObject({ id: 9, seq: 2, contact: 'c', sections: { career: '가나다라마', intro: '' } })
    expect(full.versions.map((v) => v.seq)).toEqual([2, 1])
  })
})

describe('itemLabel — 점검 항목 이름표', () => {
  it('AI 말투 점검은 따로 이름을 붙인다', () => {
    expect(itemLabel({ kind: 'check', rubric_item: 'T0-AITONE-01' })).toBe('AI 말투')
  })
  it('그 밖은 종류 이름', () => {
    expect(itemLabel({ kind: 'check', rubric_item: 'T0-DATE-01' })).toBe('기본 점검')
    expect(itemLabel({ kind: 'ask_fact' })).toBe('사실 확인')
  })
})
