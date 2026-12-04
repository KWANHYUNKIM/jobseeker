#!/usr/bin/env node
// 커서 반응 래칫 — 한 번 줄인 숫자가 다시 늘지 않게 한다(IT_Company hover-feedback 10_plan §5 S7).
//   node scripts/check-ix.mjs            → 지금 숫자를 세어 scripts/ix-baseline.json 과 견준다. 늘었으면 exit 1
//   node scripts/check-ix.mjs --update   → 줄었을 때 기준을 낮춘다(늘어난 숫자로는 못 올린다)
// 세는 것:
//   hexHover   — hover:(bg|text|border)-[#…] 유틸리티. 색은 토큰으로 쓴다(hover:bg-hover-bg · hover:border-hover-line ·
//                hover:text-text · hover:border-faint · hover:border-navy). 제 팔레트가 따로 있는 자리는 ALLOW 에 이유와 함께.
//   transitionAll — transition-all (크기·여백까지 움직여 줄이 밀린다). transition 이나 transition-colors 를 쓴다.
//   clickableNonButton — onClick 을 단 <div|li|tr|td|span|g> 중 키보드 길(role·tabIndex·pressable)이 없는 것.
//                진짜 <button>/<a> 를 쓰거나 utils/pressable.ts 를 붙인다.
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const src = path.join(root, 'src')
const baseFile = path.join(root, 'scripts', 'ix-baseline.json')

// 일부러 남긴 것 — 파일 경로(src 기준) 접두어와 이유
const ALLOW = [
  ['dev/', '실험실의 "지금 사이트" 칸 — 바꾸기 전 모습을 그대로 보여 줘야 한다'],
  ['features/jobs/components/RoleReading.tsx', '직무 풀이 칸의 파란 팔레트(#3657c8 계열) — 사이트 공통 토큰이 아니다'],
  ['features/lectures/components/AlgoReel.tsx', '코테 풀이 영상의 남색 단추 진한 톤(#2f2b63) — 녹화 화면 팔레트'],
]
// 키보드 길이 다른 곳에 있는 클릭 칸 — 이유와 함께
const CLICK_ALLOW = [
  ['onRowClick', '목록 줄 — 제목 <a> 가 키보드 길이다(JobList)'],
  ['bg-black/30', '드로어 뒤 어두운 막 — Esc·닫기 단추가 키보드 길'],
  ['data-cat=', '3D 조립 상자의 면 — 부품 목록 단추가 키보드 길(HardwareStage)'],
]

function walk(d, acc = []) {
  for (const e of fs.readdirSync(d, { withFileTypes: true })) {
    const p = path.join(d, e.name)
    if (e.isDirectory()) walk(p, acc)
    else if (/\.(tsx|ts)$/.test(e.name) && !/\.test\.tsx?$/.test(e.name)) acc.push(p)
  }
  return acc
}

const counts = { hexHover: 0, transitionAll: 0, clickableNonButton: 0 }
const where = { hexHover: [], transitionAll: [], clickableNonButton: [] }
for (const f of walk(src)) {
  const rel = path.relative(src, f).replaceAll('\\', '/')
  const s = fs.readFileSync(f, 'utf8')
  const line = (i) => s.slice(0, i).split('\n').length
  if (!ALLOW.some(([pre]) => rel.startsWith(pre))) {
    for (const m of s.matchAll(/hover:(bg|text|border)-\[#[0-9a-fA-F]{3,8}\]/g)) {
      counts.hexHover++
      where.hexHover.push(`${rel}:${line(m.index)} ${m[0]}`)
    }
  }
  for (const m of s.matchAll(/\btransition-all\b/g)) {
    counts.transitionAll++
    where.transitionAll.push(`${rel}:${line(m.index)}`)
  }
  // 여는 태그 — 다음 '<' 전까지(속성 안의 => 때문에 '>' 로는 못 자른다)
  for (const m of s.matchAll(/<(div|li|tr|td|span|g)\b([^<]{0,600}?)\bonClick=/g)) {
    const open = s.slice(m.index, m.index + 900).split(/\n\s*<|\/>|>\s*\n/)[0]
    if (/\brole=|tabIndex=|pressable\(|aria-hidden/.test(open)) continue
    if (CLICK_ALLOW.some(([k]) => open.includes(k))) continue
    counts.clickableNonButton++
    where.clickableNonButton.push(`${rel}:${line(m.index)} <${m[1]}>`)
  }
}

const base = fs.existsSync(baseFile) ? JSON.parse(fs.readFileSync(baseFile, 'utf8')) : null
const update = process.argv.includes('--update')
let bad = false
for (const [k, v] of Object.entries(counts)) {
  const b = base?.[k]
  const mark = b == null ? '(기준 없음)' : v > b ? `▲ 기준 ${b} 보다 늘었다` : v < b ? `▼ 기준 ${b} → --update 로 낮추기` : '= 기준'
  console.log(`${k.padEnd(20)} ${String(v).padStart(4)}  ${mark}`)
  if (b != null && v > b) {
    bad = true
    for (const w of where[k]) console.log('   ' + w)
  }
}
if (update || !base) {
  if (bad) {
    console.error('늘어난 숫자로는 기준을 올리지 않는다 — 먼저 줄인다.')
    process.exit(1)
  }
  fs.writeFileSync(baseFile, JSON.stringify(counts, null, 2) + '\n')
  console.log(`기준 저장: ${path.relative(root, baseFile)}`)
}
process.exit(bad ? 1 : 0)
