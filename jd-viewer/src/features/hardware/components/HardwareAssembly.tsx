import { Suspense, lazy, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import {
  RES_LABEL,
  SPEC_COLUMNS,
  buildTotal,
  checkBuild,
  conflictsOf,
  estimateFps,
  fmtSpec,
  fpsWord,
  priceOf,
  useModels,
  won,
  type Build,
  type Category,
  type HwData,
  type UseDef,
  type Qty,
} from '../utils/hardware'
import { TABLE_ORDER, dimsOf, fitIssues, perfScore, powerOf, repModel, sceneOf, type Fit, type ModelsByCat, type Scene } from '../utils/assembly'
import { AssemblyStage } from './HardwareStage'

// 실물 3D(three.js)는 이 화면에서만 받는다 — 받는 동안·WebGL 이 없을 때는 상자 모형
const AssemblyStage3D = lazy(() => import('./HardwareStage3D'))
const PartView3D = lazy(() => import('./HardwarePartView3D'))
import { BuyRow } from './HardwareBuy'
import { OfficialImage } from './OfficialImage'
import { useRenders } from '../utils/renders'

const VIEW_LABEL: Record<string, string> = { hero: '대표', side: '옆', detail: '가까이', top: '위' }
import { onLinkClick } from '../../../utils/navigation'
import { paths } from '../../../utils/urls'
import { pressable } from '../../../utils/pressable'

// 조립 화면의 위쪽 — 3D 미리보기 + 오른쪽 칸 + '내 조합' 표(Penpot 「PC 조립 · 3D 개선안」).
//
//   기본      오른쪽 = 합계(검은 칸) · 예상 성능 · 예상 소비 전력
//   부품 선택  3D 이름표나 표의 줄을 누르면 오른쪽이 그 부품 칸이 된다 — 실제 크기·주요 사양·호환
//   보는 중    다른 후보를 누르면 3D 에 먼저 넣어 본다(아직 안 담음). 성능·FPS·전력·합계가 전→후로 바뀐다
//   호환 불가  담기 전에 막는다 — 무엇이 몇 mm 넘치는지, 이 조합에 맞는 다른 후보
//
// 크기는 대표 제품(다나와 인기순이 가장 앞인 매물의 제품)의 공식 치수다(utils/assembly.ts 머리말).

const ICON: Record<Category, string> = { case: '🗄', mainboard: '▦', cpu: '◼', cooler: '❄', ram: '▮', gpu: '▬', ssd: '▭', hdd: '◫', psu: '⚡' }

function useBuildModels(data: HwData, build: Build, previewId: string | null): { models: ModelsByCat; preview: ReturnType<typeof repModel> } {
  // 훅은 같은 순서로 불러야 한다 — 분류 순서가 고정이라 이렇게 풀어 쓴다
  const lists = {
    case: useModels(build.case ?? ''),
    mainboard: useModels(build.mainboard ?? ''),
    cpu: useModels(build.cpu ?? ''),
    cooler: useModels(build.cooler ?? ''),
    ram: useModels(build.ram ?? ''),
    gpu: useModels(build.gpu ?? ''),
    ssd: useModels(build.ssd ?? ''),
    hdd: useModels(build.hdd ?? ''),
    psu: useModels(build.psu ?? ''),
  } as const
  const previewList = useModels(previewId ?? '')
  const byId = useMemo(() => new Map(data.parts.map((p) => [p.id, p])), [data.parts])
  const models: ModelsByCat = {}
  for (const c of TABLE_ORDER) models[c] = repModel(build[c] ? byId.get(build[c]!) : undefined, lists[c], data)
  const preview = previewId ? repModel(byId.get(previewId), previewList, data) : null
  return { models, preview }
}

/** 3D 무대만 — 조립 시안(인벤토리)이 같은 3D 를 쓴다. preview 를 주면 그 부품을 focus 칸에 먼저 넣어 본다 */
export function BuildStage({
  data,
  build,
  focus,
  preview,
  onPick,
  topLeft,
  banner,
  height = 440,
  qty,
}: {
  data: HwData
  build: Build
  focus: Category | null
  preview: string | null
  onPick: (c: Category) => void
  topLeft?: ReactNode
  banner?: ReactNode
  height?: number
  /** 같은 부품 개수 — 그래픽카드 장수(AI PC)·HDD 개수(NAS·서버) */
  qty?: Qty
}) {
  const catName = (c: Category) => data.categories.find((d) => d.key === c)?.name ?? c
  const { models, preview: previewModel } = useBuildModels(data, build, preview)
  const live: ModelsByCat = focus && preview ? { ...models, [focus]: previewModel } : models
  const scene = sceneOf({ build, parts: data.parts, models: live, focus, preview, catName, qty })
  return (
    <Suspense fallback={<AssemblyStage scene={scene} onPick={onPick} topLeft={topLeft} banner={banner} height={height} />}>
      <AssemblyStage3D scene={scene} onPick={onPick} topLeft={topLeft} banner={banner} height={height} />
    </Suspense>
  )
}

export function Assembly({
  data,
  use,
  build,
  required,
  onBuild,
  totalExtra,
}: {
  data: HwData
  use: UseDef
  build: Build
  required: Category[]
  onBuild: (b: Build) => void
  /** 검은 합계 칸 아래쪽 — 예산 대비·한 단계 위 */
  totalExtra?: ReactNode
}) {
  const [focus, setFocus] = useState<Category | null>(null)
  const [preview, setPreview] = useState<string | null>(null)
  const byId = useMemo(() => new Map(data.parts.map((p) => [p.id, p])), [data.parts])
  const catName = (c: Category) => data.categories.find((d) => d.key === c)?.name ?? c
  const { models, preview: previewModel } = useBuildModels(data, build, preview)
  const live: ModelsByCat = focus && preview ? { ...models, [focus]: previewModel } : models
  const cand: Build = focus && preview ? { ...build, [focus]: preview } : build

  const scene = sceneOf({ build, parts: data.parts, models: live, focus, preview, catName })
  const fits = fitIssues(build, data.parts, models)
  const candFits = fitIssues(cand, data.parts, live)
  const checks = checkBuild(build, data.parts)

  const pick = (c: Category) => {
    setFocus(c)
    setPreview(null)
  }
  const close = () => {
    setFocus(null)
    setPreview(null)
  }
  const commit = () => {
    if (!focus || !preview) return
    onBuild({ ...build, [focus]: preview })
    setPreview(null)
  }

  const shown = TABLE_ORDER.filter((c) => c !== 'hdd' || build.hdd || (focus === 'hdd' && preview))
  const filled = required.filter((c) => build[c]).length
  const empties = required.filter((c) => !build[c])

  const score = perfScore(build, use, data)
  const candScore = perfScore(cand, use, data)
  const total = buildTotal(build, data.parts, data.prices).total
  const candTotal = buildTotal(cand, data.parts, data.prices).total

  const previewPart = preview ? byId.get(preview) : undefined
  const previewErrors = focus && preview ? errorsFor(focus, preview, build, data, candFits) : []
  const previewBad = previewErrors.length > 0

  const topLeft = focus ? (
    <>
      <span className="inline-flex items-center h-7 rounded-full bg-(--color-accent) px-3 text-[12px] font-bold text-white">
        {previewBad ? '✕ 호환 불가' : `${catName(focus)} 선택됨`}
      </span>
      <button type="button" onClick={close} className="inline-flex items-center h-7 rounded-full bg-white/90 px-3 text-[12px] font-bold text-[#474747] shadow-sm hover:text-text">
        ← 전체 조립 보기
      </button>
    </>
  ) : (
    <span className="inline-flex items-center h-7 rounded-full bg-white/90 px-3 text-[12px] font-bold text-[#474747] shadow-sm">3D 미리보기 · 조립 상태</span>
  )
  const banner =
    focus && previewPart && !previewBad ? (
      <span className="inline-flex items-center h-9 rounded-full bg-[#272727] px-4 text-[13px] font-bold text-white shadow">
        ✓ {catName(focus)}를 넣어 봤어요 · 성능 {fmtDelta(candScore - score)} · 합계 {won(candTotal)}
      </span>
    ) : null

  return (
    <div className="flex flex-col gap-4">
      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_360px] items-start">
        <Suspense fallback={<AssemblyStage scene={scene} onPick={pick} topLeft={topLeft} banner={banner} height={560} />}>
          <AssemblyStage3D scene={scene} onPick={pick} topLeft={topLeft} banner={banner} />
        </Suspense>
        <div className="flex flex-col gap-3" data-nosnippet>
          {focus ? (
            <PartPanel
              data={data}
              use={use}
              cat={focus}
              build={build}
              preview={preview}
              models={live}
              scene={scene}
              errors={previewErrors}
              onPreview={(id) => setPreview(id === build[focus] ? null : id)}
              onCommit={commit}
              onRemove={required.includes(focus) ? undefined : () => (onBuild({ ...build, [focus]: undefined }), close())}
            />
          ) : (
            <>
              <div className="rounded-[22px] bg-[#272727] px-6 py-5 text-white">
                <div className="text-[13px] text-[#bbb]">부품 조합 합계</div>
                <div className="mt-1 text-[34px] font-bold leading-[44px] tracking-[-0.8px] tabular-nums">{won(total)}</div>
                <div className="mt-1 text-[13px] text-[#ddd]">
                  {filled} / {required.length} 부품
                  {empties.length > 0 && (
                    <>
                      {' '}
                      · <b className="text-[#ff9a9a]">{empties.map(catName).join('·')}</b>가 비어 있어요
                    </>
                  )}
                </div>
                {empties.length > 0 && (
                  <button type="button" onClick={() => pick(empties[0])} className="mt-3 inline-flex items-center h-8 rounded-full bg-(--color-accent) px-4 text-[13px] font-bold">
                    {catName(empties[0])} 고르기 →
                  </button>
                )}
                {totalExtra && <div className="mt-3 flex flex-col gap-2">{totalExtra}</div>}
              </div>
              <PerfCard data={data} use={use} build={build} />
              <PowerCard data={data} build={build} />
            </>
          )}
        </div>
      </div>

      {/* 내 조합 */}
      <section className="rounded-[22px] border border-[#e2e8ec] bg-white px-5 sm:px-7 pt-5 pb-3">
        <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
          <h3 className="text-[19px] font-bold text-[#272727]">내 조합</h3>
          <span className="text-[13px] text-[#777]">
            부품 {filled} / {required.length} · 행을 누르면 3D 에서 그 부품을 보여 줘요
          </span>
          <span className="ml-auto text-[19px] font-bold text-[#272727] tabular-nums" data-nosnippet>
            합계 {won(focus && preview && !previewBad ? candTotal : total)}
          </span>
        </div>
        <div className="mt-3 overflow-x-auto">
          <table className="w-full min-w-[640px] text-left">
            <thead>
              <tr className="text-[12px] text-[#888] border-b border-[#eef1f3]">
                <th className="py-2 font-medium">부품</th>
                <th className="py-2 font-medium">상세 크기</th>
                <th className="py-2 font-medium text-right">가격</th>
                <th className="py-2 pl-6 font-medium">호환</th>
              </tr>
            </thead>
            <tbody data-nosnippet>
              {shown.map((c) => row(c))}
            </tbody>
          </table>
        </div>
        <p className="mt-2 mb-2 text-[12px] leading-[18px] text-[#999]">
          ※ 크기는 대표 제품(다나와 인기순 1위 매물)의 공식 치수예요. <b className="font-medium text-[#777]">보통 크기</b>는 제품 치수를 아직 못 찾아 규격·급의
          보통 값으로 그린 것이에요. 3D 는 그 치수로 세운 상자 모형이라 실제 모양·색과 달라요.
        </p>
      </section>

      {fits.length > 0 && (
        <section>
          <h3 className="text-[17px] font-bold text-[#272727]">담기 전에 걸리는 곳</h3>
          <div className="mt-3 grid gap-3 md:grid-cols-3">
            {fits.map((f) => (
              <FitCard key={f.key} f={f} onFix={() => pick(f.cats[0])} />
            ))}
          </div>
        </section>
      )}
    </div>
  )

  function row(c: Category) {
    const isPreview = focus === c && !!preview
    const id = isPreview ? preview! : build[c]
    const p = id ? byId.get(id) : undefined
    const req = required.includes(c)
    const d = p ? dimsOf(c, p, (isPreview ? live : models)[c] ?? null, { case: byId.get(cand.case ?? '') }) : null
    const pr = p ? priceOf(p, data.prices) : null
    const rowErr = isPreview
      ? previewErrors
      : p && c !== 'case'
        ? [...checks.filter((k) => k.level === 'error' && k.cats.includes(c)).map((k) => k.text), ...fits.filter((f) => f.cats.includes(c)).map((f) => f.text)]
        : []
    const caseNote = c === 'case' && p ? (isPreview ? candFits : fits).map((f) => `${f.title.replace(/ .*/, '')} 허용 ${f.limit} mm`)[0] : null
    const tone = !p ? (req ? 'bg-[#fff5f5]' : '') : isPreview ? (rowErr.length ? 'bg-[#fff5f5]' : 'bg-[#effaf3]') : rowErr.length ? 'bg-[#fff5f5]' : focus === c ? 'bg-[#f7f9fa]' : ''
    return (
      <tr key={c} onClick={() => pick(c)} {...pressable(() => pick(c), { row: true })} className={'ix-row cursor-pointer border-b border-[#eef1f3] last:border-0 ' + tone}>
        <td className="py-2.5 pr-3">
          <div className="flex items-center gap-3 min-w-0">
            <span
              className={
                'grid place-items-center w-10 h-10 shrink-0 rounded-[10px] text-[16px] ' + (p ? 'bg-[#f1f4f8] text-[#474747]' : 'border-2 border-dashed border-(--color-accent) text-(--color-accent)')
              }
              aria-hidden
            >
              {p ? ICON[c] : '+'}
            </span>
            <div className="min-w-0">
              <div className="text-[12px] text-[#888]">
                {catName(c)}
                {caseNote && <span className="ml-1 text-(--color-accent)">— {caseNote}</span>}
                {isPreview && <span className="ml-1 text-(--color-accent)">— 누른 부품</span>}
              </div>
              <div className={'text-[14px] font-bold truncate ' + (p ? 'text-[#272727]' : 'text-(--color-accent)')}>
                {p ? `${p.name}${c === 'ram' ? ' × 2' : ''}${isPreview && !rowErr.length ? ' (보는 중)' : ''}` : req ? `비어 있음 — ${catName(c)}를 골라 주세요` : '없음'}
              </div>
            </div>
          </div>
        </td>
        <td className="py-2.5 pr-3 text-[13px] text-[#474747] whitespace-nowrap">
          {d ? d.text : '—'}
          {d?.est && <span className="ml-1 text-[11px] text-[#aaa]">보통 크기</span>}
        </td>
        <td className="py-2.5 text-right text-[14px] font-bold text-[#272727] tabular-nums whitespace-nowrap">{pr != null ? won(pr * (c === 'ram' ? 2 : 1)) : '—'}</td>
        <td className="py-2.5 pl-6 whitespace-nowrap">
          {!p ? (
            req ? (
              <Badge tone="add">+ 담기 필요</Badge>
            ) : (
              <span className="text-[12px] text-[#aaa]">—</span>
            )
          ) : rowErr.length ? (
            <Badge tone="bad" title={rowErr.join('\n')}>
              ✕ 호환 불가
            </Badge>
          ) : isPreview ? (
            <Badge tone="new">보는 중 · 아직 안 담음</Badge>
          ) : (
            <Badge tone="ok">✓ 호환</Badge>
          )}
        </td>
      </tr>
    )
  }
}

/** 후보를 이 분류에 넣으면 생기는 '안 된다' — 급 단위 검사 + 제품 치수로 잰 충돌 */
function errorsFor(cat: Category, id: string, build: Build, data: HwData, fits: Fit[]): string[] {
  return [...conflictsOf(cat, id, build, data.parts), ...fits.filter((f) => f.cats.includes(cat)).map((f) => `${f.text} — ${f.detail}`)]
}

const fmtDelta = (d: number) => (d > 0 ? `+${d}` : d < 0 ? `${d}` : '±0')

function Badge({ tone, title, children }: { tone: 'ok' | 'bad' | 'add' | 'new'; title?: string; children: ReactNode }) {
  const cls = {
    ok: 'bg-[#e9f7ee] text-[#1e8a3c]',
    bad: 'bg-(--color-accent) text-white',
    add: 'border border-(--color-accent) text-(--color-accent) bg-white',
    new: 'bg-(--color-accent) text-white',
  }[tone]
  return (
    <span title={title} className={'inline-flex items-center h-7 rounded-full px-3 text-[12px] font-bold ' + cls}>
      {children}
    </span>
  )
}

const GAMES = ['pubg', 'cyberpunk', 'valorant']

function gameRows(data: HwData, use: UseDef, build: Build) {
  const m = new Map(data.parts.map((p) => [p.id, p]))
  const gpu = build.gpu ? m.get(build.gpu) : undefined
  const cpu = build.cpu ? m.get(build.cpu) : undefined
  return GAMES.map((k) => data.bench.games.find((g) => g.key === k))
    .filter((g): g is HwData['bench']['games'][number] => !!g)
    .map((g) => ({ g, fps: gpu ? estimateFps(g, use.res, gpu, cpu ?? null).fps : null }))
}

function PerfCard({ data, use, build }: { data: HwData; use: UseDef; build: Build }) {
  const score = perfScore(build, use, data)
  const rows = gameRows(data, use, build)
  const worst = rows.find((r) => r.fps != null && fpsWord(r.fps).tone === 'bad')
  return (
    <div className="rounded-[22px] border border-[#e2e8ec] bg-white px-6 py-5">
      <div className="flex items-start">
        <h3 className="text-[15px] font-bold text-[#272727]">예상 성능</h3>
        <div className="ml-auto text-right">
          <span className="text-[30px] font-bold leading-8 text-[#272727] tabular-nums">{score}</span>
          <div className="text-[11px] text-[#999]">/ 100점</div>
        </div>
      </div>
      <div className="mt-2 h-2 rounded bg-[#f1f4f8]">
        <div className="h-2 rounded bg-(--color-accent)" style={{ width: `${score}%` }} />
      </div>
      <p className="mt-2 text-[12px] leading-[18px] text-[#777]">
        {!build.gpu
          ? '그래픽카드가 비어 있어요 — 게임·AI 숫자는 그래픽카드를 고르면 나와요.'
          : worst
            ? `${worst.g.name}는 ${RES_LABEL[use.res]} 에서 끊겨요 — 그래픽카드 급을 올리면 좋아져요.`
            : `${use.name} 용도의 가중치로 섞은 점수예요. 가장 빠른 부품 조합이 100점이에요.`}
      </p>
      <ul className="mt-2">
        {rows.map(({ g, fps }) => (
          <li key={g.key} className="flex items-center h-11 border-b border-[#eef1f3] last:border-0">
            <div className="min-w-0">
              <div className="text-[13px] font-bold text-[#272727] truncate">{g.name}</div>
              <div className="text-[11px] text-[#999]">
                {RES_LABEL[use.res]} · {g.preset}
              </div>
            </div>
            <span className={'ml-auto text-[15px] font-bold tabular-nums ' + (fps == null ? 'text-[#bbb]' : fpsWord(fps).tone === 'bad' ? 'text-(--color-accent)' : 'text-[#272727]')}>
              {fps == null ? '—' : `${fps} fps`}
            </span>
          </li>
        ))}
      </ul>
    </div>
  )
}

function PowerBar({ need, psu, before }: { need: number; psu: number | null; before?: number }) {
  const cap = Math.max(psu ?? need * 1.3, need)
  return (
    <div className="mt-2 relative h-2 rounded bg-[#f1f4f8]">
      {before != null && <div className="absolute inset-y-0 left-0 rounded bg-[#c9d1d8]" style={{ width: `${(Math.min(before, need) / cap) * 100}%` }} />}
      <div className={'absolute inset-y-0 rounded ' + (psu != null && need > psu ? 'bg-(--color-accent)' : 'bg-[#272727]')} style={{ left: `${before != null ? (Math.min(before, need) / cap) * 100 : 0}%`, width: `${((need - (before != null ? Math.min(before, need) : 0)) / cap) * 100}%` }} />
    </div>
  )
}

function PowerCard({ data, build }: { data: HwData; build: Build }) {
  const { need, psu } = powerOf(build, data.parts)
  return (
    <div className="rounded-[22px] border border-[#e2e8ec] bg-white px-6 py-5">
      <div className="flex items-baseline">
        <h3 className="text-[15px] font-bold text-[#272727]">예상 소비 전력</h3>
        <span className="ml-auto text-[14px] font-bold tabular-nums text-[#272727]">
          {need} W {psu != null && <span className="text-[#999] font-medium">/ {psu} W</span>}
        </span>
      </div>
      <PowerBar need={need} psu={psu} />
      <p className="mt-2 text-[12px] leading-[18px] text-[#777]">💡 3D 에서 부품을 누르면 그 부품의 크기·사양이 바로 보여요.</p>
    </div>
  )
}

function FitCard({ f, onFix }: { f: Fit; onFix: () => void }) {
  return (
    <div className="rounded-[18px] border border-[#ffd6d6] bg-[#fff5f5] px-5 py-4">
      <span className="inline-flex items-center h-6 rounded-full bg-white px-2.5 text-[12px] font-bold text-(--color-accent)">✕ {f.title}</span>
      <div className="mt-2 text-[14px] font-bold text-[#272727]">{f.text}</div>
      <p className="mt-1 text-[12px] leading-[18px] text-[#666]">{f.detail}</p>
      <button type="button" onClick={onFix} className="mt-2 text-left text-[12px] font-bold text-[#1e8a3c] hover:underline">
        해결 · {f.fix} →
      </button>
    </div>
  )
}

// ── 부품 칸 ──────────────────────────────────────────────────────────

function PartPanel({
  data,
  use,
  cat,
  build,
  preview,
  models,
  scene,
  errors,
  onPreview,
  onCommit,
  onRemove,
}: {
  data: HwData
  use: UseDef
  cat: Category
  build: Build
  preview: string | null
  models: ModelsByCat
  scene: Scene
  errors: string[]
  onPreview: (id: string) => void
  onCommit: () => void
  onRemove?: () => void
}) {
  const byId = new Map(data.parts.map((p) => [p.id, p]))
  const catName = data.categories.find((d) => d.key === cat)?.name ?? cat
  const id = preview ?? build[cat]
  const part = id ? byId.get(id) : undefined
  const cand: Build = preview ? { ...build, [cat]: preview } : build
  const bad = errors.length > 0
  const csPart = cand.case ? byId.get(cand.case) : undefined
  const d = part ? dimsOf(cat, part, models[cat] ?? null, { case: csPart }) : null
  const price = part ? priceOf(part, data.prices) : null
  const okChecks = part ? checkBuild(cand, data.parts).filter((c) => c.level === 'ok' && c.cats.includes(cat)) : []

  const options = data.parts
    .filter((p) => p.category === cat)
    .map((p) => ({ p, why: conflictsOf(cat, p.id, build, data.parts), price: priceOf(p, data.prices) }))
    .sort((a, b) => (a.why.length ? 1 : 0) - (b.why.length ? 1 : 0) || (a.price ?? Infinity) - (b.price ?? Infinity))
  const alts = bad
    ? options
        .filter((o) => !o.why.length && o.p.id !== id)
        .sort((a, b) => Math.abs((a.price ?? 0) - (price ?? 0)) - Math.abs((b.price ?? 0) - (price ?? 0)))
        .slice(0, 3)
    : []

  // 크기를 케이스 한도와 견준다 — 그래픽카드 길이·쿨러 높이
  const limit =
    csPart && d
      ? cat === 'gpu'
        ? { have: d.a, max: Number(models.case?.specs.max_gpu_mm ?? csPart.specs.max_gpu_mm), what: '길이', unit: '케이스 허용' }
        : cat === 'cooler' && !part?.specs.radiator_mm
          ? { have: d.b, max: Number(models.case?.specs.max_cooler_mm ?? csPart.specs.max_cooler_mm), what: '높이', unit: '케이스 허용' }
          : null
      : null

  const before = { score: perfScore(build, use, data), rows: gameRows(data, use, build), power: powerOf(build, data.parts), total: buildTotal(build, data.parts, data.prices).total }
  const after = { score: perfScore(cand, use, data), rows: gameRows(data, use, cand), power: powerOf(cand, data.parts), total: buildTotal(cand, data.parts, data.prices).total }
  const gpuPsu = cat === 'gpu' && part ? Number(part.specs.psu_w) || null : null

  return (
    <>
      <div className={'rounded-[22px] border bg-white px-6 py-5 ' + (bad ? 'border-(--color-accent)' : 'border-[#e2e8ec]')}>
        <div className="flex flex-wrap items-center gap-2">
          <span className="inline-flex items-center h-6 rounded-full bg-[#f1f4f8] px-2.5 text-[12px] font-bold text-[#474747]">{catName}</span>
          {part &&
            (bad ? (
              <span className="inline-flex items-center h-6 rounded-full bg-(--color-accent) px-2.5 text-[12px] font-bold text-white">⚠ 호환 불가</span>
            ) : (
              <span className="inline-flex items-center h-6 rounded-full bg-[#e9f7ee] px-2.5 text-[12px] font-bold text-[#1e8a3c]">✓ 지금 조합에 맞아요</span>
            ))}
        </div>
        {bad && <div className="mt-3 text-[16px] font-bold text-(--color-accent)">이 {catName}는 지금 조합에 못 넣어요</div>}
        {part ? (
          <>
            <div className="mt-2 text-[19px] font-bold leading-[26px] text-[#272727]">{part.name}</div>
            <div className="text-[12px] text-[#888]">{models[cat]?.name ? `대표 제품 ${models[cat]!.name}` : part.maker}</div>
            <div className="mt-2 flex items-baseline gap-2">
              <span className="text-[24px] font-bold text-(--color-accent) tabular-nums">{price != null ? won(price * (cat === 'ram' ? 2 : 1)) : '가격 모름'}</span>
              {preview && <span className="ml-auto text-[12px] text-[#888] tabular-nums">담으면 합계 {won(after.total)}</span>}
            </div>
          </>
        ) : (
          <p className="mt-2 text-[14px] text-[#666]">아래에서 {catName}를 눌러 3D 에 먼저 넣어 보세요.</p>
        )}

        {part && <PhotoAnd3D scene={scene} cat={cat} image={models[cat]?.image ?? part.image ?? null} name={models[cat]?.name ?? part.name} page={models[cat]?.sources[0]?.url ?? part.sources[0]?.url} />}

        {d && (
          <div className="mt-4">
            <div className="text-[12px] font-bold text-[#888]">실제 크기</div>
            <div className="mt-1 text-[18px] font-bold text-[#272727] tabular-nums">{d.text}</div>
            {d.est && <div className="text-[11px] text-[#aaa]">제품 치수를 아직 못 찾아 보통 크기로 그렸어요</div>}
            {limit && Number.isFinite(limit.max) && limit.max > 0 && (
              <div className="mt-2">
                <div className="relative h-2.5 rounded bg-[#f1f4f8]">
                  <div
                    className={'absolute inset-y-0 left-0 rounded ' + (limit.have > limit.max ? 'bg-(--color-accent)' : 'bg-[#272727]')}
                    style={{ width: `${Math.min(100, (limit.have / Math.max(limit.have, limit.max)) * 100)}%` }}
                  />
                  <div className="absolute -top-1 -bottom-1 w-0.5 bg-(--color-accent)" style={{ left: `${(limit.max / Math.max(limit.have, limit.max)) * 100}%` }} />
                </div>
                <div className="mt-1 flex text-[11px] text-[#888] tabular-nums">
                  <span>
                    {limit.what} {Math.round(limit.have)} mm
                  </span>
                  <span className="ml-auto">
                    {limit.unit} {limit.max} mm{limit.have <= limit.max ? ` · 여유 ${Math.round(limit.max - limit.have)} mm` : ''}
                  </span>
                </div>
              </div>
            )}
          </div>
        )}

        {part && (
          <div className="mt-4">
            <div className="text-[12px] font-bold text-[#888]">주요 사양</div>
            <dl className="mt-1 grid grid-cols-[auto_minmax(0,1fr)] gap-x-4 gap-y-1 text-[13px]">
              {SPEC_COLUMNS[cat]
                .filter((s) => part.specs[s.key] != null)
                .slice(0, 5)
                .map((s) => (
                  <div key={s.key} className="contents">
                    <dt className="text-[#888]">{s.label}</dt>
                    <dd className="font-bold text-[#272727] truncate">{fmtSpec(part.specs[s.key] as string | number | boolean | null, s.unit)}</dd>
                  </div>
                ))}
            </dl>
          </div>
        )}

        {part && (
          <div className={'mt-4 rounded-[14px] px-4 py-3 text-[12px] leading-[18px] ' + (bad ? 'bg-[#fff5f5] text-[#c92a2a]' : 'bg-[#effaf3] text-[#1e6b35]')}>
            {bad ? (
              <ul className="flex flex-col gap-1">
                {errors.map((e) => (
                  <li key={e}>✕ {e}</li>
                ))}
              </ul>
            ) : (
              <>
                <div className="font-bold">✓ 지금 조합에 넣을 수 있어요</div>
                <ul className="mt-1 flex flex-col gap-0.5">
                  {okChecks.slice(0, 3).map((c) => (
                    <li key={c.text}>· {c.text}</li>
                  ))}
                  {limit && limit.have <= limit.max && (
                    <li>
                      · {catName} {limit.what} {Math.round(limit.have)} mm ≤ {limit.unit} {limit.max} mm
                    </li>
                  )}
                </ul>
              </>
            )}
          </div>
        )}

        {preview && (
          <div className="mt-4 flex gap-2">
            <button type="button" onClick={onCommit} disabled={bad} className="flex-1 h-11 rounded-[12px] bg-(--color-accent) text-[15px] font-bold text-white disabled:bg-[#e2e2e2] disabled:text-[#999]">
              {bad ? '담기 불가' : '담기'}
            </button>
            <a href={paths.hardwarePart(preview)} onClick={onLinkClick(paths.hardwarePart(preview))} className="h-11 px-4 inline-flex items-center rounded-[12px] border border-[#e2e2e2] text-[13px] font-bold text-[#474747]">
              부품 상세
            </a>
          </div>
        )}
        {preview && !bad && (
          <p className="mt-2 text-[12px] text-[#888] tabular-nums">
            담으면 예상 성능 {before.score} → {after.score} ({fmtDelta(after.score - before.score)})
          </p>
        )}
        {!preview && part && <BuyRow data={data} part={part} />}
        {!preview && part && onRemove && (
          <button type="button" onClick={onRemove} className="mt-2 text-[12px] text-[#999] hover:text-(--color-accent)">
            이 부품 빼기
          </button>
        )}
      </div>

      {bad && alts.length > 0 && (
        <div className="rounded-[22px] border border-[#e2e8ec] bg-white px-6 py-4">
          <h4 className="text-[14px] font-bold text-[#272727]">이 조합에 맞는 {catName}</h4>
          <ul className="mt-2">
            {alts.map((o) => (
              <li key={o.p.id}>
                <button type="button" onClick={() => onPreview(o.p.id)} className="w-full flex items-center gap-2 h-11 border-b border-[#eef1f3] last:border-0 text-left hover:bg-hover-bg">
                  <span className="min-w-0 flex-1 text-[13px] font-bold text-[#272727] truncate">{o.p.name}</span>
                  <span className="text-[13px] font-bold tabular-nums">{o.price != null ? won(o.price) : '—'}</span>
                  <span className="text-[11px] font-bold text-[#1e8a3c]">✓ 호환</span>
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}

      {preview && !bad && (
        <div className="rounded-[22px] border border-[#e2e8ec] bg-white px-6 py-5">
          <h4 className="text-[15px] font-bold text-[#272727]">예상 성능 변화</h4>
          <div className="text-[11px] text-[#999]">{part?.name}를 담았을 때 · 예상치</div>
          <div className="mt-3 flex items-center text-[14px]">
            <span className="font-bold text-[#272727]">종합 점수</span>
            <span className="ml-auto font-bold tabular-nums">
              {before.score} → {after.score}
            </span>
            <Delta d={after.score - before.score} />
          </div>
          <div className="mt-2 text-[12px] font-bold text-[#888]">예상 FPS</div>
          <ul>
            {after.rows.map((r, i) => {
              const b = before.rows[i]?.fps
              return (
                <li key={r.g.key} className="flex items-center h-9 text-[13px]">
                  <span className="min-w-0 truncate text-[#272727]">{r.g.name}</span>
                  <span className="ml-auto font-bold tabular-nums">
                    {b ?? '—'} → {r.fps ?? '—'} fps
                  </span>
                  <Delta d={r.fps != null ? r.fps - (b ?? 0) : 0} />
                </li>
              )
            })}
          </ul>
          <div className="mt-2 flex items-center text-[13px]">
            <span className="font-bold text-[#272727]">소비 전력 / 파워 용량</span>
            <span className="ml-auto font-bold tabular-nums">
              {after.power.need} W {after.power.psu != null && `/ ${after.power.psu} W`}
            </span>
          </div>
          <PowerBar need={after.power.need} psu={after.power.psu} before={before.power.need} />
          <div className="mt-1 text-[11px] text-[#888] tabular-nums">
            전 {before.power.need} W → 후 {after.power.need} W ({fmtDelta(after.power.need - before.power.need)} W)
            {after.power.psu != null && ` · 여유 ${after.power.psu - after.power.need} W`}
          </div>
          {gpuPsu && after.power.psu != null && (
            <div className={'mt-1 text-[12px] font-bold ' + (after.power.psu >= gpuPsu ? 'text-[#1e8a3c]' : 'text-(--color-accent)')}>
              {after.power.psu >= gpuPsu ? `✓ 권장 파워 ${gpuPsu} W 이상 — 그대로 써도 돼요` : `✕ 권장 파워 ${gpuPsu} W 보다 작아요 — 파워를 올려요`}
            </div>
          )}
          <div className="mt-3 rounded-[14px] bg-[#272727] px-4 py-3 text-white">
            <div className="text-[11px] text-[#bbb]">부품 조합 합계</div>
            <div className="flex items-baseline">
              <span className="text-[22px] font-bold tabular-nums">{won(after.total)}</span>
              <span className="ml-auto text-[13px] font-bold text-[#ff9a9a] tabular-nums">
                {after.total - before.total >= 0 ? '+' : '−'}
                {won(Math.abs(after.total - before.total))}
              </span>
            </div>
            <div className="text-[11px] text-[#bbb] tabular-nums">전 {won(before.total)}</div>
          </div>
        </div>
      )}

      <div className="rounded-[22px] border border-[#e2e8ec] bg-white px-6 py-4">
        <h4 className="text-[14px] font-bold text-[#272727]">{part ? `다른 ${catName} 넣어 보기` : `${catName} 고르기`}</h4>
        <p className="text-[11px] text-[#999]">누르면 3D 에 먼저 넣어 봐요 — '담기'를 눌러야 조합이 바뀌어요.</p>
        <ul className="mt-2 max-h-[280px] overflow-y-auto pr-1">
          {options.map((o) => {
            const on = o.p.id === id
            const cur = o.p.id === build[cat]
            return (
              <li key={o.p.id}>
                <button
                  type="button"
                  onClick={() => onPreview(o.p.id)}
                  className={'w-full flex items-center gap-2 min-h-10 py-1.5 border-b border-[#eef1f3] last:border-0 text-left hover:bg-hover-bg ' + (on ? 'bg-[#f7f9fa]' : '')}
                >
                  <span className={'min-w-0 flex-1 text-[13px] truncate ' + (o.why.length ? 'text-[#aaa]' : on ? 'font-bold text-(--color-accent)' : 'text-[#272727]')} title={o.why[0]}>
                    {o.why.length ? '✕ ' : ''}
                    {o.p.name}
                    {cur && <span className="ml-1 text-[11px] font-bold text-[#888]">· 지금</span>}
                  </span>
                  <span className="text-[12px] font-bold tabular-nums text-[#474747]">{o.price != null ? won(o.price * (cat === 'ram' ? 2 : 1)) : '—'}</span>
                </button>
              </li>
            )
          })}
        </ul>
      </div>
    </>
  )
}

function Delta({ d }: { d: number }) {
  if (!d) return <span className="ml-2 w-12" />
  return (
    <span className={'ml-2 inline-flex justify-center w-12 rounded-full text-[11px] font-bold tabular-nums ' + (d > 0 ? 'bg-[#e9f7ee] text-[#1e8a3c]' : 'bg-[#fff5f5] text-(--color-accent)')}>
      {fmtDelta(d)}
    </span>
  )
}

// 공식 사진 · 3D — 같은 제품을 2D(제조사 대표 사진)와 3D(공식 치수·사진에서 읽은 모양으로 깎은 모형)로 나란히 본다.
// 사진은 받아 두지 않고 제조사 주소에서 불러온다(출처를 단다). 사진이 없는 제품은 제품 스펙 레인(hw-models)이 대표 이미지를 채운다.
type View = 'both' | 'photo' | '3d' | 'render'
function PhotoAnd3D({ scene, cat, image, name, page }: { scene: Scene; cat: Category; image: { url: string; credit: string; page: string } | null; name: string; page?: string }) {
  const renders = useRenders()
  const slot = scene.slots[cat]
  const rkey = slot ? `${slot.part.id}/${slot.model?.id ?? '_class'}` : ''
  const render = renders?.parts[rkey]
  const [view, setView] = useState<View>('both')
  const tab = (v: View, label: string) => (
    <button
      key={v}
      type="button"
      aria-pressed={view === v}
      onClick={() => setView(v)}
      className={'h-6 px-2.5 rounded-md text-[11px] font-bold ' + (view === v ? 'bg-[#272727] text-white' : 'text-[#666] hover:text-text')}
    >
      {label}
    </button>
  )
  return (
    <div className="mt-4">
      <div className="flex items-center">
        <span className="text-[12px] font-bold text-[#888]">공식 사진 · 3D</span>
        <div className="ml-auto inline-flex gap-0.5 rounded-lg bg-[#f1f4f8] p-0.5">
          {tab('both', '나란히')}
          {tab('photo', '사진')}
          {tab('3d', '3D')}
          {render && tab('render', '실사')}
        </div>
      </div>
      <div className="mt-2 flex flex-col gap-2">
        {view === 'render' && render && <RenderGallery base={`/hardware/renders/parts/${rkey}`} views={render.views} turn={render.turn} alt={name} />}
        {view !== '3d' && view !== 'render' &&
          (image ? (
            <OfficialImage image={image} alt={name} className="w-full h-[180px] rounded-[14px] border border-[#eef1f3]" caption />
          ) : (
            <div className="h-[110px] rounded-[14px] border border-dashed border-[#d8dde2] grid place-items-center px-4 text-center text-[11px] leading-4 text-[#999]">
              공식 대표 사진을 아직 못 찾았어요
              {page && (
                <a href={page} target="_blank" rel="noreferrer" className="mt-1 font-bold text-[#666] hover:underline">
                  제조사 페이지에서 보기 ↗
                </a>
              )}
            </div>
          ))}
        {view !== 'photo' && view !== 'render' && (
          <Suspense fallback={<div className="h-[220px] rounded-[14px] bg-[#f1f4f8]" />}>
            <PartView3D scene={scene} cat={cat} height={220} />
          </Suspense>
        )}
      </div>
      <p className="mt-1 text-[11px] leading-4 text-[#999]">3D 는 공식 치수와 사진에서 읽은 모양(팬 수·커넥터 자리 등)으로 깎은 모형이에요 — 글자·로고는 그리지 않아요.</p>
    </div>
  )
}

/** 렌더 그림 여러 장 — 큰 그림 하나 + 작은 보기 단추 */
/**
 * 360° 돌려보기 — 블렌더가 대표 높이에서 한 바퀴 돌며 그린 실사 그림(turn/000.webp …)을 끄는 대로 넘긴다.
 * 실시간 3D 보다 사진에 가깝고, 돌리는 느낌은 같다. 8px 끌면 한 장(10°). 화살표 자판으로도 돈다.
 */
function TurnView({ base, n, alt, dark = false }: { base: string; n: number; alt: string; dark?: boolean }) {
  const [i, setI] = useState(0)
  const drag = useRef<{ x: number; i: number } | null>(null)
  const frame = (k: number) => `${base}/turn/${String(k).padStart(3, '0')}.webp`
  useEffect(() => {
    // 끌 때 빈 그림이 안 보이게 미리 받는다
    for (let k = 1; k < n; k++) new Image().src = frame(k)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [base, n])
  const turn = (d: number) => setI((x) => (((x + d) % n) + n) % n)
  return (
    <div
      role="slider"
      tabIndex={0}
      aria-label={`${alt} — 360° 돌려보기`}
      aria-valuemin={0}
      aria-valuemax={359}
      aria-valuenow={Math.round((i * 360) / n)}
      aria-valuetext={`${Math.round((i * 360) / n)}°`}
      onKeyDown={(e) => {
        if (e.key === 'ArrowLeft') turn(1)
        else if (e.key === 'ArrowRight') turn(-1)
      }}
      onPointerDown={(e) => {
        drag.current = { x: e.clientX, i }
        e.currentTarget.setPointerCapture(e.pointerId)
      }}
      onPointerMove={(e) => {
        const d = drag.current
        if (d) setI((((d.i - Math.round((e.clientX - d.x) / 8)) % n) + n) % n)
      }}
      onPointerUp={() => (drag.current = null)}
      onPointerCancel={() => (drag.current = null)}
      className="relative select-none touch-none cursor-grab active:cursor-grabbing outline-none focus-visible:ring-2 focus-visible:ring-(--color-accent) rounded-[14px]"
    >
      <img
        src={frame(i)}
        alt={`${alt} — 실사 렌더 ${Math.round((i * 360) / n)}°`}
        draggable={false}
        className={'w-full rounded-[14px] object-contain ' + (dark ? 'bg-[radial-gradient(ellipse_at_50%_40%,#2a1d3d_0%,#0d0a14_100%)]' : 'bg-[radial-gradient(ellipse_at_50%_35%,#ffffff_0%,#eceef1_100%)]')}
      />
      <span className="pointer-events-none absolute left-2 bottom-2 inline-flex items-center h-6 rounded-full bg-white/90 px-2.5 text-[11px] font-bold text-[#474747] shadow-sm">⟷ 끌어서 360° 돌려 보기</span>
    </div>
  )
}

function RenderGallery({ base, views, turn, alt, dark = false }: { base: string; views: string[]; turn?: number; alt: string; dark?: boolean }) {
  const [cur, setCur] = useState(views[0])
  const all = turn ? [...views, 'turn'] : views
  return (
    <div className="flex flex-col gap-1.5">
      {cur === 'turn' && turn ? (
        <TurnView base={base} n={turn} alt={alt} dark={dark} />
      ) : (
      <img
        src={`${base}/${cur}.webp`}
        alt={`${alt} — 실사 렌더(${VIEW_LABEL[cur.replace('-rgb', '')] ?? cur})`}
        loading="lazy"
        className={'w-full rounded-[14px] object-contain ' + (dark || cur.endsWith('-rgb') ? 'bg-[radial-gradient(ellipse_at_50%_40%,#2a1d3d_0%,#0d0a14_100%)]' : 'bg-[radial-gradient(ellipse_at_50%_35%,#ffffff_0%,#eceef1_100%)]')}
      />
      )}
      <div className="flex flex-wrap gap-1">
        {all.map((v) => (
          <button
            key={v}
            type="button"
            aria-pressed={cur === v}
            onClick={() => setCur(v)}
            className={'h-6 px-2 rounded-md text-[11px] font-bold ' + (cur === v ? 'bg-[#272727] text-white' : 'bg-[#f1f4f8] text-[#666] hover:text-text')}
          >
            {v === 'turn' ? '360°' : v.endsWith('-rgb') ? 'RGB 켬' : (VIEW_LABEL[v] ?? v)}
          </button>
        ))}
      </div>
    </div>
  )
}

