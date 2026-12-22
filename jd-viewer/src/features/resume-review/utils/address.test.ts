import { describe, expect, it } from 'vitest'
import { formatAddress, putAddress } from './address'

describe('formatAddress', () => {
  it('도로명 + 동 + 아파트 이름', () => {
    expect(
      formatAddress({ zonecode: '35000', roadAddress: '대전 중구 계백로 1', bname: '문화동', buildingName: '센트럴파크', apartment: 'Y' }),
    ).toBe('(35000) 대전 중구 계백로 1 (문화동, 센트럴파크)')
  })
  it('아파트가 아니면 건물 이름을 붙이지 않는다', () => {
    expect(formatAddress({ zonecode: '1', roadAddress: '길 2', bname: '리', buildingName: '상가', apartment: 'N' })).toBe('(1) 길 2')
  })
  it('도로명이 없으면 지번', () => {
    expect(formatAddress({ zonecode: '1', roadAddress: '', jibunAddress: '문화동 1-1' })).toBe('(1) 문화동 1-1')
  })
})

describe('putAddress', () => {
  it('있던 주소 줄을 바꾼다', () => {
    expect(putAddress('이름\n주소: 옛 주소\n전화: 1', '(1) 새 길', '3동 4호')).toBe('이름\n주소: (1) 새 길 3동 4호\n전화: 1')
  })
  it('없으면 끝에 붙인다', () => {
    expect(putAddress('이름\n', '(1) 길')).toBe('이름\n주소: (1) 길')
  })
  it('빈 칸이면 주소 줄만', () => {
    expect(putAddress('', '(1) 길')).toBe('주소: (1) 길')
  })
})
