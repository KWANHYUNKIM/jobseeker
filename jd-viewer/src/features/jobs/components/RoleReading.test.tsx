import { describe, expect, it } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import { LineDetail, RichText, RoleAside, RoleStudyPath } from './RoleReading'
import { normalizeLine, normalizeReading, type RoleLine, type RoleSource } from '../hooks/useRoleReading'

// 화면에 [n]·{추론}·** 가 글자 그대로 나오면 안 된다(R4 #8). 어긋난 꼴의 풀이를 다 펼쳐도 던지면 안 된다(R4 FE-R4-1).
const RAW = /\[\d+\]|\{추론\}|\*\*/
const sources: RoleSource[] = [{ n: 1, title: '출처', url: 'https://example.com', kind: 'company' }]
const text = (html: string) => html.replace(/<[^>]+>/g, '').replace(/&[a-z]+;/g, ' ')
const P = '**굵게** 쓴다[1] {추론}.'

describe('LineDetail — 모든 글 칸이 RichText 를 거친다', () => {
  it('어느 칸에도 표기가 글자 그대로 남지 않는다', () => {
    const line: RoleLine = {
      section: 'task',
      quote: 'q',
      short: P,
      why: P,
      actually: { intro: P, items: [P] },
      level: { basic: P, work: P, team: P },
      flows: [{ caption: P, steps: [`${P} · ${P} · ${P}`, P] }],
      examples: [{ title: P, body: P, lang: 'py', code: 'x = 1', output: '1' }],
      how_far: P,
    }
    const html = renderToStaticMarkup(<LineDetail line={line} sources={sources} resources={[]} examplesOpen />)
    expect(text(html)).not.toMatch(RAW)
    expect(text(html)).toContain('출력')
  })

  it('level 이 한 낱말이면 빈 칸 셋이 아니라 태그 하나', () => {
    const html = renderToStaticMarkup(<LineDetail line={normalizeLine({ section: 'task', quote: 'q', short: 's', why: 'w', level: '실무' })} sources={sources} resources={[]} />)
    expect(html).toContain('실무')
    expect(html).not.toContain('이 팀 수준')
  })

  it('어긋난 꼴을 다 펼치고 예시를 다 열어도 던지지 않는다', () => {
    const drift = [
      { flows: ['a', 'b'] },
      { examples: [{ title: 't', lang: 'python', code: 'c', output: 'o' }, { caption: 'c', note: 'n' }, 'str'] },
      { actually: '문자열' },
      { level: '이 팀' },
      { why: undefined, flows: [{ caption: undefined, steps: undefined }] },
    ]
    for (const d of drift) {
      const line = normalizeLine({ section: 'task', quote: 'q', short: 's', why: 'w', ...d })
      expect(() => renderToStaticMarkup(<LineDetail line={line} sources={sources} resources={[]} examplesOpen />)).not.toThrow()
    }
  })
})

describe('RichText', () => {
  it('칩·번호 뒤의 문장부호를 한 덩어리로 묶는다(외톨이 "." 방지)', () => {
    const html = renderToStaticMarkup(<RichText text="상태입니다 {추론}." sources={sources} />)
    expect(html).toMatch(/<span class="whitespace-nowrap"><span[^>]*>추론<\/span>\.<\/span>/)
  })
  it('추론 칩은 노랑을 쓰지 않는다(노랑 = 직무 풀이)', () => {
    const html = renderToStaticMarkup(<RichText text="{추론}" sources={sources} />)
    expect(html).toContain('추론')
    expect(html).not.toMatch(/#fff4d6|#ffd84d|#8a5a00/i)
  })
  it('문자열이 아니어도 던지지 않는다', () => {
    expect(renderToStaticMarkup(<RichText text={undefined} sources={sources} />)).toBe('')
  })
})

describe('오른쪽 칸·로드맵 — caveat·team·goal/task', () => {
  it('표기가 글자 그대로 남지 않는다', () => {
    const r = normalizeReading({
      id: 'x',
      company: 'C',
      role: 'R',
      team: P,
      lines: [],
      sources,
      caveat: P,
      interview: [{ q: P, a: P }],
      fit: { good: [P], hard: [P] },
      study_path: [{ title: 't', goal: P, task: P, resources: [] }],
    })
    expect(text(renderToStaticMarkup(<RoleAside r={r} />))).not.toMatch(RAW)
    expect(text(renderToStaticMarkup(<RoleStudyPath r={r} />))).not.toMatch(RAW)
  })
})
