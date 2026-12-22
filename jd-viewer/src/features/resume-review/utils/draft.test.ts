import { describe, expect, it } from 'vitest'
import type { ReviewItem } from '../api'
import { previousFacts } from './draft'
import { askFactText, assembleDraft, composeTag, interviewFollowUps, decisionsFromReactions, fillSlots, moveTarget, numberItems, placeItems, questionsOf, resolveSpan, slotsOf } from './draft'
import { EMPTY_SECTIONS, sliceCp, splitBlocks, type SectionKey, type Sections } from './sections'

const S: Sections = {
  ...EMPTY_SECTIONS,
  intro: '2년 차 백엔드 개발자입니다.\n열정적으로 배웁니다.',
  career: '결제 서버 개발을 담당했습니다.\nRedis 캐시를 도입했습니다.\n사이드 프로젝트 모아장부 (4인)',
  project: '정산 조회 API를 개발했습니다.',
}
let nextId = 1
function item(section: SectionKey, kind: ReviewItem['kind'], quote: string, suggestion = ''): ReviewItem {
  const at = quote ? Array.from(S[section].slice(0, S[section].indexOf(quote))).length : 0
  return { id: nextId++, seq: nextId, section, kind, severity: null, span_start: at, span_end: at + Array.from(quote).length, quote, suggestion, reason: '' }
}

describe('앞 버전의 사실 확인', () => {
  const quote = 'Redis 캐시를 도입했습니다.'
  const fact = item('career', 'ask_fact', quote, '변경 전?\n변경 후?')
  const answers = { [fact.id]: ['200ms', '50ms'] }
  it('최신 글의 위치가 달라져도 정확한 인용 하나에만 답을 추가한다', () => {
    const latest = { ...S, career: '새 경력\n' + S.career }
    const result = previousFacts(latest, [fact], answers)
    expect(result.sections.career).toBe(latest.career.replace(quote, quote + ' (200ms, 50ms)'))
    expect(result.applied).toEqual([fact.id])
  })
  it.each(['수정한 글', quote + quote, quote + ' (기존 답)', ''])('인용이 모호하면 글은 유지하고 답만 보여 준다 (%s)', career => {
    const result = previousFacts({ ...S, career }, [fact], answers)
    expect(result.sections.career).toBe(career)
    expect(result.notes[0].text).toBe('200ms, 50ms')
  })
  it('두 번째 질문부터 입력해도 답을 모두 쓰기 전에는 넣지 않는다', () => {
    const partial: string[] = []
    partial[1] = '50ms'
    expect(previousFacts(S, [fact], { [fact.id]: partial }).applied).toEqual([])
  })
})

describe('resolveSpan', () => {
  it('서버 자리가 원문과 맞으면 그대로', () => {
    const it1 = item('career', 'rewrite', 'Redis 캐시를 도입했습니다.')
    const span = resolveSpan(S.career, it1)!
    expect(sliceCp(S.career, span.start, span.end)).toBe(it1.quote)
  })
  it('자리가 어긋나면 글에서 인용을 찾는다, 없으면 null', () => {
    const off = { ...item('career', 'rewrite', 'Redis 캐시를 도입했습니다.'), span_start: 0, span_end: 5 }
    const span = resolveSpan(S.career, off)!
    expect(sliceCp(S.career, span.start, span.end)).toBe(off.quote)
    expect(resolveSpan(S.career, { span_start: 0, span_end: 3, quote: '글에 없는 문장' })).toBeNull()
    expect(resolveSpan(S.career, { span_start: 0, span_end: 0, quote: '' })).toBeNull()
  })
})

describe('빈칸과 물음', () => {
  it('고친 글의 [빈칸]을 찾고, 다 채워야만 글이 된다', () => {
    const t = '결제 서버에서 [맡은 기능]을 개발해 [달라진 점]을 만들었습니다.'
    expect(slotsOf(t)).toEqual(['맡은 기능', '달라진 점'])
    expect(fillSlots(t, ['환불 API', ''])).toBeNull()
    expect(fillSlots(t, ['환불 API'])).toBeNull()
    expect(fillSlots(t, [' 환불 API ', '처리 시간 단축'])).toBe('결제 서버에서 환불 API을 개발해 처리 시간 단축을 만들었습니다.')
    expect(fillSlots('빈칸 없는 글', [])).toBe('빈칸 없는 글')
  })
  it('사실 확인은 내가 적은 답만 들어간다 — 하나라도 비면 반영할 수 없다', () => {
    expect(questionsOf('도입 전은?\n\n 도입 후는? ')).toEqual(['도입 전은?', '도입 후는?'])
    expect(askFactText('캐시를 도입했습니다.', ['800ms', ''], 2)).toBeNull()
    expect(askFactText('캐시를 도입했습니다.', ['800ms'], 2)).toBeNull()
    expect(askFactText('캐시를 도입했습니다.', ['800ms', '120ms'], 2)).toBe('캐시를 도입했습니다. (800ms, 120ms)')
  })
  it('옮길 칸은 제안 글에서 찾고, 못 찾으면 null', () => {
    expect(moveTarget({ section: 'career', suggestion: '프로젝트 칸으로 옮기기' })).toBe('project')
    expect(moveTarget({ section: 'career', suggestion: '경력 → 프로젝트' })).toBe('project')
    expect(moveTarget({ section: 'career', suggestion: '다른 곳으로' })).toBeNull()
  })
})

describe('assembleDraft — 반영한 제안으로 새 버전 초안', () => {
  const rewrite = item('career', 'rewrite', '결제 서버 개발을 담당했습니다.', '결제 서버의 환불 API를 만들었습니다.')
  const slot = item('project', 'rewrite', '정산 조회 API를 개발했습니다.', '정산 조회 API의 [맡은 일]을 했습니다.')
  const ask = item('career', 'ask_fact', 'Redis 캐시를 도입했습니다.', '얼마나 빨라졌나요?')
  const remove = item('intro', 'remove', '열정적으로 배웁니다.')
  const move = item('career', 'move', '사이드 프로젝트 모아장부 (4인)', '프로젝트 칸으로 옮기기')
  const check = item('edu', 'check', '')
  const items = [rewrite, slot, ask, remove, move, check]

  it('아무것도 고르지 않으면 원문 그대로, 원본은 바뀌지 않는다', () => {
    const before = JSON.stringify(S)
    const d = assembleDraft(S, items, {})
    expect(d.sections).toEqual(S)
    expect(d.applied).toEqual([])
    expect(JSON.stringify(S)).toBe(before)
  })
  it('반영 = 제안 글로 바꾼다, 넘긴 것은 그대로', () => {
    const d = assembleDraft(S, items, { [rewrite.id]: { action: 'accepted' }, [ask.id]: { action: 'rejected', reason: 'not_true' } })
    expect(d.sections.career).toBe('결제 서버의 환불 API를 만들었습니다.\nRedis 캐시를 도입했습니다.\n사이드 프로젝트 모아장부 (4인)')
    expect(d.applied).toEqual([rewrite.id])
    expect(d.manual).toEqual([])
  })
  it('고쳐서 반영 = 내가 쓴 글이 들어간다', () => {
    const d = assembleDraft(S, items, { [rewrite.id]: { action: 'edited', text: ' 환불 API를 맡았습니다. ' } })
    expect(d.sections.career.split('\n')[0]).toBe('환불 API를 맡았습니다.')
  })
  it('빈칸이 남은 고친 글은 넣지 않는다(대괄호가 이력서에 들어가지 않게)', () => {
    const raw = assembleDraft(S, items, { [slot.id]: { action: 'accepted' } })
    expect(raw.sections.project).toBe(S.project)
    expect(raw.manual).toEqual([slot.id])
    const filled = assembleDraft(S, items, { [slot.id]: { action: 'accepted', text: '정산 조회 API의 설계를 했습니다.' } })
    expect(filled.sections.project).toBe('정산 조회 API의 설계를 했습니다.')
  })
  it('사실 확인은 내 답이 있을 때만 글이 바뀐다 — 새로 고친 뒤(답이 메모리에 없음)에는 손대지 않는다', () => {
    const none = assembleDraft(S, items, { [ask.id]: { action: 'accepted' } })
    expect(none.sections.career).toBe(S.career)
    expect(none.manual).toEqual([ask.id])
    const mine = assembleDraft(S, items, { [ask.id]: { action: 'accepted', text: 'Redis 캐시를 도입했습니다. (800ms, 120ms)' } })
    expect(mine.sections.career.split('\n')[1]).toBe('Redis 캐시를 도입했습니다. (800ms, 120ms)')
  })
  it('빼기 = 문장과 빈 줄을 같이 치운다', () => {
    const d = assembleDraft(S, items, { [remove.id]: { action: 'accepted' } })
    expect(d.sections.intro).toBe('2년 차 백엔드 개발자입니다.')
  })
  it('옮기기 = 원래 칸에서 빼고 가리킨 칸 끝에 붙인다', () => {
    const d = assembleDraft(S, items, { [move.id]: { action: 'accepted' } })
    expect(d.sections.career).toBe('결제 서버 개발을 담당했습니다.\nRedis 캐시를 도입했습니다.')
    expect(d.sections.project).toBe('정산 조회 API를 개발했습니다.\n사이드 프로젝트 모아장부 (4인)')
  })
  it('기본 점검(check)은 확인만 — 글을 바꾸지 않고 "못 넣음"으로도 세지 않는다', () => {
    const d = assembleDraft(S, items, { [check.id]: { action: 'accepted' } })
    expect(d.sections).toEqual(S)
    expect(d).toMatchObject({ applied: [], manual: [] })
  })
  it('한 칸에 여러 개를 같이 반영해도 자리가 밀리지 않고, 새 글에서의 자리를 돌려준다', () => {
    const d = assembleDraft(S, items, {
      [rewrite.id]: { action: 'accepted' },
      [ask.id]: { action: 'accepted', text: 'Redis 캐시로 조회를 800ms에서 120ms로 줄였습니다.' },
      [move.id]: { action: 'accepted' },
    })
    expect(d.sections.career).toBe('결제 서버의 환불 API를 만들었습니다.\nRedis 캐시로 조회를 800ms에서 120ms로 줄였습니다.')
    expect(d.applied).toEqual([rewrite.id, ask.id, move.id])
    const at = (id: number) => d.spans.find((x) => x.item_id === id)!
    expect(sliceCp(d.sections.career, at(rewrite.id).span_start, at(rewrite.id).span_end)).toBe('결제 서버의 환불 API를 만들었습니다.')
    expect(sliceCp(d.sections.career, at(ask.id).span_start, at(ask.id).span_end)).toBe('Redis 캐시로 조회를 800ms에서 120ms로 줄였습니다.')
    expect(at(move.id).span_end - at(move.id).span_start).toBe(0)
  })
  it('같은 자리를 가리키는 두 제안은 앞의 것만 넣고 뒤의 것은 사람에게 맡긴다', () => {
    const dup = { ...rewrite, id: 900, suggestion: '다른 고친 글입니다.' }
    const d = assembleDraft(S, [rewrite, dup], { [rewrite.id]: { action: 'accepted' }, 900: { action: 'accepted' } })
    expect(d.applied).toEqual([rewrite.id])
    expect(d.manual).toEqual([900])
  })
  it('자리를 못 찾은 제안은 글에 손대지 않는다', () => {
    const lost = { ...rewrite, id: 901, quote: '글에 없는 문장', span_start: 0, span_end: 4 }
    const d = assembleDraft(S, [lost], { 901: { action: 'accepted' } })
    expect(d.sections).toEqual(S)
    expect(d.manual).toEqual([901])
  })
})

describe('화면 번호와 문장에 붙이기', () => {
  it('글에 나오는 순서로 1부터 — 서버 순서와 달라도', () => {
    const a = item('project', 'rewrite', '정산 조회 API를 개발했습니다.')
    const b = item('career', 'rewrite', 'Redis 캐시를 도입했습니다.')
    const c = item('career', 'rewrite', '결제 서버 개발을 담당했습니다.')
    const d = item('intro', 'check', '')
    expect(numberItems(S, [a, b, c, d]).map((x) => [x.item.id, x.n])).toEqual([[d.id, 1], [c.id, 2], [b.id, 3], [a.id, 4]])
  })
  it('제안은 겹치는 첫 문장 조각에, 자리 없는 제안은 칸 전체로', () => {
    const b = item('career', 'rewrite', 'Redis 캐시를 도입했습니다.')
    const loose = { ...item('career', 'check', ''), span_start: 0, span_end: 0 }
    const blocks = splitBlocks(S.career)
    const placed = placeItems(S.career, blocks, [{ item: b, n: 1 }, { item: loose, n: 2 }])
    expect([...placed.byBlock.keys()]).toEqual([1])
    expect(placed.loose.map((x) => x.n)).toEqual([2])
  })
  it('서버가 기억하는 마지막 반응으로 결정을 되살린다(고친 글은 없다)', () => {
    expect(decisionsFromReactions([{ item_id: 3, action: 'rejected', reason_code: 'too_generic' }, { item_id: 4, action: 'edited', reason_code: null }])).toEqual({
      3: { action: 'rejected', reason: 'too_generic' },
      4: { action: 'edited', reason: undefined },
    })
  })
})

describe('interviewFollowUps', () => {
  it('내 답의 숫자로 측정 질문을 먼저, 그다음 선택 이유와 내 몫 — 날짜는 측정값이 아니다', () => {
    const q = interviewFollowUps(['820ms', '2024년 3월부터 190ms'])
    expect(q).toHaveLength(3)
    expect(q[0].startsWith('820ms → 190ms')).toBe(true)
    expect(q.join(' ')).not.toContain('2024')
  })
  it('숫자가 없으면 측정 질문 없이 두 개', () => {
    expect(interviewFollowUps(['인덱스를 다시 설계했어요'])).toHaveLength(2)
  })
})

describe('interviewFollowUps · 단위와 날짜', () => {
  it('네 자리 수도 측정값이고, 같은 단위만 전→후로 잇고, 조사는 딸려 오지 않는다', () => {
    expect(interviewFollowUps(['1200ms에서', '300ms로'])[0].startsWith('1200ms → 300ms')).toBe(true)
    expect(interviewFollowUps(['4명이 3일 만에'])[0].startsWith('4명, 3일')).toBe(true)
    expect(interviewFollowUps(['5배로 늘렸어요'])[0].startsWith('5배 ')).toBe(true)
    expect(interviewFollowUps(['2023년 11월에 했어요'])).toHaveLength(2)
  })
  it('기술 이름·버전의 숫자는 측정값이 아니고, 대·만·GB 단위도 읽는다', () => {
    expect(interviewFollowUps(['Java 17, Spring Boot 3'])).toHaveLength(2)
    expect(interviewFollowUps(['S3로 옮겨 200ms'])[0].startsWith('200ms —')).toBe(true)
    expect(interviewFollowUps(['EC2 4대', '2대'])[0].startsWith('4대 → 2대')).toBe(true)
    expect(interviewFollowUps(['16gb', '32GB'])[0].startsWith('16gb → 32GB')).toBe(true)
  })
})

describe('composeTag', () => {
  it('끝난 compose 줄에만 고름을 단다(실패·대기 줄은 서버가 404)', () => {
    const c = { id: 7, status: 'done' as const, sentence: null, dropped: true, reason: 'c8_thin', poll_after_s: null }
    expect(composeTag(c, 'fallback')).toEqual({ compose: { id: 7, outcome: 'fallback' } })
    expect(composeTag({ ...c, status: 'failed' }, 'rejected')).toEqual({})
    expect(composeTag(undefined, 'accepted')).toEqual({})
  })
})
