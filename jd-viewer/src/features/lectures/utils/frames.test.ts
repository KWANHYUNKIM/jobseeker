import { describe, expect, it } from 'vitest'
import { REELS, type ReelVariant } from './reels'

// 움직이는 코테 풀이 — index.json 의 모든 주제 × 모든 Java 버전(variants)마다:
//   1) 등록부(reels.ts)에 주제가 있고  2) 생성기의 마지막 장면 결과가 그 Java 의 실제 출력(stdout)과 같고
//   3) 장면마다 지나가는 줄 번호(walk)가 모두 코드 안에 있다.
// 새 주제를 더하면(algo-engine 루프) 여기서 자동으로 검사된다.
// eslint-disable-next-line @typescript-eslint/no-explicit-any
const SPECS = import.meta.glob('../../../../public/lectures/algo/*.json', { eager: true, import: 'default' }) as Record<string, any>
const spec = (key: string) => SPECS[`../../../../public/lectures/algo/${key}.json`]
const index = spec('index') as { items: { key: string }[] }

describe('움직이는 코테 풀이 — 장면 = Java 출력', () => {
  for (const { key } of index.items) {
    const s = spec(key)
    it(`${key}: 데이터 파일과 등록부가 있다`, () => {
      expect(s, `public/lectures/algo/${key}.json`).toBeTruthy()
      expect(REELS[key], `utils/reels.ts 의 REELS.${key}`).toBeTruthy()
      expect((s.variants ?? []).length).toBeGreaterThan(0)
    })
    for (const v of (s?.variants ?? []) as ReelVariant[]) {
      it(`${key} · ${v.file}`, () => {
        const def = REELS[key]
        const frames = def.gen(v, s) as { walk?: number[]; state: unknown }[]
        expect(frames.length).toBeGreaterThan(1)
        expect(def.out(frames[frames.length - 1].state)).toBe(v.stdout.trim())
        const lines = v.src.split('\n').length
        for (const f of frames) for (const l of f.walk ?? []) expect(l >= 1 && l <= lines, `walk ${l}`).toBe(true)
      })
    }
  }
})
