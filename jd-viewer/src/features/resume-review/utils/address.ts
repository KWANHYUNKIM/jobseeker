/**
 * 연락처 칸의 '주소:' 줄 — 우편번호 검색(다음 우편번호 서비스)이 고른 주소를 넣는다.
 * 연락처 칸은 한 덩어리 글이라, '주소'로 시작하는 줄이 있으면 그 줄을 바꾸고 없으면 맨 끝에 붙인다.
 */

/** 다음 우편번호 서비스가 돌려주는 값 중 쓰는 것만. */
export type PostcodeResult = {
  zonecode: string
  roadAddress: string
  jibunAddress?: string
  bname?: string
  buildingName?: string
  apartment?: string
}

/** "(34116) 대전 유성구 신성남로 91-18 (신성동, ○○아파트)" — 도로명 주소의 참고 항목 꼴. */
export function formatAddress(r: PostcodeResult): string {
  const extra: string[] = []
  if (r.bname && /[동로가]$/.test(r.bname)) extra.push(r.bname)
  if (r.buildingName && r.apartment === 'Y') extra.push(r.buildingName)
  const base = `(${r.zonecode}) ${r.roadAddress || r.jibunAddress || ''}`.trim()
  return extra.length ? `${base} (${extra.join(', ')})` : base
}

const ADDRESS_LINE = /^\s*주소\s*[:：]/

/** 연락처 글에 주소 줄을 넣는다(있던 주소 줄은 바꾼다). 상세 주소는 뒤에 띄어 붙인다. */
export function putAddress(contact: string, address: string, detail = ''): string {
  const line = `주소: ${[address.trim(), detail.trim()].filter(Boolean).join(' ')}`
  const lines = contact.split('\n')
  const at = lines.findIndex((l) => ADDRESS_LINE.test(l))
  if (at >= 0) {
    lines[at] = line
    return lines.join('\n')
  }
  const body = contact.replace(/\s+$/, '')
  return body ? `${body}\n${line}` : line
}
