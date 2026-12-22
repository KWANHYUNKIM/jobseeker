import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import { mockAiCheck } from '../mockAiCheck'
import { AiCheckPanel, AiCheckResult } from './AiCheckPanel'

const SECTIONS = {
  intro: [
    '저는 사용자 경험을 중요하게 생각하는 백엔드 개발자입니다.',
    '또한, 대규모 트래픽 환경에서 시스템을 운영했습니다.',
    '주문 시스템을 설계하며, 장애 대응 체계를 마련했습니다.',
    '특히, 캐시 계층을 도입하여 응답 속도를 개선했습니다.',
    '이 경험은 큰 밑거름이 되었습니다.',
    '결제 모듈을 Java 로 새로 만들었습니다.',
    '사내 어드민 화면을 React 로 옮겼습니다.',
    '신입 두 명의 코드 리뷰를 맡았습니다.',
    '앞으로도 끊임없이 성장하는 개발자가 되겠습니다.',
  ].join('\n'),
  career: '',
  project: '',
  skill: '',
  edu: '',
}

describe('AiCheckResult', () => {
  const check = mockAiCheck(SECTIONS, 3)

  it('수준·표·참고 문구·출처, 점수 말 없음', () => {
    const html = renderToStaticMarkup(<AiCheckResult check={check} sections={SECTIONS} />)
    expect(html).toContain('AI 글 흔적')
    expect(html).toContain('3단계 중')
    expect(html).toContain('참고 지표예요 · 판정이 아니에요')
    expect(html).toContain('<table')
    expect(html).toContain('<caption')
    expect(html).toContain('KatFishNet')
    expect(html).toContain('v3')
    expect(html).not.toMatch(/점수|확률|합격/)
  })

  it('걸린 문장을 글 속에서 <mark> 로, 이유 목록과 번호가 맞는다', () => {
    const html = renderToStaticMarkup(<AiCheckResult check={check} sections={SECTIONS} />)
    const marks = html.match(/<mark/g) ?? []
    expect(marks.length).toBe(check.findings.length)
    expect(html).toContain('1번 단서')
    expect(html).toContain(`걸린 문장 ${check.findings.length}개`)
  })

  it('compact(폼 옆) — 글 속 강조 없이 목록만', () => {
    const html = renderToStaticMarkup(<AiCheckResult check={check} sections={SECTIONS} compact />)
    expect(html).not.toContain('<mark')
    expect(html).toContain('걸린 문장과 이유')
  })

  it('글이 바뀐 결과는 강조를 그리지 않고 알린다', () => {
    const html = renderToStaticMarkup(<AiCheckResult check={check} sections={SECTIONS} stale />)
    expect(html).toContain('글이 바뀌었어요')
    expect(html).not.toContain('<mark')
  })

  it('짧은 글', () => {
    const short = mockAiCheck({ ...SECTIONS, intro: '저는 성실한 개발자입니다.' })
    const html = renderToStaticMarkup(<AiCheckResult check={short} />)
    expect(html).toContain('판단하기에 짧아요')
  })
})

describe('AiCheckPanel', () => {
  it('처음에는 단추와 안내만 — 결과 없음', () => {
    const html = renderToStaticMarkup(<AiCheckPanel run={() => Promise.resolve(mockAiCheck(SECTIONS))} buttonLabel="검사" title="저장 전에 AI 글 검사" compact />)
    expect(html).toContain('저장 전에 AI 글 검사')
    expect(html).toContain('type="button"')
    expect(html).toContain('점검 횟수를 쓰지 않고')
    expect(html).not.toContain('<table')
  })
})
