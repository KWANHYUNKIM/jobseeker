import {
  CATEGORY_ORDER,
  groupOffers,
  systemWatts,
  type Build,
  type Category,
  type HwData,
  type Model,
  type Part,
  type Qty,
  type UseDef,
} from './hardware'

// 조립 3D — '조립된 PC 를 한눈에'(Penpot 「PC 조립 · 3D 개선안」 1~5).
//
// 3D 는 렌더 이미지가 아니라 **공식 치수로 그린 상자 모형**이다. 부품(parts.json)은 칩·급 단위라
// 길이를 모른다 — 크기는 그 부품의 대표 제품(다나와 인기순 1위 매물이 걸린 models/ 제품)의 공식
// 사양에서 읽고, 제품 치수가 없으면 규격 기본값(ATX 305×244, M.2 2280…)이나 보통 크기로 그리고
// `est` 를 단다(화면이 '보통 크기'라고 적는다).
//
// 담기 전 충돌(fitIssues)은 그 치수로 잰다 — checkBuild 가 급 단위라 '확인하라'(warn)로만 말하던
// 그래픽카드 길이·쿨러 높이·파워 길이를 제품 숫자로 '안 들어간다'까지 말한다.

export interface Dims {
  /** 표에 적는 순서 그대로(가로 × 세로 × 깊이) — 부품마다 뜻이 다르다(text 가 풀어 쓴다) */
  a: number
  b: number
  c?: number
  /** '304 × 126 × 61 mm' 같은 표 문구 */
  text: string
  /** 제품 공식 치수가 아니라 규격 기본값·보통 크기로 그렸다 */
  est: boolean
  /** 어느 제품의 치수인가 */
  model?: string
}

const num = (v: unknown): number | null => {
  const n = Number(v)
  return v == null || v === '' || !Number.isFinite(n) || n <= 0 ? null : n
}

/** 대표 제품 — 오늘 매물 중 다나와 인기순이 가장 앞인 매물이 걸린 제품. 매물이 없으면 치수가 있는 첫 제품 */
export function repModel(part: Part | undefined, models: Model[] | null, data: HwData): Model | null {
  if (!part || !models?.length) return null
  const offers = data.prices[part.id]?.offers ?? []
  const { byModel } = groupOffers(offers, models)
  let best: Model | null = null
  let bestRank = Infinity
  for (const m of models) {
    const os = byModel.get(m.id) ?? []
    const r = Math.min(...os.map((o) => o.rank ?? 999))
    if (os.length && r < bestRank) {
      best = m
      bestRank = r
    }
  }
  return best ?? models.find((m) => num(m.specs.length_mm) || num(m.specs.height_mm) || num(m.specs.width_mm)) ?? models[0]
}

/** 보드 규격 — 제품 규격이 있으면 그것, 없으면 칩셋이 나오는 규격 중 케이스에 맞는 가장 큰 것 */
export function boardForm(mb: Part | undefined, model: Model | null, cs: Part | undefined): 'ATX' | 'M-ATX' | 'Mini-ITX' {
  const own = String(model?.specs.form ?? '')
  if (/itx/i.test(own)) return 'Mini-ITX'
  if (/m-?atx|micro/i.test(own)) return 'M-ATX'
  if (/atx/i.test(own)) return 'ATX'
  const forms = String(mb?.specs.forms ?? 'ATX')
  const small = cs?.specs.form === 'M-ATX'
  if (!small && /(^|[^-])ATX/.test(forms.replace('M-ATX', ''))) return 'ATX'
  if (forms.includes('M-ATX')) return 'M-ATX'
  return forms.includes('ITX') ? 'Mini-ITX' : 'ATX'
}

const BOARD_MM: Record<string, [number, number]> = { ATX: [305, 244], 'M-ATX': [244, 244], 'Mini-ITX': [170, 170] }
// 폭·높이·깊이(mm). 랙은 19인치 랙에 들어가는 몸통 폭 430mm(귀 빼고) · 1U = 44.45mm(EIA-310) — 깊이는 이 급의 흔한 값.
// NAS 는 이 급의 대표 제품(Jonsbo N2 · Fractal Node 804)에 가까운 값이다 — 제품 치수가 없으니 추정으로 표시된다.
const CASE_DEFAULT: Record<string, [number, number, number]> = {
  'M-ATX': [205, 400, 410],
  ATX: [225, 475, 450],
  'E-ATX': [245, 540, 520],
  'NAS-ITX': [226, 230, 302],
  'NAS-ATX': [344, 307, 389],
  'rack-1U': [430, 44, 500],
  'rack-2U': [430, 89, 560],
  'rack-4U': [430, 178, 650],
}

/** 조립 모양 — 타워(개인 PC·AI PC) · NAS(앞에 디스크 칸) · 랙(눕힌 섀시) */
export type Layout = 'tower' | 'nas' | 'rack'
export const layoutOf = (cs: Part | undefined): Layout => {
  const f = String(cs?.specs.form ?? '')
  return f.startsWith('rack') ? 'rack' : f.startsWith('NAS') ? 'nas' : 'tower'
}

/** 3.5인치 디스크 크기(mm) — SFF-8301 */
const HDD_MM = { w: 101.6, h: 26.1, d: 147 }

/**
 * i 번째 HDD 자리(장면 좌표, 가운데·크기). 타워는 앞 아래에서 위로 쌓는다(케이지 한 칸 30mm). NAS 는 같은 쌓기를
 * 앞판에 붙인다(앞에서 꽂는 베이). 랙은 앞판을 따라 옆으로 한 줄 — 4U 는 세워서, 2U·1U 는 높이가 모자라 눕혀서 꽂는다.
 * 줄이 차면 다음 줄(타워·NAS 는 안쪽 열, 랙은 뒤쪽 줄)로 넘긴다.
 */
export function hddSpot(f: Frame, i: number) {
  if (f.layout === 'rack') {
    const stand = f.W >= 120
    const w = stand ? HDD_MM.w : HDD_MM.h, h = stand ? HDD_MM.h : HDD_MM.w
    const per = Math.max(1, Math.floor((f.H - 40) / (h + 6)))
    const row = Math.floor(i / per), k = i % per
    return { x: f.W / 2 - 8 - w / 2, y: -f.H / 2 + 20 + h / 2 + k * (h + 6), z: f.D / 2 - 10 - HDD_MM.d / 2 - row * (HDD_MM.d + 20), w, h, d: HDD_MM.d }
  }
  const x0 = f.W / 2 - 22 - 75, y0 = f.H / 2 - 14 - 60
  const per = Math.max(1, Math.floor((y0 - (-f.H / 2 + 33)) / 30) + 1)
  const col = Math.floor(i / per), k = i % per
  const z = f.layout === 'nas' ? f.D / 2 - 12 - HDD_MM.d / 2 : f.D / 2 - 45 - 74
  return { x: x0 - col * 110, y: y0 - k * 30, z, w: HDD_MM.w, h: HDD_MM.h, d: HDD_MM.d }
}

/** 그래픽카드 한 장이 차지하는 슬롯 칸 수 — 제품 값이 없으면 두께로(2칸 이상) */
export const gpuSlotsOf = (thickness: number, slots?: number | null) => slots ?? Math.max(2, Math.ceil(thickness / 20.32))

/** 그래픽카드 보통 크기(길이·높이·두께) — 제품 치수가 없을 때. 전력이 클수록 길고 두껍다 */
function gpuTypical(gpu: Part): [number, number, number] {
  const w = Number(gpu.specs.tdp_w) || 200
  if (w <= 160) return [245, 115, 42]
  if (w <= 260) return [295, 122, 52]
  if (w <= 380) return [325, 135, 65]
  return [350, 145, 75]
}

export function dimsOf(cat: Category, part: Part | undefined, model: Model | null, ctx: { case?: Part; boardModel?: Model | null; mainboard?: Part } = {}): Dims | null {
  if (!part) return null
  const s = model?.specs ?? {}
  const name = model?.name
  const mm = (xs: (number | null | undefined)[], tail = '') => xs.filter((x) => x != null).map((x) => Math.round(Number(x))).join(' × ') + ' mm' + tail
  switch (cat) {
    case 'case': {
      const d0 = CASE_DEFAULT[String(part.specs.form)] ?? CASE_DEFAULT.ATX
      const w = num(s.width_mm), h = num(s.height_mm), d = num(s.depth_mm)
      const est = !(w && h && d)
      const a = w ?? d0[0], b = h ?? d0[1], c = d ?? d0[2]
      return { a, b, c, text: mm([a, b, c]), est, model: est ? undefined : name }
    }
    case 'gpu': {
      const t = gpuTypical(part)
      const L = num(s.length_mm), H = num(s.width_mm), T = num(s.thickness_mm)
      const est = !L
      const a = L ?? t[0], b = H ?? t[1], c = T ?? t[2]
      return { a, b, c, text: mm([a, b, c]), est, model: est ? undefined : name }
    }
    case 'mainboard': {
      const f = boardForm(part, ctx.boardModel ?? model, ctx.case)
      const [a, b] = BOARD_MM[f]
      return { a, b, text: `${a} × ${b} mm · ${f}`, est: !model?.specs.form, model: model?.specs.form ? name : undefined }
    }
    case 'cpu': {
      const amd = String(part.specs.socket).startsWith('AM')
      const [a, b] = amd ? [40, 40] : [37.5, 45]
      return { a, b, text: `${a} × ${b} mm · ${part.specs.socket} 소켓`, est: false }
    }
    case 'cooler': {
      if (part.specs.radiator_mm) {
        const r = Number(part.specs.radiator_mm)
        return { a: r + 30, b: 120, c: 52, text: `${r + 30} × 120 × 52 mm · 라디에이터+팬`, est: true }
      }
      const h = num(s.height_mm) ?? num(part.specs.height_mm) ?? 155
      const dual = /dual|듀얼/i.test(part.id + part.name)
      const a = num(s.width_mm) ?? 125, c = num(s.depth_mm) ?? (dual ? 135 : 75)
      return { a, b: h, c, text: mm([a, h, c]), est: !num(s.height_mm), model: num(s.height_mm) ? name : undefined }
    }
    case 'ram':
      return { a: 133, b: 42, text: '133 × 42 mm · 2개', est: false }
    case 'ssd':
      return /sata|2\.5/i.test(String(part.specs.form ?? part.specs.interface))
        ? { a: 100, b: 70, c: 7, text: '100 × 70 × 7 mm · 2.5인치', est: false }
        : { a: 80, b: 22, text: '80 × 22 mm · M.2 2280', est: false }
    case 'hdd':
      return { a: 147, b: 102, c: 26, text: '147 × 102 × 26 mm · 3.5인치', est: false }
    case 'psu': {
      const L = num(s.length_mm)
      return { a: 150, b: L ?? 140, c: 86, text: mm([150, L ?? 140, 86]), est: !L, model: L ? name : undefined }
    }
  }
  return null
}

// ── 담기 전 충돌 ────────────────────────────────────────────────────

export interface Fit {
  key: 'gpu-length' | 'cooler-height' | 'radiator' | 'psu-length'
  cats: Category[]
  /** 빨간 딱지 문구 — '그래픽카드 길이' */
  title: string
  /** 'GPU 길이 336 mm > 케이스 허용 320 mm' */
  text: string
  /** '앞 팬 프레임에 16 mm 닿아요' */
  detail: string
  /** '해결 · 320 mm 이하 그래픽카드, 또는 허용 336 mm 이상 케이스' */
  fix: string
  /** 넘친 길이(mm) */
  over: number
  /** 허용 한도(mm) — 3D 가 경계면을 긋는다 */
  limit: number
}

export type ModelsByCat = Partial<Record<Category, Model | null>>

/** 케이스 한도 — 제품 사양이 있으면 그것, 없으면 급(parts.json)의 값 */
function caseLimit(cs: Part, csModel: Model | null | undefined, key: string): number | null {
  return num(csModel?.specs[key]) ?? num(cs.specs[key])
}

export function fitIssues(build: Build, parts: Part[], models: ModelsByCat): Fit[] {
  const m = new Map(parts.map((p) => [p.id, p]))
  const get = (c: Category) => (build[c] ? m.get(build[c]!) : undefined)
  const cs = get('case')
  if (!cs) return []
  const out: Fit[] = []
  const gpu = get('gpu')
  if (gpu) {
    const d = dimsOf('gpu', gpu, models.gpu ?? null)!
    const lim = caseLimit(cs, models.case, 'max_gpu_mm')
    if (lim && d.a > lim) {
      out.push({
        key: 'gpu-length',
        cats: ['gpu', 'case'],
        title: '그래픽카드 길이',
        text: `GPU 길이 ${Math.round(d.a)} mm > 케이스 허용 ${lim} mm`,
        detail: `앞 팬 프레임에 ${Math.round(d.a - lim)} mm 닿아요. 빨간 부분이 겹치는 곳이에요.`,
        fix: `${lim} mm 이하 그래픽카드, 또는 허용 ${Math.ceil(d.a / 10) * 10} mm 이상 케이스`,
        over: d.a - lim,
        limit: lim,
      })
    }
  }
  const cooler = get('cooler')
  if (cooler && !cooler.specs.radiator_mm) {
    const d = dimsOf('cooler', cooler, models.cooler ?? null)!
    const lim = caseLimit(cs, models.case, 'max_cooler_mm')
    if (lim && d.b > lim) {
      out.push({
        key: 'cooler-height',
        cats: ['cooler', 'case'],
        title: 'CPU 쿨러 높이',
        text: `쿨러 높이 ${Math.round(d.b)} mm > 케이스 허용 ${lim} mm`,
        detail: `옆 유리에 ${Math.round(d.b - lim)} mm 걸려 패널을 닫을 수 없어요.`,
        fix: `${lim} mm 이하 쿨러, 또는 수랭 쿨러`,
        over: d.b - lim,
        limit: lim,
      })
    }
  }
  if (cooler?.specs.radiator_mm) {
    const r = Number(cooler.specs.radiator_mm)
    const lim = caseLimit(cs, models.case, 'max_radiator_mm')
    if (lim && r > lim) {
      out.push({
        key: 'radiator',
        cats: ['cooler', 'case'],
        title: '라디에이터 크기',
        text: `라디에이터 ${r} mm > 케이스 허용 ${lim} mm`,
        detail: '라디에이터를 달 자리가 모자라요.',
        fix: `${lim} mm 이하 수랭, 또는 공랭 쿨러`,
        over: r - lim,
        limit: lim,
      })
    }
  }
  const psu = get('psu')
  if (psu) {
    const d = dimsOf('psu', psu, models.psu ?? null)!
    const lim = num(models.case?.specs.psu_max_mm)
    if (lim && !d.est && d.b > lim) {
      out.push({
        key: 'psu-length',
        cats: ['psu', 'case'],
        title: '파워 길이',
        text: `파워 길이 ${Math.round(d.b)} mm > 케이스 허용 ${lim} mm`,
        detail: '파워 칸에 다 들어가지 않거나 선을 꽂을 자리가 없어요.',
        fix: `${lim} mm 이하 파워, 또는 파워 칸이 긴 케이스`,
        over: d.b - lim,
        limit: lim,
      })
    }
  }
  return out
}

// ── 성능 점수·전력 ──────────────────────────────────────────────────

/** 성능 점수(0~100) — 이 용도의 가중치로 그래픽카드·CPU 지수를 섞고, 가장 빠른 두 부품 = 100 으로 놓는다 */
export function perfScore(build: Build, use: UseDef, data: HwData): number {
  const m = new Map(data.parts.map((p) => [p.id, p]))
  const top = (c: Category) => Math.max(1, ...data.parts.filter((p) => p.category === c).map((p) => p.perf.index))
  const idx = (c: Category) => (build[c] ? (m.get(build[c]!)?.perf.index ?? 0) : 0)
  const wg = use.no_gpu ? 0 : use.weights.gpu
  const wc = use.weights.cpu
  if (wg + wc <= 0) return 0
  return Math.round((100 * (wg * (idx('gpu') / top('gpu')) + wc * (idx('cpu') / top('cpu')))) / (wg + wc))
}

export function powerOf(build: Build, parts: Part[]): { need: number; psu: number | null } {
  const m = new Map(parts.map((p) => [p.id, p]))
  const get = (c: Category) => (build[c] ? m.get(build[c]!) : undefined)
  const psu = get('psu')
  return { need: systemWatts(get('cpu'), get('gpu')), psu: psu ? Number(psu.specs.watt) : null }
}

// ── 3D 배치 ────────────────────────────────────────────────────────
//
// 좌표는 mm, 원점은 케이스 한가운데. x = 폭(-: 유리 옆판, +: 보드 받침), y = 높이(-: 위, CSS 처럼 아래가 +),
// z = 깊이(-: 뒤, +: 앞). 보드는 받침 쪽 벽에 세워 붙고, 부품은 보드 면에서 유리 쪽(-x)으로 튀어나온다.

export type Tone = 'case' | 'part' | 'focus' | 'preview' | 'bad' | 'ghost'

export interface Box {
  key: string
  cat: Category
  x: number
  y: number
  z: number
  w: number
  h: number
  d: number
  tone: Tone
  /** 부품 모양 힌트 — 색과 무늬를 고른다 */
  kind: 'shell' | 'board' | 'chip' | 'tower' | 'fan' | 'stick' | 'card' | 'brick' | 'drive' | 'limit' | 'over'
}

export interface Anchor {
  cat: Category
  x: number
  y: number
  z: number
  label: string
  tone: Tone
}

/** 실제 부착 위치를 다시 쓰는 기준선(mm) — 3D 렌더러가 보드 부품·선 경로를 여기서 잡는다 */
export interface Frame {
  W: number
  H: number
  D: number
  /** 보드 받침(트레이) 면의 x, 보드 앞면(부품이 붙는 면)의 x */
  trayX: number
  face: number
  boardTop: number
  boardRear: number
  boardH: number
  boardD: number
  form: 'ATX' | 'M-ATX' | 'Mini-ITX'
  cpuY: number
  cpuZ: number
  /** 첫 x16 슬롯 줄의 y — 그래픽카드 PCB 윗면 */
  slotY: number
  gpuRear: number
  /** 파워 덮개(슈라우드) 윗면의 y */
  shroudTop: number
  /** 조립 모양 — 랙은 이 좌표(세운 타워) 그대로 깎은 뒤 world 가 통째로 -90° 돌려 눕힌다 */
  layout: Layout
}

export interface Scene {
  size: { w: number; h: number; d: number }
  boxes: Box[]
  anchors: Anchor[]
  frame: Frame
  /** 이 장면(보는 중 후보 포함)에 들어간 부품과 대표 제품 */
  slots: Partial<Record<Category, { part: Part; model: Model | null }>>
  /** 같은 부품 개수 — 그래픽카드 장수(AI PC)·HDD 개수(NAS·서버) */
  qty: { gpu: number; hdd: number }
}

export interface SceneInput {
  build: Build
  parts: Part[]
  models: ModelsByCat
  /** 눌러 본 분류 — 그 부품을 강조한다 */
  focus?: Category | null
  /** 담기 전에 '보는 중'인 후보(focus 분류에 들어간다) */
  preview?: string | null
  catName: (c: Category) => string
  /** 같은 부품 개수 — 적지 않으면 1 */
  qty?: Qty
}

export function sceneOf({ build, parts, models, focus, preview, catName, qty = {} }: SceneInput): Scene {
  const m = new Map(parts.map((p) => [p.id, p]))
  const b: Build = preview && focus ? { ...build, [focus]: preview } : build
  const get = (c: Category) => (b[c] ? m.get(b[c]!) : undefined)
  const fits = fitIssues(b, parts, models)
  const badCats = new Set<Category>(fits.flatMap((f) => f.cats.filter((c) => c !== 'case')))
  const toneOf = (c: Category): Tone => (badCats.has(c) ? 'bad' : preview && focus === c ? 'preview' : focus === c ? 'focus' : 'part')

  const cs = get('case')
  const csD = dimsOf('case', cs ?? ({ specs: { form: 'ATX' } } as unknown as Part), models.case ?? null)!
  const layout = layoutOf(cs)
  // 랙은 세운 타워처럼 깎는다 — 타워의 폭(x, 보드에서 유리까지) = 랙의 높이, 타워의 높이(y) = 랙의 폭
  const rack = layout === 'rack'
  const W = rack ? csD.b : csD.a, H = rack ? csD.a : csD.b, D = csD.c!
  const nGpu = Math.max(1, qty.gpu ?? 1), nHdd = Math.max(1, qty.hdd ?? 1)
  const boxes: Box[] = []
  const anchors: Anchor[] = []
  const add = (x: Omit<Box, 'key'>, key?: string) => boxes.push({ key: key ?? `${x.cat}-${boxes.length}`, ...x })

  // 케이스 껍데기 — 면마다 따로 그린다(유리·메시·판)
  const caseTone: Tone = focus === 'case' ? 'focus' : 'case'
  add({ cat: 'case', kind: 'shell', x: 0, y: 0, z: 0, w: W, h: H, d: D, tone: caseTone }, 'case-shell')
  anchors.push({ cat: 'case', x: -W / 2, y: H / 2 - 30, z: D / 2 - 30, label: cs ? catName('case') : `${catName('case')} 자리`, tone: cs ? caseTone : 'ghost' })

  // 보드
  const mbPart = get('mainboard')
  const form = boardForm(mbPart, models.mainboard ?? null, cs)
  const [bh, bd] = BOARD_MM[form]
  const trayX = rack ? W / 2 - 8 : W / 2 - 22 // 랙은 보드가 바닥판에 바로 앉는다
  const face = trayX - 2
  const boardTop = -H / 2 + 28
  const boardRear = -D / 2 + 22
  if (mbPart) {
    add({ cat: 'mainboard', kind: 'board', x: trayX, y: boardTop + bh / 2, z: boardRear + bd / 2, w: 3, h: bh, d: bd, tone: toneOf('mainboard') })
    // 이름표·카메라는 보드에서 보이는 곳(CPU 와 그래픽카드 사이, 메모리 앞)에 — 아래쪽은 그래픽카드에 가린다
    anchors.push({ cat: 'mainboard', x: face, y: boardTop + 125, z: boardRear + bd - 22, label: catName('mainboard'), tone: toneOf('mainboard') })
  } else {
    add({ cat: 'mainboard', kind: 'board', x: trayX, y: boardTop + bh / 2, z: boardRear + bd / 2, w: 3, h: bh, d: bd, tone: 'ghost' })
    anchors.push({ cat: 'mainboard', x: face, y: boardTop + bh / 2, z: boardRear + bd / 2, label: `${catName('mainboard')} 자리`, tone: 'ghost' })
  }

  // CPU · 쿨러
  const cpuY = boardTop + 78
  const cpuZ = boardRear + Math.min(118, bd * 0.48)
  const cpu = get('cpu')
  if (cpu) add({ cat: 'cpu', kind: 'chip', x: face - 3, y: cpuY, z: cpuZ, w: 6, h: 40, d: 40, tone: toneOf('cpu') })
  const cooler = get('cooler')
  if (cooler) {
    const cd = dimsOf('cooler', cooler, models.cooler ?? null)!
    const t = toneOf('cooler')
    if (cooler.specs.radiator_mm) {
      add({ cat: 'cooler', kind: 'chip', x: face - 6 - 22, y: cpuY, z: cpuZ, w: 44, h: 62, d: 62, tone: t })
      const r = cd.a
      add({ cat: 'cooler', kind: 'fan', x: face - 18 - 60, y: -H / 2 + 6 + 26, z: Math.min(D / 2 - 30 - r / 2, 0), w: 120, h: 52, d: r, tone: t })
      anchors.push({ cat: 'cooler', x: face - 70, y: -H / 2 + 20, z: 0, label: catName('cooler'), tone: t })
    } else {
      add({ cat: 'cooler', kind: 'tower', x: face - 6 - cd.b / 2, y: cpuY, z: cpuZ, w: cd.b, h: cd.a, d: cd.c!, tone: t })
      anchors.push({ cat: 'cooler', x: face - 6 - cd.b, y: cpuY - cd.a / 2 + 10, z: cpuZ, label: catName('cooler'), tone: t })
    }
  } else if (cpu) {
    anchors.push({ cat: 'cpu', x: face - 6, y: cpuY, z: cpuZ, label: 'CPU', tone: toneOf('cpu') })
  }
  if (!cpu) anchors.push({ cat: 'cpu', x: face - 6, y: cpuY, z: cpuZ, label: 'CPU 자리', tone: 'ghost' })

  // 메모리 두 장 — CPU 앞쪽에 세로로
  const ram = get('ram')
  if (ram) {
    const t = toneOf('ram')
    for (const i of [0, 1]) add({ cat: 'ram', kind: 'stick', x: face - 21, y: cpuY - 2, z: cpuZ + 62 + i * 9, w: 42, h: 133, d: 7, tone: t })
    anchors.push({ cat: 'ram', x: face - 42, y: cpuY - 60, z: cpuZ + 70, label: catName('ram'), tone: t })
  }

  // SSD — CPU 와 그래픽카드 슬롯 사이
  // 확장 슬롯 — ATX 규격 슬롯 간격 20.32mm, 맨 아래 슬롯 중심이 보드 아래 끝에서 약 15mm. ATX(7칸)·M-ATX(4칸)
  // 모두 맨 위 슬롯이 보드 위 끝에서 ~168mm 로 같은 자리다(그래서 같은 케이스 뒤판 슬롯에 맞는다).
  const SLOTS = { ATX: 7, 'M-ATX': 4, 'Mini-ITX': 1 } as const
  const slotY = boardTop + bh - 15 - (SLOTS[form] - 1) * 20.32
  const ssd = get('ssd')
  if (ssd) {
    const sd = dimsOf('ssd', ssd, null)!
    const t = toneOf('ssd')
    if (sd.c) add({ cat: 'ssd', kind: 'drive', x: 0, y: H / 2 - 30, z: D / 2 - 70, w: sd.b, h: sd.c, d: sd.a, tone: t })
    else add({ cat: 'ssd', kind: 'drive', x: face - 3, y: slotY - 28, z: cpuZ, w: 4, h: 22, d: 80, tone: t })
    anchors.push({ cat: 'ssd', x: face - 4, y: slotY - 28, z: cpuZ + 30, label: 'SSD', tone: t })
  }

  // 그래픽카드 — 뒤 브래킷에서 앞으로 뻗는다. 케이스 한도를 넘으면 넘친 부분을 따로 그린다.
  const gpu = get('gpu')
  const gpuRear = -D / 2 + 14
  if (gpu) {
    const gd = dimsOf('gpu', gpu, models.gpu ?? null)!
    const t = toneOf('gpu')
    const L = gd.a, Hc = gd.b, T = gd.c!
    const x = face - 6 - Hc / 2
    const y = slotY + T / 2
    const fit = fits.find((f) => f.key === 'gpu-length')
    if (fit) {
      const inL = fit.limit
      add({ cat: 'gpu', kind: 'card', x, y, z: gpuRear + inL / 2, w: Hc, h: T, d: inL, tone: t })
      add({ cat: 'gpu', kind: 'over', x, y, z: gpuRear + inL + fit.over / 2, w: Hc + 2, h: T + 2, d: fit.over, tone: 'bad' })
      add({ cat: 'case', kind: 'limit', x: x, y: y, z: gpuRear + inL, w: Hc + 40, h: T + 60, d: 1, tone: 'bad' })
      anchors.push({ cat: 'gpu', x: x - Hc / 2, y: y - T / 2, z: gpuRear + inL, label: `GPU 길이 ${Math.round(L)} mm > 케이스 허용 ${inL} mm`, tone: 'bad' })
    } else {
      add({ cat: 'gpu', kind: 'card', x, y, z: gpuRear + L / 2, w: Hc, h: T, d: L, tone: t })
      anchors.push({
        cat: 'gpu',
        x: x - Hc / 2,
        y,
        z: gpuRear + L / 2,
        label: preview && focus === 'gpu' ? `새로 담음 · ${shortName(gpu.name)}` : nGpu > 1 ? `${catName('gpu')} × ${nGpu}` : catName('gpu'),
        tone: t,
      })
    }
    // 여러 장(AI PC) — 한 장이 차지하는 슬롯 칸만큼 아래 슬롯에 차례로 꽂는다. 보드 슬롯을 넘친 카드도 그대로 그린다(판정이 막는다)
    const step = gpuSlotsOf(T, num(models.gpu?.specs.slots)) * 20.32
    for (let i = 1; i < nGpu; i++) add({ cat: 'gpu', kind: 'card', x, y: y + i * step, z: gpuRear + Math.min(L, fit?.limit ?? L) / 2, w: Hc, h: T, d: Math.min(L, fit?.limit ?? L), tone: t })
  } else if (layout === 'tower') {
    // 빈 그래픽카드 자리 점선은 타워(개인 PC·AI PC)에서만 — 서버·NAS 는 그래픽카드 없이 짜는 게 보통이다
    const L = 300, Hc = 120, T = 50
    add({ cat: 'gpu', kind: 'card', x: face - 6 - Hc / 2, y: slotY + T / 2, z: gpuRear + L / 2, w: Hc, h: T, d: L, tone: 'ghost' })
    anchors.push({ cat: 'gpu', x: face - 6 - Hc, y: slotY + T / 2, z: gpuRear + L / 2, label: `+ ${catName('gpu')} 자리 · 눌러서 고르기`, tone: 'ghost' })
  }

  // 파워 — 바닥 뒤
  const psu = get('psu')
  {
    const pd = dimsOf('psu', psu ?? ({ specs: {} } as unknown as Part), models.psu ?? null)!
    const t = psu ? toneOf('psu') : 'ghost'
    add({ cat: 'psu', kind: 'brick', x: W / 2 - 20 - 75, y: H / 2 - 14 - 43, z: -D / 2 + 12 + pd.b / 2, w: 150, h: 86, d: pd.b, tone: t })
    anchors.push({ cat: 'psu', x: W / 2 - 95 - 75, y: H / 2 - 57, z: -D / 2 + 12 + pd.b / 2, label: psu ? (layout !== 'tower' ? catName('psu') : `${catName('psu')} (아래 덮개 안)`) : `${catName('psu')} 자리`, tone: t })
  }

  // HDD — 앞 아래
  const hdd = get('hdd')
  const frame: Frame = { W, H, D, trayX, face, boardTop, boardRear, boardH: bh, boardD: bd, form, cpuY, cpuZ, slotY, gpuRear, shroudTop: H / 2 - 14 - 86 - 10, layout }
  if (hdd) {
    const t = toneOf('hdd')
    // 케이스 베이를 넘친 디스크는 빨갛게 — 판정(checkBuild)이 같은 수로 막는다
    const bays = cs?.specs.drive_bays_35 != null ? Number(cs.specs.drive_bays_35) : null
    for (let i = 0; i < nHdd; i++) {
      const s = hddSpot(frame, i)
      add({ cat: 'hdd', kind: 'drive', x: s.x, y: s.y, z: s.z, w: s.w, h: s.h, d: s.d, tone: bays != null && i >= bays ? 'bad' : t })
    }
    const s = hddSpot(frame, 0)
    anchors.push({ cat: 'hdd', x: s.x - s.w / 2, y: s.y, z: s.z, label: nHdd > 1 ? `HDD × ${nHdd}` : 'HDD', tone: t })
  }

  const slots: Scene['slots'] = {}
  for (const c of TABLE_ORDER) {
    const p = get(c)
    if (p) slots[c] = { part: p, model: models[c] ?? null }
  }
  // 랙은 world 가 장면을 -90° 돌려 눕힌다 — 이름표·카메라가 가리킬 점도 같이 돌린다((x, y) → (-y, x))
  const shown = rack ? anchors.map((p) => ({ ...p, x: -p.y, y: p.x })) : anchors
  return { size: rack ? { w: H, h: W, d: D } : { w: W, h: H, d: D }, boxes, anchors: shown, frame, slots, qty: { gpu: nGpu, hdd: nHdd } }
}

const shortName = (n: string) => n.replace('GeForce ', '').replace('Radeon ', '')

/** 표의 줄 순서 — 디자인 시안은 케이스부터 안쪽으로 읽는다 */
export const TABLE_ORDER: Category[] = ['case', 'mainboard', 'cpu', 'cooler', 'ram', 'gpu', 'ssd', 'hdd', 'psu']

export { CATEGORY_ORDER }
