/**
 * 시안 C — '붙여넣어 채우기'. 붙여넣은 이력서 글을 **이 브라우저 안에서 글자 규칙으로만** 줄마다 칸에 나눈다
 * (AI 아님, 네트워크 없음). 회원이 줄마다 칸을 고친 뒤 → 그대로 저장(source 'paste') 하거나 → 칸별로 고치기(폼 A 에 채움).
 *
 * 붙여넣은 원문은 이 컴포넌트의 메모리에만 있다 — 서버 자동 저장에도 보내지 않는다(폼에 채운 뒤부터 자동 저장된다).
 */
import {
  emptyForm,
  emptyCareer,
  emptyProject,
  newKey,
  SKILL_GROUPS,
  tidyPeriod,
  type Career,
  type Project,
  type ResumeFormState,
  type SkillGroup,
} from './resumeBlocks'
import { EMPTY_SECTIONS, SECTION_KEYS, type SectionKey, type Sections } from './sections'

export type Tag = SectionKey | 'contact' | 'drop' | 'undecided'
export type PasteLine = { id: number; text: string; tag: Tag; heading: boolean; gapBefore: boolean }

export const TAG_LABEL: Record<Tag, string> = {
  contact: '연락처',
  intro: '소개',
  career: '경력',
  project: '프로젝트',
  skill: '기술',
  edu: '학력',
  undecided: '정하기',
  drop: '빼기',
}
export const TAG_ORDER: Tag[] = ['contact', 'intro', 'career', 'project', 'skill', 'edu', 'drop', 'undecided']

const norm = (s: string) => s.toLowerCase().replace(/[\s\p{P}\p{S}]/gu, '')

const HEADINGS: Record<Exclude<Tag, 'drop' | 'undecided'>, string[]> = {
  contact: ['연락처', '인적사항', '기본정보', '개인정보', 'contact'],
  intro: ['소개', '자기소개', '자기소개서', '한줄소개', '요약', '프로필', 'about', 'aboutme', 'summary', 'profile'],
  career: ['경력', '경력사항', '경력기술서', '회사경력', '업무경력', '직무경험', '경력요약', 'experience', 'workexperience', 'career'],
  project: ['프로젝트', '프로젝트경험', '주요프로젝트', '수행프로젝트', '개인프로젝트', 'projects', 'project'],
  skill: ['기술', '보유기술', '기술스택', '스킬', '사용기술', 'skills', 'skill', 'techstack'],
  edu: ['학력', '학력사항', '교육', '교육이수', '교육사항', '자격증', '자격', '어학', '수상', '학력자격', '자격사항', 'education', 'certifications'],
}
const HEADING_OF = new Map<string, Tag>()
for (const [tag, words] of Object.entries(HEADINGS)) for (const w of words) HEADING_OF.set(norm(w), tag as Tag)

const PHONE = /01[016789][-\s.]?\d{3,4}[-\s.]?\d{4}/
const EMAIL = /[\w.+-]+@[\w-]+(?:\.[\w-]+)+/
const URL = /(?:https?:\/\/\S+|\b(?:github\.com|gitlab\.com|velog\.io|linkedin\.com|[\w-]+\.tistory\.com|[\w-]+\.notion\.site|brunch\.co\.kr)\S*)/i
const PAGE = /^\s*[-–]?\s*\d{1,3}\s*(?:\/|of)\s*\d{1,3}\s*[-–]?\s*$|^\s*[-–]\s*\d{1,3}\s*[-–]\s*$|^\s*\d{1,3}\s*$/i
// 받지 않는 정보(R3: 생년월일·사진·병역·희망연봉은 더하지 않는다) — '정하기'로 두고 회원이 고른다(기본은 저장 안 됨).
const SENSITIVE = /(희망\s*연봉|연봉|병역|군필|미필|생년월일|나이|성별|사진|결혼|종교|희망\s*근무지)/

function headingTag(line: string): Tag | null {
  const t = line.trim()
  if (!t || t.length > 20) return null
  return HEADING_OF.get(norm(t)) ?? null
}

export function isContactLine(line: string): boolean {
  return PHONE.test(line) || EMAIL.test(line) || URL.test(line)
}

/** 줄마다 칸을 붙인다 — 제목줄이 칸을 열고, 연락처 모양 줄은 어디서든 연락처, 모르는 줄은 '정하기'. */
export function tagLines(text: string): PasteLine[] {
  const out: PasteLine[] = []
  let current: Tag | null = null
  let gap = false
  let id = 0
  for (const raw of text.replace(/\r\n?/g, '\n').split('\n')) {
    const line = raw.replace(/\s+$/, '').replace(/\u00a0/g, ' ')
    if (!line.trim()) {
      gap = out.length > 0
      continue
    }
    const h = headingTag(line)
    let tag: Tag
    let heading = false
    if (h) {
      current = h
      tag = h
      heading = true
    } else if (PAGE.test(line) || SENSITIVE.test(line)) tag = 'undecided'
    else if (isContactLine(line) && current !== 'project' && current !== 'career') tag = 'contact'
    else if (isContactLine(line) && /^[\s\p{P}]*(?:https?:\/\/|github|velog|linkedin)/iu.test(line.trim()) && charCount(line) < 80) tag = 'contact'
    else if (current) tag = current
    else if (out.length < 3 && /^[가-힣]{2,5}$/.test(line.trim())) tag = 'contact'
    else tag = 'undecided'
    out.push({ id: id++, text: line, tag, heading, gapBefore: gap })
    gap = false
  }
  return out
}

function charCount(s: string) {
  return Array.from(s).length
}

const kept = (l: PasteLine) => !l.heading && l.tag !== 'drop' && l.tag !== 'undecided'

function joinLines(lines: PasteLine[]): string {
  return lines.map((l, i) => (i > 0 && l.gapBefore ? `\n${l.text}` : l.text)).join('\n')
}

/** '이대로 저장' — 칸마다 그 줄들을 원문 그대로 잇는다. 제목줄·빼기·정하기는 저장하지 않는다. */
export function pastedSections(lines: PasteLine[]): { sections: Sections; contact: string } {
  const sections: Sections = { ...EMPTY_SECTIONS }
  for (const k of SECTION_KEYS) sections[k] = joinLines(lines.filter((l) => kept(l) && l.tag === k))
  return { sections, contact: joinLines(lines.filter((l) => kept(l) && l.tag === 'contact')) }
}

export function tagCounts(lines: PasteLine[]): Record<Tag, number> {
  const out = Object.fromEntries(TAG_ORDER.map((t) => [t, 0])) as Record<Tag, number>
  for (const l of lines) out[l.tag] += 1
  return out
}

// ── 칸별로 고치기: 줄들을 폼 A 의 블록으로 대강 묶는다(회원이 바로 고친다) ──────────────

const BULLET = /^\s*(?:[-•·*▪◦–—>‣○●■□]|\d{1,2}[.)])\s+/
const DATE = /\d{4}\s*[.\-/년]\s*\d{1,2}/
const RANGE = /(\d{4}\s*[.\-/년]\s*\d{1,2})\s*월?\s*[~\-–—]\s*(\d{4}\s*[.\-/년]\s*\d{1,2}\s*월?|재직\s*중|현재|진행\s*중)?/
const TEAMISH = /(팀|실|부|본부|센터|그룹|파트|랩|셀|스쿼드|챕터|사업부|연구소)$/
const strip = (s: string) => s.replace(BULLET, '').trim()

function period(text: string): { from: string; to: string; current: boolean; rest: string } {
  const m = RANGE.exec(text)
  if (!m) return { from: '', to: '', current: false, rest: text }
  const toRaw = (m[2] ?? '').trim()
  const current = /재직|현재|진행/.test(toRaw)
  return {
    from: tidyPeriod(m[1]),
    to: current || !toRaw ? '' : tidyPeriod(toRaw.replace(/월$/, '')),
    current,
    rest: (text.slice(0, m.index) + text.slice(m.index + m[0].length)).replace(/\(\s*[,]?\s*/g, '(').replace(/\(\s*\)/g, ''),
  }
}
const parts = (s: string) =>
  s
    .split(/\s*[|·•/,]\s*|\s{2,}|\s*\(\s*|\s*\)\s*/)
    .map((x) => x.trim())
    .filter(Boolean)

function looseBlocks<T extends { lines: string[] }>(lines: string[], make: (header: string) => T): { blocks: T[]; extra: string[] } {
  const blocks: T[] = []
  const extra: string[] = []
  for (const l of lines) {
    const bullet = BULLET.test(l)
    if (!bullet && DATE.test(l)) {
      blocks.push(make(l))
      continue
    }
    const cur = blocks[blocks.length - 1]
    if (cur) cur.lines.push(strip(l))
    else extra.push(l)
  }
  for (const b of blocks) {
    b.lines = b.lines.filter(Boolean)
    if (!b.lines.length) b.lines = ['']
  }
  return { blocks, extra }
}

function careerFrom(header: string): Career {
  const p = period(header)
  const [company = '', ...rest] = parts(p.rest)
  const c: Career = { ...emptyCareer(), company, from: p.from, to: p.to, current: p.current, lines: [] }
  if (rest.length >= 2) [c.team, c.title] = rest
  else if (rest.length === 1) {
    if (TEAMISH.test(rest[0])) c.team = rest[0]
    else c.title = rest[0]
  }
  return c
}

function projectFrom(header: string): Project {
  const p = period(header)
  const ps = parts(p.rest)
  const out: Project = { ...emptyProject(), name: ps[0] ?? '', from: p.from, to: p.to, current: p.current, lines: [] }
  for (const x of ps.slice(1)) {
    const m = /^(\d+)\s*(?:명|인)$/.exec(x)
    if (m) out.size = m[1]
    else if (!out.role) out.role = x
  }
  return out
}

function projectLines(p: Project): Project {
  const lines: string[] = []
  for (const l of p.lines) {
    const m = /^(?:사용\s*)?(?:기술|스택|tech)\s*[:：]\s*(.+)$/i.exec(l)
    if (m && !p.tech.length) p.tech = m[1].split(/\s*[,/·|]\s*/).filter(Boolean)
    else lines.push(l)
  }
  return { ...p, lines: lines.length ? lines : [''] }
}

function skillsFrom(lines: string[]): { groups: SkillGroup[]; extra: string[] } {
  const groups: SkillGroup[] = []
  const extra: string[] = []
  for (const l of lines) {
    const t = strip(l)
    const m = /^([^:：]{1,15})\s*[:：]\s*(.+)$/.exec(t)
    const body = m ? m[2] : t
    const items = body.split(/\s*[,/·|]\s*/).map((x) => x.trim()).filter(Boolean)
    if (!items.length || items.some((x) => charCount(x) > 30 || /(?:[.!?]|다|요)$/.test(x))) {
      extra.push(l)
      continue
    }
    const label = m ? m[1].trim() : ''
    const known = (SKILL_GROUPS as readonly string[]).find((g) => norm(g) === norm(label))
    groups.push({ key: newKey(), group: known ?? (label && !/기술|스킬|skill/i.test(label) ? label : ''), items })
  }
  return { groups, extra }
}

const LANG = /(TOEIC|TOEFL|TEPS|IELTS|OPIc|JLPT|HSK|토익|토플|텝스|오픽)/i
const CERT = /(기사|산업기사|기능사|자격|SQLD|SQLP|ADsP|AWS\s+Certified|정보처리|리눅스마스터|컴활)/i

function eduFrom(lines: string[], f: ResumeFormState) {
  f.schools = []
  const extra: string[] = []
  for (const l of lines) {
    const t = strip(l)
    const date = /(\d{4}\s*[.\-/년]\s*\d{1,2})/.exec(t)
    if (/(대학교|대학원|대학|고등학교)/.test(t) && !CERT.test(t)) {
      const p = period(t)
      const tokens = parts(p.rest).flatMap((x) => x.split(/\s+/)).filter(Boolean)
      const si = tokens.findIndex((x) => /(대학교|대학원|대학|고등학교)$/.test(x))
      const status = tokens.find((x) => /^(졸업예정|졸업|재학|휴학|수료|중퇴)$/.test(x)) ?? ''
      f.schools.push({
        key: newKey(),
        school: tokens.slice(0, si + 1).join(' '),
        major: tokens.slice(si + 1).filter((x) => x !== status).join(' '),
        from: p.from,
        to: p.to,
        status: status === '졸업예정' ? '졸업 예정' : status,
      })
    } else if (LANG.test(t)) {
      const tokens = t.replace(/\(.*?\)/g, ' ').replace(/^어학\s*[:：]?\s*/, '').trim().split(/\s+/)
      const last = tokens.length > 1 && /^[0-9A-Za-z]{1,4}급?$/.test(tokens[tokens.length - 1]) ? tokens.pop()! : ''
      f.langs.push({ key: newKey(), test: tokens.join(' '), score: last, date: date ? tidyPeriod(date[1]) : '' })
    } else if (CERT.test(t)) {
      f.certs.push({ key: newKey(), name: t.replace(/^자격증?\s*[:：]?\s*/, '').replace(/\(?\s*\d{4}\s*[.\-/년]\s*\d{1,2}\s*월?\s*\)?/, '').trim(), date: date ? tidyPeriod(date[1]) : '' })
    } else extra.push(l)
  }
  f.eduExtra = extra.join('\n')
}

function contactFrom(lines: string[], f: ResumeFormState) {
  const extra: string[] = []
  const c = f.contact
  for (const l of lines) {
    let rest = l
    const take = (re: RegExp, key: 'phone' | 'email' | 'link') => {
      const m = re.exec(rest)
      if (m && !c[key]) {
        c[key] = m[0]
        rest = rest.replace(m[0], ' ')
      }
    }
    take(EMAIL, 'email')
    take(URL, 'link')
    take(PHONE, 'phone')
    rest = rest.replace(/^(?:\s*(?:이름|성명|전화|휴대폰|핸드폰|연락처|이메일|e-?mail|링크|깃허브|github)\s*[:：]?)+/i, '').replace(/[\s|·,/]+/g, ' ').trim()
    const addr = /^(?:주소\s*[:：]\s*)(.+)$/.exec(l.trim())
    if (addr && !c.address) c.address = addr[1].trim()
    else if (rest && !c.name && /^[가-힣]{2,5}$/.test(rest)) c.name = rest
    else if (rest && rest === l.trim()) extra.push(l)
    else if (rest && charCount(rest) > 1) extra.push(rest)
  }
  c.extra = extra.join('\n')
}

/** 칸별로 고치기 — 태그대로 폼 A 를 채운다. 블록으로 못 묶은 줄은 그 칸의 '그 밖의 내용'에 원문 그대로. */
export function pasteToForm(lines: PasteLine[]): ResumeFormState {
  const by = (t: Tag) => lines.filter((l) => kept(l) && l.tag === t).map((l) => l.text)
  const f = emptyForm()
  f.intro = joinLines(lines.filter((l) => kept(l) && l.tag === 'intro'))
  const car = looseBlocks(by('career'), careerFrom)
  f.career = car.blocks.length ? car.blocks : car.extra.length ? [] : [emptyCareer()]
  f.careerExtra = car.extra.join('\n')
  const pro = looseBlocks(by('project'), projectFrom)
  f.project = pro.blocks.length ? pro.blocks.map(projectLines) : pro.extra.length ? [] : [emptyProject()]
  f.projectExtra = pro.extra.join('\n')
  const sk = skillsFrom(by('skill'))
  f.skill = sk.groups.length || sk.extra.length ? sk.groups : f.skill
  f.skillExtra = sk.extra.join('\n')
  eduFrom(by('edu'), f)
  if (!f.schools.length && !f.certs.length && !f.langs.length && !f.eduExtra) f.schools = emptyForm().schools
  contactFrom(by('contact'), f)
  return f
}
