import { docFetch } from '../../../api/client'

// 제품 모양 사양 — 2D 자료(제조사 치수 도면·정면/측면/윗면 제품 사진·설명서 그림)를 읽고 '숫자'로 옮긴 것.
// 3D 렌더러(utils/three/)가 이 숫자로 부품을 깎는다. 이미지·메시를 받아 두지 않는다 — 남의 사진에서 만든
// 모델은 2차 저작물이라 공개할 수 없고, 숫자(팬 3개·90mm, 백플레이트 있음, 16핀 커넥터가 끝에서 40%)는
// 사실이라 적어도 된다. 크기(mm)는 여기 적지 않는다 — models/<부품 id>.json 의 공식 치수가 원본이다.
//
// 파일: public/hardware/shapes/<부품 id>.json  { schema, part, shapes: { <제품 id>: ShapeSpec } }
// 채우는 곳: hw-3d 레인(automation/loops.py) — hw-engine/3D.md 의 절차. 없으면 렌더러가 급의 보통 모양으로 그린다.

export type Hex = string // '#1d1f22'
export type MarkWhere = 'edge' | 'backplate' | 'cover' | 'io' | 'chipset' | 'front' | 'shroud' | 'side'

export interface ShapeBase {
  /** 바깥 주색·포인트색 — 제품 사진에서 읽은 대략의 색 */
  color?: Hex
  accent?: Hex
  /** 팬 날개 수(사진에서 센다)·팬 불빛 */
  fan_blades?: number
  fan_light?: 'none' | 'rgb' | 'argb' | 'white'
  /** 팬 틀 네 모서리에 도드라진 방진 패드가 있나(사진에서 모서리가 틀과 다른 색·두께) */
  fan_pads?: boolean
  /**
   * 제품에 찍힌 글자(상표·제품명) — 공식 사진에서 읽은 '글자'와 자리. 로고 그림은 옮기지 않고 글자만 우리 글꼴로 쓴다
   * (어떤 제품인지 알아보게 하는 표시). 자리: edge(그래픽카드 바깥 모서리)·backplate·cover(쿨러 윗덮개)·io(보드 I/O 덮개)·
   * chipset(보드 칩셋 방열판)·front(케이스 앞판 아래)·shroud(케이스 파워 덮개 옆)·side(파워·메모리 옆면)
   */
  marks?: { text: string; where: MarkWhere; color?: Hex; glow?: boolean }[]
  /** 근거 — 어느 공식 자료(도면·제품 페이지·설명서 쪽수)를 보고 적었나 */
  sources: { title: string; url: string }[]
  confidence: 'low' | 'medium' | 'high'
  checked_at: string
  note?: string
}

export interface GpuShape extends ShapeBase {
  kind: 'gpu'
  /** 팬 — 개수와 지름(mm). 가운데 팬이 큰 제품은 지름을 하나씩 적는다 */
  fans?: number[]
  /** 지름은 모르고 개수만 셀 수 있을 때(사진 각도) — 렌더러가 카드 길이로 지름을 나눈다 */
  fan_count?: number
  /** 쉬라우드의 발광 판 — 옆 모서리 띠(side) · 팬을 감싼 앞면 판(front) · 둘 다. 색은 accent */
  light?: 'side' | 'front' | 'both'
  /** 브래킷이 차지하는 슬롯 수(2, 2.5, 3, 3.5…) */
  slots?: number
  backplate?: boolean
  /** 보조 전원 — 종류·개수·자리(PCB 길이에 대한 비율 0=브래킷 쪽 ~ 1=끝) */
  power?: { type: '12v-2x6' | '8pin' | '6pin'; n: number; at: number }
  /** 방열판이 쉬라우드 끝을 지나 뚫려 있나(플로스루) */
  flow_through?: boolean
  /** 쉬라우드 앞면 — 팬 구멍만 뚫린 막힌 판(closed, 기본) / 팬마다 둥근 테와 바깥 테만 남아 사이로 방열 핀이 보이는 판(open) */
  shroud?: 'closed' | 'open'
}

export interface CaseShape extends ShapeBase {
  kind: 'case'
  front?: 'mesh' | 'glass' | 'solid'
  /** 메시 앞판을 감싼 테의 너비(mm) — 테가 몸통보다 앞으로 나온다. 없으면 테 없는 판 */
  front_frame?: number
  /** 옆판 강화유리 */
  glass_side?: boolean
  /** 앞+옆이 이어진 유리(어항형) */
  panoramic?: boolean
  /** 파워 덮개(슈라우드) */
  shroud?: boolean
  /** 보드 받침 옆 선 구멍(고무 그로밋) 개수 */
  grommets?: number
  /** 3.5인치 하드 칸 */
  drive_cage?: boolean
  /** 뒤판 확장 슬롯 수 */
  expansion_slots?: number
  /** 트레이 선 구멍 — 고무 그로밋인가, 뚫린 구멍인가 */
  grommet_style?: 'rubber' | 'open'
  /** 파워 덮개 옆면 — 타공(메시)인가 막힌 판인가 */
  shroud_side?: 'mesh' | 'solid'
  /** 발 — 둥근 발 4개 / 앞뒤 가로 막대 */
  feet?: 'round' | 'bar'
  /** 트레이의 CPU 뒷면 구멍(쿨러 백플레이트를 끼운 채 다는 구멍) */
  cpu_cutout?: boolean
}

export interface CoolerShape extends ShapeBase {
  kind: 'cooler'
  heatpipes?: number
  /** 핀 묶음 수(1 = 싱글타워, 2 = 듀얼타워) */
  stacks?: 1 | 2
  fans?: number
  fan_mm?: number
  /** 수랭 — 펌프 머리 지름(mm)·호스 길이(mm) */
  pump_mm?: number
  tube_mm?: number
  /** 베이스 — 히트파이프가 CPU 에 바로 닿는가(direct) 구리판 위인가(plate) */
  base?: 'direct' | 'plate'
  /** 핀 가장자리 모양 — 평평 / 계단(톱니) */
  fin_edge?: 'flat' | 'stepped'
}

export interface PsuShape extends ShapeBase {
  kind: 'psu'
  modular?: 'full' | 'semi' | 'none'
  fan_mm?: number
}

export interface RamShape extends ShapeBase {
  kind: 'ram'
  /** 방열판까지 높이(mm) — 쿨러 간섭을 본다 */
  height_mm?: number
  rgb?: boolean
}

export interface BoardShape extends ShapeBase {
  kind: 'mainboard'
  /** VRM 방열판 높이(mm) — 쿨러 간섭 */
  vrm_mm?: number
  /** 24핀이 옆으로 누운(90°) 단자인가 */
  angled_24pin?: boolean
  m2_heatsinks?: number
  /** 뒤 I/O 덮개 — 보드 위쪽 절반을 덮는 큰 덮개(tall)인가 단자 위만(short)인가 */
  io_cover?: 'tall' | 'short'
  /** 첫 M.2 방열판이 x16 슬롯 위인가 아래인가 */
  m2_position?: 'above' | 'below'
  /** CPU 보조전원 단자 핀 수 — [8, 8] · [8, 4] · [8] */
  eps?: number[]
  pcb?: Hex
}

export type ShapeSpec = GpuShape | CaseShape | CoolerShape | PsuShape | RamShape | BoardShape

export interface ShapeFile {
  schema: 1
  part: string
  shapes: Record<string, ShapeSpec>
}

const cache = new Map<string, Promise<ShapeFile | null>>()

/** 부품 하나의 모양 파일 — 없으면 null(아직 조사 전). 한 번 받은 것은 다시 받지 않는다 */
export function loadShapes(partId: string): Promise<ShapeFile | null> {
  let p = cache.get(partId)
  if (!p) {
    p = docFetch(`/hardware/shapes/${partId}.json`)
      .then((r) => (r.ok ? (r.json() as Promise<ShapeFile>) : null))
      .catch(() => null)
    cache.set(partId, p)
  }
  return p
}

export function shapeOf(file: ShapeFile | null | undefined, modelId: string | undefined | null): ShapeSpec | null {
  if (!file || !modelId) return null
  return file.shapes[modelId] ?? null
}
