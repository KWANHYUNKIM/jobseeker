// 화면 검사 — /lectures/algo/<key> 를 1512×812·390×844 에서 열고, 모든 선택지를 끝까지 넘기며
// 콘솔 오류·"Java 실행 결과와 달라요" 경고·칸 밖 넘침·가로 스크롤을 센다. 스크린샷은 algo-engine/state/shots/.
import { createRequire } from 'node:module'
const require = createRequire('C:/Users/farmin/penpot/frontend/package.json')
const { chromium } = require('playwright')
const [key, outDir] = process.argv.slice(2)
const b = await chromium.launch({ channel: 'chrome', headless: true })
let problems = 0
for (const [w, h] of [[1512, 812], [390, 844]]) {
  const p = await b.newPage({ viewport: { width: w, height: h } })
  const errs = []
  p.on('pageerror', (e) => errs.push(String(e)))
  await p.goto(`http://localhost:5173/lectures/algo/${key}`, { waitUntil: 'networkidle' })
  await p.waitForTimeout(600)
  const tabs = p.locator('section[aria-label="실행 화면"] [role=tab]')
  const nt = Math.max(1, await tabs.count())
  let warn = 0, overflow = []
  for (let t = 0; t < nt; t++) {
    if (await tabs.count()) await tabs.nth(t).click()
    const n = Number((await p.locator('span.w-20').textContent()).split('/')[1])
    for (let i = 0; i < n - 1; i++) {
      await p.getByRole('button', { name: '다음 단계' }).click()
      if (i === Math.floor(n / 2) && t === 0) { await p.waitForTimeout(1200); await p.screenshot({ path: `${outDir}/${key}_w${w}.png` }) }
    }
    warn += await p.locator('text=Java 실행 결과(').count()
    overflow.push(...await p.evaluate(() => {
      const out = []
      for (const col of document.querySelector('section[aria-label="실행 화면"]').children) {
        const cr = col.getBoundingClientRect()
        for (const el of col.querySelectorAll('*')) {
          if (el.closest('[aria-label^="Java 코드"]')) continue
          // 폰에서 화면 아래에 붙인(position: fixed) 이전/다음 막대는 일부러 칸 밖에 있다
          let a = el, pinned = false
          while (a && a !== col) { if (getComputedStyle(a).position === 'fixed') { pinned = true; break } a = a.parentElement }
          if (pinned) continue
          const r = el.getBoundingClientRect()
          if (r.width && (r.right > cr.right + 1 || r.left < cr.left - 1)) out.push((el.textContent || el.tagName).trim().slice(0, 30))
        }
      }
      return out.slice(0, 5)
    }))
  }
  const hs = await p.evaluate(() => document.documentElement.scrollWidth > innerWidth)
  const bad = errs.length + warn + overflow.length + (hs ? 1 : 0)
  problems += bad
  console.log(`${key} ${w}x${h}: 선택지 ${nt} · 콘솔 오류 ${errs.length} · 출력 불일치 ${warn} · 칸 밖 넘침 ${overflow.length} ${overflow.join(' | ')} · 가로 스크롤 ${hs} → ${bad ? 'FAIL' : 'ok'}`)
  await p.close()
}
await b.close()
process.exit(problems ? 1 : 0)
