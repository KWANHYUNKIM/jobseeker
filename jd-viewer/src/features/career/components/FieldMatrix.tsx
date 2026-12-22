import { useEffect, useState } from 'react'
import { docFetch } from '../../../api/client'
import { ErrorState, Loader } from '../../../components/ui'

// public/career_matrix.json — bin/build_mindmap.py 의 build_matrix 가 만든다.
// 공고 한 건 = 직군 하나 × 개발 분야 하나. 칸 키는 '직군|분야'.
interface Sample {
  title: string
  company: string
  url: string
  new: boolean
}
interface Cell {
  n: number
  new: number
  inferred: number
  company_count: number
  tech: [string, number][]
  companies: [string, number][]
  all_companies: string[]
  samples: Sample[]
}
interface Scope {
  jobs: number
  companies: number
  cells: Record<string, Cell>
}
type ScopeKey = 'kr' | 'all' | 'kr_new' | 'all_new'
interface MatrixFile {
  generated_at: string
  roles: string[]
  groups: string[]
  fields: { name: string; group: string }[]
  dropped: Record<string, number>
  scopes: Record<ScopeKey, Scope>
}

export interface MindmapSummary {
  companies: number
  jobs: number
}

const GENERAL = '일반 서비스 개발'
const SHORT: Record<string, string> = { 프론트엔드: '프론트', '펌웨어/임베디드': '임베디드', 'DevOps/인프라': 'DevOps' }
const keyOf = (role: string, field: string) => `${role}|${field}`
const fmt = (n: number) => n.toLocaleString('ko-KR')
const pct = (a: number, b: number) => (b ? Math.round((a / b) * 100) : 0)

/** 칸 색 — 공고 수의 제곱근 비율로 브랜드 코랄을 섞는다(큰 칸 몇 개가 나머지를 다 희게 만들지 않게). */
function heat(n: number, max: number) {
  if (!n) return { background: '#fafafa', color: '#c4c4c4' }
  const k = Math.sqrt(n / max)
  return {
    background: `color-mix(in srgb, var(--color-accent) ${Math.round(8 + k * 92)}%, white)`,
    color: k > 0.67 ? '#fff' : '#272727',
  }
}

/**
 * 커리어 마인드맵 — 개발 분야(행) × 직군(열) 표. 칸을 누르면 그 자리에서 요구하는 기술·뽑는 회사·공고 예시가 열린다.
 * 모바일은 표를 줄이지 않고 직군 하나를 고른 뒤 분야 목록(막대)을 펼쳐 보는 구성으로 바꾼다.
 */
export function FieldMatrix({ query, onSummary }: { query: string; onSummary?: (s: MindmapSummary) => void }) {
  const [data, setData] = useState<MatrixFile | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [overseas, setOverseas] = useState(false)
  const [newOnly, setNewOnly] = useState(false)
  const [group, setGroup] = useState<string | null>(null)
  const [picked, setPicked] = useState<string | null>(null)
  const [mobileRole, setMobileRole] = useState('백엔드')
  const [mobileOpen, setMobileOpen] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    docFetch('/career_matrix.json')
      .then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status} - career_matrix.json`)
        return r.json() as Promise<MatrixFile>
      })
      .then((d) => !cancelled && setData(d))
      .catch((e) => !cancelled && setError(String(e)))
    return () => {
      cancelled = true
    }
  }, [])

  useEffect(() => {
    if (data && onSummary) onSummary({ jobs: data.scopes.all.jobs, companies: data.scopes.all.companies })
  }, [data, onSummary])

  if (error) return <ErrorState title="커리어 마인드맵 데이터를 불러오지 못했습니다" detail={error} />
  if (!data) return <Loader label="커리어 마인드맵 불러오는 중…" />

  const scope = data.scopes[`${overseas ? 'all' : 'kr'}${newOnly ? '_new' : ''}` as ScopeKey]
  const fields = data.fields.filter((f) => !group || f.group === group)
  const q = query.trim().toLowerCase()
  const hit = (c: Cell | undefined) => !!c && c.all_companies.some((name) => name.toLowerCase().includes(q))

  let max = 1
  for (const f of fields) for (const r of data.roles) max = Math.max(max, scope.cells[keyOf(r, f.name)]?.n ?? 0)

  // 처음 여는 칸 — 검색어가 있으면 그 회사가 가장 많이 낸 칸, 없으면 '일반'을 뺀 가장 큰 칸.
  let fallback: string | null = null
  for (const f of fields) {
    if (!q && f.name === GENERAL) continue
    for (const r of data.roles) {
      const k = keyOf(r, f.name)
      const c = scope.cells[k]
      if (!c || (q && !hit(c))) continue
      if (!fallback || c.n > scope.cells[fallback].n) fallback = k
    }
  }

  const visible = (k: string | null) =>
    !!k && !!scope.cells[k] && fields.some((f) => k.endsWith(`|${f.name}`)) && (!q || hit(scope.cells[k]))
  const sel = visible(picked) ? picked : fallback
  const groupOf = (field: string) => data.fields.find((f) => f.name === field)?.group ?? ''
  const rowTotal = (field: string) => data.roles.reduce((s, r) => s + (scope.cells[keyOf(r, field)]?.n ?? 0), 0)

  const mobileRows = fields
    .map((f) => ({ ...f, cell: scope.cells[keyOf(mobileRole, f.name)] }))
    .filter((f) => f.cell && (!q || hit(f.cell)))
  const mobileMax = Math.max(1, ...mobileRows.map((f) => f.cell!.n))

  return (
    <div>
      <p className="text-sm leading-[21px] tracking-[-0.16px] text-[#666]">
        {overseas ? '국내·해외' : '국내 근무'} {newOnly && '신입 지원 가능 '}개발 공고{' '}
        <b className="font-bold text-(--color-accent)">{fmt(scope.jobs)}건</b> · 회사 {fmt(scope.companies)}곳을 직군 × 개발 분야로
        나눴어요. 칸을 누르면 그 자리에서 쓰는 기술과 뽑는 회사가 보여요.
      </p>

      <div className="mt-4 flex flex-wrap items-center gap-3">
        <div role="group" aria-label="근무 지역" className="inline-flex h-9 rounded-[18px] border border-[#d8d8d8] overflow-hidden">
          {[
            [false, '국내 근무'],
            [true, '해외 포함'],
          ].map(([v, label]) => (
            <button
              key={String(v)}
              type="button"
              aria-pressed={overseas === v}
              onClick={() => setOverseas(v as boolean)}
              className={'px-[15px] text-sm tracking-[-0.3px] ' + (overseas === v ? 'bg-[#272727] text-white' : 'bg-white text-[#272727]')}
            >
              {label}
            </button>
          ))}
        </div>
        <label className="inline-flex items-center gap-1.5 text-sm text-[#272727] cursor-pointer select-none">
          <input type="checkbox" checked={newOnly} onChange={(e) => setNewOnly(e.target.checked)} className="w-4 h-4 accent-(--color-accent)" />
          신입 지원 가능만
        </label>
      </div>

      <div className="mt-3 -mx-4 px-4 md:mx-0 md:px-0 flex gap-1.5 overflow-x-auto md:flex-wrap [scrollbar-width:none]">
        {[null, ...data.groups].map((g) => (
          <button
            key={g ?? '전체'}
            type="button"
            aria-pressed={group === g}
            onClick={() => {
              setGroup(g)
              setPicked(null)
              setMobileOpen(null)
            }}
            className={
              'ix-chip ix-chip-fill shrink-0 h-8 px-[13px] rounded-2xl border text-[13px] tracking-[-0.3px] whitespace-nowrap ' +
              (group === g ? 'bg-(--color-accent) border-(--color-accent) text-white' : 'bg-white border-[#d8d8d8] text-[#272727] hover:border-hover-line')
            }
          >
            {g ?? '전체'}
          </button>
        ))}
      </div>

      <div className="hidden md:grid mt-5 gap-7 xl:grid-cols-[minmax(0,1fr)_340px] items-start">
        <div className="min-w-0">
          <table className="w-full table-fixed border-separate border-spacing-[3px]">
            <thead>
              <tr>
                <th className="w-[170px]" />
                {data.roles.map((r) => (
                  <th key={r} title={r} className="px-0.5 pb-1 text-xs font-medium leading-[15px] text-[#666] align-bottom">
                    {SHORT[r] ?? r}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {fields.map((f, i) => (
                <FieldRow
                  key={f.name}
                  field={f.name}
                  groupLabel={!group && f.group !== fields[i - 1]?.group ? f.group : null}
                  roles={data.roles}
                  total={rowTotal(f.name)}
                  cells={scope.cells}
                  max={max}
                  sel={sel}
                  q={q}
                  onPick={setPicked}
                />
              ))}
            </tbody>
          </table>
          <div className="mt-2.5 ml-[173px] flex items-center gap-2 text-xs text-[#999]">
            공고 적음
            <i className="inline-block w-[120px] h-2 rounded bg-linear-to-r from-[color-mix(in_srgb,var(--color-accent)_8%,white)] to-(--color-accent)" />
            많음
          </div>
        </div>
        <aside className="xl:sticky xl:top-4 rounded-[14px] border border-[#e6e6e6] p-5">
          {sel ? (
            <CellDetail cellKey={sel} group={groupOf(sel.split('|')[1])} cell={scope.cells[sel]} newOnly={newOnly} />
          ) : (
            <Empty>이 조건에 맞는 공고가 없어요.</Empty>
          )}
        </aside>
      </div>

      <div className="md:hidden mt-3">
        <div className="-mx-4 px-4 pb-2.5 flex gap-1.5 overflow-x-auto border-b border-[#e6e6e6] [scrollbar-width:none]">
          {data.roles.map((r) => (
            <button
              key={r}
              type="button"
              aria-pressed={mobileRole === r}
              onClick={() => {
                setMobileRole(r)
                setMobileOpen(null)
              }}
              className={
                'shrink-0 h-9 px-3.5 rounded-[18px] border text-sm whitespace-nowrap ' +
                (mobileRole === r ? 'bg-[#272727] border-[#272727] text-white' : 'bg-white border-[#d8d8d8] text-[#272727]')
              }
            >
              {r}
            </button>
          ))}
        </div>
        {mobileRows.length === 0 ? (
          <Empty>이 조건에 맞는 공고가 없어요.</Empty>
        ) : (
          mobileRows.map((f, i) => {
            const k = keyOf(mobileRole, f.name)
            const open = mobileOpen === k
            return (
              <div key={f.name}>
                {!group && f.group !== mobileRows[i - 1]?.group && <div className="mt-[18px] mb-1 text-xs font-bold text-[#999]">{f.group}</div>}
                <button
                  type="button"
                  aria-expanded={open}
                  onClick={() => setMobileOpen(open ? null : k)}
                  className="block w-full text-left py-2.5 border-b border-[#f3f3f3]"
                >
                  <span className="flex justify-between gap-3 text-[15px]">
                    <span className="font-medium text-[#272727]">{f.name}</span>
                    <span className="shrink-0 text-[13px] text-[#666] tabular-nums">{fmt(f.cell!.n)}건</span>
                  </span>
                  <span className="mt-[7px] block h-1.5 rounded-[3px] bg-[#f3f3f3] overflow-hidden">
                    <span className="block h-full bg-(--color-accent)" style={{ width: `${(f.cell!.n / mobileMax) * 100}%` }} />
                  </span>
                </button>
                {open && (
                  <div className="pt-3 pb-4 border-b border-[#e6e6e6]">
                    <CellDetail cellKey={k} group={f.group} cell={f.cell!} newOnly={newOnly} />
                  </div>
                )}
              </div>
            )
          })
        )}
      </div>

      <p className="mt-12 pt-4 border-t border-[#e6e6e6] text-xs leading-[19px] text-[#999]">
        <b className="text-[#666]">어떻게 셌나요</b> · 모집중 공고에서 회사·제목이 같은 중복 {fmt(data.dropped.duplicate ?? 0)}건, 기획·디자인·영업
        같은 비개발 직무 {fmt(data.dropped.non_dev ?? 0)}건, 직군을 판정하지 못한 {fmt(data.dropped.no_role ?? 0)}건을 뺐어요. 직군은
        공고마다 하나만 고르고(풀스택 공고를 백엔드·프론트엔드에 함께 세지 않아요), 분야는 제목·주요 업무·자격요건·기술 키워드로 골라요.
        분야 단서가 없는 공고는 같은 회사의 다른 공고가 주로 속한 분야로 채우고, 그래도 없으면 '{GENERAL}'로 둬요. 기준 {data.generated_at}
      </p>
    </div>
  )
}

function FieldRow({
  field,
  groupLabel,
  roles,
  total,
  cells,
  max,
  sel,
  q,
  onPick,
}: {
  field: string
  groupLabel: string | null
  roles: string[]
  total: number
  cells: Record<string, Cell>
  max: number
  sel: string | null
  q: string
  onPick: (k: string) => void
}) {
  return (
    <>
      {groupLabel && (
        <tr>
          <td colSpan={roles.length + 1} className="pt-3 pb-0.5 text-[11px] font-bold text-[#999]">
            {groupLabel}
          </td>
        </tr>
      )}
      <tr>
        <td title={field} className="pr-2 text-[13px] text-[#272727] whitespace-nowrap overflow-hidden text-ellipsis">
          {field}
          <small className="ml-1 text-[11px] text-[#999] tabular-nums">{fmt(total)}</small>
        </td>
        {roles.map((r) => {
          const k = keyOf(r, field)
          const c = cells[k]
          const n = c?.n ?? 0
          const dim = !!q && !c?.all_companies.some((name) => name.toLowerCase().includes(q))
          return (
            <td key={r} className="p-0">
              <button
                type="button"
                disabled={!n}
                onClick={() => onPick(k)}
                aria-pressed={sel === k}
                aria-label={`${field} ${r} ${n}건`}
                className={
                  'block w-full h-[34px] rounded-md text-xs tabular-nums transition-[transform,opacity] enabled:hover:scale-[1.06] disabled:cursor-default ' +
                  (sel === k ? 'shadow-[inset_0_0_0_2px_#272727] ' : '') +
                  (dim ? 'opacity-20' : '')
                }
                style={heat(n, max)}
              >
                {n || '·'}
              </button>
            </td>
          )
        })}
      </tr>
    </>
  )
}

function CellDetail({ cellKey, group, cell, newOnly }: { cellKey: string; group: string; cell: Cell; newOnly: boolean }) {
  const [role, field] = cellKey.split('|')
  return (
    <div>
      <div className="text-xs text-[#999]">
        {group} › {field}
      </div>
      <div className="mt-1 text-xl font-bold leading-7 text-[#272727]">{role}</div>
      <div className="mt-3 flex gap-4 text-[13px] text-[#666]">
        {[
          [fmt(cell.n), '공고'],
          [fmt(cell.company_count), '회사'],
          [`${newOnly ? 100 : pct(cell.new, cell.n)}%`, '신입 가능'],
        ].map(([v, label]) => (
          <div key={label}>
            <b className="block text-xl text-[#272727] tabular-nums">{v}</b>
            {label}
          </div>
        ))}
      </div>

      <h3 className="mt-5 mb-2 text-xs font-bold text-[#999]">많이 요구하는 기술 (공고 대비)</h3>
      {cell.tech.length ? (
        cell.tech.map(([t, n]) => (
          <div key={t} className="my-[5px] grid grid-cols-[92px_1fr_40px] items-center gap-2 text-[13px]">
            <span className="truncate text-[#272727]">{t}</span>
            <span className="h-2 rounded bg-[#f3f3f3] overflow-hidden">
              <span className="block h-full rounded bg-(--color-accent)" style={{ width: `${pct(n, cell.n)}%` }} />
            </span>
            <span className="text-right text-xs text-[#666] tabular-nums">{pct(n, cell.n)}%</span>
          </div>
        ))
      ) : (
        <p className="text-xs text-[#999]">기술 키워드를 적은 공고가 없어요.</p>
      )}

      <h3 className="mt-5 mb-2 text-xs font-bold text-[#999]">많이 뽑는 회사</h3>
      <ul className="flex flex-wrap gap-1.5">
        {cell.companies.map(([c, n]) => (
          <li key={c} className="rounded-xl bg-[#f5f5f5] px-[9px] py-1 text-xs text-[#272727]">
            {c}
            <span className="ml-1 text-[#999] tabular-nums">{n}</span>
          </li>
        ))}
      </ul>

      <h3 className="mt-5 mb-1 text-xs font-bold text-[#999]">공고 예시</h3>
      <ul>
        {cell.samples.map((s) => (
          <li key={s.url} className="border-t border-[#eee]">
            <a href={s.url} target="_blank" rel="noopener noreferrer" className="block py-2 text-[13px] leading-[19px] text-[#272727] hover:text-(--color-accent)">
              {s.title}
              {s.new && <span className="ml-1 rounded-lg border border-[#fbc9c9] px-1.5 text-[10px] text-(--color-accent)">신입 가능</span>}
              <span className="block text-[11px] text-[#999]">{s.company}</span>
            </a>
          </li>
        ))}
      </ul>
      {cell.inferred > 0 && (
        <p className="mt-3 text-[11px] leading-4 text-[#999]">
          이 중 {fmt(cell.inferred)}건은 공고에 분야 단서가 없어 같은 회사의 다른 공고로 분야를 추정했어요.
        </p>
      )}
    </div>
  )
}

function Empty({ children }: { children: string }) {
  return <p className="py-10 text-center text-sm text-[#999]">{children}</p>
}
