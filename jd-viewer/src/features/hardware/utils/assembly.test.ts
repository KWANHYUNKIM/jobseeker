import { describe, expect, it } from 'vitest'
import { boardForm, dimsOf, fitIssues, sceneOf } from './assembly'
import type { Model, Part } from './hardware'

const part = (id: string, category: Part['category'], specs: Part['specs']): Part => ({
  id,
  category,
  name: id,
  maker: '',
  released: null,
  status: 'current',
  specs,
  perf: { index: 50, basis: '', confidence: 'seed' },
  sources: [],
  checked_at: '',
})
const model = (id: string, specs: Model['specs']): Model => ({ id, name: id, brand: '', match: { must: [id] }, specs, sources: [], confidence: 'high', checked_at: '' })

const cs = part('case-matx-mini', 'case', { form: 'M-ATX', max_gpu_mm: 330, max_cooler_mm: 160, max_radiator_mm: 240 })
const gpu = part('gpu-x', 'gpu', { tdp_w: 320, psu_w: 850 })
const air = part('cooler-air-dual', 'cooler', { type: '공랭', cpu_watt: 250, height_mm: 160, radiator_mm: null })
const aio = part('cooler-aio-360', 'cooler', { type: '수랭', cpu_watt: 320, height_mm: null, radiator_mm: 360 })
const parts = [cs, gpu, air, aio]

describe('fitIssues', () => {
  it('제품 길이가 케이스 한도를 넘으면 넘친 mm 와 함께 막는다', () => {
    const f = fitIssues({ case: cs.id, gpu: gpu.id }, parts, { gpu: model('long', { length_mm: 336, width_mm: 140, thickness_mm: 72 }) })
    expect(f).toHaveLength(1)
    expect(f[0].key).toBe('gpu-length')
    expect(f[0].over).toBe(6)
    expect(f[0].text).toBe('GPU 길이 336 mm > 케이스 허용 330 mm')
  })
  it('케이스 제품 사양이 급 값보다 앞선다', () => {
    const f = fitIssues({ case: cs.id, gpu: gpu.id }, parts, {
      gpu: model('long', { length_mm: 336 }),
      case: model('roomy', { max_gpu_mm: 400 }),
    })
    expect(f).toHaveLength(0)
  })
  it('제품 치수를 모르면 보통 크기로 잰다(전력 큰 카드 = 325mm)', () => {
    const d = dimsOf('gpu', gpu, null)!
    expect(d.est).toBe(true)
    expect(d.a).toBe(325)
    expect(fitIssues({ case: cs.id, gpu: gpu.id }, parts, {})).toHaveLength(0)
  })
  it('라디에이터·쿨러 높이도 잰다', () => {
    expect(fitIssues({ case: cs.id, cooler: aio.id }, parts, {}).map((f) => f.key)).toEqual(['radiator'])
    expect(fitIssues({ case: cs.id, cooler: air.id }, parts, { cooler: model('tall', { height_mm: 167 }) }).map((f) => f.key)).toEqual(['cooler-height'])
  })
})

describe('boardForm', () => {
  it('M-ATX 케이스면 칩셋이 내는 M-ATX 로 그린다', () => {
    const mb = part('mb', 'mainboard', { forms: 'ATX · M-ATX' })
    expect(boardForm(mb, null, cs)).toBe('M-ATX')
    expect(boardForm(mb, null, undefined)).toBe('ATX')
    expect(boardForm(mb, model('m', { form: 'Mini-ITX' }), undefined)).toBe('Mini-ITX')
  })
})

describe('sceneOf', () => {
  it('넘친 그래픽카드는 한도면과 넘친 조각을 따로 그린다', () => {
    const s = sceneOf({ build: { case: cs.id, gpu: gpu.id }, parts, models: { gpu: model('long', { length_mm: 336 }) }, catName: (c) => c })
    expect(s.boxes.some((b) => b.kind === 'over')).toBe(true)
    expect(s.boxes.some((b) => b.kind === 'limit')).toBe(true)
    expect(s.anchors.find((a) => a.cat === 'gpu')?.tone).toBe('bad')
  })
  it('빈 칸은 점선 자리로 그린다', () => {
    const s = sceneOf({ build: { case: cs.id }, parts, models: {}, catName: (c) => c })
    expect(s.boxes.find((b) => b.cat === 'gpu')?.tone).toBe('ghost')
  })
})
