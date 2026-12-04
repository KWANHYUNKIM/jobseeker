import { describe, expect, it } from 'vitest'
import { careerBandOf, estimateWage, type WageDoc } from './wage'

const doc: WageDoc = {
  year: '2025',
  source: { title: 't', url: 'u' },
  note: '',
  occupations: {
    '222': {
      name: '컴퓨터 시스템 및 소프트웨어 전문가',
      careers: {
        '1년미만': { annual_만원: 4152 },
        '1~3년미만': { annual_만원: 4952 },
        '3~5년미만': { annual_만원: 5518 },
        '5~10년미만': { annual_만원: 6878 },
        '10년이상': { annual_만원: 9140 },
      },
    },
    '223': { name: '데이터 및 네트워크', careers: { '1년미만': { annual_만원: 4505 } } },
  },
  sizes_college: {
    '전규모5인이상': { 전체: { annual_만원: 6466 } },
    '500인이상': { 전체: { annual_만원: 8929 } },
  },
}

describe('careerBandOf', () => {
  it('신입·무관은 신입 구간', () => {
    expect(careerBandOf('신입')).toMatchObject({ key: "1년미만", label: "신입 기준" })
    expect(careerBandOf('신입·경력')?.key).toBe('1년미만')
    expect(careerBandOf('경력무관')?.label).toBe('경력 무관 · 신입 기준')
    expect(careerBandOf('')?.key).toBe('1년미만')
  })
  it('경력 n년은 그 연차가 든 구간 — 범위면 아래쪽', () => {
    expect(careerBandOf('경력3년↑')).toMatchObject({ key: "3~5년미만", label: "경력 3년 기준", short: "3년차 기준" })
    expect(careerBandOf('경력 3~10년')?.key).toBe('3~5년미만')
    expect(careerBandOf('경력 2년 이상')?.key).toBe('1~3년미만')
    expect(careerBandOf('경력10년↑')?.key).toBe('10년이상')
  })
  it('연차 없는 경력은 1~3년으로 표시하고 그렇다고 적는다', () => {
    expect(careerBandOf('경력')?.label).toContain('연차 미표기')
  })
})

describe('제목 직급·해외·직종', () => {
  it('경력 칸이 비면 제목의 Senior·주니어를 본다', () => {
    expect(careerBandOf('', 'Senior Platform Engineer')?.key).toBe('5~10년미만')
    expect(careerBandOf('경력무관', '[네이버] 주니어 백엔드')?.key).toBe('1~3년미만')
    expect(careerBandOf('경력 3년↑', 'Senior Engineer')?.key).toBe('3~5년미만')
  })
  it('해외 공고는 추정하지 않는다', () => {
    expect(estimateWage(doc, { title: 'Backend', career: '', overseas: true })).toBeNull()
  })
  it("linux 는 디자이너가 아니다", () => {
    expect(estimateWage(doc, { title: 'Senior Linux Engineer', career: '' })?.occName).toContain('소프트웨어')
  })
})

describe('estimateWage', () => {
  it('제목으로 직종, 경력으로 구간을 고른다', () => {
    expect(estimateWage(doc, { title: '백엔드 개발자', career: '경력 3년 이상' })?.annual).toBe(5520)
    expect(estimateWage(doc, { title: '데이터 엔지니어', career: '신입' })?.annual).toBe(4510)
  })
  it('대기업은 규모 보정, 중소기업은 보정하지 않는다', () => {
    const big = estimateWage(doc, { title: '백엔드 개발자', career: '신입', company_size: '대기업' })
    expect(big?.sizeLabel).toBe('500인이상')
    expect(big?.annual).toBe(Math.round((4152 * 8929) / 6466 / 10) * 10)
    expect(estimateWage(doc, { title: '백엔드 개발자', career: '신입', company_size: '중소기업' })?.annual).toBe(4150)
  })
})
