import { useState, type ReactNode } from 'react'
import {
  RES_LABEL,
  TIER_COLOR,
  buildTotal,
  checkBuild,
  hddWatts,
  planKind,
  usedOf,
  isWorkstation,
  ramSticks,
  estimateBuildMin,
  estimateFps,
  estimateImageSec,
  estimateLlm,
  planBuild,
  priceOf,
  systemWatts,
  tierOf,
  tpsWord,
  won,
  type Build,
  type Category,
  type Check,
  type HwData,
  type Part,
  type Qty,
  type Res,
  type UseDef,
  useModels,
} from '../utils/hardware'
import { repModel } from '../utils/assembly'
import { TierBadge } from './HardwareView'
import { BuildStage } from './HardwareAssembly'
import { useRenders } from '../utils/renders'
import { OfficialImage } from './OfficialImage'
import { aiTiers, devTiers, videoTiers } from '../utils/tiers'

// 조립 화면(/hardware) — 게임 인벤토리처럼 고른다.
//   위: 용도·예산(작게) · 왼쪽: 장착 슬롯 · 가운데: 3D + 인벤토리 · 오른쪽: 용도별 성능 표·전력·가격
//   아래(below): 이 조합을 사러 가기·저장·완제품·용도별 상세 — HardwareView 가 채운다
// 기본 조합(planBuild)을 끼운 채로 시작한다. 카드에 커서를 올리면 3D 에 먼저 끼워 보고, 누르면 장착한다.
// 판정과 성능은 조립 화면과 같은 checkBuild·estimateFps·estimateLlm·estimateBuildMin 을 그대로 쓴다.

type Tag = '호환' | '크기' | '전력' | '발열' | '성능'
interface Issue {
  level: 'error' | 'warn'
  tag: Tag
  text: string
}

const TAG_ICON: Record<Tag, string> = { 호환: '🔌', 크기: '📏', 전력: '⚡', 발열: '🔥', 성능: '🐢' }

/** 케이스 바람길 안내(checkBuild '열을 빼나') — CPU·그래픽카드에도 걸려 있지만 고칠 곳은 케이스다 */
const isAirflow = (c: Check) => c.cats.includes('case') && c.text.includes('발열')

/** 검사 하나가 무엇에 걸렸나 — 바람길은 발열, 케이스가 끼면 크기, 파워면 전력, 쿨러면 발열, 나머지는 호환 */
function tagOf(c: Check): Tag {
  if (isAirflow(c)) return '발열'
  if (c.cats.includes('case')) return '크기'
  if (c.cats.includes('psu')) return '전력'
  if (c.cats.includes('cooler')) return '발열'
  return '호환'
}

type SlotKey = Category | 'gpu2'
const SLOTS: { key: SlotKey; name: string; icon: string; optional?: boolean }[] = [
  { key: 'cpu', name: 'CPU', icon: '🧠' },
  { key: 'gpu', name: '그래픽카드', icon: '🎴', optional: true },
  { key: 'gpu2', name: '그래픽카드 2', icon: '🎴' },
  { key: 'mainboard', name: '메인보드', icon: '🧩' },
  { key: 'ram', name: '메모리 ×2', icon: '📶' },
  { key: 'ssd', name: 'SSD', icon: '💾' },
  { key: 'hdd', name: 'HDD', icon: '🗄', optional: true },
  { key: 'psu', name: '파워', icon: '🔋' },
  { key: 'cooler', name: 'CPU 쿨러', icon: '❄️' },
  { key: 'case', name: '케이스', icon: '🗃' },
]
/** 인벤토리가 처음 펼치는 수 — 장착 가능은 카드, 장착 불가는 한 줄 */
const FIT_SHOWN = 8
const BLOCKED_SHOWN = 6
const ICON_OF = Object.fromEntries(SLOTS.map((s) => [s.key, s.icon])) as Record<SlotKey, string>

// ── 성능 — 용도마다 재는 잣대가 다르다 ───────────────────────────────

type View = 'game' | 'ai' | 'dev' | 'video' | 'server' | 'nas'
const VIEW_NAME: Record<View, string> = { game: '게임', ai: 'AI·딥러닝', dev: '개발', video: '영상 편집', server: '서버', nas: '저장 용량' }
/** 이 잣대를 움직이는 부품 — 카드의 성능 ▲▼ 는 여기서만 단다 */
const VIEW_CATS: Record<View, Category[]> = { game: ['gpu', 'cpu'], ai: ['gpu', 'ram'], dev: ['cpu'], video: ['gpu'], server: ['cpu'], nas: ['hdd'] }
const viewOf = (u: UseDef): View => (u.key.startsWith('game') ? 'game' : u.key === 'llm' ? 'ai' : u.key === 'video' ? 'video' : 'dev')

interface Metric {
  value: number | null
  unit: string
  /** 'down' 이면 작을수록 좋다(빌드 시간) */
  better: 'up' | 'down'
  label: string
}

interface Picks {
  gpu?: Part
  cpu?: Part
  ram?: Part
  mb?: Part
  hdd?: Part
  cs?: Part
  /** 그래픽카드 장수 — 개인 PC 는 1, AI PC 는 1~4 */
  gpus: number
  /** HDD 개수 — NAS 는 베이 수만큼 */
  hdds: number
  /** 메모리 장수 — 보드 채널 수(일반 2 · TRX50 4 · WRX90 8) */
  sticks: number
}
const picksOf = (b: Build, byId: Map<string, Part>, gpus: number, hdds = 1): Picks => ({
  gpu: b.gpu ? byId.get(b.gpu) : undefined,
  cpu: b.cpu ? byId.get(b.cpu) : undefined,
  ram: b.ram ? byId.get(b.ram) : undefined,
  mb: b.mainboard ? byId.get(b.mainboard) : undefined,
  hdd: b.hdd ? byId.get(b.hdd) : undefined,
  cs: b.case ? byId.get(b.case) : undefined,
  gpus,
  hdds,
  sticks: ramSticks(b.mainboard ? byId.get(b.mainboard) : undefined),
})

/** 무엇을 만드나 — 개인 PC · AI PC(그래픽카드 여러 장) · 서버(랙) · NAS(HDD 여러 개) */
type Mode = 'pc' | 'ai' | 'server' | 'nas'
const MODE_NAME: Record<Mode, string> = { pc: '개인 PC', ai: 'AI PC', server: '서버', nas: 'NAS' }
/** 모드마다 보여 줄 성능 탭 — 서버는 코어·메모리, NAS 는 디스크 용량이 먼저다 */
const VIEWS_OF: Record<Mode, View[]> = { pc: ['game', 'ai', 'dev', 'video'], ai: ['ai', 'game', 'dev', 'video'], server: ['server', 'dev', 'ai'], nas: ['nas', 'dev'] }
const SERVER_BUDGET = { min: 2_000_000, max: 100_000_000, step: 500_000, start: 10_000_000 }
const NAS_BUDGET = { min: 800_000, max: 30_000_000, step: 100_000, start: 3_000_000 }
const MAX_HDDS = 24
/** AI PC 예산 — 워크스테이션 한 대는 천만 원 단위다. 시작값은 지금 시세로 RTX 5090 한 장이 들어가는 금액 */
const AI_BUDGET = { min: 3_000_000, max: 80_000_000, step: 500_000, start: 15_000_000 }
const PC_BUDGET = { min: 1_000_000, max: 13_000_000, step: 100_000, start: 3_000_000 }
const MAX_GPUS = 4

/** AI 화면의 기준 모델 — 코딩 도우미로 쓸 만해지는 14B. 없으면 첫 모델 */
const aiModelOf = (data: HwData) => data.bench.llm.models.find((m) => m.key === '14b') ?? data.bench.llm.models[0]
const ramBwOf = (ram?: Part) => (ram ? Number(ram.specs.dual_bandwidth_gbs) : null)

function gameOf(data: HwData, res: Res, { gpu, cpu }: Picks) {
  if (!gpu) return null
  const est = data.bench.games.map((g) => ({ g, e: estimateFps(g, res, gpu, cpu ?? null) }))
  return {
    avg: Math.round(est.reduce((s, x) => s + x.e.fps, 0) / est.length),
    // 그래픽카드가 낼 수 있는 fps 중 실제로 나오는 비율 — CPU 가 발목이면 100% 아래로 내려간다
    gpuUse: est.reduce((s, x) => s + Math.min(1, x.e.fps / x.e.gpuFps), 0) / est.length,
    rows: est.map((x) => ({ name: x.g.name, fps: x.e.fps, bound: x.e.bound })),
  }
}

function metricOf(view: View, data: HwData, res: Res, k: Picks, mode: Mode): Metric {
  switch (view) {
    case 'game':
      return { value: gameOf(data, res, k)?.avg ?? null, unit: 'fps', better: 'up', label: `평균 예상 fps · ${RES_LABEL[res]} · 게임 ${data.bench.games.length}개` }
    case 'ai': {
      // AI PC 는 '무엇이 들어가나'가 먼저다 — 그래픽 메모리 합계를 큰 숫자로 둔다
      if (mode === 'ai') {
        const v = k.gpu ? Number(k.gpu.specs.vram_gb) * k.gpus : null
        return { value: v, unit: 'GB', better: 'up', label: `그래픽 메모리 합계 · 그래픽카드 ${k.gpus}장` }
      }
      const m = aiModelOf(data)
      const tps = k.gpu ? estimateLlm(data.bench, m, k.gpu, ramBwOf(k.ram), k.gpus).tps : null
      return { value: tps == null ? null : Math.round(tps * 10) / 10, unit: '토큰/초', better: 'up', label: `${m.name} 글 생성 속도` }
    }
    case 'dev': {
      const min = k.cpu ? estimateBuildMin(data.bench, k.cpu) : null
      return { value: min == null ? null : Math.round(min * 10) / 10, unit: '분', better: 'down', label: '대형 프로젝트 풀 빌드 시간' }
    }
    case 'server':
      return { value: k.cpu ? Number(k.cpu.specs.cores) : null, unit: '코어', better: 'up', label: `CPU 코어 · 스레드 ${k.cpu?.specs.threads ?? '—'}` }
    case 'nas':
      return { value: k.hdd ? Number(k.hdd.specs.capacity_tb) * k.hdds : null, unit: 'TB', better: 'up', label: `디스크 용량 합계 · HDD ${k.hdd ? k.hdds : 0}개(RAID 전)` }
    case 'video': {
      const v = k.gpu ? data.bench.video?.gpu[k.gpu.id]?.effects : undefined
      return { value: v == null ? null : Math.round(v), unit: '점', better: 'up', label: 'DaVinci Resolve 효과 점수(실측)' }
    }
  }
}

// ── 가격·부품 한 줄 ────────────────────────────────────────────────

/** 이 칸에 드는 돈 — 메모리는 채널 수만큼, 그래픽카드는 장수만큼 */
function priceIn(cat: Category, p: Part, data: HwData, k: Picks) {
  const pr = priceOf(p, data.prices)
  return pr == null ? null : pr * (cat === 'ram' ? k.sticks : cat === 'gpu' ? k.gpus : 1)
}

/** 부품 카드 한 줄 요약 — 분류마다 고를 때 보는 값 하나 둘 */
function statLine(p: Part, sticks: number): string {
  const s = p.specs
  switch (p.category) {
    case 'gpu':
      return `VRAM ${s.vram_gb}GB${s.tdp_w != null ? ` · ${s.tdp_w}W` : ''}`
    case 'cpu':
      return `${s.cores}코어 · ${s.socket}${s.igpu ? ' · 내장그래픽' : ''}`
    case 'mainboard':
      return `${s.socket} · ${s.mem}${s.gpu_slots ? ` · 그래픽 슬롯 ${s.gpu_slots}` : ''}`
    case 'ram':
      return `${s.type}-${s.speed_mts}${s.module === 'RDIMM' ? ' ECC RDIMM' : ''} · ${Number(s.capacity_gb) * sticks}GB(${sticks}장)`
    case 'ssd':
      return `${Number(s.capacity_gb) >= 1000 ? `${Number(s.capacity_gb) / 1000}TB` : `${s.capacity_gb}GB`} · ${s.interface}`
    case 'hdd':
      return `${s.capacity_tb}TB · ${s.rpm}rpm`
    case 'psu':
      return `${s.watt}W · ${s.rating}${s.atx3 ? ' · ATX3' : ''}`
    case 'cooler':
      return `${s.type} · ${s.cpu_watt}W 까지`
    case 'case':
      return `그래픽카드 ${s.max_gpu_mm}mm · 쿨러 ${s.max_cooler_mm}mm`
  }
}

/** 부품 사진 — 제조사 공식 사진(원본 주소·출처). 급(級) 부품처럼 부품 사진이 없으면 그 급의 대표 제품(다나와 인기순) 공식 사진,
 *  그것도 없으면 우리 블렌더 렌더, 그것도 없으면 아이콘 */
function PartPhoto({ p, data, renderKey, className }: { p: Part; data: HwData; renderKey?: string; className: string }) {
  const models = useModels(p.image ? '' : p.id)
  const rep = repModel(p, models, data)
  const shot = rep?.image ? rep : models?.find((m) => m.image)
  const ours = renderKey ? (
    <img src={`/hardware/renders/parts/${renderKey}/hero.webp`} alt={`${p.name} 렌더`} loading="lazy" className={`${className} object-contain bg-white`} />
  ) : (
    <span className={`${className} grid place-items-center bg-[#f2f3f5] text-[26px]`} aria-hidden>
      {ICON_OF[p.category]}
    </span>
  )
  const image = p.image ?? shot?.image
  if (!image) return ours
  return <OfficialImage image={image} alt={p.image || !shot ? p.name : `${p.name} — 대표 제품 ${shot.name}`} className={className} fallback={ours} />
}

// ── 화면 ───────────────────────────────────────────────────────────

export interface BuilderState {
  use: UseDef
  budget: number
  build: Build
  /** 같은 부품 개수 — 그래픽카드 장수(AI PC)·HDD 개수(NAS) */
  qty: Qty
  total: number
  /** 저장한 조합 불러오기 — 슬롯을 통째로 갈아끼운다 */
  load: (b: Build) => void
}

interface Swap {
  k: number
  slot: Category
  out?: string
  in?: string
  /** 바꾸기 전 조합 — 되돌리기는 이것으로 통째 돌아간다(함께 빠진 부품까지) */
  prev: Build
}

export function InventoryBuilder({ data, below }: { data: HwData; below?: (s: BuilderState) => ReactNode }) {
  const byId = new Map(data.parts.map((p) => [p.id, p]))
  const renders = useRenders()
  const renderKeyOf = (p: Part) => (renders ? Object.keys(renders.parts).find((k) => k.startsWith(`${p.id}/`)) : undefined)

  const [mode, setMode] = useState<Mode>('pc')
  const [useKey, setUseKey] = useState((data.uses.find((u) => u.key === 'game-qhd') ?? data.uses[0]).key)
  const use = data.uses.find((u) => u.key === useKey) ?? data.uses[0]
  const [budget, setBudget] = useState(PC_BUDGET.start)
  const [build, setBuild] = useState<Build>(() => planBuild(PC_BUDGET.start, use, data).build)
  const [gpus, setGpus] = useState(1)
  const [hdds, setHdds] = useState(1)
  // 같은 부품을 여러 개 — 그래픽카드 장수(AI PC)·HDD 개수(NAS)
  const qty = { gpu: gpus, hdd: hdds }
  const [view, setView] = useState<View>(viewOf(use))
  const [slot, setSlot] = useState<SlotKey>('cpu')
  const [hover, setHover] = useState<string | null>(null)
  const [more, setMore] = useState(false)
  const [moreBlocked, setMoreBlocked] = useState(false)
  const [sort, setSort] = useState<'추천' | '가격' | '성능'>('추천')
  const [maker, setMaker] = useState<string | null>(null)
  const [swap, setSwap] = useState<Swap | null>(null)

  const res: Res = use.key.startsWith('game') ? use.res : 'qhd'
  /** 크기 고르기(NAS 베이·서버 U) 결과 안내 — 그 크기로는 조합이 안 될 때 이유를 한 줄로 */
  const [notice, setNotice] = useState<string | null>(null)
  const restart = (nextUse: UseDef, nextBudget: number, nextMode: Mode = mode, caseId?: string) => {
    setNotice(null)
    setMode(nextMode)
    setUseKey(nextUse.key)
    setBudget(nextBudget)
    setView(viewOf(nextUse))
    if (nextMode === 'pc') {
      setBuild(planBuild(nextBudget, nextUse, data).build)
      setGpus(1)
      setHdds(1)
    } else {
      // 예산 안에 드는 조합이 없으면 빈 슬롯에서 시작한다 — '확인할 것'이 빈 칸을 말한다
      const plan = planKind(nextMode, nextBudget, data, { caseId })
      if (!plan && caseId) {
        // 고른 크기로는 안 된다 — 지금 조합을 두고 이유만 알린다
        const cs = byId.get(caseId)
        setNotice(`${cs?.name ?? '그 케이스'} 로는 예산 ${won(nextBudget)} 안에서 맞는 조합이 없어요 — 예산을 올리거나 다른 크기를 골라 보세요(파워·쿨러 규격이 맞는 부품이 없을 수도 있어요)`)
        return
      }
      setBuild(plan?.build ?? {})
      setGpus(plan?.qty.gpu ?? 1)
      setHdds(plan?.qty.hdd ?? 1)
      setView(VIEWS_OF[nextMode][0])
    }
    if (slot === 'gpu2' && nextMode !== 'pc') setSlot('gpu')
    setSwap(null)
  }
  const findUse = (k: string) => data.uses.find((u) => u.key === k) ?? use
  const START: Record<Mode, () => void> = {
    pc: () => restart(findUse('game-qhd'), PC_BUDGET.start, 'pc'),
    ai: () => restart(findUse('llm'), AI_BUDGET.start, 'ai'),
    server: () => restart(findUse('dev'), SERVER_BUDGET.start, 'server'),
    nas: () => restart(findUse('office'), NAS_BUDGET.start, 'nas'),
  }
  const switchMode = (m: Mode) => START[m]()
  const range = { pc: PC_BUDGET, ai: AI_BUDGET, server: SERVER_BUDGET, nas: NAS_BUDGET }[mode]
  // 크기 고르기 — 서버는 랙 섀시(U), NAS 는 베이 수를 아는 NAS 케이스. 작은 것부터
  const sizeCases = data.parts
    .filter((p) => p.category === 'case' && p.status === 'current')
    .filter((p) => (mode === 'server' ? String(p.specs.form).startsWith('rack') : mode === 'nas' && String(p.specs.form).startsWith('NAS')))
    .sort((a, b) => Number(a.specs.rack_u ?? a.specs.drive_bays_35 ?? 0) - Number(b.specs.rack_u ?? b.specs.drive_bays_35 ?? 0))
  const sizeLabel = (p: Part) => (p.specs.rack_u ? `${p.specs.rack_u}U 랙` : `${p.specs.drive_bays_35}베이${String(p.specs.form) === 'NAS-ITX' ? ' 소형' : ''}`)

  const checks = checkBuild(build, data.parts, qty)
  const known = new Set(checks.map((c) => c.text))
  const picks = picksOf(build, byId, gpus, hdds)
  const metric = metricOf(view, data, res, picks, mode)
  const { total, missing } = buildTotal(build, data.parts, data.prices, qty)
  const cat: Category | null = slot === 'gpu2' ? null : slot
  const curPrice = cat && build[cat] ? priceIn(cat, byId.get(build[cat]!)!, data, picks) : null

  // 인벤토리 — 이 칸의 후보마다 '끼우면 어떻게 되나'를 미리 돌려 본다
  const cur = metric
  const items = !cat
    ? []
    : data.parts
      // 개인 PC 에는 워크스테이션·서버 부품(Threadripper·EPYC·RDIMM·RTX PRO·랙 섀시 등)을 보이지 않는다
      .filter((p) => p.category === cat && p.status === 'current' && (mode !== 'pc' || (!isWorkstation(p) && p.specs.segment !== 'server')))
      .map((p) => {
        const next = { ...build, [cat]: p.id }
        // 카드에는 지금 조합에 없던 문제만 — 이미 있는 것은 오른쪽 '확인할 것'에 있다
        const issues: Issue[] = checkBuild(next, data.parts, qty)
          .filter((c) => c.level !== 'ok' && c.cats.includes(cat) && (c.level === 'error' || !known.has(c.text)))
          .map((c) => ({ level: c.level as 'error' | 'warn', tag: tagOf(c), text: c.text }))
        const np = picksOf(next, byId, gpus, hdds)
        // 성능 저하 — 게임에서 그래픽카드 힘의 80% 도 못 쓰면 CPU 가 발목이다
        const g = view === 'game' && (cat === 'gpu' || cat === 'cpu') ? gameOf(data, res, np) : null
        if (g && g.gpuUse < 0.8) issues.push({ level: 'warn', tag: '성능', text: `CPU 가 발목 — 그래픽카드 성능의 ${Math.round(g.gpuUse * 100)}% 만 나와요` })
        const m = VIEW_CATS[view].includes(cat) ? metricOf(view, data, res, np, mode) : cur
        const price = priceIn(cat, p, data, np)
        return {
          p,
          price,
          issues,
          blocked: issues.some((i) => i.level === 'error'),
          dMetric: m.value != null && cur.value != null ? Math.round((m.value - cur.value) * 10) / 10 : 0,
          // 한쪽 가격을 모르면 차이도 모른다 — 0 이면 카드가 ▲▼ 를 달지 않는다
          dPrice: price == null || (build[cat] && curPrice == null) ? 0 : price - (curPrice ?? 0),
          equipped: build[cat] === p.id,
        }
      })

  const makers = [...new Set(items.map((x) => x.p.maker))]
  const good = (d: number) => (metric.better === 'up' ? d : -d)
  const shown = items
    .filter((x) => !maker || x.p.maker === maker)
    .sort((a, b) =>
      sort === '가격'
        ? (a.price ?? 9e12) - (b.price ?? 9e12)
        : sort === '성능'
          ? b.p.perf.index - a.p.perf.index
          : a.issues.length - b.issues.length || good(b.dMetric) - good(a.dMetric),
    )
  const fit = shown.filter((x) => !x.blocked)
  const blocked = shown.filter((x) => x.blocked)
  const fitCount = items.filter((x) => !x.blocked).length
  const openSlot = (k: SlotKey) => {
    setSlot(k)
    setMaker(null)
    setMore(false)
    setMoreBlocked(false)
  }
  const preview = hover ? items.find((x) => x.p.id === hover) : undefined

  const slotIssues = (k: SlotKey) =>
    k === 'gpu2' ? [] : checks.filter((c) => c.level !== 'ok' && c.cats.includes(k) && (!isAirflow(c) || k === 'case'))

  // 넣기·빼기 — 무엇이 빠지고 무엇이 들어갔는지 남겨서 슬롯 잔상과 장착 기록으로 보여 준다
  const put = (c: Category, id: string | null) => {
    if ((build[c] ?? null) === id) return
    // 안 맞는 부품은 빼고 끼운다 — 게임에서 장비를 바꾸면 같이 못 쓰는 장비가 벗겨지는 것처럼.
    // 플랫폼을 바꿀 때(AM5 → Threadripper) CPU 와 보드가 서로를 막아 아무것도 못 끼는 일을 막는다
    const evict = id
      ? [...new Set(checkBuild({ ...build, [c]: id }, data.parts, qty).filter((k) => k.level === 'error' && k.cats.includes(c)).flatMap((k) => k.cats))].filter((k) => k !== c && build[k])
      : []
    const outs = [build[c], ...evict.map((k) => build[k])].map((x) => (x ? byId.get(x)?.name : undefined)).filter(Boolean)
    const prev = build
    setBuild((b) => {
      const n = { ...b }
      if (id) n[c] = id
      else delete n[c]
      for (const k of evict) delete n[k]
      return n
    })
    setSwap((s) => ({ k: (s?.k ?? 0) + 1, slot: c, out: outs.length ? outs.join(' · ') : undefined, in: id ? byId.get(id)?.name : undefined, prev }))
    setHover(null)
  }

  const mb = build.mainboard ? byId.get(build.mainboard) : undefined
  const psu = build.psu ? byId.get(build.psu) : undefined
  const watts = systemWatts(picks.cpu, picks.gpu, gpus, hddWatts(build.hdd ? byId.get(build.hdd) : undefined, hdds))
  // AI PC 에서는 '그래픽카드 2' 자물쇠 칸 대신 그래픽카드 칸에서 장수를 고른다
  const slots = SLOTS.filter((s) => mode === 'pc' || s.key !== 'gpu2').map((s) => (s.key === 'ram' ? { ...s, name: `메모리 ×${picks.sticks}` } : s))
  const empty = slots.filter((s) => s.key !== 'gpu2' && !s.optional && !build[s.key as Category])
  const problems: { level: 'error' | 'warn'; icon: string; text: string }[] = [
    ...empty.map((s) => ({ level: 'error' as const, icon: '⛔', text: `${s.name} 가 비어 있어요 — 이대로는 조립이 안 돼요` })),
    ...checks
      .filter((c) => c.level !== 'ok')
      .map((c) => ({ level: c.level as 'error' | 'warn', icon: c.level === 'error' ? '⛔' : TAG_ICON[tagOf(c)], text: c.text })),
  ]
  const over = total - budget
  // 중고로 사면 — 새 가격보다 중고 시세가 싼 부품만, 개수(메모리 장수·그래픽카드 장수·HDD 개수)까지 곱한다
  const savings = (Object.entries(build) as [Category, string | undefined][]).reduce(
    (acc, [c, id]) => {
      const p = id ? byId.get(id) : undefined
      const nw = p ? priceOf(p, data.prices) : null
      const u = p ? usedOf(p, data.prices) : null
      if (nw == null || u == null || u >= nw) return acc
      const k = c === 'ram' ? picks.sticks : c === 'gpu' ? gpus : c === 'hdd' ? hdds : 1
      return { won: acc.won + (nw - u) * k, n: acc.n + 1 }
    },
    { won: 0, n: 0 },
  )
  const slotName = slots.find((s) => s.key === slot)?.name ?? ''


  return (
    <div className="flex flex-col gap-5">
      {/* ── 용도·예산 — 작게 한 줄 ── */}
      <div className="flex flex-wrap items-center gap-x-4 gap-y-3 rounded-[18px] border border-[#e2e8ec] bg-white px-4 py-3">
        <div role="tablist" aria-label="무엇을 만드나" className="flex rounded-full bg-[#f2f3f5] p-1">
          {(['pc', 'ai', 'server', 'nas'] as const).map((m) => (
            <button
              key={m}
              type="button"
              role="tab"
              aria-selected={mode === m}
              onClick={() => mode !== m && switchMode(m)}
              className={'h-7 rounded-full px-3.5 text-[13px] font-bold ' + (mode === m ? 'bg-[#17191d] text-white' : 'text-[#555] hover:text-[#272727]')}
            >
              {MODE_NAME[m]}
            </button>
          ))}
        </div>
        {mode !== 'pc' ? (
          <span className="text-[13px] text-[#555]">
            {mode === 'ai' && <>로컬 LLM·학습·미세조정용 워크스테이션 — 예산 안에서 <b className="text-[#272727]">그래픽 메모리 합계</b>가 가장 큰 조합부터 짜요</>}
            {mode === 'server' && <>랙에 넣는 서버 — <b className="text-[#272727]">CPU 코어</b>가 많은 조합부터, IPMI(원격 관리) 보드·ECC 메모리를 먼저 골라요</>}
            {mode === 'nas' && <>파일·사진·백업을 모으는 저장 서버 — <b className="text-[#272727]">디스크 용량</b>이 큰 조합부터, 케이스 베이만큼 HDD 를 채워요</>}
            {(mode === 'server' || mode === 'nas') && (
              <span className="mt-1.5 flex flex-wrap items-center gap-1.5" role="group" aria-label="크기 고르기">
                <span className="text-[12px] font-bold text-[#272727]">크기</span>
                {sizeCases.map((cs) => (
                  <button
                    key={cs.id}
                    type="button"
                    aria-pressed={build.case === cs.id}
                    onClick={() => restart(use, budget, mode, cs.id)}
                    className={'h-7 rounded-full border px-2.5 text-[12px] ' + (build.case === cs.id ? 'border-[#17191d] bg-[#17191d] text-white' : 'border-[#dcdcdc] bg-white text-[#444] hover:border-hover-line')}
                    title={cs.name}
                  >
                    {sizeLabel(cs)}
                  </button>
                ))}
              </span>
            )}
            {notice && <span className="mt-1 block text-[12px] text-[#c4262e]">{notice}</span>}
          </span>
        ) : (
        <>
        <span className="text-[13px] font-bold text-[#272727]">어디에 쓰나</span>
        <div className="flex flex-wrap gap-1.5">
          {data.uses.map((u) => (
            <button
              key={u.key}
              type="button"
              aria-pressed={u.key === useKey}
              onClick={() => restart(u, u.budget ?? budget)}
              className={
                'ix-chip h-8 rounded-full border px-3 text-[13px] font-medium ' +
                (u.key === useKey ? 'border-(--color-accent) bg-(--color-accent) text-white' : 'border-[#dcdcdc] bg-white text-[#444] hover:border-hover-line')
              }
            >
              {u.name}
            </button>
          ))}
        </div>
        </>
        )}
        <div className="ml-auto flex items-center gap-2 min-w-[260px]">
          <span className="text-[13px] font-bold text-[#272727]">예산</span>
          <input
            type="range"
            min={range.min}
            max={range.max}
            step={range.step}
            value={budget}
            onChange={(e) => setBudget(Number(e.target.value))}
            onPointerUp={() => restart(use, budget)}
            onKeyUp={() => restart(use, budget)}
            className="flex-1 accent-(--color-accent)"
            aria-label="예산"
          />
          <span className="w-[64px] text-right text-[13px] font-bold tabular-nums text-(--color-accent)">{won(budget)}</span>
        </div>
      </div>

      <div className="grid items-start gap-5 lg:grid-cols-[minmax(0,1fr)_320px] xl:grid-cols-[240px_minmax(0,1fr)_340px]">
        <section aria-label="장착 슬롯" className="min-w-0 rounded-[20px] bg-[#17191d] p-3 text-white lg:col-span-2 xl:col-span-1">
          <div className="px-1 pb-2 text-[12px] font-bold tracking-wide text-[#9aa1a8]">장착 중 · 기본 조합에서 시작</div>
          <ul className="-mx-1 flex gap-1.5 overflow-x-auto px-1 pb-1 pt-1.5 lg:grid lg:grid-cols-5 lg:overflow-visible xl:grid-cols-1">
            {slots.map((s) => {
              const id = s.key === 'gpu2' ? undefined : build[s.key]
              const p = id ? byId.get(id) : undefined
              const iss = slotIssues(s.key)
              const locked = s.key === 'gpu2'
              const missing = !locked && !p && !s.optional
              const err = missing || iss.some((c) => c.level === 'error')
              const warn = !err && iss.length > 0
              const tier = p ? tierOf(p, data.categories)?.tier : undefined
              const on = slot === s.key
              const ejected = swap && swap.slot === s.key && swap.out ? swap : null
              return (
                <li key={s.key} className="relative w-[180px] shrink-0 lg:w-auto">
                  <button
                    type="button"
                    onClick={() => openSlot(s.key)}
                    aria-pressed={on}
                    className={
                      'w-full flex items-center gap-2.5 rounded-[12px] border-2 px-2 py-1.5 text-left transition-colors ' +
                      (on ? 'bg-white/12 ' : 'bg-white/4 hover:bg-white/8 ') +
                      (missing ? 'border-dashed ' : '') +
                      (err ? 'border-[#ff5a5a]' : warn ? 'border-[#f2a93b]' : on ? 'border-white/70' : 'border-transparent')
                    }
                  >
                    <span
                      key={id ?? 'empty'}
                      className="grid h-11 w-11 shrink-0 place-items-center overflow-hidden rounded-[10px] bg-[#2a2d33] text-[18px] animate-[ix-pop_.45s_ease-out]"
                      style={{ boxShadow: p && tier ? `inset 0 0 0 2px ${TIER_COLOR[tier]}` : undefined }}
                    >
                      {locked ? '🔒' : p ? <PartPhoto p={p} data={data} renderKey={renderKeyOf(p)} className="h-11 w-11 rounded-[10px] p-0.5" /> : <span className="opacity-50">{s.icon}</span>}
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className="block text-[11px] text-[#9aa1a8]">{s.name}</span>
                      <span className={'block truncate text-[13px] font-semibold ' + (p ? 'text-white' : missing ? 'text-[#ff8a8a]' : 'text-[#6b7178]')}>
                        {locked ? '잠김 — 눌러서 이유 보기' : p ? p.name : missing ? '비어 있음 — 눌러서 끼우기' : '비어 있음 (선택)'}
                      </span>
                    </span>
                    {err && !missing ? <span title="장착 불가">⛔</span> : warn ? <span title="주의">⚠️</span> : null}
                  </button>
                  {p && !locked && (
                    <button
                      type="button"
                      onClick={() => put(s.key as Category, null)}
                      aria-label={`${s.name} 빼기`}
                      title="빼기"
                      className="absolute -right-1.5 -top-1.5 grid h-5 w-5 place-items-center rounded-full bg-[#3a3e45] text-[11px] text-[#ddd] hover:bg-[#e5484d] hover:text-white"
                    >
                      ✕
                    </button>
                  )}
                  {s.key === 'hdd' && p && (
                    <div className="mt-1 flex items-center gap-1.5 px-1 text-[12px]" aria-label="HDD 개수">
                      <span className="text-[#9aa1a8]">개수</span>
                      <button type="button" aria-label="HDD 하나 빼기" disabled={hdds <= 1} onClick={() => setHdds(hdds - 1)} className="h-6 w-7 rounded-[7px] bg-white/8 font-bold text-[#c9cdd2] hover:bg-white/16 disabled:opacity-40">−</button>
                      <span className="w-7 text-center font-bold tabular-nums text-white">{hdds}</span>
                      <button type="button" aria-label="HDD 하나 더" disabled={hdds >= MAX_HDDS} onClick={() => setHdds(hdds + 1)} className="h-6 w-7 rounded-[7px] bg-white/8 font-bold text-[#c9cdd2] hover:bg-white/16 disabled:opacity-40">+</button>
                      <span className="ml-auto tabular-nums text-[#c9cdd2]">{Number(p.specs.capacity_tb) * hdds}TB</span>
                    </div>
                  )}
                  {mode === 'ai' && s.key === 'gpu' && p && (
                    <div className="mt-1 flex items-center gap-1.5 px-1 text-[12px]" aria-label="그래픽카드 장수">
                      <span className="text-[#9aa1a8]">장수</span>
                      {Array.from({ length: MAX_GPUS }, (_, i) => i + 1).map((n) => (
                        <button
                          key={n}
                          type="button"
                          aria-pressed={gpus === n}
                          onClick={() => setGpus(n)}
                          className={'h-6 w-7 rounded-[7px] font-bold tabular-nums ' + (gpus === n ? 'bg-white text-[#17191d]' : 'bg-white/8 text-[#c9cdd2] hover:bg-white/16')}
                        >
                          {n}
                        </button>
                      ))}
                      <span className="ml-auto tabular-nums text-[#c9cdd2]">{Number(p.specs.vram_gb) * gpus}GB</span>
                    </div>
                  )}
                  {ejected && (
                    <span
                      key={ejected.k}
                      aria-hidden
                      className="pointer-events-none absolute left-2 top-1.5 z-10 max-w-[200px] truncate rounded-[10px] bg-[#e5484d] px-2 py-1 text-[11px] font-bold text-white shadow-lg animate-[hw-eject_.8s_ease-in_forwards]"
                    >
                      ↩ {ejected.out}
                    </span>
                  )}
                </li>
              )
            })}
          </ul>
        </section>

        <div className="flex min-w-0 flex-col gap-3">
          <BuildStage
            data={data}
            build={build}
            focus={preview ? cat : null}
            preview={preview && !preview.equipped ? preview.p.id : null}
            onPick={(c) => openSlot(c)}
            height={480}
            qty={qty}
            topLeft={<span className="inline-flex items-center h-7 rounded-full bg-white/90 px-3 text-[12px] font-bold text-[#474747] shadow-sm">3D 미리보기</span>}
          />

          {swap && (
            <div key={swap.k} role="status" className="flex flex-wrap items-center gap-2 rounded-[14px] bg-[#f4f6f8] px-3 py-2 text-[13px] animate-[toast-in_.3s_ease-out]">
              {swap.out && (
                <span className="rounded-full bg-[#fdecec] px-2.5 py-0.5 font-semibold text-[#c4262e]">↩ 뺌 · {swap.out}</span>
              )}
              {swap.out && swap.in && <span className="text-[#999]">→</span>}
              {swap.in && <span className="rounded-full bg-[#e6f7ee] px-2.5 py-0.5 font-semibold text-[#1d8a55]">✓ 장착 · {swap.in}</span>}
              <button
                type="button"
                onClick={() => (setBuild(swap.prev), setSwap(null))}
                className="ml-auto text-[12px] text-[#666] underline-offset-2 hover:underline"
              >
                되돌리기
              </button>
            </div>
          )}

          <section aria-label="인벤토리" className="min-w-0 rounded-[20px] border border-[#e2e8ec] bg-white p-4">
            {slot === 'gpu2' ? (
              <LockedSlot mbName={mb?.name} pcie={mb ? String(mb.specs.pcie_gpu) : null} />
            ) : (
              <>
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="text-[18px] font-bold text-[#272727]">{slotName} 인벤토리</h2>
                  <span className="text-[13px] text-[#777]">
                    <b className="text-[#2bb673]">{fitCount}</b> 장착 가능 · <b className="text-[#e5484d]">{items.length - fitCount}</b> 불가
                  </span>
                  <div className="ml-auto flex gap-1">
                    {(['추천', '가격', '성능'] as const).map((k) => (
                      <button
                        key={k}
                        type="button"
                        aria-pressed={sort === k}
                        onClick={() => setSort(k)}
                        className={'h-7 rounded-full px-2.5 text-[12px] ' + (sort === k ? 'bg-[#272727] text-white' : 'bg-[#f2f3f5] text-[#555] hover:bg-[#e8e9ec]')}
                      >
                        {k}순
                      </button>
                    ))}
                  </div>
                </div>
                {/* 범례 — 카드 색(등급)·아이콘 뜻·사진 출처. 예전에는 화면 맨 아래 문단에 있었다 */}
                <p className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-[#888]">
                  <span className="inline-flex items-center gap-1">
                    카드 색 = 등급
                    {['S', 'A', 'B', 'C', 'D'].map((k) => (
                      <TierBadge key={k} tier={k} size={14} />
                    ))}
                  </span>
                  <span>🔒 장착 불가 · 📏 크기 · ⚡ 전력 · 🔥 발열 · 🐢 성능 저하</span>
                  <span>사진은 제조사 공식(원본 주소), 없으면 우리 3D 렌더</span>
                </p>
                <div className="mt-2.5 flex flex-wrap items-center gap-1.5">
                  {makers.length > 1 &&
                    [null, ...makers].map((m) => (
                      <button
                        key={m ?? 'all'}
                        type="button"
                        aria-pressed={maker === m}
                        onClick={() => setMaker(m)}
                        className={'h-7 rounded-full border px-2.5 text-[12px] ' + (maker === m ? 'border-(--color-accent) text-(--color-accent) bg-[#fff7f7]' : 'border-[#e2e2e2] text-[#555] hover:border-hover-line')}
                      >
                        {m ?? '전체'}
                      </button>
                    ))}
                </div>

                <ul className="mt-3 grid gap-2 sm:grid-cols-2 2xl:grid-cols-3">
                  {(more ? fit : fit.slice(0, FIT_SHOWN)).map((x) => {
                    const tier = tierOf(x.p, data.categories)?.tier ?? 'D'
                    const col = TIER_COLOR[tier]
                    const first = x.issues[0]
                    const showPerf = cat != null && VIEW_CATS[view].includes(cat) && !x.equipped && x.dMetric !== 0
                    const act = () => put(cat!, x.equipped ? null : x.p.id)
                    return (
                      <li key={x.p.id} className="min-w-0">
                        <div
                          role="button"
                          tabIndex={0}
                          onClick={act}
                          onKeyDown={(e) => (e.key === 'Enter' || e.key === ' ') && act()}
                          onMouseEnter={() => setHover(x.p.id)}
                          onMouseLeave={() => setHover(null)}
                          onFocus={() => setHover(x.p.id)}
                          onBlur={() => setHover(null)}
                          className="group relative grid h-full w-full cursor-pointer grid-cols-[52px_minmax(0,1fr)] items-start gap-x-2.5 rounded-[14px] border-2 bg-white p-2 text-left transition-colors hover:shadow-[0_4px_14px_rgba(0,0,0,0.07)]"
                          style={{ borderColor: x.equipped ? '#272727' : `${col}66`, background: `linear-gradient(90deg, ${col}14, #fff 45%)` }}
                        >
                          <span className="relative block">
                            <PartPhoto p={x.p} data={data} renderKey={renderKeyOf(x.p)} className="h-[52px] w-[52px] rounded-[10px]" />
                            <span className="absolute -left-1 -top-1">
                              <TierBadge tier={tier} size={18} />
                            </span>
                          </span>
                          <span className="min-w-0">
                            <span className="flex items-center gap-1.5">
                              <span className="min-w-0 truncate text-[14px] font-bold text-[#272727]" title={x.p.name}>
                                {x.p.name}
                              </span>
                              {x.equipped && <span className="shrink-0 rounded bg-[#272727] px-1.5 text-[10px] font-bold leading-4 text-white">장착 중</span>}
                            </span>
                            <span className="block truncate text-[12px] text-[#777]">{statLine(x.p, picks.sticks)}</span>
                            <span className="mt-0.5 flex flex-wrap items-baseline gap-x-2 whitespace-nowrap text-[12px] tabular-nums">
                              <span className="text-[13px] font-bold text-[#272727]">{won(x.price)}</span>
                              {usedOf(x.p, data.prices) != null && <span className="text-[11px] text-[#888]">중고 {won(usedOf(x.p, data.prices))}~</span>}
                              {!x.equipped && <Delta v={x.dPrice} good={x.dPrice < 0} text={won(Math.abs(x.dPrice))} />}
                              {showPerf && <Delta v={x.dMetric} good={good(x.dMetric) > 0} text={`${Math.abs(x.dMetric)}${metric.unit}`} />}
                            </span>
                            {first && (
                              <span className="mt-1 block truncate text-[11px] text-[#9a5b00]" title={first.text}>
                                {TAG_ICON[first.tag]} {first.text}
                                {x.issues.length > 1 && ` 외 ${x.issues.length - 1}건`}
                              </span>
                            )}
                          </span>
                        </div>
                      </li>
                    )
                  })}
                </ul>
                {fit.length > FIT_SHOWN && (
                  <button type="button" onClick={() => setMore(!more)} className="mt-2.5 w-full rounded-[12px] bg-[#f4f6f8] py-2 text-[13px] font-semibold text-[#444] hover:bg-[#eceef1]">
                    {more ? '접기' : `장착 가능한 ${fit.length - FIT_SHOWN}개 더 보기`}
                  </button>
                )}
                {fit.length === 0 && <p className="mt-6 text-center text-[13px] text-[#888]">지금 조합에 낄 수 있는 부품이 없어요 — 아래 이유를 보고 다른 칸부터 바꿔 보세요.</p>}

                {blocked.length > 0 && (
                  <div className="mt-4 rounded-[14px] border border-[#f3d4d4] bg-[#fdf7f7] p-3">
                    <div className="text-[13px] font-bold text-[#c4262e]">
                      🔒 낄 수 없어요 · {blocked.length}
                      <span className="ml-2 text-[11px] font-normal text-[#9a5050]">누르면 끼고, 안 맞는 부품은 빼요</span>
                    </div>
                    <ul className="mt-2 grid gap-1 sm:grid-cols-2">
                      {(moreBlocked ? blocked : blocked.slice(0, BLOCKED_SHOWN)).map((x) => (
                        <li
                          key={x.p.id}
                          role="button"
                          tabIndex={0}
                          onClick={() => put(cat!, x.p.id)}
                          onKeyDown={(e) => (e.key === 'Enter' || e.key === ' ') && put(cat!, x.p.id)}
                          onMouseEnter={() => setHover(x.p.id)}
                          onMouseLeave={() => setHover(null)}
                          className="flex min-w-0 cursor-pointer items-baseline gap-2 rounded-[8px] bg-white px-2 py-1.5 text-[12px] hover:ring-1 hover:ring-[#e5484d]"
                          title={`${x.issues.find((i) => i.level === 'error')?.text} — 누르면 끼우고 안 맞는 부품은 빼요`}
                        >
                          <span className="shrink-0 font-semibold text-[#444]">{x.p.name}</span>
                          <span className="min-w-0 truncate text-[#c4262e]">{x.issues.find((i) => i.level === 'error')?.text}</span>
                        </li>
                      ))}
                    </ul>
                    {blocked.length > BLOCKED_SHOWN && (
                      <button type="button" onClick={() => setMoreBlocked(!moreBlocked)} className="mt-2 text-[12px] font-semibold text-[#c4262e] hover:underline">
                        {moreBlocked ? '접기' : `${blocked.length - BLOCKED_SHOWN}개 더 보기`}
                      </button>
                    )}
                  </div>
                )}
              </>
            )}
          </section>
        </div>

        <aside aria-label="성능·가격" className="flex min-w-0 flex-col gap-3 lg:sticky lg:top-4">
          <div className="rounded-[20px] bg-[#17191d] p-4 text-white">
            <div role="tablist" aria-label="성능 보기" className="flex gap-1 rounded-full bg-white/8 p-1">
              {VIEWS_OF[mode].map((v) => (
                <button
                  key={v}
                  type="button"
                  role="tab"
                  aria-selected={view === v}
                  onClick={() => setView(v)}
                  className={'h-7 flex-1 rounded-full text-[12px] font-semibold ' + (view === v ? 'bg-white text-[#17191d]' : 'text-[#c9cdd2] hover:text-white')}
                >
                  {VIEW_NAME[v]}
                </button>
              ))}
            </div>
            <div className="mt-3 text-[12px] text-[#9aa1a8]">{metric.label}</div>
            <div className="mt-1 flex items-baseline gap-2">
              <span className="text-[40px] font-bold leading-none tabular-nums">{metric.value ?? '—'}</span>
              <span className="text-[14px] text-[#9aa1a8]">{metric.unit}</span>
              {preview && !preview.equipped && !preview.blocked && preview.dMetric !== 0 && (
                <span className={'text-[16px] font-bold tabular-nums ' + (good(preview.dMetric) > 0 ? 'text-[#5fd39a]' : 'text-[#ff7b7b]')}>
                  {preview.dMetric > 0 ? '▲' : '▼'} {Math.abs(preview.dMetric)}
                </span>
              )}
            </div>
            <div className="mt-3">
              {view === 'game' && <GamePanel data={data} res={res} picks={picks} />}
              {view === 'server' && <ServerPanel picks={picks} />}
              {view === 'nas' && <NasPanel picks={picks} />}
              {view === 'ai' && <AiPanel data={data} picks={picks} />}
              {/* 개인 PC 의 AI 탭에서 그래픽 메모리가 모자라면 AI PC 로 잇는다 */}
              {view === 'ai' && mode === 'pc' && (
                <button type="button" onClick={() => switchMode('ai')} className="mt-3 w-full rounded-[12px] bg-white/10 px-3 py-2 text-left text-[12px] font-semibold text-white hover:bg-white/16">
                  더 큰 모델·학습이 목표라면 — 그래픽카드 여러 장을 꼽는 AI PC 로 짜 보기 ›
                </button>
              )}
              {view === 'dev' && <DevPanel data={data} use={use} picks={picks} />}
              {view === 'video' && <VideoPanel data={data} picks={picks} />}
            </div>
            <p className="mt-3 text-[11px] leading-4 text-[#8b9198]">판정과 성능은 추정이에요 — 근거는 아래 '이 조합으로 무엇을 할 수 있나'에 있어요.</p>
          </div>

          <div className="rounded-[20px] border border-[#e2e8ec] bg-white p-4">
            <div className="flex items-baseline justify-between">
              <span className="text-[12px] text-[#777]">합계</span>
              <span className="text-[24px] font-bold tabular-nums text-[#272727]">
                {won(total)}
                {preview && !preview.equipped && preview.dPrice !== 0 && (
                  <span className={'ml-1.5 text-[13px] ' + (preview.dPrice > 0 ? 'text-[#e5484d]' : 'text-[#2bb673]')}>
                    {preview.dPrice > 0 ? '+' : '−'}
                    {won(Math.abs(preview.dPrice))}
                  </span>
                )}
              </span>
            </div>
            <Bar v={Math.min(1, total / budget)} color={over > 0 ? '#e5484d' : 'var(--color-accent)'} />
            <div className="mt-1 text-[11px] text-[#888]">
              예산 {won(budget)} · {over > 0 ? <b className="text-[#e5484d]">{won(over)} 넘어요</b> : <>{won(-over)} 남아요</>}
              {savings.n > 0 && (
                <span className="block text-[#2bb673]">
                  중고로 사면 최대 {won(savings.won)} 아껴요 — 중고 시세가 있는 부품 {savings.n}개
                </span>
              )}
              {missing.length > 0 && (
                <span className="block text-[#c47a00]" title={missing.join(' · ')}>
                  가격 모르는 부품 {missing.length}개 빼고 — 다나와 최저가가 아직 안 잡혔어요
                </span>
              )}
            </div>
            <div className="mt-3 flex items-baseline justify-between">
              <span className="text-[12px] text-[#777]">전력</span>
              <span className="text-[13px] tabular-nums text-[#272727]">
                최대 {watts}W / {psu ? `${psu.specs.watt}W` : '파워 없음'}
              </span>
            </div>
            <Bar v={psu ? Math.min(1, watts / Number(psu.specs.watt)) : 1} color={psu && watts / Number(psu.specs.watt) < 0.77 ? '#2bb673' : '#f2a93b'} />
          </div>

          <div className="rounded-[20px] border border-[#e2e8ec] bg-white p-4">
            <div className="text-[13px] font-bold text-[#272727]">{problems.length ? `확인할 것 ${problems.length}` : '문제 없어요 ✓'}</div>
            <ul className="mt-2 flex flex-col gap-1.5">
              {problems.map((c, i) => (
                <li key={i} className={'rounded-[8px] px-2 py-1.5 text-[12px] leading-[17px] ' + (c.level === 'error' ? 'bg-[#fdecec] text-[#c4262e]' : 'bg-[#fff8ea] text-[#8a5300]')}>
                  {c.icon} {c.text}
                </li>
              ))}
            </ul>
          </div>
        </aside>
      </div>

      {below?.({ use, budget, build, qty, total, load: (b) => (setBuild(b), setSwap(null)) })}
    </div>
  )
}

// ── 용도별 성능 표 ─────────────────────────────────────────────────

function Row({ name, sub, right, tone }: { name: ReactNode; sub?: ReactNode; right: ReactNode; tone?: 'good' | 'ok' | 'bad' }) {
  const col = tone === 'good' ? 'text-[#5fd39a]' : tone === 'bad' ? 'text-[#ff7b7b]' : tone === 'ok' ? 'text-[#f2c14b]' : 'text-white'
  return (
    <li className="flex items-baseline justify-between gap-3 border-t border-white/8 py-1.5 text-[12px]">
      <span className="min-w-0">
        <span className="block truncate text-[#e4e6e9]">{name}</span>
        {sub && <span className="block truncate text-[11px] text-[#8b9198]">{sub}</span>}
      </span>
      <span className={'shrink-0 text-right font-semibold tabular-nums ' + col}>{right}</span>
    </li>
  )
}

function Need({ text }: { text: string }) {
  return <p className="rounded-[10px] bg-white/6 px-3 py-2 text-[12px] text-[#c9cdd2]">{text}</p>
}

function GamePanel({ data, res, picks }: { data: HwData; res: Res; picks: Picks }) {
  const g = gameOf(data, res, picks)
  if (!g) return <Need text="그래픽카드를 끼우면 게임 fps 가 나와요." />
  return (
    <>
      <div className="flex justify-between text-[11px] text-[#9aa1a8]">
        <span>CPU ↔ 그래픽카드 균형</span>
        <span className={g.gpuUse < 0.8 ? 'text-[#f2a93b]' : 'text-[#5fd39a]'}>
          {g.gpuUse < 0.8 ? `CPU 가 발목 (${Math.round(g.gpuUse * 100)}%)` : g.gpuUse < 0.95 ? '조금 기울어요' : '균형 좋아요'}
        </span>
      </div>
      <Bar v={g.gpuUse} color={g.gpuUse < 0.8 ? '#f2a93b' : '#5fd39a'} dark />
      <ul className="mt-2">
        {g.rows.map((r) => (
          <Row key={r.name} name={r.name} sub={r.bound === 'cpu' ? 'CPU 가 천장' : undefined} right={`${r.fps} fps`} tone={r.fps >= 144 ? 'good' : r.fps >= 60 ? undefined : 'bad'} />
        ))}
      </ul>
    </>
  )
}

/** 이 급이면 — 지금 부품이 어느 급인지, 한 급 위에서 가장 싼 부품과 그 차이. 급 기준은 아래 '이럴 때 이 급을 산다'와 같다 */
function TierHint({ label, why, next, mine }: { label: string; why: string; mine: number | null; next?: { p: Part; price: number; gain: string } }) {
  return (
    <div className="mt-3 rounded-[12px] bg-white/6 px-3 py-2.5 text-[12px] leading-[17px]">
      <div className="text-[11px] text-[#9aa1a8]">이 급이면</div>
      <div className="font-bold text-white">{label}</div>
      <p className="mt-0.5 text-[#c9cdd2]">{why}</p>
      {next && (
        <p className="mt-2 border-t border-white/8 pt-2 text-[#c9cdd2]">
          한 급 위 <b className="text-white">{next.p.name}</b> {won(next.price)}
          {mine != null && <span className="text-[#f2c14b]"> ({next.price >= mine ? '+' : '−'}{won(Math.abs(next.price - mine))})</span>} — {next.gain}
        </p>
      )}
    </div>
  )
}

function AiPanel({ data, picks }: { data: HwData; picks: Picks }) {
  const { gpu, ram, gpus } = picks
  if (!gpu) return <Need text="머신러닝·딥러닝은 그래픽카드 메모리(VRAM)가 핵심이에요 — 그래픽카드를 끼우면 모델별 속도가 나와요." />
  const vram = Number(gpu.specs.vram_gb)
  const vramTotal = vram * gpus
  const img = estimateImageSec(data.bench, gpu, data.parts)
  const ai = aiTiers(data, gpu)
  return (
    <>
      <div className="text-[11px] text-[#9aa1a8]">
        VRAM <b className="text-white">{gpus > 1 ? `${vram}GB × ${gpus}장 = ${vramTotal}GB` : `${vram}GB`}</b> · {String(gpu.specs.stack)}
        {gpu.specs.stack !== 'CUDA' && ' (CUDA 가 아니면 되는 도구가 줄어요)'}
      </div>
      {gpus > 1 && (
        <p className="mt-1 text-[11px] leading-4 text-[#8b9198]">
          여러 장은 모델을 나눠 담아 더 큰 모델이 들어가지만, 한 사람이 쓸 때 글 속도는 한 장과 비슷해요(카드를 차례로 거친다). 여러 사람이 동시에 쓰는 서빙(vLLM)은 더 빨라져요.
        </p>
      )}
      <div className="mt-2 text-[11px] font-bold text-[#9aa1a8]">언어 모델 돌리기 (Q4 양자화)</div>
      <ul>
        {data.bench.llm.models.map((m) => {
          const e = estimateLlm(data.bench, m, gpu, ramBwOf(ram), gpus)
          const w = tpsWord(data.bench, e.tps)
          return (
            <Row
              key={m.key}
              name={m.name}
              sub={e.fits ? `${m.size_gb}GB · VRAM 에 다 들어가요` : `${m.size_gb}GB · ${e.note}`}
              right={`${e.tps < 10 ? e.tps.toFixed(1) : Math.round(e.tps)} 토큰/초`}
              tone={w.tone}
            />
          )
        })}
      </ul>
      <div className="mt-2 text-[11px] font-bold text-[#9aa1a8]">이미지 생성</div>
      <ul>
        <Row name="SDXL 1024² · 30스텝" right={img == null ? 'VRAM 부족' : `${img.toFixed(1)}초/장`} tone={img == null ? 'bad' : img <= 5 ? 'good' : img <= 15 ? 'ok' : 'bad'} />
      </ul>
      <div className="mt-2 text-[11px] font-bold text-[#9aa1a8]">학습 · 미세조정</div>
      <ul>
        {data.bench.finetune.map((f) => (
          <Row
            key={f.key}
            name={f.name}
            sub={`VRAM ${f.vram_gb}GB 필요 · ${vram < f.vram_gb && vramTotal >= f.vram_gb ? `${gpus}장에 나눠(FSDP·DeepSpeed)` : f.plain}`}
            right={vramTotal >= f.vram_gb ? '✓ 돼요' : '✕ 안 돼요'}
            tone={vram >= f.vram_gb ? 'good' : vramTotal >= f.vram_gb ? 'ok' : 'bad'}
          />
        ))}
      </ul>
      <TierHint
        label={`VRAM ${ai.my.label}`}
        why={ai.my.why}
        mine={priceOf(gpu, data.prices)}
        next={ai.next && { ...ai.next.xs[0], gain: `VRAM ${ai.next.xs[0].vram}GB 로 더 큰 모델을 통째로` }}
      />
    </>
  )
}

function ServerPanel({ picks }: { picks: Picks }) {
  const { cpu, ram, mb, cs } = picks
  if (!cpu) return <Need text="CPU 를 끼우면 코어·메모리가 나와요." />
  const ramGb = ram ? Number(ram.specs.capacity_gb) * picks.sticks : 0
  const threads = Number(cpu.specs.threads)
  // 가상머신 어림 — vCPU 2개·메모리 8GB 짜리를 몇 대 띄우나(호스트 몫 vCPU 2·8GB 는 뺐다). 실제는 쓰는 일에 따라 다르다
  const vms = Math.max(0, Math.min(Math.floor((threads - 2) / 2), Math.floor((ramGb - 8) / 8)))
  return (
    <ul>
      <Row name="코어 / 스레드" right={`${cpu.specs.cores} / ${threads}`} />
      <Row name="메모리" sub={ram ? `${picks.sticks}채널 × ${ram.specs.capacity_gb}GB${ram.specs.ecc ? ' · ECC' : ''}` : undefined} right={ramGb ? `${ramGb}GB` : '없음'} tone={ramGb >= 64 ? 'good' : ramGb ? 'ok' : 'bad'} />
      <Row name="ECC 메모리" sub="메모리 오류를 스스로 고친다 — 오래 켜 두는 서버의 기본" right={ram?.specs.ecc ? '예' : '아니오'} tone={ram?.specs.ecc ? 'good' : 'ok'} />
      <Row name="PCIe 레인" sub="NVMe·네트워크 카드·그래픽카드를 얼마나 꽂나" right={cpu.specs.pcie_lanes ? `${cpu.specs.pcie_lanes}개` : '—'} />
      <Row name="원격 관리(IPMI)" sub="꺼져 있어도 네트워크로 켜고 화면을 본다" right={mb?.specs.ipmi ? '있어요' : mb ? '없어요' : '—'} tone={mb?.specs.ipmi ? 'good' : 'ok'} />
      <Row name="랙 높이" right={cs?.specs.rack_u ? `${cs.specs.rack_u}U` : cs ? '랙 아님(타워)' : '—'} />
      <Row name="가상머신 어림" sub="vCPU 2·메모리 8GB 짜리 기준 · 호스트 몫 뺌" right={`${vms}대`} />
    </ul>
  )
}

/** RAID 별 쓸 수 있는 용량과 견디는 고장 — 디스크 크기가 모두 같다고 본다 */
function raidRows(n: number, tb: number) {
  return [
    { name: 'RAID 0 (묶기)', ok: n >= 2, use: n * tb, why: '하나만 고장 나도 전부 잃어요', need: '2개 이상' },
    { name: 'RAID 1 (거울)', ok: n >= 2, use: tb, why: `${n - 1}개 고장까지 견뎌요`, need: '2개 이상' },
    { name: 'RAID 5', ok: n >= 3, use: (n - 1) * tb, why: '1개 고장까지 견뎌요', need: '3개 이상' },
    { name: 'RAID 6', ok: n >= 4, use: (n - 2) * tb, why: '2개 고장까지 견뎌요', need: '4개 이상' },
    { name: 'RAID 10', ok: n >= 4 && n % 2 === 0, use: (n / 2) * tb, why: '짝마다 1개 고장까지 견뎌요', need: '4개 이상 짝수' },
  ]
}

function NasPanel({ picks }: { picks: Picks }) {
  const { hdd, hdds: n } = picks
  if (!hdd) return <Need text="HDD 를 끼우면 용량·RAID 가 나와요." />
  const tb = Number(hdd.specs.capacity_tb)
  return (
    <>
      <ul>
        <Row name="디스크" sub={`${hdd.name} × ${n}`} right={`${tb * n}TB`} />
        {raidRows(n, tb).map((r) => (
          <Row key={r.name} name={r.name} sub={r.ok ? r.why : `${r.need}부터`} right={r.ok ? `${r.use}TB` : '—'} tone={!r.ok ? undefined : r.name.startsWith('RAID 0') ? 'bad' : 'good'} />
        ))}
        <Row name="HDD 전력" sub="데이터시트 평균 동작 전력 · 모르면 한 개 8W" right={`${hddWatts(hdd, n)}W`} />
        <Row name="기록 방식" sub="NAS·RAID 에는 CMR 을 권한다(SMR 은 다시 맞추는 데 오래 걸린다)" right={hdd.specs.cmr ? 'CMR' : 'SMR'} tone={hdd.specs.cmr ? 'good' : 'bad'} />
      </ul>
      <p className="mt-2 text-[11px] leading-4 text-[#8b9198]">TB 는 제조사 표기(1TB = 10¹² 바이트)예요 — 운영체제는 약 9% 작게 보여 줘요.</p>
    </>
  )
}

function DevPanel({ data, use, picks }: { data: HwData; use: UseDef; picks: Picks }) {
  const { cpu, ram } = picks
  if (!cpu) return <Need text="CPU 를 끼우면 빌드 시간이 나와요." />
  const ramGb = ram ? Number(ram.specs.capacity_gb) * picks.sticks : 0
  const needRam = Math.max(32, use.min_ram_gb ?? 0)
  const { mins: min, step, my } = devTiers(data, cpu)
  return (
    <>
    <ul>
      <Row name="풀 빌드" sub="대형 C++/자바 프로젝트 · 9950X 10분 기준" right={`${min.toFixed(1)}분`} tone={min <= 12 ? 'good' : min <= 20 ? 'ok' : 'bad'} />
      <Row name="코어 / 스레드" sub="도커·IDE·브라우저를 같이 띄울 여유" right={`${cpu.specs.cores} / ${cpu.specs.threads}`} />
      <Row name="메모리" sub={`도커·여러 IDE 라면 ${needRam}GB 이상`} right={ramGb ? `${ramGb}GB` : '없음'} tone={ramGb >= needRam ? 'good' : 'bad'} />
      <Row name="내장 그래픽" sub="그래픽카드 없이 화면이 나오나" right={cpu.specs.igpu ? '있어요' : '없어요'} tone={cpu.specs.igpu ? 'good' : 'ok'} />
    </ul>
    {my && (
      <TierHint
        label={my.label}
        why={my.why}
        mine={priceOf(cpu, data.prices)}
        next={step && step.p.id !== cpu.id ? { ...step, gain: `풀 빌드 ${min.toFixed(1)}분 → ${step.min.toFixed(1)}분` } : undefined}
      />
    )}
    </>
  )
}

function VideoPanel({ data, picks }: { data: HwData; picks: Picks }) {
  const { gpu, ram } = picks
  const v = gpu ? data.bench.video?.gpu[gpu.id] : undefined
  if (!gpu || !data.bench.video) return <Need text="그래픽카드를 끼우면 영상 편집 점수가 나와요." />
  if (!v) return <Need text={`${gpu.name} 은 DaVinci Resolve 실측 점수가 아직 없어요.`} />
  const vm = data.bench.video
  const vram = Number(gpu.specs.vram_gb)
  const ramGb = ram ? Number(ram.specs.capacity_gb) * picks.sticks : 0
  const vt = videoTiers(data, gpu)
  return (
    <>
      <div className="flex justify-between text-[11px] text-[#9aa1a8]">
        <span>효과 점수 (RTX 5090 = {Math.round(vm.effects_top)})</span>
        <span>{Math.round((v.effects / vm.effects_top) * 100)}%</span>
      </div>
      <Bar v={v.effects / vm.effects_top} color="#8b5cf6" dark />
      <ul className="mt-2">
        <Row name="총점" sub="PugetBench for DaVinci Resolve" right={v.overall.toLocaleString()} />
        <Row name="폰·카메라 원본 재생" sub="H.264·HEVC Long-GOP" right={Math.round(v.longgop)} />
        <Row name="10비트 4:2:2 하드웨어 디코딩" right={v.dec422.length ? v.dec422.join('·').toUpperCase() : '안 돼요'} tone={v.dec422.length ? 'good' : 'bad'} />
        <Row name="AV1 인코딩" right={v.av1_enc ? '돼요' : '안 돼요'} tone={v.av1_enc ? 'good' : 'ok'} />
        <Row name="4K 편집 VRAM" sub={`${vm.vram_min_gb.uhd}GB 이상 권장`} right={`${vram}GB`} tone={vram >= vm.vram_min_gb.uhd ? 'good' : 'bad'} />
        <Row name="4K 편집 메모리" sub={`${vm.ram_min_gb.uhd}GB 이상 권장`} right={ramGb ? `${ramGb}GB` : '없음'} tone={ramGb >= vm.ram_min_gb.uhd ? 'good' : 'bad'} />
      </ul>
      {vt?.my && (
        <TierHint
          label={vt.my.label}
          why={vt.my.why}
          mine={priceOf(gpu, data.prices)}
          next={vt.step && { ...vt.step, gain: `효과 점수 ${Math.round(v.effects)} → ${Math.round(vt.step.v.effects)}` }}
        />
      )}
    </>
  )
}

function Bar({ v, color, dark = false }: { v: number; color: string; dark?: boolean }) {
  return (
    <div className={'mt-1.5 h-2 overflow-hidden rounded-full ' + (dark ? 'bg-white/10' : 'bg-[#eef0f2]')}>
      <div className="h-full rounded-full transition-[width] duration-300" style={{ width: `${Math.max(2, Math.min(1, v) * 100)}%`, background: color }} />
    </div>
  )
}

function Delta({ v, good, text }: { v: number; good: boolean; text: string }) {
  if (!v) return null
  return (
    <span className={'font-semibold ' + (good ? 'text-[#2bb673]' : 'text-[#e5484d]')}>
      {v > 0 ? '▲' : '▼'}
      {text}
    </span>
  )
}

/** 그래픽카드 두 번째 칸 — 일부러 잠가 둔 칸. 왜 못 끼는지를 게임의 '잠긴 슬롯'처럼 설명한다 */
function LockedSlot({ mbName, pcie }: { mbName?: string; pcie: string | null }) {
  return (
    <div className="flex flex-col items-center px-4 py-10 text-center">
      <span className="text-[44px]" aria-hidden>
        🔒
      </span>
      <h2 className="mt-2 text-[18px] font-bold text-[#272727]">그래픽카드 2장은 잠겨 있어요</h2>
      <ul className="mt-4 max-w-[520px] text-left text-[13px] leading-[21px] text-[#555] list-disc pl-5">
        <li>게임에서 그래픽카드 두 장을 묶는 SLI·CrossFire 는 지원이 끝났어요 — 두 장을 꽂아도 게임 fps 는 오르지 않아요.</li>
        <li>
          일반 CPU·보드{mbName ? `(${mbName})` : ''}는 그래픽카드용 고속 슬롯이 하나{pcie ? `(${pcie})` : ''}예요. 두 번째 긴 슬롯은 대개 칩셋을 거치는 x4 배선이라 거기 꽂은 카드는 제 성능이 안 나와요.
        </li>
        <li>파워·발열·케이스 공간도 두 배로 필요해요.</li>
      </ul>
      <p className="mt-4 text-[12px] text-[#888]">로컬 AI 처럼 그래픽 메모리를 합쳐 쓰는 용도는 예외예요 — 위의 'AI PC' 에서 그래픽카드를 여러 장 꼽을 수 있어요.</p>
    </div>
  )
}
