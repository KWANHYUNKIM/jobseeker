import type { Struct } from '../utils/algo'
import { STRUCT_INFO, STRUCTS } from '../utils/structs'

// 자료구조 레일(작업 공간 ①열) — 저장 방식과 이웃 정렬을 고르면 오른쪽의 그림·코드·출력이 그 방식으로 다시 만들어진다.
// 그림은 지금 고른 방식으로 담긴 실제 값이고, 지금 차례 노드의 줄과 살펴보는 칸이 같이 칠해진다(코랄 = 지금).
// 디자인: IT_Company R4_uiux_jobseeker_design.md — 글자 22/17/15/13, 코랄은 '지금' 만, 조작은 남색.


const seg = (on: boolean) => 'h-9 rounded-md px-3 text-left text-[15px] ' + (on ? 'bg-[#3c377a] text-white' : 'text-[#272727] hover:bg-[#f5f5f5]')
const cell = (row: boolean, now: boolean) =>
  'grid h-6 min-w-6 place-items-center rounded-md border px-0.5 ' + (now ? 'border-(--color-accent) bg-(--color-accent) text-white' : row ? 'border-[#0a58a8] text-[#272727]' : 'border-[#d4d4d4] text-[#272727]')

export function StorageRail({
  struct,
  sorted,
  onStruct,
  onSorted,
  adj,
  cur,
  next,
}: {
  struct: Struct
  sorted: boolean
  onStruct: (s: Struct) => void
  onSorted: (b: boolean) => void
  adj: number[][]
  cur: number | null
  next: number | null
}) {
  const m = STRUCT_INFO[struct]
  const n = adj.length - 1
  const ids = Array.from({ length: n }, (_, i) => i + 1)
  const isList = struct === 'arraylist' || struct === 'linkedlist'
  const label = (i: number) => (struct === 'arraylist' ? `get(${i})` : `[${i}]`)

  return (
    <div className="flex min-h-0 flex-col gap-4">
      <div>
        <p className="text-[15px] font-semibold text-[#272727]">자료구조</p>
        <p className="text-[13px] text-[#666] [word-break:keep-all]">고르면 코드·그림·출력이 바뀌어요</p>
        <div role="tablist" aria-label="저장 방식" className="mt-2 grid gap-1">
          {STRUCTS.map((k) => (
            <button key={k} type="button" role="tab" aria-selected={struct === k} onClick={() => onStruct(k)} className={seg(struct === k) + ' flex items-center justify-between font-mono'}>
              {STRUCT_INFO[k].tab}
              <span className={'font-sans text-[13px] ' + (struct === k ? 'text-white/80' : 'text-[#767676]')}>{STRUCT_INFO[k].total}</span>
            </button>
          ))}
        </div>
      </div>

      {isList && (
        <div>
          <p className="text-[13px] text-[#666]">이웃 순서</p>
          <div role="group" aria-label="이웃 순서" className="mt-2 grid grid-cols-2 gap-1">
            {[false, true].map((b) => (
              <button key={String(b)} type="button" aria-pressed={sorted === b} onClick={() => onSorted(b)} className={seg(sorted === b) + ' text-center'}>
                {b ? '작은 번호부터' : '입력 순서'}
              </button>
            ))}
          </div>
        </div>
      )}

      <div className="min-h-0">
        <p className="font-mono text-[13px] whitespace-pre-wrap break-words text-[#666]">{m.decl}</p>
        <div className="mt-2 overflow-x-auto font-mono text-[15px]">
          {struct === 'matrix' ? (
            <table className="border-collapse text-[13px]">
              <tbody>
                <tr>
                  <td />
                  {ids.map((j) => <td key={j} className="h-[22px] w-[22px] text-center text-[#767676]">{j}</td>)}
                </tr>
                {ids.map((i) => (
                  <tr key={i}>
                    <td className={'pr-1 text-right ' + (cur === i ? 'font-semibold text-(--color-accent)' : 'text-[#767676]')}>{i}</td>
                    {ids.map((j) => {
                      const on = adj[i].includes(j)
                      const row = cur === i
                      return (
                        <td key={j} className={'h-[22px] w-[22px] border text-center ' + (row && next === j ? 'border-(--color-accent) bg-(--color-accent) text-white' : row ? 'border-[#eeeeee] bg-(--color-accent-weak) ' + (on ? 'text-[#272727]' : 'text-[#b5b5b5]') : on ? 'border-[#eeeeee] text-[#0a58a8]' : 'border-[#eeeeee] text-[#c8c8c8]')}>
                          {on ? 1 : 0}
                        </td>
                      )
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <div className="grid gap-1">
              {ids.map((i) => (
                <div key={i} className={'flex items-center gap-1 rounded-md px-1 ' + (cur === i ? 'bg-(--color-accent-weak)' : '')}>
                  <span className={'w-[62px] shrink-0 text-[13px] ' + (cur === i ? 'font-semibold text-(--color-accent)' : 'text-[#767676]')}>{label(i)}</span>
                  {adj[i].map((x, k) => (
                    <span key={k} className="inline-flex items-center gap-1">
                      <span className={cell(cur === i, cur === i && next === x)}>{x}</span>
                      {struct === 'linkedlist' && <span className="text-[13px] text-[#767676]">{k === adj[i].length - 1 ? '→null' : '→'}</span>}
                    </span>
                  ))}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      <dl className="grid grid-cols-[64px_minmax(0,1fr)] gap-x-2 gap-y-1 text-[13px] leading-5">
        <dt className="text-[#666]">이웃 찾기</dt><dd className="text-[#272727]">{m.find}</dd>
        <dt className="text-[#666]">BFS 전체</dt><dd className="font-mono text-[#272727]">{m.total}{isList && sorted ? ' + 정렬 O(E log E)' : ''}</dd>
        <dt className="text-[#666]">메모리</dt><dd className="text-[#272727]">{m.mem}</dd>
      </dl>
    </div>
  )
}

// ── 다익스트라 레일: 우선순위 큐 + 리스트 / 배열 + 행렬 ─────────────────────────
export interface RailOption { key: string; tab: string; decl?: string; find?: string; total?: string; mem?: string; trait?: string }
const DIJ_DEFAULT: RailOption[] = [
  { key: 'pq', tab: '우선순위 큐 + 리스트', decl: 'List<List<int[]>> g; PriorityQueue<int[]> pq;', find: '가장 가까운 노드를 큐가 꺼내 줘요(log V)', total: 'O(E log V)', mem: 'O(V + E)' },
  { key: 'array', tab: '배열 + 행렬', decl: 'int[][] g = new int[n+1][n+1]; boolean[] done;', find: '매번 거리 표를 V칸 다 훑어 가장 가까운 걸 찾아요', total: 'O(V²)', mem: 'O(V²)' },
]
export function DijkstraRail({ opt, onOpt, options, edges, n, cur, edge }: { opt: string; onOpt: (k: string) => void; options?: RailOption[]; edges: number[][]; n: number; cur: number | null; edge: [number, number] | null }) {
  const list = options?.length ? options : DIJ_DEFAULT
  const m = list.find((x) => x.key === opt) ?? list[0]
  const ids = Array.from({ length: n }, (_, i) => i + 1)
  const w = (a: number, b: number) => edges.find(([x, y]) => x === a && y === b)?.[2]
  return (
    <div className="flex min-h-0 flex-col gap-4">
      <div>
        <p className="text-[15px] font-semibold text-[#272727]">자료구조</p>
        <p className="text-[13px] text-[#666] [word-break:keep-all]">고르면 코드·그림·출력이 바뀌어요</p>
        <div role="tablist" aria-label="저장 방식" className="mt-2 grid gap-1">
          {list.map((k) => (
            <button key={k.key} type="button" role="tab" aria-selected={opt === k.key} onClick={() => onOpt(k.key)} className={seg(opt === k.key) + ' flex items-center justify-between'}>
              {k.tab}<span className={'text-[13px] ' + (opt === k.key ? 'text-white/80' : 'text-[#767676]')}>{k.total}</span>
            </button>
          ))}
        </div>
      </div>
      <div className="min-h-0">
        {m.decl && <p className="font-mono text-[13px] whitespace-pre-wrap break-words text-[#666]">{m.decl}</p>}
        <div className="mt-2 overflow-x-auto font-mono text-[15px]">
          {opt === 'array' ? (
            <table className="border-collapse text-[13px]">
              <tbody>
                <tr><td />{ids.map((j) => <td key={j} className="h-[26px] w-[30px] text-center text-[#767676]">{j}</td>)}</tr>
                {ids.map((i) => (
                  <tr key={i}>
                    <td className={'pr-1 text-right ' + (cur === i ? 'font-semibold text-(--color-accent)' : 'text-[#767676]')}>{i}</td>
                    {ids.map((j) => {
                      const v = w(i, j)
                      const now = cur === i && edge?.[1] === j
                      return <td key={j} className={'h-[26px] w-[30px] border text-center ' + (now ? 'border-(--color-accent) bg-(--color-accent) text-white' : cur === i ? 'border-[#eeeeee] bg-(--color-accent-weak) ' + (v ? 'text-[#272727]' : 'text-[#b5b5b5]') : v ? 'border-[#eeeeee] text-[#0a58a8]' : 'border-[#eeeeee] text-[#c8c8c8]')}>{v ?? 0}</td>
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <div className="grid gap-1">
              {ids.map((i) => (
                <div key={i} className={'flex items-center gap-1 rounded-md px-1 ' + (cur === i ? 'bg-(--color-accent-weak)' : '')}>
                  <span className={'w-[52px] shrink-0 text-[13px] ' + (cur === i ? 'font-semibold text-(--color-accent)' : 'text-[#767676]')}>get({i})</span>
                  {edges.filter(([a]) => a === i).map(([, b, wt]) => (
                    <span key={b} className={'grid h-6 place-items-center rounded-md border px-1 text-[13px] ' + (cur === i && edge?.[1] === b ? 'border-(--color-accent) bg-(--color-accent) text-white' : cur === i ? 'border-[#0a58a8] text-[#272727]' : 'border-[#d4d4d4] text-[#272727]')}>→{b}:{wt}</span>
                  ))}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
      <dl className="grid grid-cols-[64px_minmax(0,1fr)] gap-x-2 gap-y-1 text-[13px] leading-5">
        {m.find && <><dt className="text-[#666]">가장 가까운</dt><dd className="text-[#272727]">{m.find}</dd></>}
        <dt className="text-[#666]">전체</dt><dd className="font-mono text-[#272727]">{m.total}</dd>
        {m.mem && <><dt className="text-[#666]">메모리</dt><dd className="text-[#272727]">{m.mem}</dd></>}
      </dl>
    </div>
  )
}

// ── 정렬 레일: 입력 배열 고르기 ─────────────────────────────────────────────
export interface InputInfo { key: string; tab?: string; note?: string }
export function InputRail({ opt, onOpt, variants, inputs, current, counts, opLabels }: {
  opt: string; onOpt: (k: string) => void; variants: { struct: string; label?: string; src: string }[]; inputs?: InputInfo[]
  current: number[]; counts: Record<string, number>; opLabels: Record<string, string>
}) {
  const info = inputs?.find((x) => x.key === opt)
  return (
    <div className="flex min-h-0 flex-col gap-4">
      <div>
        <p className="text-[15px] font-semibold text-[#272727]">입력 배열</p>
        <p className="text-[13px] text-[#666] [word-break:keep-all]">고르면 코드·그림·출력이 바뀌어요</p>
        <div role="tablist" aria-label="입력" className="mt-2 grid gap-1">
          {variants.map((v) => (
            <button key={v.struct} type="button" role="tab" aria-selected={opt === v.struct} onClick={() => onOpt(v.struct)} className={seg(opt === v.struct)}>
              {inputs?.find((x) => x.key === v.struct)?.tab ?? v.label ?? v.struct}
            </button>
          ))}
        </div>
      </div>
      <div>
        <p className="text-[13px] text-[#666]">처음 배열 int[] a</p>
        {/* 칸 수만큼 한 줄로 나눠 담아 — 8칸이든 10칸이든 줄이 넘어가지 않게 */}
        <div className="mt-2 grid gap-1 font-mono" style={{ gridTemplateColumns: `repeat(${current.length}, minmax(0, 1fr))` }}>
          {current.map((x, i) => <span key={i} className={'grid h-8 place-items-center rounded-md border border-[#d4d4d4] font-semibold text-[#272727] ' + (current.length > 8 ? 'text-[13px]' : 'text-[15px]')}>{x}</span>)}
        </div>
      </div>
      <dl className="grid grid-cols-[72px_minmax(0,1fr)] gap-x-2 gap-y-1 text-[13px] leading-5">
        {Object.entries(opLabels).map(([k, l]) => <div key={k} className="contents"><dt className="text-[#666]">{l}</dt><dd className="font-mono text-[#272727]">{counts[k] ?? 0}번 (끝까지)</dd></div>)}
      </dl>
      {info?.note && <p className="text-[13px] leading-5 text-[#272727] [word-break:keep-all]">{info.note}</p>}
    </div>
  )
}

// ── 일반 레일: spec.options 목록(자료구조·방식·입력) — 새 주제의 기본 왼쪽 칸 ───────────────
export function OptionsRail({ opt, onOpt, options }: { opt: string; onOpt: (k: string) => void; options: RailOption[] }) {
  const m = options.find((x) => x.key === opt) ?? options[0]
  return (
    <div className="flex min-h-0 flex-col gap-4">
      <div>
        <p className="text-[15px] font-semibold text-[#272727]">자료구조 · 방식</p>
        <p className="text-[13px] text-[#666] [word-break:keep-all]">고르면 코드·그림·출력이 바뀌어요</p>
        <div role="tablist" aria-label="방식" className="mt-2 grid gap-1">
          {options.map((k) => (
            <button key={k.key} type="button" role="tab" aria-selected={opt === k.key} onClick={() => onOpt(k.key)} className={seg(opt === k.key) + ' flex items-center justify-between'}>
              {k.tab}{k.total && <span className={'text-[13px] ' + (opt === k.key ? 'text-white/80' : 'text-[#767676]')}>{k.total}</span>}
            </button>
          ))}
        </div>
      </div>
      {m?.decl && <p className="font-mono text-[13px] whitespace-pre-wrap break-words text-[#666]">{m.decl}</p>}
      <dl className="grid grid-cols-[64px_minmax(0,1fr)] gap-x-2 gap-y-1 text-[13px] leading-5">
        {m?.find && <><dt className="text-[#666]">핵심 동작</dt><dd className="text-[#272727]">{m.find}</dd></>}
        {m?.total && <><dt className="text-[#666]">전체</dt><dd className="font-mono text-[#272727]">{m.total}</dd></>}
        {m?.mem && <><dt className="text-[#666]">메모리</dt><dd className="text-[#272727]">{m.mem}</dd></>}
      </dl>
      {m?.trait && <p className="text-[13px] leading-5 text-[#272727] [word-break:keep-all]">{m.trait}</p>}
    </div>
  )
}
