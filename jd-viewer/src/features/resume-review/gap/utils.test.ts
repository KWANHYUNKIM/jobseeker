import { describe, expect, it } from 'vitest'
import { emptyForm, serializeSections } from '../utils/resumeBlocks'
import { toGapView, toInterview, toMark, toRoleView, toVerdict, type GapLine, type LineGuide, type RoleSkill } from './api'
import * as U from './utils'

const line = (p: Partial<GapLine> = {}): GapLine => ({ hash: 'a'.repeat(16), kind: 'required', text: 'Kafka 경험', status: 'missing', partial: false, stacksMet: [], stacksMissing: ['Kafka'], quote: null, learn: [], project: null, noMaterial: false, stacksAlt: [], evidenceOnly: false, tier: null, rank: null, guide: null, gist: null, type: null, blocked: false, strength: null, shallow: null, market: null, ...p })

describe('조사', () => {
  it('영문 기술 이름도 끝소리 받침에 맞춰 붙여 쓴다', () => {
    expect(U.josa('Git', '으로', '로')).toBe('Git으로')
    expect(U.josa('Redis', '으로', '로')).toBe('Redis로')
    expect(U.josa('MySQL', '이', '가')).toBe('MySQL이')
    expect(U.josa('Kafka', '을', '를')).toBe('Kafka를')
    expect(U.josa('임베디드', '으로', '로')).toBe('임베디드로')
  })
})

describe('문구', () => {
  it('모든 고정 문구에 점수·합격·부족 낱말이 없다', () => {
    const texts = [U.VIEW_TITLE, U.ROLE_TITLE, U.MISSING_HEAD, U.LEARN_HEAD, U.PROJECT_HEAD, U.NO_MATERIAL, U.DONE_NOTE, U.TEMPLATE_LABEL, U.GUIDE_LABEL, ...Object.values(U.MARK_LABEL), ...Object.values(U.REASON_LABEL), ...U.coldText(['few_stacks', 'short_experience'])]
    for (const t of texts) expect(U.GAP_BANNED.test(t), t).toBe(false)
    for (const l of [line(), line({ partial: true, stacksMet: ['Docker'], stacksMissing: ['Kubernetes'] }), line({ status: 'met', stacksMet: ['Java'] }), line({ status: 'unknown' })]) expect(U.GAP_BANNED.test(U.lineDetail(l))).toBe(false)
    expect(U.GAP_BANNED.test('부족해요')).toBe(true)
    expect(U.GAP_BANNED.test('미달')).toBe(true)
  })
  it('상태는 기호 + 글자', () => {
    expect([U.glyph('met'), U.glyph('missing'), U.glyph('unknown')]).toEqual(['✓', '○', '?'])
    expect(U.statusLabel('missing')).toBe('이력서에 안 보임')
    expect(U.lineDetail(line({ partial: true, stacksMet: ['Docker'], stacksMissing: ['Kubernetes'] }))).toBe('Docker은 보여요 · Kubernetes은 이력서에 안 보여요')
    expect(U.lineDetail(line({ status: 'unknown' }))).toContain('확인 못함')
  })
  it('셈 문구는 0인 것을 뺀다', () => {
    expect(U.countsText('required', { total: 6, met: 4, ev: 0, missing: 1, unknown: 1 })).toBe('자격요건 6줄: 근거 있음 4 · 이력서에 안 보임 1 · 확인 못함 1')
    expect(U.countsText('preferred', { total: 2, met: 0, ev: 0, missing: 2, unknown: 0 })).toBe('우대 2줄: 이력서에 안 보임 2')
    expect(U.countsText('preferred', { total: 0, met: 0, ev: 0, missing: 0, unknown: 0 })).toBe('')
  })
  it('비율(%)은 직무 숫자에서만, 30건 이상일 때만', () => {
    const s: RoleSkill = { key: 'kafka', name: 'Kafka', n: 121, nReq: 70, nPref: 20, nChip: 100, companies: 90, share: 29, shareReq: 18, shareChip: 25, mine: false, hash: 'a'.repeat(16), learn: [], project: null }
    expect(U.roleCountText(s, 412)).toBe('모집 중 412건 중 121건(29%) · 회사 90곳')
    expect(U.roleCountText({ ...s, share: 29 }, 18)).toBe('모집 중 18건 중 121건 · 회사 90곳')
    expect(U.roleCountText({ ...s, share: null }, 412)).not.toContain('%')
    expect(U.asOfText('2026-12-09')).toBe('12-09 기준')
  })
})

describe('주소의 gap=', () => {
  it('공고·직무를 읽고 모르는 꼴은 버린다', () => {
    expect(U.parseGap('job:wanted-123')).toEqual({ kind: 'job', key: 'wanted-123' })
    expect(U.parseGap('job:ats-ashby:42dot:49f9a5ec-7140')).toEqual({ kind: 'job', key: 'ats-ashby:42dot:49f9a5ec-7140' })
    expect(U.parseGap('role:백엔드|1-2년')).toEqual({ kind: 'role', role: '백엔드', career: '1-2년' })
    expect(U.parseGap('role:요리사|1-2년')).toBeNull()
    expect(U.parseGap('job:<script>')).toBeNull()
    expect(U.parseGap('job:wanted-1 2')).toBeNull()
    expect(U.parseGap(null)).toBeNull()
    expect(U.gapHref(3, { kind: 'job', key: 'wanted-9' })).toBe('/me?tab=resume&id=3&gap=job%3Awanted-9')
    expect(U.parseGap(decodeURIComponent(U.gapParam({ kind: 'role', role: 'AI/ML', career: '8년+' })))).toEqual({ kind: 'role', role: 'AI/ML', career: '8년+' })
  })
})

describe('표시', () => {
  it('마지막에 쓴 것이 이기고, 프로젝트는 덮는 줄 중 하나에 달린다', () => {
    const a = toMark({ line_hash: 'a'.repeat(16), line_kind: 'required', item_kind: 'project', item_ref: 'tpl:kafka:any', status: 'doing' })!
    const b = { ...a, status: 'done' as const }
    const list = U.upsertMark([a], b)
    expect(list).toHaveLength(1)
    expect(U.markOf(list, a.lineHash, 'project', 'tpl:kafka:any')?.status).toBe('done')
    expect(U.projectMark(list, ['b'.repeat(16), 'a'.repeat(16)], 'tpl:kafka:any')?.status).toBe('done')
    expect(U.projectMark(list, ['b'.repeat(16)], 'tpl:kafka:any')).toBeNull()
  })
  it('증거 주소는 http(s)만 받는다', () => {
    expect(toMark({ line_hash: 'a'.repeat(16), item_ref: 'x', evidence_url: 'javascript:alert(1)' })!.evidenceUrl).toBeNull()
    expect(toMark({ line_hash: 'a'.repeat(16), item_ref: 'x', evidence_url: 'https://blog.example.com/a' })!.evidenceUrl).toBe('https://blog.example.com/a')
    expect(toMark({ line_hash: 'nothex', item_ref: 'x' })).toBeNull()
  })
})

describe('응답 읽기', () => {
  it('바깥 주소·모르는 모양을 버린다', () => {
    const v = toGapView({
      status: 'ok',
      posting: { key: 'wanted-1', path: 'https://evil.example', title: 't', company: 'c', open: true },
      lines: [
        { hash: 'a'.repeat(16), kind: 'required', text: 'Kafka', status: 'missing', learn: [{ ref: 'r', kind: 'guide', title: 'T', path: 'javascript:x', links: [{ title: 'x', url: 'javascript:x' }, { title: 'ok', url: 'https://kafka.apache.org/' }] }] },
        { hash: 'bad', text: 'x' },
      ],
      projects: [1, 2, 3, 4, 5].map((i) => ({ id: `p${i}`, title: `P${i}`, covers: ['a'.repeat(16), 'zz'] })),
    })
    expect(v.posting!.path).toBe('')
    expect(v.lines).toHaveLength(1)
    expect(v.lines[0].learn[0].path).toBeNull()
    expect(v.lines[0].learn[0].links.map((l) => l.url)).toEqual(['https://kafka.apache.org/'])
    expect(v.projects).toHaveLength(3)
    expect(v.projects[0].covers).toEqual(['a'.repeat(16)])
  })
  it('직무 숫자: hidden 이면 목록을 비우고, few 면 비율을 버린다', () => {
    const skills = [{ key: 'java', name: 'Java', n: 12, share: 66, companies: 9 }]
    expect(toRoleView({ status: 'hidden', skills }).skills).toEqual([])
    expect(toRoleView({ status: 'few', skills }).skills[0].share).toBeNull()
    expect(toRoleView({ status: 'ok', skills }).skills[0].share).toBe(66)
  })
})

describe('이력서에 넣기', () => {
  it('프로젝트 블록을 더한다 — 이름·기술·글 주소만, 한 일·결과는 비워 둔다', () => {
    const f = U.addProjectBlock(emptyForm(), { name: 'Kafka 생산자·소비자', tech: ['Kafka'], link: 'https://blog.example.com/kafka' })
    expect(f.project).toHaveLength(1)
    const text = serializeSections(f).project
    expect(text).toContain('Kafka 생산자·소비자')
    expect(text).toContain('기술: Kafka')
    expect(text).toContain('- 자세한 글: https://blog.example.com/kafka')
    expect(text).not.toMatch(/\d+\s*%|배 빨라|만 건/)
    const g = U.addProjectBlock(f, { name: '', tech: ['Kubernetes'], link: null })
    expect(g.project).toHaveLength(2)
    expect(g.project[1].name).toBe('')
  })
})

describe('빈칸 순서·근거 적기·예시 기술', () => {
  const H = (c: string) => c.repeat(16)
  const mk = (c: string, p: Partial<GapLine> = {}) => line({ hash: H(c), text: `줄 ${c}`, ...p })
  it('서버 순서의 앞 5개 + 외 N개, ? 와 ✓ 는 따로', () => {
    const lines = ['1', '2', '3', '4', '5', '6', '7'].map((c) => mk(c))
    const v = { lines: [...lines, mk('8', { status: 'unknown' }), mk('9', { status: 'met' })], gaps: lines.map((l, i) => ({ hash: l.hash, tier: 'req' as const, rank: 7 - i })), gapsTop: 5 }
    const g = U.gapGroups(v)
    expect(g.top.map((l) => l.text)).toEqual(['줄 7', '줄 6', '줄 5', '줄 4', '줄 3'])
    expect(g.rest).toHaveLength(2)
    expect(g.unknown.map((l) => l.text)).toEqual(['줄 8'])
    expect(g.met.map((l) => l.text)).toEqual(['줄 9'])
  })
  it('옛 응답(gaps 없음)은 ○ 줄을 받은 순서대로', () => {
    expect(U.gapGroups({ lines: [mk('1'), mk('2', { status: 'met' })], gaps: [], gapsTop: 5 }).top.map((l) => l.hash)).toEqual([H('1')])
  })
  it('예시 기술은 빠진 것으로 말하지 않고, 근거 적기 줄은 고를 수 있다', () => {
    const t = U.lineDetail(mk('1', { stacksMissing: ['AWS'], stacksAlt: ['GCP'] }))
    expect(t).toBe('AWS — 이력서에 안 보여요 · 예시로 든 것: GCP')
    const ev = mk('2', { status: 'met', stacksMet: ['Redis'], evidenceOnly: true })
    expect(U.lineDetail(ev)).toBe('Redis — 기술 칸에만 보여요')
    expect(U.selectable(ev)).toBe(true)
    expect(U.selectable(mk('3', { status: 'met' }))).toBe(false)
    for (const x of [U.EVIDENCE_HEAD, U.EVIDENCE_NOTE, U.IDEA_HEAD, U.IDEA_WAIT, ...Object.values(U.IDEA_REASON_LABEL), ...Object.values(U.KIND_LABEL)]) expect(U.GAP_BANNED.test(x), x).toBe(false)
  })
})

describe('직무 숫자는 분모마다 따로', () => {
  const s: RoleSkill = { key: 'kafka', name: 'Kafka', n: 121, nReq: 70, nPref: 20, nChip: 100, companies: 90, share: 29, shareReq: 19, shareChip: 26, mine: false, hash: 'a'.repeat(16), learn: [], project: null }
  it('자격요건 줄은 줄을 읽은 공고로, 칩은 칩이 있는 공고로 나눈다', () => {
    expect(U.roleReqText(s, 370)).toBe('자격요건 줄에 적은 공고: 줄을 읽은 370건 중 70건(19%)')
    expect(U.roleChipText(s, 390)).toBe('기술 칩에 단 공고: 칩이 있는 390건 중 100건(26%)')
    expect(U.roleReqText({ ...s, shareReq: null }, 20)).not.toContain('%')
    expect(U.roleChipText({ ...s, nChip: 0 }, 390)).toBe('')
  })
})

describe('표시 저장 흐름·옛 응답 버리기', () => {
  const m = toMark({ line_hash: 'a'.repeat(16), item_kind: 'learn', item_ref: 'x', status: 'doing' })!
  it('실패하면 이전 목록으로 되돌린다', async () => {
    const seen: number[] = []
    const r = await U.saveMarkFlow([], m, () => Promise.reject(new Error('x')), (l) => seen.push(l.length))
    expect(r.ok).toBe(false)
    expect(seen).toEqual([1, 0])
  })
  it('성공하면 서버 답으로 바꾼다', async () => {
    let last: unknown[] = []
    const r = await U.saveMarkFlow([], m, async () => ({ ...m, status: 'done' }), (l) => (last = l))
    expect(r.ok).toBe(true)
    expect((last[0] as { status: string }).status).toBe('done')
  })
  it('다른 목표·회차의 응답은 지금 것이 아니다', () => {
    expect(U.isCurrent({ key: 'job:a:1:0' }, 'job:a:1', 0)).toBe(true)
    expect(U.isCurrent({ key: 'job:a:1:0' }, 'job:b:1', 0)).toBe(false)
    expect(U.isCurrent({ key: 'job:a:1:0' }, 'job:a:1', 1)).toBe(false)
    expect(U.isCurrent(null, 'job:a:1', 0)).toBe(false)
  })
})

describe('공고 화면의 단추·이어 쓰기에도 넣은 블록', () => {
  it('이력서가 없으면 보이는 글로 알려 준다', () => {
    expect(U.pillTarget(null, 'wanted-1')).toMatchObject({ href: '/me?tab=resume', label: '이력서 먼저 적기' })
    expect(U.pillTarget(3, 'wanted-1').href).toBe('/me?tab=resume&id=3&gap=job%3Awanted-1')
  })
  it('초안을 이어 써도 더한 프로젝트 블록이 남는다(R5 M1)', () => {
    const draft = emptyForm()
    const f = U.withPrefill(draft, (x) => U.addProjectBlock(x, { name: 'Kafka 소비자', tech: ['Kafka'], link: null }))
    expect(f.project.some((p) => p.name === 'Kafka 소비자' && p.tech.includes('Kafka'))).toBe(true)
    expect(U.withPrefill(draft)).toBe(draft)
  })
})

// ── R6 A — planOf(먼저 하면 좋은 3가지) ─────────────────────────────
describe('planOf', () => {
  const H = (c: string) => c.padStart(16, '0')
  const learn = (ref: string) => ({ ref, kind: 'docs' as const, title: ref, check: '', drill: '', path: null, links: [], via: 'stack' as const, company: '' })
  const mk = (c: string, p: Partial<GapLine> = {}) => line({ hash: H(c), text: `줄 ${c}`, ...p })
  const idea = (i: number, covers: string[], size: number | null = 3, grade: 'good' | 'bad' | null = null) => ({ id: `ai:${'c'.repeat(32)}:${i}`, title: `초안 ${i}`, build: [], evidence: [], doneWhen: '', stacks: [], sizeDays: size, covers: covers.map(H), grade: grade ? { verdict: grade, reason: null } : null })
  const proj = (id: string, covers: string[]) => ({ id, source: 'template' as const, title: id, build: [], doneWhen: '', stacks: [], covers: covers.map(H) })
  const v = (lines: GapLine[], o: { gaps?: [string, number][]; projects?: ReturnType<typeof proj>[]; ideas?: ReturnType<typeof idea>[]; status?: 'done' | 'queued' } = {}) => ({
    lines,
    gaps: (o.gaps ?? []).map(([c, rank]) => ({ hash: H(c), tier: 'req' as const, rank })),
    projects: o.projects ?? [],
    ideas: { status: o.status ?? ('done' as const), label: 'AI 초안 · 검토 전', items: o.ideas ?? [] },
  })
  const kinds = (p: U.Plan) => p.steps.map((s) => s.type)
  const mark = (c: string, itemKind: 'learn' | 'project' | 'line', ref: string, status: 'done' | 'dropped' | 'doing') => toMark({ line_hash: H(c), item_kind: itemKind, item_ref: ref, status })!

  const base = [
    mk('1', { learn: [learn('l1a'), learn('l1b')] }),
    mk('2', { learn: [learn('l2')] }),
    mk('3', { kind: 'preferred', learn: [learn('l3a'), learn('l3b')] }),
    mk('4', { status: 'met', evidenceOnly: true, stacksMet: ['Redis'] }),
    mk('5', { status: 'unknown' }),
    mk('6', { status: 'met' }),
  ]

  it('적기 → 만들기 → 배우기, 만들기는 자격요건 줄을 가장 많이 덮는 것 하나, 배우기는 덮이지 않은 첫 줄', () => {
    const p = U.planOf(v(base, { ideas: [idea(0, ['1', '2']), idea(1, ['3'])], projects: [proj('tpl:a', ['1'])] }))
    expect(kinds(p)).toEqual(['write', 'build', 'learn'])
    const b = p.steps[1] as U.BuildStep
    expect(b.id).toBe(`ai:${'c'.repeat(32)}:0`)
    expect(b.covers.map((l) => l.hash)).toEqual([H('1'), H('2')])
    expect(b.alts.map(U.buildId)).toEqual(['tpl:a'])                    // 겹치는 다른 안만
    const l = p.steps[2] as U.LearnStep
    expect(l.line.hash).toBe(H('3'))
    expect(l.item.ref).toBe('l3a')
    expect(l.more.map((x) => x.ref)).toEqual(['l3b'])
    expect(p.stepOf).toEqual({ [H('4')]: 1, [H('1')]: 2, [H('2')]: 2, [H('3')]: 3 })
    expect(p.later).toEqual([])
  })
  it('같은 초안은 두 줄 밑에 두 번 나오지 않는다(카드 하나)', () => {
    const p = U.planOf(v(base, { ideas: [idea(0, ['1', '2'])] }))
    expect(p.steps.filter((s) => s.type === 'build')).toHaveLength(1)
  })
  it('동점: 자격요건 수 → 덮는 줄 수 → 작은 크기 → AI 초안 → id', () => {
    const lines = [mk('1'), mk('2', { kind: 'preferred' })]
    expect((U.planOf(v(lines, { ideas: [idea(0, ['1'], 5), idea(1, ['1'], 2)] })).steps[0] as U.BuildStep).id).toMatch(/:1$/)
    expect((U.planOf(v(lines, { ideas: [idea(0, ['1'], 2), idea(1, ['1', '2'], 7)] })).steps[0] as U.BuildStep).id).toMatch(/:1$/)
    expect((U.planOf(v(lines, { ideas: [idea(0, ['1'], 3)], projects: [proj('tpl:a', ['1'])] })).steps[0] as U.BuildStep).id).toMatch(/:0$/)
    expect((U.planOf(v(lines, { projects: [proj('tpl:b', ['1']), proj('tpl:a', ['1'])] })).steps[0] as U.BuildStep).id).toBe('tpl:a')
    // 크기·종류까지 같으면 더 앞(서버 순서) 줄을 덮는 것
    expect((U.planOf(v([mk('1'), mk('3')], { gaps: [['3', 2], ['1', 1]], projects: [proj('tpl:a', ['3']), proj('tpl:z', ['1'])] })).steps[0] as U.BuildStep).id).toBe('tpl:z')
    // 같은 입력은 늘 같은 답 — 순서를 뒤집어도
    const a = U.planOf(v(lines, { projects: [proj('tpl:b', ['1']), proj('tpl:a', ['1'])] }))
    const b = U.planOf(v(lines, { projects: [proj('tpl:a', ['1']), proj('tpl:b', ['1'])] }))
    expect(a).toEqual(b)
  })
  it('별로예요 초안·안 함 표시는 빼고, 끝냄은 끝낸 칸으로 — 다음 것이 올라온다', () => {
    const ideas = [idea(0, ['1', '2'], 3, 'bad'), idea(1, ['1'])]
    expect((U.planOf(v(base, { ideas })).steps[1] as U.BuildStep).id).toMatch(/:1$/)
    const done = U.planOf(v(base, { ideas: [idea(0, ['1', '2']), idea(1, ['1'])] }), [mark('1', 'project', `ai:${'c'.repeat(32)}:0`, 'done')])
    expect((done.steps[1] as U.BuildStep).id).toMatch(/:1$/)
    expect(done.done.map((s) => (s.type === 'build' ? s.id : ''))).toEqual([`ai:${'c'.repeat(32)}:0`])
    const dropped = U.planOf(v(base), [mark('3', 'learn', 'l3a', 'dropped'), mark('1', 'learn', 'l1a', 'done')])
    const l = dropped.steps.find((s) => s.type === 'learn') as U.LearnStep
    expect([l.line.hash, l.item.ref]).toEqual([H('1'), 'l1b'])
    expect(dropped.done.some((s) => s.type === 'learn' && s.item.ref === 'l1a')).toBe(true)
  })
  it('적기: 이미 적었어요면 빠지고(그다음에도 없음), 안 할래요면 그다음으로', () => {
    expect(kinds(U.planOf(v(base), [mark('4', 'line', U.WRITE_ITEM, 'done')]))[0]).not.toBe('write')
    expect(U.planOf(v(base), [mark('4', 'line', U.WRITE_ITEM, 'done')]).later.map((l) => l.hash)).not.toContain(H('4'))
    expect(U.planOf(v(base), [mark('4', 'line', U.WRITE_ITEM, 'dropped')]).later.map((l) => l.hash)).toContain(H('4'))
  })
  it('자격요건이 우대보다 먼저(서버 rank 가 섞여 와도), 그 안에서는 rank 순', () => {
    const lines = [mk('1', { kind: 'preferred', learn: [learn('p')] }), mk('2', { learn: [learn('r2')] }), mk('3', { learn: [learn('r3')] })]
    const p = U.planOf(v(lines, { gaps: [['1', 1], ['3', 2], ['2', 3]] }))
    expect((p.steps[0] as U.LearnStep).item.ref).toBe('r3')
    expect(p.later.map((l) => l.hash)).toEqual([H('2'), H('1')])
  })
  it('빈칸 없음 · 확인 못함만 → 단계 없음(채우지 않는다)', () => {
    expect(U.planOf(v([mk('1', { status: 'met' })])).steps).toEqual([])
    const onlyUnknown = U.planOf(v([mk('1', { status: 'unknown' }), mk('2', { status: 'unknown' })]))
    expect(onlyUnknown.steps).toEqual([])
    expect(onlyUnknown.later).toEqual([])
    const h = U.heroText({ lines: [mk('1', { status: 'unknown' }), mk('2', { status: 'met' })], status: 'none_missing', baseStatus: null }, onlyUnknown)
    expect(h.rest).toBe('확인할 수 있는 줄은 모두 이력서에 보여요 · 확인 못한 줄 1개.')
    expect(GAP_BANNED_ALL(h)).toBe(false)
  })
  it('AI 초안을 만드는 중이면 틀만 후보', () => {
    const p = U.planOf(v(base, { status: 'queued', ideas: [idea(0, ['1', '2'])], projects: [proj('tpl:a', ['1'])] }))
    expect((p.steps[1] as U.BuildStep).id).toBe('tpl:a')
  })
  it('20줄이 넘어도 3단계까지, 나머지는 서버 순서대로 그다음에', () => {
    const lines = Array.from({ length: 24 }, (_, i) => mk(String(i + 10), { kind: i < 12 ? 'required' : 'preferred', learn: [learn(`L${i}`)] }))
    const p = U.planOf(v(lines, { gaps: lines.map((l, i) => [l.hash.replace(/^0+/, ''), i + 1]), projects: [proj('tpl:a', ['10', '11', '12'])], ideas: [idea(0, ['13', '30'])] }))
    expect(kinds(p)).toEqual(['build', 'learn'])
    expect((p.steps[0] as U.BuildStep).id).toBe('tpl:a')
    expect((p.steps[1] as U.LearnStep).line.hash).toBe(H('13'))
    expect(p.later).toHaveLength(24 - 4)
    expect(p.later[0].hash).toBe(H('14'))
    expect(Object.keys(p.stepOf)).toHaveLength(4)
  })
  it('문구에 금지 낱말 없음', () => {
    for (const t of [U.PLAN_HEAD, U.PLAN_SUB, ...Object.values(U.STEP_LABEL), U.START, U.FINISH, U.DROP, U.ALREADY, U.LATER_HEAD, U.ALL_LINES_HEAD, U.DONE_HEAD, U.LEARN_DONE_NOTE, U.EV_LABEL, U.UNKNOWN_NOTE, U.COND_NOTE]) expect(U.GAP_BANNED.test(t), t).toBe(false)
    expect(U.nextMark(null)).toEqual({ label: '시작했어요', to: 'doing' })
    expect(U.nextMark('doing')).toEqual({ label: '끝냈어요', to: 'done' })
  })
})

describe('marketText', () => {
  it('건수로만 말하고 받침에 맞는 조사를 붙인다', () => {
    const t = U.marketText({ stack: 'Kafka', nReq: 40, n: 80, companies: 30, role: '백엔드', career: '3-4년' })
    expect(t).toBe('백엔드·3-4년 공고 80건 중 40건이 자격요건에 Kafka를 적었어요 · 회사 30곳')
    expect(U.marketText({ stack: '쿠버네티스', nReq: 3, n: 12, companies: 0, role: '', career: '' })).toBe('공고 12건 중 3건이 자격요건에 쿠버네티스를 적었어요')
    expect(U.GAP_BANNED.test(t)).toBe(false)
  })
})

const GAP_BANNED_ALL = (h: { lead: string; strong: string; rest: string }) => U.GAP_BANNED.test(`${h.lead}${h.strong}${h.rest}`)

describe('직무 — 순서·접기·계획', () => {
  const s = (key: string, n: number, mine: boolean, p: Partial<RoleSkill> = {}): RoleSkill => ({ key, name: key, n, nReq: 0, nPref: 0, nChip: 0, companies: 1, share: Math.round(n / 4), shareReq: null, shareChip: null, mine, hash: mine ? '' : key.padStart(16, '0'), learn: [], project: null, ...p })
  it('많이 찾는 순(같으면 열쇠 순) · 앞 12개를 두 무리로, 나머지는 접는다', () => {
    const skills = [s('b', 10, false), s('a', 10, true), ...Array.from({ length: 14 }, (_, i) => s(`k${String(i).padStart(2, '0')}`, 100 - i, i % 3 === 0))]
    expect(U.rankSkills(skills).slice(-2).map((x) => x.key)).toEqual(['a', 'b'])
    const o = U.roleOverview(skills)
    expect(o.shown.length + o.open.length).toBe(12)
    expect(o.rest.map((x) => x.key)).toEqual(['k12', 'k13', 'a', 'b'])
    expect(o.open.every((x) => !x.mine)).toBe(true)
    expect(U.roleShortText(s('x', 121, false, { share: 29 }), 412)).toBe('121건(29%)')
    expect(U.roleShortText(s('x', 12, false, { share: 29 }), 18)).toBe('12건')
    expect(U.roleSummary({ role: '백엔드', career: '1-2년', n: 412, skills })).toBe('백엔드 · 1-2년 모집 중 412건 기준 · 자주 찾는 기술 12개 중 4개가 이력서에 보여요.')
  })
  it('계획: 만들기 = 틀이 있는 가장 많이 찾는 ○ 기술, 배우기 = 그다음 자료가 있는 ○ 기술', () => {
    const L = (ref: string) => ({ ref, kind: 'docs' as const, title: ref, check: '', drill: '', path: null, links: [], via: 'stack' as const, company: '' })
    const skills = [s('java', 300, true), s('kafka', 120, false, { learn: [L('k')] }), s('aws', 118, false, { learn: [L('a')], project: { id: 'tpl:aws:any', source: 'template', title: 'AWS', build: [], doneWhen: '', stacks: [], covers: ['aws'.padStart(16, '0')] } })]
    const p = U.planOfRole({ skills })
    expect(p.steps.map((x) => x.type)).toEqual(['build', 'learn'])
    expect((p.steps[0] as U.BuildStep).id).toBe('tpl:aws:any')
    expect((p.steps[1] as U.LearnStep).item.ref).toBe('k')
    expect(U.planOfRole({ skills: [s('java', 300, true)] }).steps).toEqual([])
  })
})

describe('줄 길잡이 — 문장 합치기·두 칸·이번 주·이력서에 넣기', () => {
  const H = (c: string) => c.repeat(16)
  const guide = (over: Partial<LineGuide> = {}): LineGuide => ({
    kind: 'stack',
    need: 'n',
    proof: null,
    near: [{ section: 'career', text: 'Docker 와 Nginx 로 결제 서버를 배포했습니다.', hits: ['Docker', 'Nginx'] }],
    questions: [
      { id: 'os', q: 'OS?', hint: '', frame: '{a} 서버에서' },
      { id: 'incident', q: '원인?', hint: '', frame: '장애 때 {a} 로 원인 확인' },
    ],
    write: { model: 'Linux 에서 [무엇]을 운영했습니다 — 결과 [측정값].', rewrite: 'Docker 와 Nginx 로 결제 서버를 배포했습니다 — Linux 에서 [무엇]을 직접 운영 · 결과 [측정값].', from: { section: 'career', text: 'Docker 와 Nginx 로 결제 서버를 배포했습니다.' }, stacks: ['Linux'] },
    study: { soft: false, steps: [] },
    ai: null,
    ...over,
  })
  it('답이 없으면 서버 본보기, 답이 있으면 인용 줄 — 틀에 넣은 답, 숫자가 없으면 [측정값] 빈칸', () => {
    const g = guide()
    expect(U.composeSentence(g, {})).toBe(g.write!.rewrite)
    expect(U.composeSentence(g, { os: 'Ubuntu', incident: ' journalctl\n' })).toBe('Docker 와 Nginx 로 결제 서버를 배포했습니다 — Ubuntu 서버에서, 장애 때 journalctl 로 원인 확인 · 결과 [측정값].')
    expect(U.composeSentence(g, { os: 'Ubuntu 22.04' })).toBe('Docker 와 Nginx 로 결제 서버를 배포했습니다 — Ubuntu 22.04 서버에서.')      // 회원이 적은 숫자는 그대로, 빈칸을 더하지 않는다
    const noFrom = guide({ write: { ...g.write!, from: null, rewrite: null } })
    expect(U.composeSentence(noFrom, {})).toBe(g.write!.model)
    expect(U.composeSentence(noFrom, { os: 'Ubuntu' }, ['systemd 로 재시작'])).toBe('[무엇] — Ubuntu 서버에서, systemd 로 재시작 · 결과 [측정값].')
    expect(U.cleanAnswer('a\u0000b   c'.padEnd(200, 'x'))).toHaveLength(120)
    expect(U.composeSentence(guide({ write: null }), { os: 'x' })).toBe('')
  })
  it('두 칸: 자격요건·우대, 칸 안은 ○·△(서버 순서) → ? → ✓, ○·△ 만 펼친다', () => {
    const ls = [line({ hash: H('1'), status: 'met' }), line({ hash: H('2'), status: 'unknown' }), line({ hash: H('3') }), line({ hash: H('4'), kind: 'preferred' }), line({ hash: H('5'), status: 'met', evidenceOnly: true })]
    const s = U.lineSections({ lines: ls, gaps: [{ hash: H('5'), tier: 'evidence', rank: 1 }, { hash: H('3'), tier: 'req', rank: 2 }] })
    expect(s.required.map((l) => l.hash)).toEqual([H('5'), H('3'), H('2'), H('1')])
    expect(s.preferred.map((l) => l.hash)).toEqual([H('4')])
    expect([U.openByDefault(ls[0]), U.openByDefault(ls[1]), U.openByDefault(ls[2]), U.openByDefault(ls[4])]).toEqual([false, false, true, true])
  })
  it('이번 주: 끄집어내기(△·가까운 줄 있는 ○) → 만들기 → 배우기, 끝냄 표시한 줄은 뺀다', () => {
    const learn = [{ ref: 'docs:k8s', kind: 'docs' as const, title: 't', check: '', drill: '', path: null, links: [], via: 'stack' as const, company: '' }]
    const ls = [
      line({ hash: H('a'), stacksMissing: ['Kafka'], guide: guide({ near: [] }) }),
      line({ hash: H('b'), stacksMissing: ['Linux'], guide: guide() }),
      line({ hash: H('c'), status: 'met', evidenceOnly: true, stacksMet: ['Redis'] }),
      line({ hash: H('d'), kind: 'preferred', stacksMissing: ['Kubernetes'], learn }),
    ]
    const v = { lines: ls, gaps: ls.map((l, i) => ({ hash: l.hash, tier: 'req' as const, rank: i + 1 })), projects: [{ id: 'tpl:kafka:any', source: 'template' as const, title: 'Kafka 만들기', build: [], doneWhen: '', stacks: ['Kafka'], covers: [H('a')] }], ideas: { status: 'off' as const, label: '', items: [] } }
    const w = U.weekPlan(v)
    expect(w.map((x) => [x.hash, x.kind])).toEqual([[H('b'), 'draw'], [H('c'), 'draw'], [H('a'), 'build']])
    expect(w[0].title).toBe('Docker·Nginx 경험에서 Linux 끄집어내기')
    const done = toMark({ line_hash: H('b'), line_kind: 'required', item_kind: 'line', item_ref: U.GUIDE_ITEM, status: 'done' })!
    expect(U.weekPlan(v, [done]).map((x) => x.kind)).toEqual(['draw', 'build', 'learn'])
    expect(U.lineMark([done], H('b'))?.status).toBe('done')
    expect(U.heroGuideText({ lines: ls, status: 'ok', baseStatus: 'ok' }, w).rest).toBe('아래 줄마다 필요한 것과 끄집어낼 것을 짚었어요 · 이번 주에는 3가지부터.')
  })
  it('이력서에 넣기: 고쳐 쓰는 줄이 폼에 있으면 그 줄을 바꾸고, 없으면 새 프로젝트 블록의 첫 줄', () => {
    const f = emptyForm()
    f.career = [{ ...f.career[0], company: '가나다', lines: ['정산 API 개발', 'Docker 와 Nginx 로 결제 서버를 배포했습니다.'] }]
    const s = 'Docker 와 Nginx 로 결제 서버를 배포했습니다 — Ubuntu 서버에서 · 결과 [측정값].'
    const g = U.addProjectBlock(f, { name: '', tech: ['Linux'], link: null, line: s, from: 'Docker 와 Nginx 로 결제 서버를 배포했습니다.' })
    expect(g.career[0].lines).toEqual(['정산 API 개발', s])
    expect(g.project).toEqual(f.project)
    const h = U.addProjectBlock(f, { name: '', tech: ['Linux'], link: null, line: s, from: '없는 줄' })
    expect(h.career).toEqual(f.career)
    expect(h.project).toHaveLength(1)
    expect(h.project[0].lines).toEqual([s])
    expect(h.project[0].tech).toEqual(['Linux'])
  })
  it('응답 읽기: 길잡이의 주소·열쇠·모양을 믿지 않는다', () => {
    const v = toGapView({ lines: [{ hash: H('a'), kind: 'required', text: 'x', status: 'missing', guide: {
      kind: 'weird', need: '필요', draw: { lines: [{ section: 'career', text: '내 줄', hits: ['A', 1] }, { text: '' }], questions: [{ id: 'Bad Id', q: 'q' }, { id: 'ok', q: '물음?', frame: 'no-slot' }] },
      write: { model: 'm [무엇]', from: { section: 'career', text: '내 줄' } },
      study: { steps: [{ kind: 'basics', text: 't', path: 'https://evil.example', links: [{ title: 'x', url: 'javascript:1' }, { title: 'y', url: 'https://ok.example/a' }] }] },
      ai: { id: 'ai:zz:1', sentence: 's' } } }, { hash: H('b'), kind: 'required', text: 'y', status: 'met' }] })
    const g = v.lines[0].guide!
    expect(g.kind).toBe('plain')
    expect(g.near).toEqual([{ section: 'career', text: '내 줄', hits: ['A'] }])
    expect(g.questions).toEqual([{ id: 'ok', q: '물음?', hint: '', frame: '{a}' }])
    expect(g.write).toEqual({ model: 'm [무엇]', rewrite: null, from: { section: 'career', text: '내 줄' }, stacks: [] })
    expect(g.study.steps[0].path).toBeNull()
    expect(g.study.steps[0].links.map((l) => l.url)).toEqual(['https://ok.example/a'])
    expect(g.ai).toBeNull()
    expect(v.lines[1].guide).toBeNull()
    expect(v.lineAi.status).toBe('off')
  })
  it('새 문구에 금지 낱말 없음', () => {
    const all = [U.WEEK_HEAD, U.WEEK_SUB, U.NEAR_NOTE, U.NO_NEAR, U.REWRITE_HEAD, U.MODEL_HEAD, U.COMPOSED_HEAD, U.BLANK_NOTE, U.ANSWER_NOTE, U.INSERT_LABEL, ...Object.values(U.BLOCK_HEAD), ...Object.values(U.WEEK_LABEL), ...Object.values(U.STUDY_STEP_LABEL), ...Object.values(U.SOFT_STEP_LABEL)]
    for (const x of all) expect(U.GAP_BANNED.test(x), x).toBe(false)
  })
})

describe('서류 판정 응답', () => {
  it('판정은 알 수 없는 등급이면 버리고, 이유의 hash 는 16자리 열쇠만 남긴다', () => {
    expect(toVerdict({ band: 'maybe', label: 'x' })).toBeNull()
    const v = toVerdict({ band: 'low', label: '서류 탈락 가능성 높음', score: 35, required: { total: 2, met: 1, weak: 1 }, roles: { posting: ['AI/ML'], resume: ['백엔드'], match: false, guessed: true },
      reasons: [{ kind: 'knockout', text: '지원 조건: 재학생', hash: 'b'.repeat(16) }, { kind: 'weird', text: '직무 불일치', hash: 'javascript:' }, { kind: 'plus', text: '' }], basis: 'b', ver: 'v1', model: null })!
    expect(v.band).toBe('low')
    expect(v.roles.match).toBe(false)
    expect(v.reasons).toEqual([{ kind: 'knockout', code: '', text: '지원 조건: 재학생', hash: 'b'.repeat(16) }, { kind: 'risk', code: '', text: '직무 불일치', hash: null }])
  })
  it('면접 질문은 열쇠·줄 hash·질문이 다 있어야 남는다', () => {
    const qs = toInterview([{ id: 'abcdef012345', hash: 'a'.repeat(16), kind: 'tech', line_kind: 'preferred', q: '왜?', tip: 't', follow: ['1', '2', '3', '4', '5'] }, { id: 'zz', hash: 'a'.repeat(16), q: '왜?' }, { id: 'abcdef012346', hash: 'a'.repeat(16), q: '' }])
    expect(qs).toHaveLength(1)
    expect(qs[0]).toMatchObject({ lineKind: 'preferred', kind: 'tech', follow: ['1', '2', '3', '4'] })
  })
  it('옛 응답(판정 없음)도 읽힌다', () => {
    const v = toGapView({ status: 'ok', lines: [] })
    expect(v.verdict).toBeNull()
    expect(v.interview).toEqual([])
  })
})

describe('줄 종류(분류기)에 따른 문구', () => {
  it('확인 못한 줄은 종류마다 칩과 설명이 다르다', () => {
    expect(U.lineLabel(line({ status: 'unknown', type: 'hard' }))).toBe('근거 없음')
    expect(U.lineLabel(line({ status: 'unknown', type: 'soft' }))).toBe('면접 확인')
    expect(U.lineLabel(line({ status: 'unknown', type: 'info' }))).toBe('안내')
    expect(U.lineLabel(line({ status: 'unknown' }))).toBe('확인 못함')
    expect(U.lineLabel(line({ status: 'met', evidenceOnly: true, stacksMet: ['Java'] }))).toBe('근거 약함')
    expect(U.lineLabel(line({ status: 'met', stacksMet: ['Java'] }))).toBe('근거 있음')
    expect(U.lineDetail(line({ status: 'unknown', type: 'hard', blocked: true }))).toContain('문장만으로는 채우기 어려워요')
    for (const type of ['hard', 'soft', 'info'] as const) expect(U.GAP_BANNED.test(U.lineDetail(line({ status: 'unknown', type })))).toBe(false)
  })
  it('근거 없는 확인 가능 요건이 있으면 첫 문장이 모두 보인다고 말하지 않는다', () => {
    const lines = [line({ status: 'met', stacksMet: ['Java'] }), line({ hash: 'c'.repeat(16), status: 'unknown', type: 'hard' })]
    const h = U.heroText({ lines, status: 'none_missing', baseStatus: null }, { steps: [], done: [], later: [], stepOf: {} })
    expect(h.rest).toBe('이력서에 근거가 안 보이는 요건이 1줄 남아 있어요.')
  })
})
