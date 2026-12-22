import { describe, expect, it } from 'vitest'
import { buildTotal, checkBuild, planKind, psuFits, type HwData, type Part } from './hardware'

const part = (id: string, category: Part['category'], specs: Part['specs'], perf = 50): Part => ({
  id,
  category,
  name: id,
  maker: '',
  released: null,
  status: 'current',
  specs,
  perf: { index: perf, multi: perf, basis: '', confidence: 'seed' },
  sources: [],
  checked_at: '',
})

const am5 = part('cpu-am5', 'cpu', { socket: 'AM5', mem: 'DDR5', cores: 8, max_power_w: 200, tdp_w: 120, igpu: true }, 80)
const tr = part('cpu-tr', 'cpu', { socket: 'sTR5', mem: 'DDR5', cores: 32, max_power_w: 350, tdp_w: 350, igpu: false }, 190)
const b850 = part('mb-b850', 'mainboard', { socket: 'AM5', mem: 'DDR5' })
const trx50 = part('mb-trx50', 'mainboard', { socket: 'sTR5', mem: 'DDR5', dimm: 'RDIMM', mem_channels: 4, gpu_slots: 3 })
const udimm = part('ram-udimm', 'ram', { type: 'DDR5', capacity_gb: 32 })
const rdimm = part('ram-rdimm', 'ram', { type: 'DDR5', module: 'RDIMM', capacity_gb: 32 })
const air = part('cooler-air', 'cooler', { cpu_watt: 250, height_mm: 150, radiator_mm: null })
const trAio = part('cooler-tr', 'cooler', { cpu_watt: 400, height_mm: null, radiator_mm: 360, sockets: ['sTR5'] as unknown as string })
const g32 = part('gpu-32', 'gpu', { vram_gb: 32, bandwidth_gbs: 1800, tdp_w: 575, cooling: 'open' })
const g96 = part('gpu-96', 'gpu', { vram_gb: 96, bandwidth_gbs: 1800, tdp_w: 600, cooling: 'flow-through' })
const psu1000 = part('psu-1000', 'psu', { watt: 1000, atx3: true })
const psu1600 = part('psu-1600', 'psu', { watt: 1600, atx3: true })
const psu2400 = part('psu-2400', 'psu', { watt: 2400, atx3: true })
const mid = part('case-mid', 'case', { form: 'ATX', max_gpu_mm: 380, max_cooler_mm: 170, max_radiator_mm: 360 })
const full = part('case-full', 'case', { form: 'E-ATX', max_gpu_mm: 450, max_cooler_mm: 185, max_radiator_mm: 420 })
const ssd = part('ssd-2tb', 'ssd', { capacity_gb: 2000 })
const parts = [am5, tr, b850, trx50, udimm, rdimm, air, trAio, g32, g96, psu1000, psu1600, psu2400, mid, full, ssd]

const errors = (b: Parameters<typeof checkBuild>[0], gpu = 1) => checkBuild(b, parts, { gpu }).filter((c) => c.level === 'error')

describe('checkBuild — AI PC', () => {
  it('RDIMM 보드에 일반 메모리, 일반 보드에 RDIMM 은 꽂히지 않는다', () => {
    expect(errors({ mainboard: trx50.id, ram: udimm.id }).map((c) => c.cats)).toEqual([['ram', 'mainboard']])
    expect(errors({ mainboard: b850.id, ram: rdimm.id }).map((c) => c.cats)).toEqual([['ram', 'mainboard']])
    expect(errors({ mainboard: trx50.id, ram: rdimm.id })).toEqual([])
  })
  it('sTR5 CPU 에는 sTR5 전용 쿨러만 맞는다', () => {
    expect(errors({ cpu: tr.id, cooler: air.id, gpu: g32.id }).some((c) => c.cats.includes('cooler'))).toBe(true)
    expect(errors({ cpu: am5.id, cooler: trAio.id }).some((c) => c.cats.includes('cooler'))).toBe(true)
    expect(errors({ cpu: tr.id, cooler: trAio.id, gpu: g32.id })).toEqual([])
  })
  it('보드 슬롯 수를 넘는 장수, 일반 보드에 3장은 막는다', () => {
    expect(errors({ mainboard: trx50.id, gpu: g32.id }, 4).some((c) => c.cats.includes('mainboard'))).toBe(true)
    expect(errors({ mainboard: trx50.id, gpu: g32.id }, 3).some((c) => c.cats.includes('mainboard'))).toBe(false)
    expect(errors({ mainboard: b850.id, gpu: g32.id }, 3).some((c) => c.cats.includes('mainboard'))).toBe(true)
    expect(checkBuild({ mainboard: b850.id, gpu: g32.id }, parts, { gpu: 2 }).find((c) => c.cats.includes('mainboard'))?.level).toBe('warn')
  })
  it('파워는 그래픽카드 장수만큼 전력을 센다', () => {
    expect(errors({ cpu: tr.id, gpu: g32.id, psu: psu1600.id }, 1)).toEqual([])
    expect(errors({ cpu: tr.id, gpu: g32.id, psu: psu1600.id }, 3).some((c) => c.cats.includes('psu'))).toBe(true)
  })
})

describe('buildTotal', () => {
  const prices = { [rdimm.id]: { min: 300_000, history: [] }, [g32.id]: { min: 4_000_000, history: [] } }
  it('메모리는 보드 채널 수만큼, 그래픽카드는 장수만큼 센다', () => {
    expect(buildTotal({ mainboard: trx50.id, ram: rdimm.id, gpu: g32.id }, parts, prices, { gpu: 2 }).total).toBe(300_000 * 4 + 4_000_000 * 2)
    expect(buildTotal({ ram: rdimm.id }, parts, prices).total).toBe(300_000 * 2)
  })
})

describe('planKind — AI PC', () => {
  const won: Record<string, number> = {
    'cpu-am5': 600_000, 'cpu-tr': 2_500_000, 'mb-b850': 200_000, 'mb-trx50': 1_200_000, 'ram-udimm': 200_000, 'ram-rdimm': 300_000,
    'cooler-air': 50_000, 'cooler-tr': 400_000, 'gpu-32': 4_000_000, 'gpu-96': 13_000_000, 'psu-1000': 200_000, 'psu-1600': 500_000,
    'psu-2400': 900_000, 'case-mid': 100_000, 'case-full': 250_000, 'ssd-2tb': 200_000,
  }
  const data = { parts, prices: Object.fromEntries(Object.entries(won).map(([id, min]) => [id, { min, history: [] }])) } as unknown as HwData
  it('예산 안에서 그래픽 메모리 합계가 가장 큰 조합을 고른다', () => {
    const small = planKind('ai', 7_000_000, data)!
    expect([small.build.gpu, small.qty.gpu, small.build.mainboard]).toEqual(['gpu-32', 1, 'mb-b850'])
    const two = planKind('ai', 15_000_000, data)!
    expect([two.build.gpu, two.qty.gpu, two.build.mainboard, two.build.ram, two.build.cooler]).toEqual(['gpu-32', 2, 'mb-trx50', 'ram-rdimm', 'cooler-tr'])
    expect(two.cost).toBeLessThanOrEqual(15_000_000)
    expect(checkBuild(two.build, parts, { gpu: two.qty.gpu }).filter((c) => c.level === 'error')).toEqual([])
  })
  it('시스템 메모리는 VRAM 합계 이상 — 96GB 카드는 두 장 보드(64GB)가 아니라 4채널 보드로 간다', () => {
    const plan = planKind('ai', 30_000_000, data)!
    expect([plan.build.gpu, plan.qty.gpu, plan.build.mainboard]).toEqual(['gpu-96', 1, 'mb-trx50'])
  })
  it('예산 안에 드는 조합이 없으면 null', () => {
    expect(planKind('ai', 1_000_000, data)).toBeNull()
  })
})

// ── 서버·NAS ──
const nasCase = part('case-nas', 'case', { form: 'NAS-ITX', psu_form: 'SFX', boards: ['Mini-ITX'] as unknown as string, drive_bays_35: 5, max_cooler_mm: 65 })
const rack4u = part('case-rack-4u', 'case', { form: 'rack-4U', rack_u: 4, psu_form: 'ATX', boards: ['ATX'] as unknown as string, drive_bays_35: 9, max_cooler_mm: 148, max_gpu_slots: 7 })
const crps = part('psu-crps', 'psu', { watt: 1600, form: 'CRPS' })
const sfx = part('psu-sfx', 'psu', { watt: 750, form: 'SFX', atx3: true })
const itx = part('mb-itx', 'mainboard', { socket: 'AM5', mem: 'DDR5', forms: 'Mini-ITX', sata_ports: 4 })
const srvBoard = part('mb-srv', 'mainboard', { socket: 'AM5', mem: 'DDR5', forms: 'ATX', ipmi: true, ecc: true, sata_ports: 8 })
const lowCooler = part('cooler-low', 'cooler', { cpu_watt: 220, height_mm: 60, radiator_mm: null })
const hdd20 = part('hdd-20', 'hdd', { capacity_tb: 20, cmr: true, power_w: 7.7 })
const am5Server = part('cpu-srv', 'cpu', { socket: 'AM5', mem: 'DDR5', cores: 16, max_power_w: 200, tdp_w: 170, igpu: false, segment: 'server' }, 79)
const nasParts = [...parts, nasCase, rack4u, crps, sfx, itx, srvBoard, lowCooler, hdd20, am5Server]
const nasErrors = (b: Parameters<typeof checkBuild>[0], hdd = 1) => checkBuild(b, nasParts, { hdd }).filter((c) => c.level === 'error')

describe('checkBuild — 서버·NAS', () => {
  it('HDD 개수가 케이스 3.5인치 베이를 넘으면 막는다', () => {
    expect(nasErrors({ case: nasCase.id, hdd: hdd20.id }, 5)).toEqual([])
    expect(nasErrors({ case: nasCase.id, hdd: hdd20.id }, 6).map((c) => c.cats)).toEqual([['hdd', 'case']])
  })
  it('보드 SATA 포트보다 많으면 HBA 가 필요하다고 경고한다', () => {
    expect(checkBuild({ mainboard: itx.id, hdd: hdd20.id }, nasParts, { hdd: 5 }).find((c) => c.cats.includes('hdd'))?.level).toBe('warn')
  })
  it('파워 규격 — ATX 자리는 ATX·SFX, SFX 자리에 ATX 는 안 되고 CRPS 는 같은 자리에만', () => {
    expect(psuFits(sfx, mid)).toBe(true)
    expect(psuFits(psu1000, nasCase)).toBe(false)
    expect(psuFits(crps, mid)).toBe(false)
    expect(nasErrors({ case: nasCase.id, psu: psu1000.id }).map((c) => c.cats)).toEqual([['psu', 'case']])
  })
  it('케이스가 받지 않는 보드 규격은 막는다', () => {
    expect(nasErrors({ case: nasCase.id, mainboard: srvBoard.id }).map((c) => c.cats)).toEqual([['mainboard', 'case']])
    expect(nasErrors({ case: nasCase.id, mainboard: itx.id })).toEqual([])
  })
  it('IPMI 보드면 그래픽카드·내장 그래픽이 없어도 화면이 나온다', () => {
    expect(nasErrors({ cpu: am5Server.id, mainboard: srvBoard.id })).toEqual([])
    expect(nasErrors({ cpu: tr.id }).some((c) => c.cats.includes('gpu'))).toBe(true)
  })
  it('HDD 는 개수만큼 값을 센다', () => {
    expect(buildTotal({ hdd: hdd20.id }, nasParts, { [hdd20.id]: { min: 500_000, history: [] } }, { hdd: 5 }).total).toBe(2_500_000)
  })
})

describe('planKind — 서버·NAS', () => {
  const won: Record<string, number> = {
    'cpu-am5': 600_000, 'mb-b850': 200_000, 'mb-itx': 300_000, 'mb-srv': 700_000, 'cpu-srv': 900_000, 'ram-udimm': 200_000,
    'cooler-air': 50_000, 'cooler-low': 80_000, 'psu-1000': 200_000, 'psu-sfx': 250_000, 'case-mid': 100_000, 'case-nas': 200_000,
    'case-rack-4u': 400_000, 'hdd-20': 500_000, 'ssd-2tb': 200_000,
  }
  const data = { parts: nasParts, prices: Object.fromEntries(Object.entries(won).map(([id, min]) => [id, { min, history: [] }])) } as unknown as HwData
  it('NAS 는 베이를 아는 케이스에 베이만큼 HDD 를 채운다', () => {
    const plan = planKind('nas', 10_000_000, data)!
    expect([plan.build.case, plan.build.hdd, plan.qty.hdd, plan.build.psu]).toEqual(['case-nas', 'hdd-20', 5, 'psu-sfx'])
    expect(checkBuild(plan.build, nasParts, plan.qty).filter((c) => c.level === 'error')).toEqual([])
  })
  it('예산이 모자라면 HDD 를 줄인다', () => {
    expect(planKind('nas', 3_000_000, data)!.qty.hdd).toBeLessThan(5)
  })
  it('서버는 랙 섀시·IPMI 보드·서버 CPU 로 짠다', () => {
    const plan = planKind('server', 10_000_000, data)!
    expect([plan.build.case, plan.build.mainboard, plan.build.cpu]).toEqual(['case-rack-4u', 'mb-srv', 'cpu-srv'])
  })
})
