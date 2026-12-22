import { describe, expect, it } from 'vitest'
import { BODY_MAX, charCount, EMPTY_SECTIONS, normalizeSections, sameBody, sliceCp, splitBlocks, tooShortToReview, totalChars, validateForm } from './sections'

const body = (p: Partial<typeof EMPTY_SECTIONS> = {}) => ({ ...EMPTY_SECTIONS, ...p })

describe('charCount · totalChars', () => {
  it('서버(char_length)처럼 코드 포인트로 센다 — 이모지는 1자', () => {
    expect(charCount('가나다')).toBe(3)
    expect(charCount('A😀B')).toBe(3)
    expect('A😀B'.length).toBe(4)
    expect(charCount('줄\n바꿈')).toBe(4)
  })
  it('합계는 다섯 칸만 — 연락처는 세지 않는다', () => {
    expect(totalChars(body({ intro: '가나', career: '다라마', edu: '바' }))).toBe(6)
  })
})

describe('validateForm', () => {
  const ok = { title: '백엔드', sections: body({ career: '결제 서버를 만들었습니다.' }), contact: '' }
  it('경력이나 프로젝트 하나만 있으면 저장할 수 있다', () => {
    expect(validateForm(ok)).toEqual([])
    expect(validateForm({ ...ok, sections: body({ project: '정산 조회 개편' }) })).toEqual([])
  })
  it('경력·프로젝트가 둘 다 비면(공백뿐이어도) 막는다', () => {
    expect(validateForm({ ...ok, sections: body({ intro: '소개만', career: '  \n' }) })).toEqual(['career_or_project_required'])
  })
  it('이름이 없거나 길면 막는다', () => {
    expect(validateForm({ ...ok, title: '  ' })).toEqual(['title_required'])
    expect(validateForm({ ...ok, title: '가'.repeat(81) })).toEqual(['title_too_long'])
  })
  it('다섯 칸 합이 20,000자까지는 되고 20,001자는 안 된다', () => {
    const at = (n: number) => validateForm({ ...ok, sections: body({ career: '가'.repeat(n - 5), skill: 'Java ' }) })
    expect(at(BODY_MAX)).toEqual([])
    expect(at(BODY_MAX + 1)).toEqual(['body_too_long'])
  })
  it('연락처는 1,000자까지 — 본문 한도와 따로 센다', () => {
    expect(validateForm({ ...ok, contact: '0'.repeat(1000) })).toEqual([])
    expect(validateForm({ ...ok, contact: '0'.repeat(1001) })).toEqual(['contact_too_long'])
  })
})

describe('tooShortToReview · sameBody · normalizeSections', () => {
  it('300자 미만이면 점검하기엔 짧다(저장은 된다)', () => {
    expect(tooShortToReview(body({ career: '가'.repeat(299) }))).toBe(true)
    expect(tooShortToReview(body({ career: '가'.repeat(300) }))).toBe(false)
  })
  it('같은 글인지는 다섯 칸 + 연락처로 본다', () => {
    const a = { sections: body({ career: '가' }), contact: 'x' }
    expect(sameBody(a, { sections: body({ career: '가' }), contact: 'x' })).toBe(true)
    expect(sameBody(a, { sections: body({ career: '가' }), contact: 'y' })).toBe(false)
    expect(sameBody(a, { sections: body({ career: '나' }), contact: 'x' })).toBe(false)
  })
  it('서버가 칸을 덜 줘도 빈 글로 채운다', () => {
    expect(normalizeSections({ career: '가', skill: 3 })).toEqual(body({ career: '가' }))
    expect(normalizeSections(null)).toEqual(EMPTY_SECTIONS)
  })
})

describe('splitBlocks', () => {
  it('줄바꿈과 문장 끝에서 끊고, 자리는 원문 그대로를 가리킨다', () => {
    const text = '결제 서버를 만들었습니다. 캐시를 넣었습니다.\n정산 배치 작업'
    const blocks = splitBlocks(text)
    expect(blocks.map((b) => b.text)).toEqual(['결제 서버를 만들었습니다.', '캐시를 넣었습니다.', '정산 배치 작업'])
    for (const b of blocks) expect(sliceCp(text, b.start, b.end)).toBe(b.text)
  })
  it('날짜·버전의 점에서는 끊지 않는다', () => {
    expect(splitBlocks('루프페이 · 2024.03 ~ 재직 중').map((b) => b.text)).toEqual(['루프페이 · 2024.03 ~ 재직 중'])
    expect(splitBlocks('Java 17. Spring Boot 3. 을 썼습니다.')).toHaveLength(1)
  })
  it('빈 줄은 조각이 아니다', () => {
    expect(splitBlocks('가\n\n  \n나')).toHaveLength(2)
    expect(splitBlocks('')).toEqual([])
  })
})
