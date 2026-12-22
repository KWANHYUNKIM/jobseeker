import { useState, type ReactNode } from 'react'
import {
  careerHeader,
  emptyCareer,
  emptyCert,
  emptyLang,
  emptyProject,
  emptySchool,
  emptySkill,
  EDU_STATUS,
  formatPeriod,
  lineCount,
  PROJECT_NOW_WORD,
  NOW_WORD,
  serializeContact,
  SKILL_GROUPS,
  type Career,
  type ContactForm,
  type Project,
  type ResumeFormState,
} from '../utils/resumeBlocks'
import { charCount, CONTACT_MAX } from '../utils/sections'
import { AddressSearch } from './AddressSearch'
import { BlockShell, BulletList, ChipInput, PeriodField, TextField, type Errs } from './FormParts'
import { field, hintText, labelText, miniBtn } from './styles'
import { FORM_SECTION_LABEL, sectionId, type FormSection } from '../utils/formSections'

export type Up = (fn: (f: ResumeFormState) => ResumeFormState) => void
export type SectionProps = {
  f: ResumeFormState
  up: Up
  errs: Errs
  /** 이 폼의 id 머리(useId). 칸 id = `${uid}-…`. */
  uid: string
  focus: (id: string, caret?: 'end') => void
  /** 저장하려다 오류가 난 블록 — 접혀 있어도 편다. */
  forceOpen: Set<string>
}

/** 정적 안내 두 줄(시안 B 에서 가져온 것) — AI 말투 표시는 실시간이 아니다(D-4). */
function LineHint() {
  return (
  <>
    <p>좋은 줄: 무엇을 → 어떻게 → 얼마나. 예) 정산 배치를 병렬로 바꿔 40분 → 12분</p>
    <p>‘열정적으로’, ‘다양한 경험’ 같은 말은 AI 점검에서 ‘AI 말투’로 표시될 수 있어요. 한 일과 결과로 적어 주세요.</p>
  </>
  )
}

function SectionHead({ uid, s, note, right }: { uid: string; s: FormSection; note?: string; right?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
      <h3 id={`${sectionId(uid, s)}-h`} tabIndex={-1} className="text-lg font-bold text-(--color-text) outline-none">
        {FORM_SECTION_LABEL[s]}
        {note && <span className="ml-2 text-[13px] font-normal text-(--color-muted)">{note}</span>}
      </h3>
      {right && <span className="text-[13px] text-(--color-muted)">{right}</span>}
    </div>
  )
}

/** '그 밖의 내용' — 칸에 맞지 않은 글(되읽기·붙여넣기에서 남은 줄)이 원문 그대로 들어가는 상자. 비어 있으면 단추만. */
function ExtraBox({ id, label, value, onChange, focus }: { id: string; label: string; value: string; onChange: (v: string) => void; focus: SectionProps['focus'] }) {
  const [shown, setShown] = useState(false)
  if (!value && !shown)
    return (
      <button
        type="button"
        className={`${miniBtn} px-0 text-(--color-muted)`}
        onClick={() => {
          setShown(true)
          focus(id)
        }}
      >
        + {label}
      </button>
    )
  return (
    <div>
      <label htmlFor={id} className={labelText}>
        {label} <span className="font-normal text-(--color-muted)">· 칸에 나누지 못한 글은 여기 그대로 둬요</span>
      </label>
      <textarea id={id} className={`${field} py-2 leading-6`} rows={Math.min(10, Math.max(3, value.split('\n').length + 1))} value={value} onChange={(e) => onChange(e.target.value)} />
    </div>
  )
}

// ── 블록 목록(경력·프로젝트) ────────────────────────────────────────────────

function BlockList<T extends { key: string }>({
  items,
  set,
  legend,
  summary,
  render,
  make,
  addLabel,
  uid,
  focus,
  forceOpen,
  firstField,
  name,
}: {
  items: T[]
  set: (items: T[]) => void
  legend: string
  summary: (b: T) => { head: string; sub: string }
  render: (b: T, i: number) => ReactNode
  make: () => T
  addLabel: string
  uid: string
  focus: SectionProps['focus']
  forceOpen: Set<string>
  firstField: (b: T) => string
  name: (b: T) => string
}) {
  const [open, setOpen] = useState<Set<string>>(() => new Set(items.slice(0, 1).map((b) => b.key)))
  const [removed, setRemoved] = useState<{ item: T; index: number } | null>(null)
  const blockId = (b: T) => `${uid}-${b.key}`
  const addId = `${uid}-${legend}-add`
  const toggle = (b: T) => {
    const next = new Set(open)
    if (next.has(b.key)) {
      next.delete(b.key)
      focus(`${blockId(b)}-toggle`)
    } else {
      next.add(b.key)
      focus(firstField(b))
    }
    setOpen(next)
  }
  const move = (i: number, dir: -1 | 1) => {
    const j = i + dir
    if (j < 0 || j >= items.length) return
    const next = [...items]
    ;[next[i], next[j]] = [next[j], next[i]]
    set(next)
    // 옮긴 블록의 같은 단추에 초점을 둔다. 끝에 닿아 단추가 꺼졌으면 반대쪽 단추로.
    const edge = j === 0 || j === items.length - 1
    focus(`${blockId(items[i])}-${edge ? (dir < 0 ? 'down' : 'up') : dir < 0 ? 'up' : 'down'}`)
  }
  const remove = (i: number) => {
    setRemoved({ item: items[i], index: i })
    const next = items.filter((_, j) => j !== i)
    set(next)
    focus(`${addId}-undo`)
  }
  const add = () => {
    const b = make()
    set([...items, b])
    setOpen(new Set([...open, b.key]))
    setRemoved(null)
    focus(firstField(b))
  }
  return (
    <div className="space-y-3">
      {items.map((b, i) => (
        <BlockShell
          key={b.key}
          id={blockId(b)}
          legend={`${legend} ${i + 1}`}
          index={i}
          count={items.length}
          open={open.has(b.key) || forceOpen.has(b.key) || items.length === 1}
          summary={summary(b)}
          onToggle={() => toggle(b)}
          onMove={(d) => move(i, d)}
          onRemove={() => remove(i)}
        >
          {render(b, i)}
        </BlockShell>
      ))}
      {removed && (
        <p className="flex flex-wrap items-center gap-x-2 text-sm text-(--color-muted)" role="status">
          {name(removed.item) ? `‘${name(removed.item)}’ ` : `${legend} 하나를 `}뺐어요.
          <button
            type="button"
            id={`${addId}-undo`}
            className={`${miniBtn} px-1 text-(--color-navy) underline`}
            onClick={() => {
              const next = [...items]
              next.splice(Math.min(removed.index, next.length), 0, removed.item)
              set(next)
              setOpen(new Set([...open, removed.item.key]))
              setRemoved(null)
              focus(firstField(removed.item))
            }}
          >
            되돌리기
          </button>
        </p>
      )}
      <button type="button" id={addId} className="inline-flex h-11 items-center rounded-[22px] border border-[#8f8f8f] bg-white px-4 text-sm text-(--color-text) hover:border-hover-line sm:h-9" onClick={add}>
        + {addLabel}
      </button>
    </div>
  )
}

const months = (from: string, to: string, current: boolean): string => {
  const a = /^(\d{4})\.(\d{2})$/.exec(from)
  const now = new Date()
  const b = current ? [0, String(now.getFullYear()), String(now.getMonth() + 1)] : /^(\d{4})\.(\d{2})$/.exec(to)
  if (!a || !b) return ''
  const n = (Number(b[1]) - Number(a[1])) * 12 + (Number(b[2]) - Number(a[2])) + 1
  if (n <= 0) return ''
  const y = Math.floor(n / 12)
  const m = n % 12
  return [y ? `${y}년` : '', m ? `${m}개월` : ''].filter(Boolean).join(' ')
}

// ── 연락처 ───────────────────────────────────────────────────────────────────

export function ContactSection({ f, up, errs, uid, focus }: SectionProps) {
  const c = f.contact
  const set = (patch: Partial<ContactForm>) => up((x) => ({ ...x, contact: { ...x.contact, ...patch } }))
  const id = (k: string) => `${uid}-contact-${k}`
  const n = charCount(serializeContact(c))
  return (
    <section id={sectionId(uid, 'contact')} aria-labelledby={`${sectionId(uid, 'contact')}-h`} className="rounded-lg bg-(--color-band) px-4 py-4 sm:px-5">
      <div className="flex flex-wrap items-baseline justify-between gap-x-3">
        <h3 id={`${sectionId(uid, 'contact')}-h`} tabIndex={-1} className="text-lg font-bold text-(--color-text) outline-none">
          연락처 <span className="ml-1 text-[13px] font-medium text-(--color-navy)">AI에 보내지 않아요</span>
        </h3>
        <span className={`text-[13px] tabular-nums ${n > CONTACT_MAX ? 'text-[#c0392b]' : 'text-(--color-muted)'}`}>
          {n.toLocaleString()} / {CONTACT_MAX.toLocaleString()}자
        </span>
      </div>
      <p className={`mt-1 ${hintText}`}>지원서에 붙일 때만 써요. AI 점검에는 아래 다섯 칸만 가요.</p>
      <div className="mt-3 grid gap-3 sm:grid-cols-2">
        <TextField id={id('name')} label="이름" value={c.name} onChange={(v) => set({ name: v })} errs={errs} autoComplete="name" maxLength={40} />
        <TextField id={id('phone')} label="휴대폰" type="tel" inputMode="tel" value={c.phone} onChange={(v) => set({ phone: v })} errs={errs} autoComplete="tel" placeholder="010-0000-0000" maxLength={20} />
        <TextField id={id('email')} label="이메일" type="email" inputMode="email" value={c.email} onChange={(v) => set({ email: v })} errs={errs} autoComplete="email" maxLength={120} />
        <TextField id={id('link')} label="링크 (GitHub·블로그)" optional type="url" inputMode="url" value={c.link} onChange={(v) => set({ link: v })} errs={errs} autoComplete="url" maxLength={200} />
        <div className="sm:col-span-2">
          <TextField id={id('address')} label="사는 곳" optional value={c.address} onChange={(v) => set({ address: v })} errs={errs} autoComplete="address-level2" placeholder="서울 마포구" maxLength={200} />
          <p className={`mt-1 ${hintText}`}>시·구까지만 적어도 돼요. 자세한 주소를 적어도 괜찮아요.</p>
          <div className="mt-1">
            <AddressSearch onPick={(address, detail) => set({ address: [address, detail].map((x) => x.trim()).filter(Boolean).join(' ') })} />
          </div>
        </div>
      </div>
      <div className="mt-3">
        <ExtraBox id={id('extra')} label="그 밖의 연락처" value={c.extra} onChange={(v) => set({ extra: v })} focus={focus} />
      </div>
    </section>
  )
}

// ── 소개 ─────────────────────────────────────────────────────────────────────

export function IntroSection({ f, up, uid }: SectionProps) {
  const id = `${uid}-intro`
  return (
    <section id={sectionId(uid, 'intro')} aria-labelledby={`${sectionId(uid, 'intro')}-h`} className="space-y-2">
      <SectionHead uid={uid} s="intro" note="2~3문장" right={`${charCount(f.intro).toLocaleString()}자`} />
      <label htmlFor={id} className="sr-only">
        소개
      </label>
      <textarea id={id} className={`${field} py-2 leading-6`} rows={3} value={f.intro} placeholder="어떤 개발자인지 두세 문장으로" onChange={(e) => up((x) => ({ ...x, intro: e.target.value }))} />
    </section>
  )
}

// ── 경력 ─────────────────────────────────────────────────────────────────────

export function CareerSection({ f, up, errs, uid, focus, forceOpen, needOne }: SectionProps & { needOne?: string }) {
  const setBlock = (key: string, patch: Partial<Career>) => up((x) => ({ ...x, career: x.career.map((c) => (c.key === key ? { ...c, ...patch } : c)) }))
  const id = (c: Career, k: string) => `${uid}-${c.key}-${k}`
  const needId = `${uid}-need-one`
  return (
    <section id={sectionId(uid, 'career')} aria-labelledby={`${sectionId(uid, 'career')}-h`} className="space-y-3">
      <SectionHead uid={uid} s="career" note="최근 회사부터" right="경력·프로젝트 중 하나는 필수" />
      {needOne && (
        <p id={needId} className="break-keep text-sm text-[#c0392b]">
          {needOne}
        </p>
      )}
      <BlockList
        items={f.career}
        set={(career) => up((x) => ({ ...x, career }))}
        legend="회사"
        addLabel="회사 추가"
        uid={uid}
        focus={focus}
        forceOpen={forceOpen}
        make={emptyCareer}
        firstField={(c) => id(c, 'company')}
        name={(c) => c.company}
        summary={(c) => ({
          head: careerHeader({ ...c, from: '', to: '', current: false }),
          sub: [formatPeriod(c.from, c.to, c.current), months(c.from, c.to, c.current), lineCount(c.lines) ? `${lineCount(c.lines)}줄` : ''].filter(Boolean).join(' · '),
        })}
        render={(c, i) => (
          <>
            <div className="grid gap-3 sm:grid-cols-2">
              <TextField id={id(c, 'company')} label="회사" required value={c.company} onChange={(v) => setBlock(c.key, { company: v })} errs={errs} autoComplete="organization" maxLength={80} />
              <TextField id={id(c, 'team')} label="부서·팀" optional value={c.team} onChange={(v) => setBlock(c.key, { team: v })} errs={errs} maxLength={80} />
              <TextField id={id(c, 'title')} label="직함·직무" value={c.title} onChange={(v) => setBlock(c.key, { title: v })} errs={errs} autoComplete="organization-title" maxLength={80} />
              <PeriodField idBase={`${uid}-${c.key}`} from={c.from} to={c.to} current={c.current} nowLabel={NOW_WORD} required errs={errs} onChange={(p) => setBlock(c.key, p)} />
            </div>
            <BulletList idBase={`${uid}-${c.key}`} label="한 일과 결과" lines={c.lines} onChange={(lines) => setBlock(c.key, { lines })} focus={focus} hint={i === 0 ? <LineHint /> : undefined} />
          </>
        )}
      />
      <ExtraBox id={`${uid}-career-extra`} label="그 밖의 경력 내용" value={f.careerExtra} onChange={(v) => up((x) => ({ ...x, careerExtra: v }))} focus={focus} />
    </section>
  )
}

// ── 프로젝트 ─────────────────────────────────────────────────────────────────

export function ProjectSection({ f, up, errs, uid, focus, forceOpen }: SectionProps) {
  const setBlock = (key: string, patch: Partial<Project>) => up((x) => ({ ...x, project: x.project.map((p) => (p.key === key ? { ...p, ...patch } : p)) }))
  const id = (p: Project, k: string) => `${uid}-${p.key}-${k}`
  return (
    <section id={sectionId(uid, 'project')} aria-labelledby={`${sectionId(uid, 'project')}-h`} className="space-y-3">
      <SectionHead uid={uid} s="project" note="회사 안팎 모두" />
      <BlockList
        items={f.project}
        set={(project) => up((x) => ({ ...x, project }))}
        legend="프로젝트"
        addLabel="프로젝트 추가"
        uid={uid}
        focus={focus}
        forceOpen={forceOpen}
        make={emptyProject}
        firstField={(p) => id(p, 'name')}
        name={(p) => p.name}
        summary={(p) => ({
          head: p.name,
          sub: [formatPeriod(p.from, p.to, p.current, PROJECT_NOW_WORD), p.size ? `${p.size}명` : '', lineCount(p.lines) ? `${lineCount(p.lines)}줄` : ''].filter(Boolean).join(' · '),
        })}
        render={(p, i) => (
          <>
            <TextField id={id(p, 'name')} label="프로젝트 이름" required value={p.name} onChange={(v) => setBlock(p.key, { name: v })} errs={errs} maxLength={100} />
            <div className="grid gap-3 sm:grid-cols-[auto_6rem_minmax(0,1fr)]">
              <PeriodField idBase={`${uid}-${p.key}`} from={p.from} to={p.to} current={p.current} nowLabel={PROJECT_NOW_WORD} errs={errs} onChange={(v) => setBlock(p.key, v)} />
              <div>
                <label htmlFor={id(p, 'size')} className={labelText}>
                  인원 <span className="font-normal text-(--color-muted)">선택</span>
                </label>
                <div className="relative">
                  <input id={id(p, 'size')} className={`${field} h-11 pr-8 tabular-nums sm:h-9`} inputMode="numeric" maxLength={4} value={p.size} onChange={(e) => setBlock(p.key, { size: e.target.value.replace(/\D/g, '') })} />
                  <span aria-hidden className="pointer-events-none absolute top-1/2 right-3 mt-0.5 -translate-y-1/2 text-sm text-(--color-muted)">
                    명
                  </span>
                </div>
              </div>
              <TextField id={id(p, 'role')} label="내 역할" value={p.role} onChange={(v) => setBlock(p.key, { role: v })} errs={errs} placeholder="백엔드 · API 설계" maxLength={80} />
            </div>
            <ChipInput id={id(p, 'tech')} label="쓴 기술" items={p.tech} onChange={(tech) => setBlock(p.key, { tech })} />
            <BulletList idBase={`${uid}-${p.key}`} label="한 일과 결과" lines={p.lines} onChange={(lines) => setBlock(p.key, { lines })} focus={focus} hint={i === 0 ? <LineHint /> : undefined} />
          </>
        )}
      />
      <ExtraBox id={`${uid}-project-extra`} label="그 밖의 프로젝트 내용" value={f.projectExtra} onChange={(v) => up((x) => ({ ...x, projectExtra: v }))} focus={focus} />
    </section>
  )
}

// ── 기술 ─────────────────────────────────────────────────────────────────────

export function SkillSection({ f, up, uid, focus }: SectionProps) {
  const set = (key: string, patch: { group?: string; items?: string[] }) => up((x) => ({ ...x, skill: x.skill.map((g) => (g.key === key ? { ...g, ...patch } : g)) }))
  return (
    <section id={sectionId(uid, 'skill')} aria-labelledby={`${sectionId(uid, 'skill')}-h`} className="space-y-3">
      <SectionHead uid={uid} s="skill" note="묶음별로" />
      <ul className="space-y-3">
        {f.skill.map((g, i) => {
          const options = [...SKILL_GROUPS, ...(g.group && !(SKILL_GROUPS as readonly string[]).includes(g.group) ? [g.group] : [])]
          return (
            <li key={g.key} className="grid items-start gap-2 sm:grid-cols-[10rem_minmax(0,1fr)_auto]">
              <div>
                <label htmlFor={`${uid}-${g.key}-group`} className="sr-only">
                  {i + 1}번째 묶음 이름
                </label>
                <select id={`${uid}-${g.key}-group`} className={`${field} mt-0 h-11 sm:h-9`} value={g.group} onChange={(e) => set(g.key, { group: e.target.value })}>
                  <option value="">묶음 없음</option>
                  {options.map((o) => (
                    <option key={o} value={o}>
                      {o}
                    </option>
                  ))}
                </select>
              </div>
              <ChipInput id={`${uid}-${g.key}-items`} label={`${g.group || '묶음 없음'} 기술`} hideLabel items={g.items} onChange={(items) => set(g.key, { items })} />
              <button
                type="button"
                className={miniBtn}
                aria-label={`${g.group || `${i + 1}번째`} 묶음 삭제`}
                onClick={() => {
                  up((x) => ({ ...x, skill: x.skill.filter((y) => y.key !== g.key) }))
                  focus(`${uid}-skill-add`)
                }}
              >
                삭제
              </button>
            </li>
          )
        })}
      </ul>
      <button
        type="button"
        id={`${uid}-skill-add`}
        className={`${miniBtn} px-0 font-medium text-(--color-navy)`}
        onClick={() => {
          const used = new Set(f.skill.map((g) => g.group))
          const g = emptySkill(SKILL_GROUPS.find((x) => !used.has(x)) ?? '')
          up((x) => ({ ...x, skill: [...x.skill, g] }))
          focus(`${uid}-${g.key}-group`)
        }}
      >
        + 묶음 추가
      </button>
      <ExtraBox id={`${uid}-skill-extra`} label="그 밖의 기술 내용" value={f.skillExtra} onChange={(v) => up((x) => ({ ...x, skillExtra: v }))} focus={focus} />
    </section>
  )
}

// ── 학력·자격 ────────────────────────────────────────────────────────────────

function RowRemove({ label, onClick }: { label: string; onClick: () => void }) {
  return (
    <button type="button" className={`${miniBtn} self-end`} aria-label={label} onClick={onClick}>
      삭제
    </button>
  )
}

export function EduSection({ f, up, errs, uid, focus }: SectionProps) {
  type ListKey = 'schools' | 'certs' | 'langs'
  const patch = <K extends ListKey>(list: K, key: string, p: Partial<ResumeFormState[K][number]>) =>
    up((x) => ({ ...x, [list]: (x[list] as { key: string }[]).map((r) => (r.key === key ? { ...r, ...p } : r)) }))
  const drop = (list: ListKey, key: string, next: string) => {
    up((x) => ({ ...x, [list]: (x[list] as { key: string }[]).filter((r) => r.key !== key) }))
    focus(next)
  }
  const addBtn = (id: string, label: string, onClick: () => void) => (
    <button type="button" id={id} className={`${miniBtn} px-0 font-medium text-(--color-navy)`} onClick={onClick}>
      + {label}
    </button>
  )
  return (
    <section id={sectionId(uid, 'edu')} aria-labelledby={`${sectionId(uid, 'edu')}-h`} className="space-y-4">
      <SectionHead uid={uid} s="edu" />
      {f.schools.map((s, i) => (
        <fieldset key={s.key} className="grid gap-3 sm:grid-cols-2">
          <legend className="sr-only">학교 {i + 1}</legend>
          <TextField id={`${uid}-${s.key}-school`} label="학교" value={s.school} onChange={(v) => patch('schools', s.key, { school: v })} errs={errs} maxLength={80} />
          <TextField id={`${uid}-${s.key}-major`} label="전공" value={s.major} onChange={(v) => patch('schools', s.key, { major: v })} errs={errs} maxLength={80} />
          <PeriodField idBase={`${uid}-${s.key}`} from={s.from} to={s.to} errs={errs} onChange={(p) => patch('schools', s.key, { from: p.from ?? s.from, to: p.to ?? s.to })} />
          <div className="flex items-end gap-2">
            <div className="min-w-0 flex-1">
              <label htmlFor={`${uid}-${s.key}-status`} className={labelText}>
                상태
              </label>
              <select id={`${uid}-${s.key}-status`} className={`${field} h-11 sm:h-9`} value={s.status} onChange={(e) => patch('schools', s.key, { status: e.target.value })}>
                <option value="">고르기</option>
                {EDU_STATUS.map((o) => (
                  <option key={o}>{o}</option>
                ))}
              </select>
            </div>
            <RowRemove label={`학교 ${i + 1} 삭제`} onClick={() => drop('schools', s.key, `${uid}-school-add`)} />
          </div>
        </fieldset>
      ))}
      {addBtn(`${uid}-school-add`, '학교 추가', () => {
        const r = emptySchool()
        up((x) => ({ ...x, schools: [...x.schools, r] }))
        focus(`${uid}-${r.key}-school`)
      })}
      {f.certs.map((c, i) => (
        <fieldset key={c.key} className="grid items-start gap-3 sm:grid-cols-[minmax(0,1fr)_9rem_auto]">
          <legend className="sr-only">자격증 {i + 1}</legend>
          <TextField id={`${uid}-${c.key}-name`} label="자격증" value={c.name} onChange={(v) => patch('certs', c.key, { name: v })} errs={errs} maxLength={80} />
          <TextField id={`${uid}-${c.key}-date`} label="취득" inputMode="decimal" placeholder="YYYY.MM" value={c.date} onChange={(v) => patch('certs', c.key, { date: v })} errs={errs} maxLength={10} />
          <RowRemove label={`자격증 ${i + 1} 삭제`} onClick={() => drop('certs', c.key, `${uid}-cert-add`)} />
        </fieldset>
      ))}
      {addBtn(`${uid}-cert-add`, '자격증 추가', () => {
        const r = emptyCert()
        up((x) => ({ ...x, certs: [...x.certs, r] }))
        focus(`${uid}-${r.key}-name`)
      })}
      {f.langs.map((l, i) => (
        <fieldset key={l.key} className="grid items-start gap-3 sm:grid-cols-[minmax(0,1fr)_7rem_9rem_auto]">
          <legend className="sr-only">어학 {i + 1}</legend>
          <TextField id={`${uid}-${l.key}-test`} label="어학 시험" value={l.test} onChange={(v) => patch('langs', l.key, { test: v })} errs={errs} placeholder="TOEIC" maxLength={40} />
          <TextField id={`${uid}-${l.key}-score`} label="점수·등급" value={l.score} onChange={(v) => patch('langs', l.key, { score: v.replace(/\s/g, '') })} errs={errs} maxLength={10} />
          <TextField id={`${uid}-${l.key}-date`} label="응시" inputMode="decimal" placeholder="YYYY.MM" value={l.date} onChange={(v) => patch('langs', l.key, { date: v })} errs={errs} maxLength={10} />
          <RowRemove label={`어학 ${i + 1} 삭제`} onClick={() => drop('langs', l.key, `${uid}-lang-add`)} />
        </fieldset>
      ))}
      {addBtn(`${uid}-lang-add`, '어학 추가', () => {
        const r = emptyLang()
        up((x) => ({ ...x, langs: [...x.langs, r] }))
        focus(`${uid}-${r.key}-test`)
      })}
      <ExtraBox id={`${uid}-edu-extra`} label="그 밖의 학력·자격 내용" value={f.eduExtra} onChange={(v) => up((x) => ({ ...x, eduExtra: v }))} focus={focus} />
    </section>
  )
}

