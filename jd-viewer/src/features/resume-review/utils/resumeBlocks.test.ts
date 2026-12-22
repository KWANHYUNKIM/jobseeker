import { describe, expect, it } from 'vitest'
import {
  blockIssues,
  emptyForm,
  newKey,
  normalizeForm,
  parseSections,
  serialize,
  serializeSections,
  stripKeys,
  tidyPeriod,
  type ResumeFormState,
} from './resumeBlocks'
import { SECTION_KEYS } from './sections'

// 지어낸 예시(진짜 회원 글 아님).
function sample(): ResumeFormState {
  return {
    intro: '결제와 정산 서버를 3년 동안 만들어 온 백엔드 개발자입니다.\n장애가 나기 전에 숫자로 먼저 봅니다.',
    career: [
      { key: newKey(), company: '루프페이', team: '결제플랫폼팀', title: '백엔드 개발자', from: '2024.03', to: '', current: true, lines: ['가맹점 정산 배치를 병렬 처리로 바꿔 실행 시간을 40분에서 12분으로 줄였습니다.', '결제 승인 API에 Redis 캐시를 도입했습니다.'] },
      { key: newKey(), company: '한빛소프트', team: 'SM운영팀', title: '', from: '2022.07', to: '2024.02', current: false, lines: ['사내 결제 관리자 화면을 운영했습니다.'] },
      { key: newKey(), company: '가나다랩스', team: '', title: '주니어 개발자', from: '2021.01', to: '2021.12', current: false, lines: [''] },
    ],
    careerExtra: '',
    project: [
      { key: newKey(), name: '가맹점 정산 조회 개편', from: '2025.02', to: '2025.06', current: false, size: '4', role: '백엔드 · API 설계'.replace(' · ', '·'), tech: ['Java', 'Spring Boot', 'MySQL'], lines: ['느린 쿼리 3건에 인덱스를 추가해 p95 응답을 2.1초에서 0.4초로 줄였습니다.'] },
      { key: newKey(), name: '모아장부', from: '2025.08', to: '', current: true, size: '', role: '', tech: [], lines: ['가계부 동기화 서버를 만들었습니다.'] },
    ],
    projectExtra: '',
    skill: [
      { key: newKey(), group: '언어', items: ['Java', 'Kotlin', 'SQL'] },
      { key: newKey(), group: 'DB·캐시', items: ['MySQL', 'Redis'] },
    ],
    skillExtra: '',
    schools: [{ key: newKey(), school: '한빛대학교', major: '컴퓨터공학과', from: '2018.03', to: '2022.02', status: '졸업' }],
    certs: [{ key: newKey(), name: '정보처리기사', date: '2021.11' }],
    langs: [{ key: newKey(), test: 'TOEIC', score: '850', date: '2024.05' }],
    eduExtra: '',
    contact: { name: '김서준', phone: '010-0000-0000', email: 'seojun.dev@example.com', link: 'github.com/seojun-dev', address: '서울 마포구', extra: '' },
  }
}

const nonBlank = (t: string) => t.split('\n').filter((l) => l.trim() !== '')
/** 빈 줄(빈 '한 일' 줄)은 글에 남지 않으므로 비교 전에 뺀다 — 빈 블록이 남는 경우만 [''] 로. */
function canonical(f: ResumeFormState): unknown {
  const lines = (l: string[]) => {
    const kept = l.filter((x) => x.trim())
    return kept.length ? kept : ['']
  }
  return stripKeys({ ...f, career: f.career.map((c) => ({ ...c, lines: lines(c.lines) })), project: f.project.map((p) => ({ ...p, lines: lines(p.lines) })) })
}

describe('serialize', () => {
  it('makes the R3 text shapes', () => {
    const { sections, contact } = serialize(sample())
    expect(sections.career.split('\n\n')[0]).toBe(
      '루프페이 · 결제플랫폼팀 · 백엔드 개발자 · 2024.03 ~ 재직 중\n- 가맹점 정산 배치를 병렬 처리로 바꿔 실행 시간을 40분에서 12분으로 줄였습니다.\n- 결제 승인 API에 Redis 캐시를 도입했습니다.',
    )
    expect(sections.career).toContain('한빛소프트 · SM운영팀 · 2022.07 ~ 2024.02')
    expect(sections.project.split('\n').slice(0, 2)).toEqual(['가맹점 정산 조회 개편 · 2025.02 ~ 2025.06 · 4명 · 백엔드·API 설계', '기술: Java, Spring Boot, MySQL'])
    expect(sections.project).toContain('모아장부 · 2025.08 ~ 진행 중\n- 가계부')
    expect(sections.skill).toBe('언어: Java, Kotlin, SQL\nDB·캐시: MySQL, Redis')
    expect(sections.edu).toBe('한빛대학교 · 컴퓨터공학과 · 2018.03 ~ 2022.02 · 졸업\n자격증: 정보처리기사 (2021.11)\n어학: TOEIC 850 (2024.05)')
    expect(contact).toBe('이름: 김서준\n전화: 010-0000-0000\n이메일: seojun.dev@example.com\n링크: github.com/seojun-dev\n주소: 서울 마포구')
  })

  it('is deterministic and drops empty parts and lines', () => {
    const f = sample()
    f.career[0].lines.push('   ', '')
    expect(serialize(f)).toEqual(serialize(sample()))
    expect(serializeSections(emptyForm())).toEqual({ intro: '', career: '', project: '', skill: '', edu: '' })
  })

  it('puts the other-content box after the blocks', () => {
    const f = sample()
    f.careerExtra = '\n그 밖의 경력 메모\n'
    expect(serialize(f).sections.career.endsWith('\n\n그 밖의 경력 메모')).toBe(true)
  })
})

describe('parse(serialize(x)) == x', () => {
  it('round-trips a form-made resume', () => {
    const f = sample()
    const s = serialize(f)
    expect(canonical(parseSections(s.sections, s.contact))).toEqual(canonical(f))
  })

  it('round-trips each block alone and with an other-content box', () => {
    const f = sample()
    f.careerExtra = '사이드 프로젝트 메모 — 칸에 안 맞는 글'
    f.eduExtra = '병역: 군필'
    f.contact.extra = '블로그 velog.io/@example'
    const s = serialize(f)
    expect(canonical(parseSections(s.sections, s.contact))).toEqual(canonical(f))
  })

  it('keeps an empty form empty', () => {
    const s = serialize(emptyForm())
    expect(canonical(parseSections(s.sections, s.contact))).toEqual(canonical(emptyForm()))
  })

  it('a lone 부서 that does not look like a team comes back as 직함 — same text either way', () => {
    const f = sample()
    f.career = [{ ...f.career[0], team: '결제플랫폼', title: '' }]
    const s = serialize(f)
    const back = parseSections(s.sections, s.contact)
    expect(back.career[0].title).toBe('결제플랫폼')
    expect(serialize(back)).toEqual(s)
  })
})

describe('serialize(parse(t)) keeps every non-blank line of t', () => {
  const free = {
    intro: '2년 차 백엔드 개발자입니다.\n\n열정적으로 배우고 책임감 있게 일합니다.',
    career: "루프페이 · 백엔드 개발자 · 2024.03 ~ 재직 중\n결제 서버 개발을 담당했습니다.\n\n\n사이드 프로젝트 '모아장부' 백엔드 개발 (4인)",
    project: '가맹점 정산 조회 개편 · 2025.02 ~ 2025.06\n- 정산 조회 API를 개발했습니다.\n\n• 테스트 코드를 작성했습니다.\n- 또 한 줄',
    skill: 'Java, Spring Boot, JPA\nAWS 사용 경험 있음\n보유 기술 : Docker',
    edu: '한빛대학교 컴퓨터공학과 졸업 (2020.03 ~ 2024.02)\n정보처리기사 (2023.11)',
  }
  const contact = '김서준(예시) · 010-0000-0000 · seojun.dev@example.com\n주소: (04001) 서울 마포구 어딘가로 1'
  const cases: [string, typeof free, string][] = [
    ['free text', free, contact],
    ['form text with junk in the middle', { ...free, career: serialize(sample()).sections.career.replace('\n\n한빛', '\n\n아무 말 · · ~ \n- 줄\n\n한빛') }, ''],
    ['out-of-order edu lines', { ...free, edu: '자격증: 정보처리기사 (2021.11)\n한빛대학교 · 컴퓨터공학과\n어학: TOEIC 850' }, '전화: 010\n이름: 김'],
    ['weird spacing', { ...free, career: '루프페이  ·  백엔드\n-  두 칸 띄움', skill: '언어:  Java' }, '이름:  김'],
  ]
  for (const [name, sections, c] of cases)
    it(name, () => {
      const f = parseSections(sections, c)
      const out = serialize(f)
      for (const k of SECTION_KEYS) expect(nonBlank(out.sections[k])).toEqual(nonBlank(sections[k]))
      expect(nonBlank(out.contact)).toEqual(nonBlank(c))
      // 한 번 더 돌려도 그대로(안정)
      expect(serialize(parseSections(out.sections, out.contact))).toEqual(out)
    })

  it('reads what it can before the first mismatch', () => {
    const f = parseSections({ intro: '', career: serialize(sample()).sections.career + '\n\n자유롭게 쓴 문단', project: '', skill: 'DB·캐시: MySQL\n손으로 쓴 줄입니다.', edu: '' }, '이름: 김서준\n카톡 아이디 example')
    expect(f.career).toHaveLength(3)
    expect(f.careerExtra).toBe('자유롭게 쓴 문단')
    expect(f.skill.map((g) => g.group)).toEqual(['DB·캐시'])
    expect(f.skillExtra).toBe('손으로 쓴 줄입니다.')
    expect(f.contact.name).toBe('김서준')
    expect(f.contact.extra).toBe('카톡 아이디 example')
  })
})

describe('checks and helpers', () => {
  it('tidies periods', () => {
    expect(tidyPeriod('202403')).toBe('2024.03')
    expect(tidyPeriod('2024.3')).toBe('2024.03')
    expect(tidyPeriod('2024년 3월')).toBe('2024.03')
    expect(tidyPeriod('작년')).toBe('작년')
  })

  it('reports field issues only for blocks with content', () => {
    const f = emptyForm()
    expect(blockIssues(f)).toEqual([])
    f.career[0].lines = ['한 일']
    f.career[0].to = '2024.3'
    f.contact.email = 'nope'
    const ids = blockIssues(f).map((i) => i.id)
    expect(ids).toEqual([`${f.career[0].key}-company`, `${f.career[0].key}-from`, `${f.career[0].key}-to`, 'contact-email'])
  })

  it('normalizes a stored draft form and survives junk', () => {
    expect(normalizeForm(null)).toBeNull()
    const back = normalizeForm(JSON.parse(JSON.stringify(sample())))!
    expect(canonical(back)).toEqual(canonical(sample()))
    const junk = normalizeForm({ career: [{ company: 3, lines: 'x' }], contact: 'x' })!
    expect(junk.career[0]).toMatchObject({ company: '', lines: [''] })
    expect(junk.contact.name).toBe('')
  })
})

describe('너그러운 읽기 — 우리 폼이 쓰지 않은 글', () => {
  const sections = {
    intro: '소개입니다.',
    career:
      '가나랩 · 연구개발 전담부서 · 2025.07 ~ 현재\n플랫폼 설명 한 줄 (Java 21, Spring Boot 3)\n- 첫 화면 6~8초 → 0.15초\n- 배포 재설계\n\n다라소프트 · 개발 1팀 사원 · 2024.03 ~ 2024.12\n- 로그 표준화',
    project:
      '예시앱 (설명) · 2026.05 ~ 현재 · 1인 개발 · Python, FastAPI, React\n- 수집기 25개\n자세히: (블로그 링크 자리)',
    skill: '언어: Java, Python',
    edu: '',
  }
  const contact = '홍길동 (GILDONG HONG) · 남 · 1990.01.01\n전화: 010-0000-0000\n이메일: a@example.test\n주소: 서울 마포구\nGitHub: https://github.com/example\n병역: 군필'
  const f = parseSections(sections, contact, true)

  it('경력: 기간 "현재"·설명 줄도 블록으로, 글자는 그대로 한 일 줄로', () => {
    expect(f.careerExtra).toBe('')
    expect(f.career.map((c) => [c.company, c.team, c.title, c.from, c.current])).toEqual([
      ['가나랩', '연구개발 전담부서', '', '2025.07', true],
      ['다라소프트', '', '개발 1팀 사원', '2024.03', false],
    ])
    expect(f.career[0].lines).toEqual(['플랫폼 설명 한 줄 (Java 21, Spring Boot 3)', '첫 화면 6~8초 → 0.15초', '배포 재설계'])
  })
  it('프로젝트: 역할·기술 칸과 머리표 없는 줄', () => {
    expect(f.projectExtra).toBe('')
    const p = f.project[0]
    expect([p.name, p.from, p.current, p.role, p.tech]).toEqual(['예시앱 (설명)', '2026.05', true, '1인 개발', ['Python', 'FastAPI', 'React']])
    expect(p.lines).toEqual(['수집기 25개', '자세히: (블로그 링크 자리)'])
  })
  it('연락처: 아는 이름표는 칸으로, 나머지 줄은 순서대로 그 밖의 연락처', () => {
    expect([f.contact.phone, f.contact.email, f.contact.address, f.contact.link]).toEqual([
      '010-0000-0000', 'a@example.test', '서울 마포구', 'https://github.com/example',
    ])
    expect(f.contact.extra).toBe('홍길동 (GILDONG HONG) · 남 · 1990.01.01\n병역: 군필')
  })
  it('기본 읽기는 그대로 — 너그러운 읽기는 버튼으로만', () => {
    expect(parseSections(sections, contact).careerExtra).toBe(sections.career)
  })
  it('기간 없는 문단은 블록으로 읽지 않고 그대로 남긴다', () => {
    const g = parseSections({ ...sections, career: '회사에서 이것저것 했습니다.\n또 했습니다.' }, '', true)
    expect(g.career).toEqual([])
    expect(g.careerExtra).toBe('회사에서 이것저것 했습니다.\n또 했습니다.')
  })
})
