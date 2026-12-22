import { describe, expect, it } from 'vitest'
import { pastedSections, pasteToForm, tagCounts, tagLines } from './pasteSplit'
import { serialize } from './resumeBlocks'

// 지어낸 예시(시안 C 의 인물). 진짜 회원 글 아님.
const PASTED = `김서준
010-0000-0000 | seojun.dev@example.com
github.com/seojun-dev

자기소개
결제와 정산 서버를 3년 동안 만들어 온 백엔드 개발자입니다.

경력사항
루프페이 | 결제플랫폼팀 | 백엔드 개발자 | 2024.03 ~ 재직중
· 가맹점 정산 배치를 병렬 처리로 바꿔 실행 시간을 40분에서 12분으로 줄였습니다.
· 결제 승인 API에 Redis 캐시를 도입해 조회 응답 시간을 줄였습니다.
희망연봉 회사내규에 따름 · 희망근무지 서울

프로젝트
가맹점 정산 조회 개편 (2025.02 ~ 2025.06, 4명)
사용 기술: Java, Spring Boot, MySQL
· 느린 쿼리 3건에 인덱스를 추가해 p95 응답을 2.1초에서 0.4초로 줄였습니다.
1 / 2
보유 기술
보유 기술: Java, Kotlin, Spring Boot, JPA
학력사항
한빛대학교 컴퓨터공학과 2018.03 ~ 2022.02 졸업
정보처리기사 (2021.11)
TOEIC 850 (2024.05)
병역: 군필`

describe('tagLines', () => {
  const lines = tagLines(PASTED)
  const tagOf = (start: string) => lines.find((l) => l.text.startsWith(start))!

  it('tags headings, contact lines, and unknown lines', () => {
    expect(tagOf('김서준').tag).toBe('contact')
    expect(tagOf('010-').tag).toBe('contact')
    expect(tagOf('github').tag).toBe('contact')
    expect(tagOf('자기소개')).toMatchObject({ tag: 'intro', heading: true })
    expect(tagOf('경력사항')).toMatchObject({ tag: 'career', heading: true })
    expect(tagOf('루프페이').tag).toBe('career')
    expect(tagOf('희망연봉').tag).toBe('undecided')
    expect(tagOf('1 / 2').tag).toBe('undecided')
    expect(tagOf('병역').tag).toBe('undecided')
    expect(tagOf('보유 기술:').tag).toBe('skill')
    expect(tagOf('TOEIC').tag).toBe('edu')
    expect(tagCounts(lines).undecided).toBe(3)
  })

  it('saves as-is: verbatim lines per section, headings and undecided lines left out', () => {
    const { sections, contact } = pastedSections(lines)
    expect(contact).toBe('김서준\n010-0000-0000 | seojun.dev@example.com\ngithub.com/seojun-dev')
    expect(sections.career.split('\n')).toHaveLength(3)
    expect(sections.career).not.toContain('희망연봉')
    expect(sections.project).not.toContain('1 / 2')
    expect(sections.intro).toBe('결제와 정산 서버를 3년 동안 만들어 온 백엔드 개발자입니다.')
    const moved = lines.map((l) => (l.text.startsWith('병역') ? { ...l, tag: 'edu' as const } : l))
    expect(pastedSections(moved).sections.edu.endsWith('병역: 군필')).toBe(true)
  })

  it('fills the blocks of form A', () => {
    const f = pasteToForm(lines)
    expect(f.career[0]).toMatchObject({ company: '루프페이', team: '결제플랫폼팀', title: '백엔드 개발자', from: '2024.03', current: true })
    expect(f.career[0].lines).toHaveLength(2)
    expect(f.project[0]).toMatchObject({ name: '가맹점 정산 조회 개편', from: '2025.02', to: '2025.06', size: '4', tech: ['Java', 'Spring Boot', 'MySQL'] })
    expect(f.skill[0].items).toEqual(['Java', 'Kotlin', 'Spring Boot', 'JPA'])
    expect(f.schools[0]).toMatchObject({ school: '한빛대학교', major: '컴퓨터공학과', from: '2018.03', to: '2022.02', status: '졸업' })
    expect(f.certs[0]).toMatchObject({ name: '정보처리기사', date: '2021.11' })
    expect(f.langs[0]).toMatchObject({ test: 'TOEIC', score: '850', date: '2024.05' })
    expect(f.contact).toMatchObject({ name: '김서준', phone: '010-0000-0000', email: 'seojun.dev@example.com', link: 'github.com/seojun-dev' })
    expect(serialize(f).sections.career.startsWith('루프페이 · 결제플랫폼팀 · 백엔드 개발자 · 2024.03 ~ 재직 중\n- 가맹점')).toBe(true)
  })

  it('never drops a kept line when it cannot make a block', () => {
    const f = pasteToForm(tagLines('경력\n회사를 다니며 여러 일을 했습니다.\n두 번째 문단입니다.'))
    expect(f.career).toEqual([])
    expect(f.careerExtra).toBe('회사를 다니며 여러 일을 했습니다.\n두 번째 문단입니다.')
  })
})
