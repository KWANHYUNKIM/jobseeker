/**
 * 입력 폼(시안 A — 칸 나눈 한 페이지)의 상태와, 그 상태 ↔ 저장 형식(다섯 칸 글 + 연락처 글) 바꾸기.
 *
 * 서버 계약은 그대로다: `{sections:{intro,career,project,skill,edu}, contact}`. 블록은 여기서 **정해진 글 모양**으로
 * 바뀐다(R3 §4) — 같은 폼이면 언제나 같은 글(같은 해시)이고, AI 점검이 인용하는 한 줄 = 한 `- ` 줄이다.
 *
 *   경력      `회사 · 부서·팀 · 직함 · 2024.03 ~ 재직 중` 다음 줄부터 `- 한 일` 줄. 블록 사이 빈 줄 하나.
 *   프로젝트  `이름 · 2025.02 ~ 2025.06 · 4명 · 역할`, `기술: Java, Spring Boot`, `- 한 일` 줄.
 *   기술      묶음마다 `언어: Java, Kotlin`.
 *   학력      `학교 · 전공 · 2018.03 ~ 2022.02 · 졸업`, `자격증: 정보처리기사 (2021.11)`, `어학: TOEIC 850 (2024.05)`.
 *   연락처    `이름: …` `전화: …` `이메일: …` `링크: …` `주소: …` 줄.
 *   소개      적은 그대로.
 *
 * 되읽기(parse — '새 버전 쓰기'를 칸에 채울 때)는 **너그럽지만 글을 바꾸지 않는다**: 블록 하나를 읽으면 다시 글로 바꿔
 * 원래 줄과 한 글자도 다르지 않을 때만 블록으로 받는다. 처음으로 맞지 않는 곳부터 끝까지는 그 칸의 '그 밖의 내용'에
 * 원문 그대로 들어간다(순서도 그대로) — 그래서 serialize(parse(글)) 은 글의 빈 줄 아닌 줄을 하나도 잃지 않는다.
 *
 * 이 상태는 메모리와 서버 자동 저장(027)에만 있다 — 브라우저 저장소·주소·console 에 두지 않는다.
 */
import { charCount, EMPTY_SECTIONS, type SectionKey, type Sections } from './sections'

export const SEP = ' · '
export const NOW_WORD = '재직 중'
export const PROJECT_NOW_WORD = '진행 중'
export const EDU_STATUS = ['졸업', '졸업 예정', '재학', '휴학', '수료', '중퇴'] as const
export const SKILL_GROUPS = ['언어', '프레임워크', 'DB·캐시', '인프라·도구', '협업·기타'] as const

export type Career = { key: string; company: string; team: string; title: string; from: string; to: string; current: boolean; lines: string[] }
export type Project = { key: string; name: string; from: string; to: string; current: boolean; size: string; role: string; tech: string[]; lines: string[] }
export type SkillGroup = { key: string; group: string; items: string[] }
export type School = { key: string; school: string; major: string; from: string; to: string; status: string }
export type Cert = { key: string; name: string; date: string }
export type Lang = { key: string; test: string; score: string; date: string }
export type ContactForm = { name: string; phone: string; email: string; link: string; address: string; extra: string }

export type ResumeFormState = {
  intro: string
  career: Career[]
  careerExtra: string
  project: Project[]
  projectExtra: string
  skill: SkillGroup[]
  skillExtra: string
  schools: School[]
  certs: Cert[]
  langs: Lang[]
  eduExtra: string
  contact: ContactForm
}

let seq = 0
/** 블록의 화면 열쇠(React key·포커스 자리). 글에는 들어가지 않는다. */
export function newKey(): string {
  seq += 1
  return `b${seq}`
}

export const emptyCareer = (): Career => ({ key: newKey(), company: '', team: '', title: '', from: '', to: '', current: false, lines: [''] })
export const emptyProject = (): Project => ({ key: newKey(), name: '', from: '', to: '', current: false, size: '', role: '', tech: [], lines: [''] })
export const emptySkill = (group = ''): SkillGroup => ({ key: newKey(), group, items: [] })
export const emptySchool = (): School => ({ key: newKey(), school: '', major: '', from: '', to: '', status: '' })
export const emptyCert = (): Cert => ({ key: newKey(), name: '', date: '' })
export const emptyLang = (): Lang => ({ key: newKey(), test: '', score: '', date: '' })
export const EMPTY_CONTACT: ContactForm = { name: '', phone: '', email: '', link: '', address: '', extra: '' }

export function emptyForm(): ResumeFormState {
  return {
    intro: '',
    career: [emptyCareer()],
    careerExtra: '',
    project: [emptyProject()],
    projectExtra: '',
    skill: [emptySkill('언어')],
    skillExtra: '',
    schools: [emptySchool()],
    certs: [],
    langs: [],
    eduExtra: '',
    contact: { ...EMPTY_CONTACT },
  }
}

// ── 작은 글 조각 ─────────────────────────────────────────────────────────────

const one = (s: string) => s.replace(/\s+/g, ' ').trim()
const trimBlank = (s: string) => s.replace(/^(?:[ \t]*\n)+/, '').replace(/(?:\n[ \t]*)+$/, '').replace(/^[ \t]*$/, '')
const join = (parts: string[]) => parts.map(one).filter(Boolean).join(SEP)

export function formatPeriod(from: string, to: string, current: boolean, nowWord = NOW_WORD): string {
  const a = one(from)
  const b = current ? nowWord : one(to)
  if (!a && !b) return ''
  return [a, '~', b].filter(Boolean).join(' ')
}

/** `2024.03 ~ 재직 중` → 칸. 물결이 없으면 기간이 아니다. */
function readPeriod(part: string, nowWord = NOW_WORD): { from: string; to: string; current: boolean } | null {
  const m = /^(.*?) ?~ ?(.*)$/.exec(part)
  if (!m) return null
  const to = m[2].trim()
  return { from: m[1].trim(), to: to === nowWord ? '' : to, current: to === nowWord }
}

const TEAMISH = /(팀|실|부|부서|본부|센터|그룹|파트|랩|셀|스쿼드|챕터|사업부|연구소|Lab|Team|Squad|Group)$/i

export const lineCount = (lines: string[]) => lines.filter((l) => one(l)).length

// ── 칸마다 글로 ─────────────────────────────────────────────────────────────

export function careerHeader(c: Career): string {
  return join([c.company, c.team, c.title, formatPeriod(c.from, c.to, c.current)])
}
function bulletLines(lines: string[]): string[] {
  return lines.map(one).filter(Boolean).map((l) => `- ${l}`)
}
function careerBlock(c: Career): string {
  return [careerHeader(c), ...bulletLines(c.lines)].filter(Boolean).join('\n')
}
export function projectHeader(p: Project): string {
  const size = one(p.size).replace(/명$/, '')
  return join([p.name, formatPeriod(p.from, p.to, p.current, PROJECT_NOW_WORD), size ? `${size}명` : '', p.role])
}
function projectBlock(p: Project): string {
  const tech = p.tech.map(one).filter(Boolean)
  return [projectHeader(p), tech.length ? `기술: ${tech.join(', ')}` : '', ...bulletLines(p.lines)].filter(Boolean).join('\n')
}
function skillLine(g: SkillGroup): string {
  const items = g.items.map(one).filter(Boolean)
  if (!items.length) return ''
  return one(g.group) ? `${one(g.group)}: ${items.join(', ')}` : items.join(', ')
}
function schoolLine(s: School): string {
  return join([s.school, s.major, formatPeriod(s.from, s.to, false), s.status])
}
const dated = (name: string, date: string) => (one(date) ? `${one(name)} (${one(date)})` : one(name))
function certLine(c: Cert): string {
  return one(c.name) ? `자격증: ${dated(c.name, c.date)}` : ''
}
function langLine(l: Lang): string {
  const head = [one(l.test), one(l.score)].filter(Boolean).join(' ')
  return head ? `어학: ${dated(head, l.date)}` : ''
}

function withExtra(main: string, extra: string, gap = '\n\n'): string {
  const e = trimBlank(extra)
  if (!main) return e
  return e ? `${main}${gap}${e}` : main
}

export function serializeSection(f: ResumeFormState, k: SectionKey): string {
  switch (k) {
    case 'intro':
      return trimBlank(f.intro)
    case 'career':
      return withExtra(f.career.map(careerBlock).filter(Boolean).join('\n\n'), f.careerExtra)
    case 'project':
      return withExtra(f.project.map(projectBlock).filter(Boolean).join('\n\n'), f.projectExtra)
    case 'skill':
      return withExtra(f.skill.map(skillLine).filter(Boolean).join('\n'), f.skillExtra, '\n')
    case 'edu':
      return withExtra(
        [...f.schools.map(schoolLine), ...f.certs.map(certLine), ...f.langs.map(langLine)].filter(Boolean).join('\n'),
        f.eduExtra,
        '\n',
      )
  }
}

export function serializeSections(f: ResumeFormState): Sections {
  return {
    intro: serializeSection(f, 'intro'),
    career: serializeSection(f, 'career'),
    project: serializeSection(f, 'project'),
    skill: serializeSection(f, 'skill'),
    edu: serializeSection(f, 'edu'),
  }
}

export const CONTACT_LABELS = [
  ['name', '이름'],
  ['phone', '전화'],
  ['email', '이메일'],
  ['link', '링크'],
  ['address', '주소'],
] as const

export function serializeContact(c: ContactForm): string {
  const lines = CONTACT_LABELS.map(([k, label]) => (one(c[k]) ? `${label}: ${one(c[k])}` : '')).filter(Boolean)
  return withExtra(lines.join('\n'), c.extra, '\n')
}

export function serialize(f: ResumeFormState): { sections: Sections; contact: string } {
  return { sections: serializeSections(f), contact: serializeContact(f.contact) }
}

// ── 글에서 칸으로(너그럽게, 글은 그대로) ─────────────────────────────────────


/** 빈 줄로 나눈 덩어리 — 각 덩어리는 원문 줄 목록. */
function chunks(text: string): string[][] {
  const out: string[][] = []
  let cur: string[] = []
  for (const l of text.split('\n')) {
    if (l.trim() === '') {
      if (cur.length) out.push(cur)
      cur = []
    } else cur.push(l)
  }
  if (cur.length) out.push(cur)
  return out
}

function readBullets(lines: string[]): string[] | null {
  const out: string[] = []
  for (const l of lines) {
    if (!l.startsWith('- ')) return null
    out.push(l.slice(2))
  }
  return out
}

function readCareer(lines: string[]): Career | null {
  if (lines[0].startsWith('- ')) return null
  const parts = lines[0].split(SEP)
  const bullets = readBullets(lines.slice(1))
  if (!bullets || parts.length > 4) return null
  const c: Career = { ...emptyCareer(), lines: bullets.length ? bullets : [''] }
  const last = parts.length > 1 ? readPeriod(parts[parts.length - 1]) : null
  const mid = parts.slice(1, last ? -1 : undefined)
  c.company = parts[0]
  if (last) Object.assign(c, last)
  if (mid.length > 2) return null
  // 기간도 '한 일' 줄도 없는 한 줄은 손으로 쓴 문단과 구별할 수 없다 — 블록으로 읽지 않는다(폼은 기간을 꼭 받는다).
  if (!last && !bullets.length) return null
  if (mid.length === 2) [c.team, c.title] = mid
  else if (mid.length === 1) {
    if (TEAMISH.test(mid[0])) c.team = mid[0]
    else c.title = mid[0]
  }
  return careerBlock(c) === lines.join('\n') ? c : null
}

function readProject(lines: string[]): Project | null {
  if (lines[0].startsWith('- ') || lines[0].startsWith('기술: ')) return null
  const parts = lines[0].split(SEP)
  const p: Project = emptyProject()
  p.name = parts[0]
  let i = 1
  const period = parts[i] != null ? readPeriod(parts[i], PROJECT_NOW_WORD) : null
  if (period) {
    p.from = period.from
    p.to = period.to
    p.current = period.current
    i += 1
  }
  if (parts[i] != null && /^\d+명$/.test(parts[i])) {
    p.size = parts[i].replace(/명$/, '')
    i += 1
  }
  if (parts[i] != null) {
    p.role = parts[i]
    i += 1
  }
  if (i !== parts.length) return null
  let rest = lines.slice(1)
  if (rest[0]?.startsWith('기술: ')) {
    p.tech = rest[0].slice(4).split(', ')
    rest = rest.slice(1)
  }
  const bullets = readBullets(rest)
  if (!bullets) return null
  if (parts.length === 1 && !p.tech.length && !bullets.length) return null
  p.lines = bullets.length ? bullets : ['']
  return projectBlock(p) === lines.join('\n') ? p : null
}

// ── 너그러운 읽기 — 우리 폼이 쓰지 않은 글(옛 버전·붙여 넣은 이력서)을 블록으로 ──────────────
// 정확히 같은 글로 되돌아가지 않아도 된다(다음 저장 때 폼 모양으로 맞춰진다). 대신 **글자는 하나도 버리지 않는다**:
// 머리줄의 모르는 칸은 직함/역할로, 글머리표 없는 줄은 '한 일' 줄로 옮긴다. 기간이 없으면 블록으로 읽지 않는다.
const NOW_WORDS = /^(?:현재|재직\s?중|진행\s?중|진행중|재직중|present|now)$/i
const LOOSE_PERIOD = /^((?:19|20)\d{2}[.\-/]\s?\d{1,2}(?:[.\-/]\d{1,2})?)\s?~\s?(.*)$/

function loosePeriod(part: string): { from: string; to: string; current: boolean } | null {
  const m = LOOSE_PERIOD.exec(part.trim())
  if (!m) return null
  const to = m[2].trim().replace(/,.*$/, '')
  return NOW_WORDS.test(to) ? { from: m[1], to: '', current: true } : { from: m[1], to, current: false }
}

function looseHeader(line: string): { parts: string[]; period: ReturnType<typeof loosePeriod>; at: number } | null {
  if (line.startsWith('- ')) return null
  const parts = line.split(/\s·\s/).map((s) => s.trim()).filter(Boolean)
  const at = parts.findIndex((p, i) => i > 0 && loosePeriod(p))
  if (at < 0) return null
  return { parts, period: loosePeriod(parts[at]), at }
}

const bodyLine = (l: string) => (l.startsWith('- ') ? l.slice(2) : l.replace(/^\s*[-·•*o]\s+/, '')).trim()

function looseCareer(lines: string[]): Career | null {
  const h = looseHeader(lines[0])
  if (!h || !h.period) return null
  const c: Career = { ...emptyCareer(), company: h.parts[0], ...h.period }
  const mid = h.parts.filter((_, i) => i !== 0 && i !== h.at)
  const team = mid.find((m) => TEAMISH.test(m))
  c.team = team ?? ''
  c.title = mid.filter((m) => m !== team).join(SEP)
  const body = lines.slice(1).map(bodyLine).filter(Boolean)
  c.lines = body.length ? body : ['']
  return c
}

function looseProject(lines: string[]): Project | null {
  const h = looseHeader(lines[0])
  if (!h || !h.period) return null
  const p: Project = { ...emptyProject(), name: h.parts[0], ...h.period }
  const rest = h.parts.filter((_, i) => i !== 0 && i !== h.at)
  const roles: string[] = []
  for (const r of rest) {
    const size = /^(\d+)\s?명/.exec(r)
    if (size && !p.size) p.size = size[1]
    else if (r.includes(',') && !p.tech.length) p.tech = r.split(/\s*,\s*/).filter(Boolean)
    else roles.push(r)
  }
  p.role = roles.join(SEP)
  const body: string[] = []
  for (const l of lines.slice(1)) {
    const t = /^(?:기술|기술 스택|사용 기술)\s?:\s?(.+)$/.exec(l.trim())
    if (t && !p.tech.length) p.tech = t[1].split(/\s*,\s*/).filter(Boolean)
    else if (bodyLine(l)) body.push(bodyLine(l))
  }
  p.lines = body.length ? body : ['']
  return p
}

const CONTACT_ALIASES: [keyof ContactForm, RegExp][] = [
  ['name', /^(?:이름|성명)$/],
  ['phone', /^(?:전화|휴대폰|핸드폰|연락처|phone|tel)$/i],
  ['email', /^(?:이메일|e-?mail|메일)$/i],
  ['link', /^(?:링크|github|깃허브|블로그|blog|portfolio|포트폴리오)$/i],
  ['address', /^(?:주소|사는 곳|거주지)$/],
]

/** 블록 칸(경력·프로젝트): 앞에서부터 읽다가 처음 맞지 않는 덩어리부터는 원문 그대로 '그 밖의 내용'. */
function readBlocks<T>(text: string, read: (lines: string[]) => T | null): { blocks: T[]; extra: string } {
  const all = text.split('\n')
  const blocks: T[] = []
  // 덩어리가 원문의 몇째 줄에서 시작하는지 알아야 나머지를 원문 그대로 떼 줄 수 있다.
  let at = 0
  for (const ch of chunks(text)) {
    while (at < all.length && all[at].trim() === '') at += 1
    const b = read(ch)
    if (!b) return { blocks, extra: trimBlank(all.slice(at).join('\n')) }
    blocks.push(b)
    at += ch.length
  }
  return { blocks, extra: '' }
}

function readSkill(line: string): SkillGroup | null {
  const m = /^([^:,]{1,20}): (.+)$/.exec(line)
  const g: SkillGroup = m ? { key: newKey(), group: m[1], items: m[2].split(', ') } : { key: newKey(), group: '', items: line.split(', ') }
  // 묶음 이름이 없는 줄은 낱말 목록일 때만 — 문장(…다. …요)은 칩으로 쪼개지 않는다.
  if (g.items.some((x) => charCount(x) > 40 || /(?:[.!?。]|다|요)$/.test(x))) return null
  return skillLine(g) === line ? g : null
}

function readDated(s: string): { name: string; date: string } {
  const m = /^(.*) \(([^()]*)\)$/.exec(s)
  return m ? { name: m[1], date: m[2] } : { name: s, date: '' }
}

function readSchool(line: string): School | null {
  const parts = line.split(SEP)
  // 칸 나눔(' · ')이 없는 긴 줄·괄호·물결이 든 줄은 손으로 쓴 문장이다 — 학교 이름 칸에 통째로 넣지 않는다.
  if (parts.length === 1 && (/[~()]/.test(line) || charCount(line) > 30)) return null
  const s = emptySchool()
  s.school = parts[0]
  let rest = parts.slice(1)
  const last = rest[rest.length - 1]
  if (last != null && (EDU_STATUS as readonly string[]).includes(last)) {
    s.status = last
    rest = rest.slice(0, -1)
  }
  const per = rest.length ? readPeriod(rest[rest.length - 1]) : null
  if (per && !per.current) {
    s.from = per.from
    s.to = per.to
    rest = rest.slice(0, -1)
  }
  if (rest.length > 1) return null
  s.major = rest[0] ?? ''
  return schoolLine(s) === line ? s : null
}

/** 줄 칸(기술·학력·연락처): 줄마다 읽다가 처음 맞지 않는 줄(또는 순서가 뒤로 가는 줄)부터 원문 그대로. */
function readLines(text: string, read: (line: string) => boolean): string {
  const all = text.split('\n')
  for (let i = 0; i < all.length; i += 1) {
    if (all[i].trim() === '') continue
    if (!read(all[i])) return trimBlank(all.slice(i).join('\n'))
  }
  return ''
}

/** loose = 우리 폼이 쓰지 않은 글을 블록으로 옮긴다(글자는 그대로, 모양은 폼 모양으로 바뀐다). 기본은 정확히 되돌아가는 읽기. */
export function parseSections(sections: Sections, contact: string, loose = false): ResumeFormState {
  const f = emptyForm()
  f.intro = trimBlank(sections.intro)

  const car = readBlocks(sections.career, (ls) => readCareer(ls) ?? (loose ? looseCareer(ls) : null))
  f.career = car.blocks.length ? car.blocks : car.extra ? [] : [emptyCareer()]
  f.careerExtra = car.extra
  const pro = readBlocks(sections.project, (ls) => readProject(ls) ?? (loose ? looseProject(ls) : null))
  f.project = pro.blocks.length ? pro.blocks : pro.extra ? [] : [emptyProject()]
  f.projectExtra = pro.extra

  const skills: SkillGroup[] = []
  f.skillExtra = readLines(sections.skill, (l) => {
    const g = readSkill(l)
    if (g) skills.push(g)
    return !!g
  })
  f.skill = skills.length || f.skillExtra ? skills : [emptySkill('언어')]

  const schools: School[] = []
  const certs: Cert[] = []
  const langs: Lang[] = []
  let stage = 0
  f.eduExtra = readLines(sections.edu, (l) => {
    if (l.startsWith('자격증: ')) {
      const c: Cert = { key: newKey(), ...readDated(l.slice(5)) }
      if (stage > 1 || certLine(c) !== l) return false
      stage = 1
      certs.push(c)
      return true
    }
    if (l.startsWith('어학: ')) {
      const d = readDated(l.slice(4))
      const sp = d.name.lastIndexOf(' ')
      const g: Lang = { key: newKey(), test: sp > 0 ? d.name.slice(0, sp) : d.name, score: sp > 0 ? d.name.slice(sp + 1) : '', date: d.date }
      if (langLine(g) !== l) return false
      stage = 2
      langs.push(g)
      return true
    }
    if (stage > 0) return false
    const s = readSchool(l)
    if (s) schools.push(s)
    return !!s
  })
  f.schools = schools.length || certs.length || langs.length || f.eduExtra ? schools : [emptySchool()]
  f.certs = certs
  f.langs = langs

  const c: ContactForm = { ...EMPTY_CONTACT }
  let pos = 0
  c.extra = readLines(contact, (l) => {
    const m = /^(이름|전화|이메일|링크|주소): (.+)$/.exec(l)
    if (!m) return false
    const idx = CONTACT_LABELS.findIndex(([, label]) => label === m[1])
    if (idx < pos) return false
    const key = CONTACT_LABELS[idx][0]
    if (one(m[2]) !== m[2]) return false
    c[key] = m[2]
    pos = idx + 1
    return true
  })
  // 우리 폼이 쓴 글이 아니면(이름 줄이 '홍길동 · 남 · …' 같은 꼴, '휴대폰:' 'GitHub:' 같은 다른 이름표) 너그럽게:
  // 아는 이름표는 칸으로, 나머지 줄은 순서 그대로 '그 밖의 연락처'로 — 줄은 하나도 버리지 않는다.
  if (loose && c.extra) {
    const lc: ContactForm = { ...EMPTY_CONTACT }
    const rest: string[] = []
    for (const l of contact.split('\n')) {
      const m = /^\s*([^:：]{1,12})\s*[:：]\s*(.+)$/.exec(l)
      const hit = m ? CONTACT_ALIASES.find(([, rx]) => rx.test(m[1].trim())) : undefined
      if (m && hit && !lc[hit[0]]) lc[hit[0]] = one(m[2])
      else if (l.trim()) rest.push(l)
    }
    lc.extra = trimBlank(rest.join('\n'))
    if (CONTACT_LABELS.some(([k]) => lc[k])) Object.assign(c, lc)
  }
  f.contact = c
  return f
}

// ── 화면용 셈 ───────────────────────────────────────────────────────────────

export function formTotal(f: ResumeFormState): number {
  const s = serializeSections(f)
  return (Object.keys(EMPTY_SECTIONS) as SectionKey[]).reduce((n, k) => n + charCount(s[k]), 0)
}

/** 같은 폼인가(블록 열쇠는 보지 않는다) — 저장할 것이 있는지, 자동 저장할 것이 있는지. */
export function sameForm(a: ResumeFormState, b: ResumeFormState): boolean {
  return JSON.stringify(stripKeys(a)) === JSON.stringify(stripKeys(b))
}

export function stripKeys(f: ResumeFormState): unknown {
  return JSON.parse(JSON.stringify(f, (k, v: unknown) => (k === 'key' ? undefined : v)))
}

/** 서버 자동 저장에서 받은 폼을 믿지 않고 모양을 맞춘다(옛 모양·덜 온 칸이어도 화면이 죽지 않게). */
export function normalizeForm(raw: unknown): ResumeFormState | null {
  if (!raw || typeof raw !== 'object') return null
  const o = raw as Record<string, unknown>
  const s = (v: unknown) => (typeof v === 'string' ? v : '')
  const b = (v: unknown) => v === true
  const strs = (v: unknown) => (Array.isArray(v) ? v.filter((x): x is string => typeof x === 'string') : [])
  const list = <T>(v: unknown, make: (x: Record<string, unknown>) => T): T[] =>
    Array.isArray(v) ? v.filter((x) => x && typeof x === 'object').map((x) => make(x as Record<string, unknown>)) : []
  const lines = (v: unknown) => {
    const l = strs(v)
    return l.length ? l : ['']
  }
  const ct = (o.contact && typeof o.contact === 'object' ? o.contact : {}) as Record<string, unknown>
  return {
    intro: s(o.intro),
    career: list(o.career, (x) => ({ key: newKey(), company: s(x.company), team: s(x.team), title: s(x.title), from: s(x.from), to: s(x.to), current: b(x.current), lines: lines(x.lines) })),
    careerExtra: s(o.careerExtra),
    project: list(o.project, (x) => ({ key: newKey(), name: s(x.name), from: s(x.from), to: s(x.to), current: b(x.current), size: s(x.size), role: s(x.role), tech: strs(x.tech), lines: lines(x.lines) })),
    projectExtra: s(o.projectExtra),
    skill: list(o.skill, (x) => ({ key: newKey(), group: s(x.group), items: strs(x.items) })),
    skillExtra: s(o.skillExtra),
    schools: list(o.schools, (x) => ({ key: newKey(), school: s(x.school), major: s(x.major), from: s(x.from), to: s(x.to), status: s(x.status) })),
    certs: list(o.certs, (x) => ({ key: newKey(), name: s(x.name), date: s(x.date) })),
    langs: list(o.langs, (x) => ({ key: newKey(), test: s(x.test), score: s(x.score), date: s(x.date) })),
    eduExtra: s(o.eduExtra),
    contact: { name: s(ct.name), phone: s(ct.phone), email: s(ct.email), link: s(ct.link), address: s(ct.address), extra: s(ct.extra) },
  }
}

// ── 검사(저장 전, 칸 옆에 보이는 오류) ─────────────────────────────────────────

export const PERIOD_RE = /^\d{4}\.(0[1-9]|1[0-2])$/

/** '202403' · '2024.3' · '2024-03' → '2024.03'. 모르는 꼴은 그대로 둔다(오류 문구가 알려 준다). */
export function tidyPeriod(v: string): string {
  const t = v.trim()
  let m = /^(\d{4})(\d{2})$/.exec(t)
  if (m) return `${m[1]}.${m[2]}`
  m = /^(\d{4})\s*[.\-/년]\s*(\d{1,2})\s*월?$/.exec(t)
  if (m) return `${m[1]}.${m[2].padStart(2, '0')}`
  return t
}

export type FieldIssue = { id: string; text: string }
export const PERIOD_TEXT = '2024.03처럼 적어 주세요.'

export function careerHasContent(c: Career): boolean {
  return !!(one(c.company) || one(c.team) || one(c.title) || one(c.from) || one(c.to) || lineCount(c.lines))
}
export function projectHasContent(p: Project): boolean {
  return !!(one(p.name) || one(p.from) || one(p.to) || one(p.size) || one(p.role) || p.tech.length || lineCount(p.lines))
}

/** 블록 칸의 오류 — id 는 화면의 입력 id 꼬리(`${blockKey}-company`)와 같다. */
export function blockIssues(f: ResumeFormState): FieldIssue[] {
  const out: FieldIssue[] = []
  const period = (key: string, v: string) => {
    if (one(v) && !PERIOD_RE.test(one(v))) out.push({ id: key, text: PERIOD_TEXT })
  }
  f.career.forEach((c, i) => {
    if (!careerHasContent(c)) return
    if (!one(c.company)) out.push({ id: `${c.key}-company`, text: `회사 ${i + 1}의 회사 이름을 적어 주세요.` })
    if (!one(c.from)) out.push({ id: `${c.key}-from`, text: `회사 ${i + 1}의 시작 연월을 적어 주세요. ${PERIOD_TEXT}` })
    else period(`${c.key}-from`, c.from)
    if (!c.current) period(`${c.key}-to`, c.to)
  })
  f.project.forEach((p, i) => {
    if (!projectHasContent(p)) return
    if (!one(p.name)) out.push({ id: `${p.key}-name`, text: `프로젝트 ${i + 1}의 이름을 적어 주세요.` })
    period(`${p.key}-from`, p.from)
    if (!p.current) period(`${p.key}-to`, p.to)
  })
  f.schools.forEach((s) => {
    period(`${s.key}-from`, s.from)
    period(`${s.key}-to`, s.to)
  })
  f.certs.forEach((c) => period(`${c.key}-date`, c.date))
  f.langs.forEach((l) => period(`${l.key}-date`, l.date))
  const ph = one(f.contact.phone)
  if (ph && !/^[0-9+\-() .]{8,20}$/.test(ph)) out.push({ id: 'contact-phone', text: '휴대폰 번호는 010-1234-5678처럼 적어 주세요.' })
  const em = one(f.contact.email)
  if (em && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(em)) out.push({ id: 'contact-email', text: '이메일은 name@example.com처럼 적어 주세요.' })
  return out
}

/** 칸에 못 넣고 '그 밖의 내용'에 남은 글이 있나 — 있으면 화면이 '칸으로 나눠 넣기'를 권한다. */
export function hasLeftover(f: ResumeFormState): boolean {
  return !!(f.careerExtra || f.projectExtra || f.skillExtra || f.eduExtra || f.contact.extra)
}
