import { describe, expect, it } from 'vitest'
import { normalizeLine, normalizeReading } from './useRoleReading'

// 역설계 루프가 실제로 쓴 어긋난 꼴(R4_frontend FE-R4-1·4) — 화면이 받기 전에 타입대로의 모양이 돼야 한다.
// 고정값은 public/roles/items 의 실제 파일에서 옮겼다(긴 글은 줄였다).

describe('normalizeLine — 어긋난 꼴', () => {
  it('flows 가 문자열 목록이면 흐름 하나로 (biztechi-sap-abap-developer)', () => {
    const l = normalizeLine({
      section: 'task',
      quote: 'BTP / ODATA/ CDS VIEW 개발',
      short: 's',
      why: 'w',
      flows: ['DB 표(VBAK 같은 표준 표·Z 표)', 'CDS 뷰 — 업무 데이터 모양', 'Fiori 화면 · BTP 앱 · 바깥 시스템'],
    })
    expect(l.flows).toEqual([{ caption: '', steps: ['DB 표(VBAK 같은 표준 표·Z 표)', 'CDS 뷰 — 업무 데이터 모양', 'Fiori 화면 · BTP 앱 · 바깥 시스템'] }])
  })

  it('body 없는 예시(title·lang·code·output·note)는 body 를 note 로 (biztechi-procurement-btp-fiori)', () => {
    const l = normalizeLine({
      section: 'task',
      quote: 'q',
      short: 's',
      why: 'w',
      examples: [
        { title: '공급사별 지출 비중 (가상 값)', lang: 'python', code: 'import sqlite3', output: 'A 40%' },
        { caption: '캡션만 있는 예시', note: '메모가 본문', lang: 'sql', code: 'select 1' },
        '문자열 예시',
        null,
      ],
    })
    expect(l.examples).toEqual([
      { title: '공급사별 지출 비중 (가상 값)', body: '', lang: 'python', code: 'import sqlite3', output: 'A 40%' },
      { title: '캡션만 있는 예시', body: '메모가 본문', lang: 'sql', code: 'select 1', output: undefined },
      { title: '예시', body: '문자열 예시' },
    ])
  })

  it('actually 가 문자열이면 intro 로 (tossbank-security-analyst)', () => {
    const l = normalizeLine({ section: 'qualification', quote: 'q', short: 's', why: 'w', actually: '아래 네 줄은 각각 ① 침해사고 대응 사례' })
    expect(l.actually).toEqual({ intro: '아래 네 줄은 각각 ① 침해사고 대응 사례', items: [] })
  })

  it('level 이 한 낱말이면 태그 문자열로 남긴다 (airoa-ai-engineer-vla)', () => {
    expect(normalizeLine({ section: 'task', quote: 'q', short: 's', why: 'w', level: '실무' }).level).toBe('실무')
    expect(normalizeLine({ section: 'task', quote: 'q', short: 's', why: 'w', level: { basic: 'a', work: 'b', team: 'c' } }).level).toEqual({ basic: 'a', work: 'b', team: 'c' })
    expect(normalizeLine({ section: 'task', quote: 'q', short: 's', why: 'w', level: 3 }).level).toBeUndefined()
  })

  it('빠진 글 칸은 빈 문자열 — 아무것도 던지지 않는다', () => {
    const l = normalizeLine({ flows: [{ caption: 1, steps: 'x' }, { steps: ['a', 2, 'b'] }] })
    expect(l.short).toBe('')
    expect(l.why).toBe('')
    expect(l.flows).toEqual([{ caption: '', steps: ['a', 'b'], mine_from: undefined }])
  })
})

describe('normalizeReading', () => {
  it('lines·sources 가 배열이 아니어도 빈 배열', () => {
    const r = normalizeReading({ id: 'x', lines: 'oops', sources: null, tldr: null })
    expect(r.lines).toEqual([])
    expect(r.sources).toEqual([])
    expect(r.tldr).toEqual({ what: '', env: '', oneline: '' })
  })
})
