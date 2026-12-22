import { describe, expect, it } from 'vitest'
import { dice, matchRoleLines, normLine, plainRole, roleTokens } from './roleText'

describe('roleTokens', () => {
  it('굵게·출처 번호·추론을 조각으로 나눈다', () => {
    expect(roleTokens('같은 용량이면 **10배** 비쌌다.[2] {추론}')).toEqual([
      { kind: 'text', text: '같은 용량이면 ' },
      { kind: 'bold', text: '10배' },
      { kind: 'text', text: ' 비쌌다.' },
      { kind: 'ref', n: 2 },
      { kind: 'text', text: ' ' },
      { kind: 'guess' },
    ])
  })
})

describe('roleTokens 안전', () => {
  it('문자열이 아니면 빈 목록 — 던지지 않는다', () => {
    expect(roleTokens(undefined)).toEqual([])
    expect(roleTokens(42)).toEqual([])
    expect(roleTokens(null)).toEqual([])
    expect(roleTokens({ a: 1 })).toEqual([])
    expect(normLine(undefined)).toBe('')
  })
  it('출처 번호 앞 공백을 지운다("다 ³ ." → "다³.")', () => {
    expect(roleTokens('된다 [3].')).toEqual([
      { kind: 'text', text: '된다' },
      { kind: 'ref', n: 3 },
      { kind: 'text', text: '.' },
    ])
  })
  it('plainRole 은 표기를 지운 맨 글', () => {
    expect(plainRole('**굵게** 쓴다[1] {추론}')).toBe('굵게 쓴다 (추론)')
    expect(plainRole(undefined)).toBe('')
  })
})

describe('matchRoleLines', () => {
  const lines = [
    { quote: 'SQL의 언어를 자유롭게 다룰 수 있는 분이 필요해요.' },
    { quote: 'Hadoop-Ecosystem 환경의 데이터처리 기술 활용 경험이 있으면 더 좋아요.' },
    { quote: '차량 제어기 SW 통합 및 배포' },
    { quote: '다양한 차종과 프로젝트의 통합 일정 관리' },
    { quote: '임베디스 SW 개발 경력 8년 이상' },
  ]
  it('글머리표·공백·문장부호가 달라도 같은 줄로 본다', () => {
    expect(matchRoleLines(lines, '- SQL의 언어를  자유롭게 다룰 수 있는 분이 필요해요', new Set())).toEqual([lines[0]])
  })
  it('짧거나 다른 줄은 맞추지 않는다', () => {
    expect(matchRoleLines(lines, '- SQL', new Set())).toEqual([])
    expect(matchRoleLines(lines, '- Kubernetes 운영 경험이 있으면 좋아요', new Set())).toEqual([])
  })
  it('사이트가 합친 한 줄은 풀이 둘을 받는다', () => {
    const hits = matchRoleLines(lines, '• 차량 제어기 SW 통합 및 배포 - 다양한 차종과 프로젝트의 통합 일정 관리', new Set())
    expect(hits).toEqual([lines[2], lines[3]])
  })
  it('같은 풀이를 두 줄에 붙이지 않는다(used 공유)', () => {
    const used = new Set<(typeof lines)[number]>()
    expect(matchRoleLines(lines, 'SQL의 언어를 자유롭게 다룰 수 있는 분이 필요해요', used)).toEqual([lines[0]])
    expect(matchRoleLines(lines, 'SQL의 언어를 자유롭게 다룰 수 있는 분이 필요해요', used)).toEqual([])
  })
  it('오타("임베디스"/"임베디드")는 글자쌍 겹침 0.8 이상이면 같은 줄', () => {
    expect(dice(normLine('임베디드 SW 개발 경력 8년 이상'), normLine(lines[4].quote))).toBeGreaterThanOrEqual(0.8)
    expect(matchRoleLines(lines, '임베디드 SW 개발 경력 8년 이상', new Set())).toEqual([lines[4]])
  })
  it('비슷한 길이의 다른 줄은 0.8 미만 → 맞추지 않는다', () => {
    expect(matchRoleLines(lines, '클라우드 인프라 운영 경력 5년 이상', new Set())).toEqual([])
  })
})
