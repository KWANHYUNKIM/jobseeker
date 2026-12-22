// 지도 위 가게 아이콘 — 네이버 지도 POI처럼 세부 종류마다 다른 그림(국·국수·토스트·카페·정육점·침구…)을
// 입체감 있는 동그란 배지(위가 밝은 그라데이션 + 흰 테두리 + 그림자)로 캔버스에 그린다. 그림은 직접 그린 24 단위 선이다.

type Icon = { key: string; color: string }

/** 세부 종류(상가정보 소분류의 짧은 이름)·대분류 → 아이콘. 위에서부터 처음 맞는 것 */
const RULES: [RegExp, string, string][] = [
  [/카페|커피|찻집/, 'cup', '#8b5e3c'],
  [/토스트|샌드위치|빵|베이커리|제과|도넛|케이크|떡/, 'bread', '#e08a1e'],
  [/국수|칼국수|냉면|우동|라멘|쌀국수|면/, 'noodle', '#f06a2b'],
  [/^국$|국밥|탕|해장|찌개|백반|한식|죽/, 'bowl', '#f06a2b'],
  [/정육|고기|소고기|갈비|곱창|족발|닭요리|구이/, 'meat', '#d9462f'],
  [/치킨/, 'chicken', '#f0902b'],
  [/피자/, 'pizza', '#f0902b'],
  [/버거/, 'burger', '#f0902b'],
  [/초밥|횟집|회|일식|돈가스|라멘/, 'sushi', '#e0465a'],
  [/중식|중국/, 'dumpling', '#d9480f'],
  [/양식|파스타|스테이크|레스토랑/, 'fork', '#7c5cf5'],
  [/분식|김밥/, 'snack', '#f59f00'],
  [/술집|주점|호프|맥주|바$|포차/, 'beer', '#c2185b'],
  [/디저트|아이스크림|빙수/, 'icecream', '#ec6aa0'],
  [/편의점/, 'store', '#2f9e44'],
  [/슈퍼|마트|식료품|반찬|과일|채소|청과|수산|생선/, 'basket', '#2f9e44'],
  [/침구|이불|커튼|가구|인테리어/, 'bed', '#5b7cf0'],
  [/의류|옷|신발|가방|잡화/, 'shirt', '#5b7cf0'],
  [/안경/, 'glasses', '#5b7cf0'],
  [/핸드폰|휴대폰|통신|전자/, 'phone', '#5b7cf0'],
  [/꽃/, 'flower', '#d6336c'],
  [/화장품/, 'lipstick', '#d6336c'],
  [/약국/, 'pill', '#12b886'],
  [/치과/, 'tooth', '#e0475b'],
  [/동물|애완|반려/, 'paw', '#a0663a'],
  [/의원|병원|한의원|내과|외과|소아|산부|피부$/, 'cross', '#e0475b'],
  [/미용|헤어|이발/, 'scissors', '#be4bdb'],
  [/네일|피부 관리|마사지|에스테/, 'spa', '#be4bdb'],
  [/세탁/, 'shirt', '#3e9be0'],
  [/학원|교습|교육|어학/, 'cap', '#3e9be0'],
  [/헬스|요가|필라테스|태권|체육|수영|골프|볼링/, 'dumbbell', '#2f9c95'],
  [/노래/, 'mic', '#7950f2'],
  [/PC|게임|오락/, 'game', '#7950f2'],
  [/숙박|모텔|호텔|여관|펜션/, 'bed', '#7a5cf0'],
  [/수리|자동차|정비|세차/, 'wrench', '#7d8597'],
]
const BY_KIND: Record<string, Icon> = {
  음식: { key: 'bowl', color: '#f06a2b' }, 소매: { key: 'bag', color: '#5b7cf0' }, 교육: { key: 'cap', color: '#3e9be0' },
  '수리·개인': { key: 'scissors', color: '#be4bdb' }, 숙박: { key: 'bed', color: '#7a5cf0' }, '예술·스포츠': { key: 'dumbbell', color: '#2f9c95' },
  보건의료: { key: 'cross', color: '#e0475b' },
}
export function iconFor(kind: string, label: string): Icon {
  for (const [re, key, color] of RULES) if (re.test(label)) return { key, color }
  return BY_KIND[kind] ?? { key: 'bag', color: '#868e96' }
}

/** 24 단위 흰 선 그림 */
const GLYPH: Record<string, string> = {
  cup: 'M5 9h11v5a5 5 0 0 1-5 5h-1a5 5 0 0 1-5-5zM16 10h2a2 2 0 0 1 0 4h-2M8 3c0 2 2 2 2 4M12 3c0 2 2 2 2 4',
  bread: 'M4 11a4 4 0 0 1 4-5h8a4 4 0 0 1 4 5v7H4zM8 11v7M12 11v7M16 11v7',
  noodle: 'M4 11h16a8 8 0 0 1-16 0zM8 11V3M12 11V4M15 4l-3 7',
  bowl: 'M3 11h18a9 9 0 0 1-18 0zM9 7c0-2 2-2 2-4M14 7c0-2 2-2 2-4M8 21h8',
  meat: 'M15 4a6 6 0 0 1 3 9l-6 6a4 4 0 0 1-6-6l6-6a6 6 0 0 1 3-3zM5 19l-2 2M11 11a1.5 1.5 0 1 0 0 .01',
  chicken: 'M14 4a6 6 0 0 1 3 10l-4 1-3 4-3-3 4-3 1-4a6 6 0 0 1 2-5zM7 16l-3 3',
  pizza: 'M12 3l9 17H3zM9 13a1 1 0 1 0 0 .01M14 15a1 1 0 1 0 0 .01M12 9a1 1 0 1 0 0 .01',
  burger: 'M4 10a8 6 0 0 1 16 0zM4 14h16M5 17h14a2 2 0 0 1-2 3H7a2 2 0 0 1-2-3z',
  sushi: 'M3 14h18v3a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2zM5 14c1-5 13-5 14 0M9 11l2-3M14 11l1-3',
  dumpling: 'M3 15c0-6 18-6 18 0zM7 12v-2M11 11V8M15 11V9M3 15c3 3 15 3 18 0',
  fork: 'M8 3v7a2 2 0 0 0 4 0V3M10 10v11M17 3c-2 1-3 4-3 7h3v11',
  snack: 'M4 12a8 4 0 0 1 16 0 8 4 0 0 1-16 0zM8 12h.01M12 12h.01M16 12h.01',
  beer: 'M6 7h10v12a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2zM16 10h2a2 2 0 0 1 2 2v3a2 2 0 0 1-2 2h-2M6 7a3 3 0 0 1 5-3 3 3 0 0 1 5 3',
  icecream: 'M7 10a5 5 0 0 1 10 0zM7 10l5 11 5-11',
  store: 'M4 9l2-5h12l2 5M4 9h16v11H4zM9 20v-5h6v5M4 9a2 2 0 0 0 4 0 2 2 0 0 0 4 0 2 2 0 0 0 4 0 2 2 0 0 0 4 0',
  basket: 'M3 9h18l-2 11H5zM8 9l3-5M16 9l-3-5M9 13v4M15 13v4',
  bed: 'M3 18V8M3 13h18v5M21 13a3 3 0 0 0-3-3h-7v3M6.5 11a1.5 1.5 0 1 0 0-.01',
  shirt: 'M8 3l-5 4 3 3 2-1v12h8V9l2 1 3-3-5-4c0 2-2 3-4 3s-4-1-4-3z',
  bag: 'M5 8h14l-1 13H6zM9 8V6a3 3 0 0 1 6 0v2',
  glasses: 'M3 12a3 3 0 1 0 6 0 3 3 0 1 0-6 0M15 12a3 3 0 1 0 6 0 3 3 0 1 0-6 0M9 12h6',
  phone: 'M7 2h10v20H7zM11 18h2',
  flower: 'M12 9a3 3 0 1 0 0 .01M12 6a3 3 0 0 1 0-4 3 3 0 0 1 0 4M12 12v9M12 17c-3 0-5-2-5-4 3 0 5 2 5 4',
  lipstick: 'M9 10h6v11H9zM10 10V5l4-2v7',
  pill: 'M8 16l8-8a3.5 3.5 0 0 1 5 5l-8 8a3.5 3.5 0 0 1-5-5zM12 12l4 4',
  tooth: 'M7 3c2 0 3 1 5 1s3-1 5-1c3 0 4 3 3 7l-2 9c-1 2-3 2-3 0l-1-4h-4l-1 4c0 2-2 2-3 0L4 10c-1-4 0-7 3-7z',
  paw: 'M12 14c3 0 5 3 5 5s-3 2-5 1c-2 1-5 1-5-1s2-5 5-5zM6 10a1.5 2 0 1 0 0 .01M10 6a1.5 2 0 1 0 0 .01M14 6a1.5 2 0 1 0 0 .01M18 10a1.5 2 0 1 0 0 .01',
  cross: 'M12 5v14M5 12h14',
  scissors: 'M6 6a2.5 2.5 0 1 0 0 .01M6 18a2.5 2.5 0 1 0 0 .01M8 8l12 10M8 16l12-10',
  spa: 'M12 21c-5 0-8-4-8-8 4 0 8 3 8 8zM12 21c5 0 8-4 8-8-4 0-8 3-8 8zM12 21c-2-4-2-9 0-13 2 4 2 9 0 13',
  cap: 'M2 9l10-5 10 5-10 5zM6 11v5c3 2 9 2 12 0v-5',
  dumbbell: 'M6 8v8M18 8v8M3 10v4M21 10v4M6 12h12',
  mic: 'M9 3h6v10a3 3 0 0 1-6 0zM5 11a7 7 0 0 0 14 0M12 18v3',
  game: 'M6 8h12a4 4 0 0 1 4 4l-1 4a2 2 0 0 1-4 0l-1-2H8l-1 2a2 2 0 0 1-4 0l-1-4a4 4 0 0 1 4-4zM8 11v3M6.5 12.5h3M16 12h.01',
  wrench: 'M14 4a5 5 0 0 0 6 6l-9 9a2 2 0 0 1-3-3l9-9a5 5 0 0 1-3-3z',
}
const paths = new Map<string, Path2D>()
const glyph = (key: string) => {
  let p = paths.get(key)
  if (!p) { p = new Path2D(GLYPH[key] ?? GLYPH.bag); paths.set(key, p) }
  return p
}
const shade = (hex: string, k: number) => {
  const n = parseInt(hex.slice(1), 16)
  const ch = (v: number) => Math.max(0, Math.min(255, Math.round(k > 0 ? v + (255 - v) * k : v * (1 + k))))
  return `rgb(${ch(n >> 16)},${ch((n >> 8) & 255)},${ch(n & 255)})`
}

/** 입체 배지 — 바닥 그림자, 흰 테두리, 위 밝고 아래 어두운 몸통, 위쪽 반짝임, 흰 그림 */
export function drawPoi(g: CanvasRenderingContext2D, x: number, y: number, r: number, icon: Icon) {
  g.save()
  g.shadowColor = 'rgba(0,0,0,.28)'; g.shadowBlur = 4; g.shadowOffsetY = 1.5
  g.beginPath(); g.arc(x, y, r + 2, 0, Math.PI * 2); g.fillStyle = '#fff'; g.fill()
  g.restore()
  const grad = g.createLinearGradient(x, y - r, x, y + r)
  grad.addColorStop(0, shade(icon.color, .28)); grad.addColorStop(1, shade(icon.color, -.12))
  g.beginPath(); g.arc(x, y, r, 0, Math.PI * 2); g.fillStyle = grad; g.fill()
  const hi = g.createLinearGradient(x, y - r, x, y)
  hi.addColorStop(0, 'rgba(255,255,255,.45)'); hi.addColorStop(1, 'rgba(255,255,255,0)')
  g.beginPath(); g.ellipse(x, y - r * .35, r * .72, r * .5, 0, 0, Math.PI * 2); g.fillStyle = hi; g.fill()
  g.save(); g.translate(x - r * .62, y - r * .62); g.scale(r * 1.24 / 24, r * 1.24 / 24)
  g.lineWidth = 2.2; g.lineCap = 'round'; g.lineJoin = 'round'; g.strokeStyle = '#fff'; g.stroke(glyph(icon.key)); g.restore()
}

/** 이름 — 네이버 지도처럼 상자 없이 굵은 글자 + 흰 테두리 */
export function drawName(g: CanvasRenderingContext2D, text: string, x: number, y: number, color = '#222') {
  g.font = '700 12px Pretendard, -apple-system, "Apple SD Gothic Neo", sans-serif'
  g.textAlign = 'left'; g.textBaseline = 'middle'
  g.lineWidth = 3; g.strokeStyle = 'rgba(255,255,255,.95)'; g.lineJoin = 'round'
  g.strokeText(text, x, y); g.fillStyle = color; g.fillText(text, x, y)
}
