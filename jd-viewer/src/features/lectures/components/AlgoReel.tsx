import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useAlgoReel } from '../hooks/useLectures'
import { onLinkClick } from '../../../utils/navigation'
import { paths } from '../../../utils/urls'
import { algoPath, codeAnchors, walkFor, type Struct } from '../utils/algo'
import { genSortFrames, parseArray, type ArrayState, type GraphState, type SortKind } from '../utils/frames'
import { REELS } from '../utils/reels'
import { DijkstraRail, InputRail, OptionsRail, StorageRail, type InputInfo, type RailOption } from './GraphStorage'
import { ArrayStage, GraphStage, type Scene } from './stages'
import { EXTRA_STAGES } from './stageRegistry'
import { STRUCT_INFO, STRUCTS } from '../utils/structs'
import { OpsChart, SpeedChart } from './charts'
import { Lineage } from './Lineage'
import { absUrl, useSeo } from '../../../utils/seo'
import { Loader, ErrorState } from '../../../components/ui'
import { SiteFooter } from '../../../components/SiteFooter'

// 움직이는 코테 풀이 — 한 화면 작업 공간: ① 자료구조·입력 ② 그림 ③ Java 코드. ◀ ▶ 로 한 단계씩 넘기면 코드가 한 줄씩
// 실행되고, 그 줄이 실행되는 순간 그림·자료구조·출력이 바뀐다. 디자인은 IT_Company `_meetings/algo-reel/R4_uiux_jobseeker_design.md`.
// 데이터: public/lectures/algo/<key>.json — variants[] 는 이 PC 의 JDK 로 실제 실행한 Java 원문과 출력. 장면은 BFS int[][] 만
// IT_Company 가 검사한 목록(frames)을 쓰고, 나머지는 utils/algo.ts·frames.ts 가 같은 규칙으로 만든다(frames.test.ts 가 출력 대조).

type Tok = string | { b: string; mono?: boolean } | { br: true }
interface Frame {
  kind: string
  ev?: string
  walk?: number[]
  step?: number
  focus?: string
  lines: number[]
  vars: Record<string, string | number>
  ops: Record<string, number>
  cap: Tok[]
  gloss: { label: string; text: string } | null
  state: GraphState & ArrayState
  demo?: { cur: number | null; queue: number[]; done: number[] } | null
  card?: string[]
  teaser?: string
  hold: number
}
interface NRow { n: string; text: string; time: string; icon: string; word: string }
interface NTable { head: string[]; rows: NRow[]; formulas: string[] }
interface Problem {
  id: string; site: string; num: string; title: string; url: string; type: string; limit: string; stat: string; source: string
  summary: string; signal: string; graph: string; state: string; size: string; changes: string; traps: string[]; java?: string; javaCheck?: string
  /** 왜 이 알고리즘인가 — 문제에 나온 말 → 뜻, 안 되는 방법, 결론, 그 말을 처리한 풀이 줄 */
  reason?: { clues: { said: string; means: string }[]; notThis?: { algo: string; why: string }[]; so: string; map?: { clue: string; lines: [number, number] }[] }
}
interface Explain {
  title: string
  oneLine: string
  analogy: string
  steps: { text: string; lines: string }[]
  why: string
  when?: string[]
  pitfalls: string[]
  keywords?: { kw: string; then: string }[]
  types?: { name: string; how: string; problems: string[] }[]
  combos?: { name: string; when: string; effect: string }[]
  problemSet?: Problem[]
  problemSetAsOf?: string
}
interface Variant { struct: string; sorted: boolean | null; file: string; src: string; stdout: string; label?: string }
interface Spec {
  id: string
  algo?: string
  kind?: 'graph' | 'array'
  title: string
  kicker: string
  explain?: Explain
  complexity?: { story?: string[]; ntable?: { sparse?: NTable; dense?: NTable; memo?: string } }
  java: { file: string; src: string; stdout: string; jdk: string }
  scene: Scene & { type?: string }
  meta: { V?: number; E?: number; opLabels?: Record<string, string>; listLabel?: string; legend?: string[][]; problemLabels?: [string, string] }
  frames?: Frame[]
  variants?: Variant[]
  options?: RailOption[]
  inputs?: InputInfo[]
}

const ROW = 24 // 코드 한 줄 높이(px)
const KW = /^(public|class|static|void|int|boolean|for|if|else|while|new|return|import)$/
const SORTS = ['bubble', 'selection', 'insertion', 'quick', 'merge', 'counting']

function JavaLine({ text }: { text: string }) {
  const parts: React.ReactNode[] = []
  const re = /(\/\/.*$)|("[^"]*")|([A-Za-z_]\w*)|(\d+)|([^"A-Za-z_\d/]+|\/)/g
  let m: RegExpExecArray | null
  let i = 0
  while ((m = re.exec(text))) {
    if (m[1]) parts.push(<span key={i++} className="text-[#767676]">{m[1]}</span>)
    else if (m[3] && KW.test(m[3])) parts.push(<span key={i++} className="font-semibold text-[#3c377a]">{m[3]}</span>)
    else parts.push(m[0])
  }
  return <>{parts}</>
}

function capLines(cap: Tok[]): string[] {
  const out = ['']
  for (const t of cap) {
    if (typeof t === 'string') out[out.length - 1] += t
    else if ('br' in t) out.push('')
    else out[out.length - 1] += t.b
  }
  return out
}

export function AlgoReelPage({ algo }: { algo: string }) {
  const { data, loading, error } = useAlgoReel<Spec>(algo)
  useSeo(
    data
      ? {
          title: `${data.title} — 움직이는 코테 풀이 (Java)`,
          description: '자료구조·입력을 고르면 Java 코드가 한 줄씩 실행되고, 그 순간 그림과 출력이 같이 바뀝니다.',
          canonical: absUrl(algoPath(algo)),
        }
      : null,
  )
  if (loading) return <Loader label="풀이 불러오는 중…" />
  if (error || !data) return <ErrorState title={`lectures/algo/${algo}.json 로드 실패`} detail={error ?? ''} />
  return <AlgoReel key={algo} spec={data} />
}

const btn = 'h-10 rounded-md text-[15px] font-semibold'

function AlgoReel({ spec }: { spec: Spec }) {
  const algo = spec.algo ?? spec.id
  const def = REELS[algo]
  const isSort = SORTS.includes(algo) || def?.rail === 'input'
  const [opt, setOpt] = useState<string>(def?.first ?? spec.variants?.[0]?.struct ?? 'array')
  const [sorted, setSorted] = useState(false)
  const [idx, setIdx] = useState(0)
  const [sub, setSub] = useState(0)
  const codeRef = useRef<HTMLDivElement>(null)

  // 고른 자료구조·입력의 Java(원문·실제 출력)
  const variant = spec.variants?.find((x) => x.struct === opt && (x.sorted == null || x.sorted === sorted)) ?? null
  const useSpecFrames = algo === 'bfs' && opt === 'array' && !!spec.frames
  const src = useSpecFrames || !variant ? spec.java.src : variant.src
  const file = useSpecFrames || !variant ? spec.java.file : variant.file
  const stdout = (useSpecFrames || !variant ? spec.java.stdout : variant.stdout).trim()
  const V = spec.meta.V ?? 8

  // 장면·이웃 목록·결과 글자는 등록부(utils/reels.ts)가 주제마다 정한다
  const adj = useMemo(() => (variant && def?.adj ? def.adj(variant, spec) : [[]]), [variant, def, spec])
  const F = useMemo<Frame[]>(() => {
    if (useSpecFrames) return spec.frames!
    if (!variant || !def) return spec.frames ?? []
    return def.gen(variant, spec) as Frame[]
  }, [useSpecFrames, spec, variant, def])
  const N = F.length
  const anchors = useMemo(() => codeAnchors(src), [src])
  const last = F[N - 1].state
  const produced = def ? def.out(last) : ''
  const totals = F[N - 1].ops ?? {}
  const opLabels = spec.meta.opLabels ?? { pop: '꺼낸 노드', check: '살펴본 선' }

  const reset = () => { setSub(0); setIdx(0) }
  const go = useCallback((i: number) => { setSub(0); setIdx(Math.max(0, Math.min(N - 1, i))) }, [N])
  const f = F[Math.min(idx, N - 1)]

  // 코드 한 줄씩 밟기 — 마지막 줄이 실행되는 순간 그림이 바뀐다
  const path = f.walk ?? walkFor(f.ev, anchors)
  const walking = !!path && path.length > 1 && sub < path.length - 1
  useEffect(() => {
    if (!path || sub >= path.length - 1) return
    const t = setTimeout(() => setSub(sub + 1), 300)
    return () => clearTimeout(t)
  }, [path, sub])
  const lit = walking ? path![sub] : path ? path[path.length - 1] : (f.lines[0] ?? (f.kind === 'intro' && f.focus === 'code' ? anchors.poll : null))
  const passed = walking ? path!.slice(0, sub) : path ? path.slice(0, -1) : []
  useEffect(() => {
    const el = codeRef.current
    if (!el || lit == null) return
    const row = el.querySelector<HTMLElement>(`[data-l="${lit}"]`)
    if (!row) return
    const top = row.offsetTop
    // 실행 줄이 보이는 동안은 그대로 — 안 보일 때만 위에서 3줄쯤에 오게
    if (top < el.scrollTop || top + row.offsetHeight > el.scrollTop + el.clientHeight) el.scrollTop = Math.max(0, top - 3 * ROW)
  }, [lit, src])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement).tagName
      if (tag === 'INPUT' || tag === 'TEXTAREA' || e.altKey || e.ctrlKey || e.metaKey) return
      if (e.key === 'ArrowLeft') { e.preventDefault(); go(idx - 1) }
      else if (e.key === 'ArrowRight') { e.preventDefault(); go(idx + 1) }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [idx, go])

  const shown = walking && idx > 0 ? F[idx - 1] : f
  const s = shown.state
  const v = f.demo ? { ...s, ...f.demo } : s
  const lines = capLines(f.cap)
  const introN = F.filter((x) => x.kind === 'intro').length
  const curV = shown.kind === 'intro' || shown.kind === 'hook' ? null : (s.cur ?? null)
  const nextV = typeof shown.vars.next === 'number' ? shown.vars.next : null
  const ring = (z: string) => (f.kind === 'intro' && f.focus === z ? ' ring-2 ring-[#3c377a] ring-offset-2 rounded-md' : '')
  const ops = shown.ops ?? {}
  const finalOut = algo === 'dijkstra' ? [] : isSort ? [] : stdout.split(/\s+/)
  const Extra = EXTRA_STAGES[spec.scene.type ?? '']
  const isGraph = !isSort && !Extra
  const legend: string[][] = spec.meta.legend ?? (isSort
    ? [['bar-cmp', '비교 중'], ['bar-swap', '바꿈 · 옮김'], ['bar-fin', '자리 확정'], ...(algo === 'quick' ? [['bar-piv', '기준(피벗)']] : [])]
    : algo === 'dijkstra'
      ? [['idle', '아직 ∞'], ['wait', '거리 알게 됨'], ['now', '지금 꺼냄'], ['done', '확정'], ['line', '고친 선'], ['dash', '안 짧은 선']]
      : [['idle', '아직 못 찾음'], ['wait', algo === 'dfs' ? '호출 중(스택)' : '줄에서 기다림'], ['now', '지금 차례 v'], ['done', algo === 'dfs' ? '끝나고 돌아감' : '이웃까지 다 봄'], ['line', '찾은 선'], ['dash', '건너뛴 선']])

  return (
    <div data-scroll className="flex-1 min-h-0 overflow-auto bg-white pb-24 lg:pb-0">
      <div className="jd-container pt-3 pb-12">
        <div className="flex min-h-12 flex-wrap items-baseline gap-x-3">
          <a href={`${paths.lectures()}?track=coding-test`} onClick={onLinkClick(`${paths.lectures()}?track=coding-test`)} className="text-[13px] text-[#666] hover:text-[#272727]">
            ← 강의 노트 · 코딩테스트
          </a>
          <h1 className="text-[22px] font-semibold text-[#272727]">{spec.title}</h1>
          <span className="text-[13px] text-[#666]">움직이는 코테 풀이 · {spec.kicker}</span>
        </div>

        <section aria-label="실행 화면" className="grid grid-cols-[minmax(0,1fr)] overflow-hidden rounded-xl border border-[#e2e2e2] lg:h-[calc(100dvh-182px)] lg:min-h-[560px] lg:grid-cols-[280px_minmax(0,1fr)_minmax(0,1fr)]">
          {/* ① 자료구조 · 입력 */}
          <div className="min-h-0 overflow-y-auto p-4">
            {def?.rail === 'options' ? (
              <OptionsRail opt={opt} onOpt={(k) => { setOpt(k); reset() }} options={spec.options ?? (spec.variants ?? []).map((x) => ({ key: x.struct, tab: x.label ?? x.struct }))} />
            ) : isSort ? (
              <InputRail opt={opt} onOpt={(k) => { setOpt(k); reset() }} variants={spec.variants ?? []} inputs={spec.inputs} current={parseArray(src)} counts={totals} opLabels={opLabels} />
            ) : algo === 'dijkstra' ? (
              <DijkstraRail opt={opt} onOpt={(k) => { setOpt(k); reset() }} options={spec.options} edges={spec.scene.edges} n={V} cur={curV} edge={s.edge} />
            ) : (
              <StorageRail struct={opt as Struct} sorted={sorted} onStruct={(k) => { setOpt(k); reset() }} onSorted={(b) => { setSorted(b); reset() }} adj={adj} cur={curV} next={nextV} />
            )}
          </div>

          {/* ② 그림 */}
          <div className="flex min-h-0 flex-col gap-3 border-t border-[#eeeeee] p-4 lg:border-t-0 lg:border-l">
            <ul className={'flex flex-wrap gap-x-4 gap-y-1 text-[13px] text-[#666]' + ring('legend')} aria-label="그림 보는 법">
              {legend.map(([k, t]) => <li key={k} className="inline-flex items-center gap-1.5"><Key k={k} />{t}</li>)}
            </ul>
            <div className={'relative h-[260px] lg:h-auto lg:min-h-0 lg:flex-1' + ring('stage')}>
              {Extra ? (
                <Extra s={s} scene={spec.scene} />
              ) : isSort ? (
                <ArrayStage s={s} counting={algo === 'counting'} />
              ) : (
                <GraphStage scene={spec.scene} s={{ ...s, ...(f.demo ? { cur: v.cur, queue: v.queue, done: v.done } : {}) }} dim={f.kind === 'hook' || !!f.card} introStep={f.kind === 'intro' ? f.step : undefined} />
              )}
              {f.card && (
                <div className="absolute inset-0 flex flex-col justify-center gap-2 bg-white/95 px-4 text-[15px] leading-6 text-[#272727]">
                  {f.card.map((l, k) => <p key={k} className={k === 0 ? 'font-mono' : ''}>{l}</p>)}
                  {f.teaser && <p className="text-[13px] text-[#666]">{f.teaser}</p>}
                </div>
              )}
            </div>

            <div className="min-h-[48px] [word-break:keep-all]" aria-live="polite">
              {f.kind === 'intro' && (
                <p className="text-[13px] text-[#666]">처음 보는 분께 {f.step}/{introN} · <button type="button" onClick={() => go(F.findIndex((x) => x.kind === 'start'))} className="underline underline-offset-2">건너뛰기</button></p>
              )}
              {lines.map((l, k) => <p key={k} className={'text-[15px] leading-6 ' + (k === 0 ? 'font-semibold text-[#272727]' : 'text-[#666]')}>{l}</p>)}
            </div>

            {isGraph && (
              <div className={'grid gap-2 text-[13px]' + ring('strips')}>
                <div className="flex items-center gap-2">
                  <span className="w-14 shrink-0 text-[#666] [word-break:keep-all]">{algo === 'dijkstra' ? '큐' : algo === 'dfs' ? '스택' : '줄(큐)'}</span>
                  {algo !== 'dijkstra' && <span className="text-[#767676]">{algo === 'dfs' ? '위' : '앞'}</span>}
                  <div className="flex min-h-7 flex-wrap items-center gap-1">
                    {v.queue.length ? v.queue.map((x, k) => (
                      <span key={k} className="grid h-7 min-w-7 place-items-center rounded-md border border-[#0a58a8] px-1 font-mono text-[15px] font-semibold text-[#272727]">{x}</span>
                    )) : <span className="text-[#767676]">비었어요</span>}
                  </div>
                  {algo !== 'dijkstra' && <span className="text-[#767676]">{algo === 'dfs' ? '아래' : '뒤'}</span>}
                </div>
                <div className="flex items-center gap-2">
                  <span className="w-14 shrink-0 text-[#666]">{algo === 'dijkstra' ? '거리' : '출력'}</span>
                  <div className="flex flex-wrap gap-1">
                    {algo === 'dijkstra'
                      ? (s.dist ?? []).slice(1).map((d, k) => (
                          <span key={k} className={'grid h-7 min-w-9 place-items-center rounded-md border px-1 font-mono text-[13px] font-semibold ' + (s.done.includes(k + 1) ? 'border-[#1b7a44] text-[#272727]' : 'border-[#d4d4d4] text-[#0a58a8]')}>{k + 1}:{d == null ? '∞' : d}</span>
                        ))
                      : finalOut.map((x, k) => (
                          <span key={k} className={'grid h-7 w-7 place-items-center rounded-md font-mono text-[15px] font-semibold ' + (k < s.order.length ? 'border border-[#1b7a44] text-[#272727]' : 'border border-dashed border-[#d4d4d4] text-transparent')}>{x}</span>
                        ))}
                  </div>
                </div>
              </div>
            )}
          </div>

          {/* ③ 코드 */}
          <div className={'flex min-h-0 flex-col border-t border-[#eeeeee] p-4 lg:border-t-0 lg:border-l' + ring('code')}>
            <p className="flex justify-between text-[13px] text-[#666]">
              <span className="font-mono">{file}</span>
              <span>{def?.rail === 'options' ? (spec.options?.find((x) => x.key === opt)?.tab ?? variant?.label ?? opt) : isSort ? (spec.inputs?.find((x) => x.key === opt)?.tab ?? variant?.label) : algo === 'dijkstra' ? spec.options?.find((x) => x.key === opt)?.tab ?? (opt === 'pq' ? '우선순위 큐' : '배열') : STRUCT_INFO[opt as Struct].tab + (opt === 'arraylist' || opt === 'linkedlist' ? (sorted ? ' · 작은 번호부터' : ' · 입력 순서') : '')}</span>
            </p>
            <div ref={codeRef} tabIndex={0} aria-label={`Java 코드 ${file}`} className="relative mt-2 h-[192px] overflow-y-auto overflow-x-hidden font-mono text-[14px] lg:h-auto lg:min-h-0 lg:flex-1 lg:text-[15px]" style={{ lineHeight: `${ROW}px` }}>
              {src.split('\n').map((t, k) => {
                const n = k + 1
                const on = n === lit
                const lead = (t.match(/^ */)?.[0].length ?? 0) + 2 // 긴 줄이 넘어가면 그 줄의 시작보다 조금 더 들여서 잇는다
                return (
                  <div key={n} data-l={n} className={'flex border-l-[3px] pr-3 ' + (on ? 'border-(--color-accent) bg-(--color-accent-weak)' : passed.includes(n) ? 'border-transparent bg-[#f7f7f7]' : 'border-transparent')}>
                    <i className={'w-10 shrink-0 select-none pr-3 text-right not-italic ' + (on ? 'font-semibold text-(--color-accent)' : 'text-[#767676]')}>{n}</i>
                    <code className="min-w-0 flex-1 whitespace-pre-wrap break-words text-[#272727]" style={{ paddingLeft: `${lead}ch`, textIndent: `-${lead}ch` }}><JavaLine text={t} /></code>
                  </div>
                )
              })}
              <div style={{ height: ROW * 4 }} />
            </div>
            <p className="mt-2 min-h-[48px] text-[15px] leading-6 text-[#272727] [word-break:keep-all]">
              {f.gloss && <><span className="mr-2 text-[13px] text-[#666]">{f.gloss.label.replace('↳ ', '')}</span>{f.gloss.text}</>}
            </p>
            <div className="border-t border-[#eeeeee] pt-2">
              <p className="min-h-6 font-mono text-[15px] text-[#272727]">
                {Object.entries(f.vars).map(([k, val], i) => <span key={k}>{i > 0 && <span className="text-[#767676]"> · </span>}{k} = <b className="font-semibold">{String(val)}</b></span>)}
              </p>
              <p className={'text-[13px] text-[#666] ' + (f.kind === 'hook' || f.kind === 'intro' ? 'invisible' : '')}>
                {/* 이 버전이 세지 않는 연산(예: 덱의 '비교'는 다시 훑기 버전만)은 0/0 으로 두지 않고 뺀다 */}
                {Object.entries(opLabels).filter(([k]) => !Object.keys(totals).length || k in totals).map(([k, l], i) => <span key={k}>{i > 0 && ' · '}{l} {ops[k] ?? 0}/{totals[k] ?? 0}</span>)}
              </p>
            </div>
            {produced !== stdout && <p className="mt-1 text-[13px] text-[#c01a10]">그림의 결과({produced})가 Java 실행 결과({stdout})와 달라요.</p>}
            <div className="fixed inset-x-0 bottom-0 z-20 flex items-center gap-2 border-t border-[#eeeeee] bg-white px-4 py-2 lg:static lg:mt-3 lg:border-0 lg:p-0">
              <button type="button" aria-label="이전 단계" disabled={idx === 0} onClick={() => go(idx - 1)} className={btn + ' flex-1 border border-[#d4d4d4] text-[#272727] hover:border-[#3c377a] disabled:opacity-40'}>◀ 이전</button>
              <span className="w-20 text-center font-mono text-[13px] text-[#666]">{idx + 1} / {N}</span>
              <button type="button" aria-label="다음 단계" disabled={idx >= N - 1} onClick={() => go(idx + 1)} className={btn + ' flex-1 bg-[#3c377a] text-white hover:bg-[#2f2b63] disabled:opacity-40'}>다음 ▶</button>
            </div>
          </div>
        </section>

        <p className="mt-2 text-[13px] text-[#666]">
          {isSort ? '왼쪽에서 입력 배열을 바꾸면 같은 코드라도 비교·바꿈 횟수가 달라져요.' : '왼쪽에서 자료구조를 바꾸면 코드·그림·출력이 그 방식으로 바뀌어요.'} 출력은 그 Java 를 실제로 실행한 결과예요.
        </p>

        {spec.explain && <Explanation spec={spec} isSort={isSort} algo={algo} />}
        <AlgoNav current={algo} />
      </div>
      <SiteFooter />
    </div>
  )
}

function Key({ k }: { k: string }) {
  if (k === 'line') return <span className="inline-block h-[2px] w-4 bg-[#1b7a44]" />
  if (k === 'dash') return <span className="inline-block w-4 border-t-2 border-dashed border-[#b5b5b5]" />
  const cls: Record<string, string> = {
    idle: 'rounded-full border-2 border-[#b5b5b5] bg-white', wait: 'rounded-full border-2 border-[#0a58a8] bg-white', now: 'rounded-full bg-(--color-accent)', done: 'rounded-full bg-[#1b7a44]',
    'bar-cmp': 'rounded-sm border-2 border-(--color-accent) bg-(--color-accent-weak)', 'bar-swap': 'rounded-sm bg-(--color-accent)', 'bar-fin': 'rounded-sm border-2 border-[#1b7a44] bg-[#e8f4ec]', 'bar-piv': 'rounded-sm border-2 border-dashed border-[#3c377a]',
  }
  return <span aria-hidden className={'inline-block h-3 w-3 shrink-0 ' + (cls[k] ?? '')} />
}

// 차례 — public/lectures/algo/index.json 의 갈래·편을 그대로(루프가 더하면 여기도 늘어난다)
interface AlgoIndex { groups: { key: string; label: string }[]; items: { key: string; name: string; group: string }[] }
function AlgoNav({ current }: { current: string }) {
  const { data } = useAlgoReel<AlgoIndex>('index')
  if (!data) return null
  return (
    <nav aria-label="다른 알고리즘" className="mt-12 grid gap-4 border-t border-[#eeeeee] pt-6">
      {data.groups.filter((g) => data.items.some((x) => x.group === g.key)).map((g) => (
        <div key={g.key}>
          <p className="text-[13px] text-[#666]">{g.label}</p>
          <div className="mt-2 flex flex-wrap gap-2">
            {data.items.filter((x) => x.group === g.key).map((x) => (
              <a key={x.key} href={algoPath(x.key)} onClick={onLinkClick(algoPath(x.key))} aria-current={x.key === current ? 'page' : undefined}
                className={'h-9 rounded-md px-3 text-[15px] leading-9 ' + (x.key === current ? 'bg-[#3c377a] text-white' : 'border border-[#d4d4d4] text-[#272727] hover:border-[#3c377a]')}>
                {x.name}
              </a>
            ))}
          </div>
        </div>
      ))}
    </nav>
  )
}

// ── 아래 설명 ───────────────────────────────────────────────────────────
const H3 = 'mt-12 scroll-mt-[134px] text-[17px] font-semibold text-[#272727]'
const P = 'text-[15px] leading-6 text-[#272727] [word-break:keep-all]'
const TH = 'border-b border-[#e2e2e2] py-2 pr-4 text-left text-[13px] font-normal text-[#666]'
const TD = 'border-b border-[#eeeeee] py-2.5 pr-4 align-top text-[15px] leading-6 text-[#272727] [word-break:keep-all]'

function Explanation({ spec, isSort, algo }: { spec: Spec; isSort: boolean; algo: string }) {
  const e = spec.explain!
  const name = spec.title.split(' —')[0]
  const toc: [string, string][] = [
    ['ex-one', '핵심 한 줄'], ['ex-origin', '어떻게 나왔나'], ['ex-kw', '이런 말이 나오면'], ['ex-steps', '도는 순서'], ['ex-why', '왜 이렇게'], ['ex-types', '문제 유형'], ['ex-reason', '왜 이 알고리즘?'], ['ex-problems', '대표 문제 깊게 보기'],
    ['ex-combos', '같이 쓰는 조합'], ['ex-struct', isSort ? '입력에 따라' : '자료구조 비교'], ['ex-speed', '속도'], ['ex-run', '실제 실행'], ['ex-pit', '자주 하는 실수'],
  ]
  const optRail = REELS[algo]?.rail === 'options' // 자료구조·방식 칸(스택·큐·힙 …) — 비교표는 spec.options 로
  const g = (x: Variant) => (algo === 'dijkstra' || optRail ? spec.options?.find((o) => o.key === x.struct)?.tab ?? x.struct : isSort ? spec.inputs?.find((o) => o.key === x.struct)?.tab ?? x.label ?? x.struct : STRUCT_INFO[x.struct as Struct]?.tab + (x.sorted == null ? '' : x.sorted ? ' · 정렬' : ' · 입력 순서'))
  return (
    <div className="mt-12 lg:grid lg:grid-cols-[200px_minmax(0,760px)] lg:gap-12">
      <nav aria-label="설명 차례" className="hidden lg:block">
        <ul className="sticky top-4 grid gap-2 text-[13px] text-[#666]">
          {toc.map(([id, t]) => (
            <li key={id}>
              {/* 주소의 #… 는 이 사이트가 옛 해시 경로로 읽어서(utils/navigation) 바꾸지 않고, 그 자리로 스크롤만 한다 */}
              <button type="button" onClick={() => document.getElementById(id)?.scrollIntoView({ behavior: 'smooth', block: 'start' })} className="text-left hover:text-[#272727]">{t}</button>
            </li>
          ))}
        </ul>
      </nav>
      <article aria-label="알고리즘 설명" className="min-w-0">
        <h2 className="text-[22px] font-semibold text-[#272727]">{name} 설명</h2>
        <h3 id="ex-one" className="mt-6 scroll-mt-[134px] text-[17px] font-semibold text-[#272727] [word-break:keep-all]">{e.oneLine}</h3>
        <p className={'mt-2 ' + P}>{e.analogy}</p>

        <Lineage algo={algo} id="ex-origin" className={H3} />

        {e.keywords && (
          <>
            <h3 id="ex-kw" className={H3}>문제에 이런 말이 나오면 {name}</h3>
            <ul className="mt-3 divide-y divide-[#eeeeee] border-y border-[#eeeeee]">
              {e.keywords.map((k) => {
                const warn = k.kw.startsWith('주의')
                return (
                  <li key={k.kw} className="py-3">
                    {warn && <span className="mr-2 text-[13px] text-[#9a3a06]">주의</span>}
                    <span className="text-[15px] font-semibold text-[#272727]">“{k.kw.replace(/^주의\s*—\s*/, '')}”</span>
                    <p className="mt-0.5 text-[15px] leading-6 text-[#666] [word-break:keep-all]">{k.then}</p>
                  </li>
                )
              })}
            </ul>
          </>
        )}

        <h3 id="ex-steps" className={H3}>어떻게 돌아가나요?</h3>
        <ol className="mt-3 grid gap-2">
          {e.steps.map((st, k) => (
            <li key={k} className="flex gap-3">
              <span className="w-5 shrink-0 font-mono text-[15px] font-semibold text-[#3c377a]">{k + 1}</span>
              <span className={P}>{st.text} <span className="font-mono text-[13px] text-[#666]">{spec.java.file} {st.lines}번 줄</span></span>
            </li>
          ))}
        </ol>

        <h3 id="ex-why" className={H3}>왜 이렇게 되나요?</h3>
        <p className={'mt-2 ' + P}>{e.why}</p>

        {e.types && (
          <>
            <h3 id="ex-types" className={H3}>대표 문제 유형</h3>
            <div className="mt-3 overflow-x-auto">
              <table className="w-full min-w-[560px] border-collapse">
                <thead><tr><th className={TH}>유형</th><th className={TH}>푸는 법</th><th className={TH}>대표 문제</th></tr></thead>
                <tbody>
                  {e.types.map((t) => (
                    <tr key={t.name}><td className={TD + ' font-semibold whitespace-nowrap'}>{t.name}</td><td className={TD}>{t.how}</td><td className={TD + ' text-[13px]'}>{t.problems.join(' · ')}</td></tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}

        {e.problemSet?.some((p) => p.reason) && (
          <>
            <h3 id="ex-reason" className={H3}>왜 이 문제들은 {name} 문제인가</h3>
            <p className="mt-1 text-[13px] text-[#666]">문제에 나온 말을 하나씩 읽고 → 그 말이 뜻하는 것 → 안 되는 방법을 지우고 → 남은 방법으로 풀이의 어느 줄을 바꿨는지까지 이어 봐요. 따옴표 속 말은 문제에서 그 부분만 짧게 옮긴 거예요.</p>
            <div className="mt-3 grid gap-3">{e.problemSet.filter((p) => p.reason).map((p, i) => <ReasonCard key={p.id} p={p} open={i === 0} />)}</div>
          </>
        )}

        {e.problemSet && (
          <>
            <h3 id="ex-problems" className={H3}>대표 문제 깊게 보기</h3>
            <p className="mt-1 text-[13px] text-[#666]">제한·통계는 {e.problemSetAsOf ?? '2026-12-03 문제 페이지 기준'}. 문제 본문은 원문에서 읽고, 여기서는 어떻게 푸는지만 분석해요.</p>
            <div className="mt-3 divide-y divide-[#eeeeee] border-y border-[#eeeeee]">{e.problemSet.map((p) => <ProblemRow key={p.id} p={p} isSort={isSort} labels={spec.meta.problemLabels} />)}</div>
          </>
        )}

        {e.combos && (
          <>
            <h3 id="ex-combos" className={H3}>같이 쓰면 더 빨라지는 조합</h3>
            <div className="mt-3 overflow-x-auto">
              <table className="w-full min-w-[560px] border-collapse">
                <thead><tr><th className={TH}>조합</th><th className={TH}>언제</th><th className={TH}>전 → 후</th></tr></thead>
                <tbody>{e.combos.map((c) => <tr key={c.name}><td className={TD + ' font-semibold whitespace-nowrap'}>{c.name}</td><td className={TD}>{c.when}</td><td className={TD + ' text-[13px]'}>{c.effect}</td></tr>)}</tbody>
              </table>
            </div>
          </>
        )}

        <h3 id="ex-struct" className={H3}>{isSort ? '입력에 따라 얼마나 달라지나' : '자료구조 비교'}</h3>
        {algo === 'bfs' || algo === 'dfs' ? (
          <div className="mt-3 overflow-x-auto">
            <table className="w-full min-w-[640px] border-collapse">
              <thead><tr><th className={TH}>자료구조</th><th className={TH}>이웃 찾기</th><th className={TH}>전체</th><th className={TH}>메모리</th><th className={TH}>특징</th></tr></thead>
              <tbody>{STRUCTS.map((k) => <tr key={k}><td className={TD + ' font-mono whitespace-nowrap'}>{STRUCT_INFO[k].tab}</td><td className={TD}>{STRUCT_INFO[k].find}</td><td className={TD + ' font-mono whitespace-nowrap'}>{STRUCT_INFO[k].total}</td><td className={TD + ' text-[13px]'}>{STRUCT_INFO[k].mem}</td><td className={TD + ' text-[13px]'}>{STRUCT_INFO[k].trait}</td></tr>)}</tbody>
            </table>
          </div>
        ) : optRail ? (
          <div className="mt-3 overflow-x-auto">
            <table className="w-full min-w-[640px] border-collapse">
              <thead><tr><th className={TH}>방식</th><th className={TH}>핵심 동작</th><th className={TH}>전체</th><th className={TH}>메모리</th><th className={TH}>특징</th></tr></thead>
              <tbody>{(spec.options ?? []).map((o) => <tr key={o.key}><td className={TD + ' whitespace-nowrap'}>{o.tab}</td><td className={TD}>{o.find}</td><td className={TD + ' font-mono whitespace-nowrap'}>{o.total}</td><td className={TD + ' text-[13px]'}>{o.mem}</td><td className={TD + ' text-[13px]'}>{o.trait}</td></tr>)}</tbody>
            </table>
          </div>
        ) : algo === 'dijkstra' ? (
          <div className="mt-3 overflow-x-auto">
            <table className="w-full min-w-[560px] border-collapse">
              <thead><tr><th className={TH}>방식</th><th className={TH}>가장 가까운 노드 찾기</th><th className={TH}>전체</th><th className={TH}>특징</th></tr></thead>
              <tbody>{(spec.options ?? []).map((o) => <tr key={o.key}><td className={TD + ' whitespace-nowrap'}>{o.tab}</td><td className={TD}>{o.find}</td><td className={TD + ' font-mono whitespace-nowrap'}>{o.total}</td><td className={TD + ' text-[13px]'}>{o.trait}</td></tr>)}</tbody>
            </table>
          </div>
        ) : (
          <InputTable spec={spec} algo={algo} />
        )}
        <div className="mt-4 overflow-x-auto">
          <table className="w-full min-w-[480px] border-collapse">
            <thead><tr><th className={TH}>Java 버전</th><th className={TH}>실제 출력</th></tr></thead>
            <tbody>{(spec.variants ?? []).map((x) => <tr key={x.file}><td className={TD}>{g(x)} <span className="font-mono text-[13px] text-[#666]">{x.file}</span></td><td className={TD + ' font-mono'}>{x.stdout}</td></tr>)}</tbody>
          </table>
        </div>
        <OpsChart labels={spec.meta.opLabels ?? {}} rows={opsRows(spec, algo, g)} />

        {spec.complexity && (
          <>
            <h3 id="ex-speed" className={H3}>얼마나 빨리 끝날까?</h3>
            <div className="mt-2 grid gap-1">{(spec.complexity.story ?? []).map((t, k) => <p key={k} className={P}>{t}</p>)}</div>
            <p className={'mt-4 ' + P}>코딩테스트는 보통 1초에 약 1억 번 계산할 수 있다고 봐요. 0.3초 안이면 ✓ 넉넉, 1초까지는 △ 아슬아슬, 넘으면 ✕ 초과예요.</p>
            {[spec.complexity.ntable?.sparse, spec.complexity.ntable?.dense].filter(Boolean).map((t, k) => (
              <SpeedChart key={k} title={t!.head[1] ?? '할 일'} rows={t!.rows} formulas={t!.formulas} />
            ))}
            {spec.complexity.ntable?.memo && <p className="mt-2 text-[13px] text-[#666]">{spec.complexity.ntable.memo}</p>}
          </>
        )}

        <h3 id="ex-run" className={H3}>코드는 실제로 돌려 봤어요</h3>
        <p className={'mt-2 ' + P}>위 표의 출력은 각 Java 를 이 컴퓨터에서 실행한 그대로예요. 그림의 마지막 장면과 같아요.</p>
        <pre className="mt-2 overflow-x-auto font-mono text-[13px] leading-5 text-[#767676]">{spec.java.jdk}</pre>

        <h3 id="ex-pit" className={H3}>자주 하는 실수</h3>
        <ul className={'mt-2 grid list-disc gap-1 pl-5 ' + P}>{e.pitfalls.map((x) => <li key={x}>{x}</li>)}</ul>
      </article>
    </div>
  )
}

/** 버전마다 마지막 장면의 연산 횟수 — 생성기를 끝까지 돌린 값(= Java 와 같은 순서로 센 값) */
function opsRows(spec: Spec, algo: string, name: (x: Variant) => string) {
  const def = REELS[algo]
  if (!def) return []
  return (spec.variants ?? []).map((x) => {
    let ops: Record<string, number | undefined> = {}
    try {
      const f = def.gen(x, spec) as { ops?: Record<string, number> }[]
      ops = f[f.length - 1]?.ops ?? {}
    } catch { /* 생성기가 못 도는 버전은 막대 없이 '안 셈' */ }
    return { name: name(x), file: x.file, ops }
  })
}

/** 정렬: 입력 3가지마다 비교·바꿈 횟수(장면을 끝까지 돌려 센 값) */
function InputTable({ spec, algo }: { spec: Spec; algo: string }) {
  const rows = (spec.variants ?? []).map((x) => {
    const f = genSortFrames(algo as SortKind, parseArray(x.src), x.src)
    return { x, ops: f[f.length - 1].ops }
  })
  const labels = spec.meta.opLabels ?? {}
  return (
    <div className="mt-3 overflow-x-auto">
      <table className="w-full min-w-[560px] border-collapse">
        <thead><tr><th className={TH}>입력</th><th className={TH}>처음 배열</th>{Object.values(labels).map((l) => <th key={l} className={TH + ' whitespace-nowrap'}>{l}</th>)}<th className={TH}>이 입력에서는</th></tr></thead>
        <tbody>
          {rows.map(({ x, ops }) => (
            <tr key={x.struct}>
              <td className={TD + ' whitespace-nowrap'}>{spec.inputs?.find((o) => o.key === x.struct)?.tab ?? x.label}</td>
              <td className={TD + ' font-mono text-[13px] whitespace-nowrap'}>{parseArray(x.src).join(' ')}</td>
              {Object.keys(labels).map((k) => <td key={k} className={TD + ' font-mono'}>{ops[k] ?? 0}</td>)}
              <td className={TD + ' text-[13px]'}>{spec.inputs?.find((o) => o.key === x.struct)?.note ?? ''}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function ReasonCard({ p, open }: { p: Problem; open: boolean }) {
  const r = p.reason!
  const src = (p.java ?? '').split('\n')
  return (
    <details open={open} className="group rounded-lg border border-[#e5e5e5] bg-white px-4 py-3">
      <summary className="flex cursor-pointer list-none flex-wrap items-baseline gap-x-3 gap-y-1">
        <span className="font-mono text-[13px] text-[#666]">{p.site} {p.num}</span>
        <span className="text-[15px] font-semibold text-[#272727]">{p.title}</span>
        <span className="min-w-0 text-[13px] text-[#666]">{r.clues.slice(0, 3).map((c) => `“${c.said}”`).join(' · ')}</span>
        <span aria-hidden className="ml-auto text-[13px] text-[#767676] group-open:rotate-90">›</span>
      </summary>
      <div className="mt-3 grid min-w-0 gap-4">
        <div>
          <p className="text-[13px] font-semibold text-[#3c377a]">① 문제에 이런 말이 나와요</p>
          <ol className="mt-2 grid gap-2">
            {r.clues.map((c, i) => (
              <li key={i} className="grid gap-x-3 gap-y-0.5 sm:grid-cols-[minmax(0,240px)_minmax(0,1fr)]">
                <span className="text-[15px] font-semibold text-[#272727] [word-break:keep-all]">“{c.said}”</span>
                <span className={P}>→ {c.means}</span>
              </li>
            ))}
          </ol>
        </div>
        {r.notThis && r.notThis.length > 0 && (
          <div>
            <p className="text-[13px] font-semibold text-[#3c377a]">② 그래서 이 방법들은 안 돼요</p>
            <ul className="mt-2 grid gap-1.5">
              {r.notThis.map((n) => (
                <li key={n.algo} className="grid gap-x-3 sm:grid-cols-[minmax(0,240px)_minmax(0,1fr)]">
                  <span className="text-[15px] text-[#666] line-through decoration-[#c4c4c4]">{n.algo}</span>
                  <span className={P}>{n.why}</span>
                </li>
              ))}
            </ul>
          </div>
        )}
        <div>
          <p className="text-[13px] font-semibold text-[#3c377a]">③ 그래서 이렇게 풀었어요</p>
          <p className={'mt-2 border-l-[3px] border-[#1b7a44] pl-3 ' + P}>{r.so}</p>
        </div>
        {r.map && r.map.length > 0 && src.length > 1 && (
          <div className="min-w-0">
            <p className="text-[13px] font-semibold text-[#3c377a]">④ 그 말을 풀이의 이 줄이 처리해요</p>
            <div className="mt-2 grid gap-2">
              {r.map.map((m) => (
                <div key={m.clue} className="grid min-w-0 gap-x-3 gap-y-1 sm:grid-cols-[minmax(0,240px)_minmax(0,1fr)]">
                  <span className={P}>{m.clue}</span>
                  <pre className="min-w-0 whitespace-pre-wrap break-words rounded-md bg-[#f7f7f7] px-3 py-1.5 font-mono text-[13px] leading-5 text-[#272727]">
                    {src.slice(m.lines[0] - 1, m.lines[1]).map((l, k) => <div key={k} className="grid grid-cols-[28px_minmax(0,1fr)]"><span className="pr-2 text-right text-[#767676] select-none">{m.lines[0] + k}</span>{l.replace(/^\s+/, (w) => w.slice(Math.min(w.length, leadOf(src, m.lines))))}</div>)}
                  </pre>
                </div>
              ))}
            </div>
            <p className="mt-2 text-[13px] text-[#666]">줄 번호는 아래 '대표 문제 깊게 보기' 의 Java 풀이 줄 번호와 같아요.</p>
          </div>
        )}
      </div>
    </details>
  )
}

/** 보여 줄 줄들의 공통 들여쓰기 — 깊이 들어간 코드도 왼쪽에 붙여 보인다 */
function leadOf(src: string[], [a, b]: [number, number]) {
  return Math.min(...src.slice(a - 1, b).filter((l) => l.trim()).map((l) => l.length - l.trimStart().length))
}

function ProblemRow({ p, isSort, labels }: { p: Problem; isSort: boolean; labels?: [string, string] }) {
  const rows: [string, string][] = [
    ['한 줄 요약', p.summary], ['문제 속 신호', p.signal], [labels?.[0] ?? (isSort ? '정렬로 보면' : '그래프로 보면'), p.graph], [labels?.[1] ?? (isSort ? '필요한 배열' : '도장(방문) 모양'), p.state],
    ['크기 계산', p.size], ['위 코드에서 바꿀 곳', p.changes],
  ]
  return (
    <details className="group py-3">
      <summary className="flex cursor-pointer list-none flex-wrap items-baseline gap-x-3 gap-y-1">
        <span className="font-mono text-[13px] text-[#666]">{p.site} {p.num}</span>
        <span className="text-[15px] font-semibold text-[#272727]">{p.title}</span>
        <span className="text-[13px] text-[#3c377a]">{p.type}</span>
        <span className="ml-auto text-[13px] text-[#666]">{p.limit} · {p.stat}</span>
        <span aria-hidden className="text-[13px] text-[#767676] group-open:rotate-90">›</span>
      </summary>
      <div className="mt-3 grid gap-3 pl-1">
        <dl className="grid gap-x-4 gap-y-2 sm:grid-cols-[140px_minmax(0,1fr)]">
          {rows.filter(([, v]) => v).map(([k, v]) => <div key={k} className="contents"><dt className="text-[13px] text-[#666]">{k}</dt><dd className={P}>{v}</dd></div>)}
          <dt className="text-[13px] text-[#666]">자주 틀리는 곳</dt>
          <dd><ul className={'grid list-disc gap-1 pl-5 ' + P}>{p.traps.map((t) => <li key={t}>{t}</li>)}</ul></dd>
        </dl>
        {p.java && (
          <details>
            <summary className="cursor-pointer text-[13px] text-[#3c377a]">Java 풀이 보기{p.javaCheck ? ` · ${p.javaCheck}` : ''}</summary>
            <pre className="mt-2 overflow-x-auto rounded-md bg-[#f7f7f7] p-3 font-mono text-[13px] leading-5 text-[#272727]">{p.java.split('\n').map((l, k) => <div key={k}><span className="mr-3 inline-block w-6 text-right text-[#767676] select-none">{k + 1}</span>{l}</div>)}</pre>
          </details>
        )}
        <p className="text-[13px] text-[#666]">원문: <a href={p.url} target="_blank" rel="noreferrer" className="text-[#3c377a] underline underline-offset-2">{p.url.replace(/^https:\/\/(www\.)?/, '')}</a>{p.source && ` · 출처 ${p.source}`}</p>
      </div>
    </details>
  )
}
