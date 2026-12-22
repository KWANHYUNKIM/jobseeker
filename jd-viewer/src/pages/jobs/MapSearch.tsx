import { useId, useRef, useState } from 'react'
import { companyKey, type MapCompany } from './mapData'

/** 검색창에서 고를 수 있는 것 — 시·도, 시·군·구, 회사, 그리고 입력한 낱말 그대로의 공고 검색 */
export type Hit =
  | { kind: 'region'; region: string; n: number }
  | { kind: 'district'; region: string; district: string; n: number }
  | { kind: 'company'; company: MapCompany }
  | { kind: 'keyword'; text: string }

type Recent = { kind: Hit['kind']; label: string; region?: string; district?: string }
const RECENT_KEY = 'jobmap-recent-v1'
const loadRecent = (): Recent[] => { try { return JSON.parse(localStorage.getItem(RECENT_KEY) || '[]') } catch { return [] } }

const norm = (s: string) => s.replace(/\s+/g, '').toLowerCase()
/** 데이터가 지역을 모르면 '정보없음' 을 넣는다 — 추천에는 지역 없음으로 본다 */
const known = (s: string | null): s is string => !!s && s !== '정보없음'
/** 앞에서 맞으면 0, 중간에서 맞으면 1, 안 맞으면 -1 — 네이버 지도처럼 앞부분이 맞는 것부터 */
const rank = (name: string, q: string) => { const i = norm(name).indexOf(q); return i < 0 ? -1 : i ? 1 : 0 }
const labelOf = (h: Hit) => h.kind === 'region' ? h.region : h.kind === 'district' ? `${h.region} ${h.district}` : h.kind === 'company' ? h.company.company : h.text

function find(q: string, regions: { name: string; count: number }[], companies: MapCompany[]): Hit[] {
  const n = norm(q)
  if (!n) return []
  const byRank = <T,>(list: T[], name: (x: T) => string, weight: (x: T) => number) =>
    list.map(x => [x, rank(name(x), n)] as const).filter(([, r]) => r >= 0).sort((a, b) => a[1] - b[1] || weight(b[0]) - weight(a[0])).map(([x]) => x)
  const gu = new Map<string, { region: string; district: string; n: number }>()
  for (const c of companies) if (known(c.region) && known(c.district)) {
    const k = c.region + ' ' + c.district
    gu.set(k, { region: c.region, district: c.district, n: (gu.get(k)?.n ?? 0) + c.n })
  }
  return [
    ...byRank(regions.filter(r => r.count), r => r.name, r => r.count).slice(0, 3).map(r => ({ kind: 'region', region: r.name, n: r.count }) as Hit),
    ...byRank([...gu.values()], g => g.district, g => g.n).slice(0, 4).map(g => ({ kind: 'district', ...g }) as Hit),
    ...byRank(companies, c => c.company, c => c.n).slice(0, 8).map(c => ({ kind: 'company', company: c }) as Hit),
    { kind: 'keyword', text: q.trim() },
  ]
}

/** 맞은 부분만 굵게 — 띄어쓰기를 무시하고 찾으므로 원문 글자 위치로 되짚는다 */
function Mark({ text, q }: { text: string; q: string }) {
  const n = norm(q)
  const flat = [...text].map((ch, i) => [ch, i] as const).filter(([ch]) => !/\s/.test(ch))
  const at = flat.map(([ch]) => ch).join('').toLowerCase().indexOf(n)
  if (!n || at < 0) return <>{text}</>
  const s = flat[at][1], e = flat[at + n.length - 1][1] + 1
  return <>{text.slice(0, s)}<mark>{text.slice(s, e)}</mark>{text.slice(e)}</>
}

const Icon = {
  search: <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>,
  close: <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18"/></svg>,
  pin: <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 21s-7-6.2-7-11.5a7 7 0 0 1 14 0C19 14.8 12 21 12 21z"/><circle cx="12" cy="9.5" r="2.5"/></svg>,
  co: <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 8h16v11H4zM9 8V6h6v2M4 13h16"/></svg>,
  clock: <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="8"/><path d="M12 8v4l3 2"/></svg>,
}

/** 채용 지도 검색창 — 네이버 지도처럼 지도 왼쪽 위에 떠 있고, 입력하면 지역·회사 추천이 아래로 펼쳐진다.
 *  고르면 지도가 그 자리로 간다(지역은 거르기, 회사는 그 회사 공고 창). Enter 는 첫 추천, 맞는 게 없으면 공고 검색 */
export function MapSearch({ keyword, regions, companies, onHit, onClear }: {
  keyword: string; regions: { name: string; count: number }[]; companies: MapCompany[]
  onHit: (h: Hit) => void; onClear: () => void
}) {
  const [text, setText] = useState(keyword)
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(0)
  const [recent, setRecent] = useState<Recent[]>(loadRecent)
  const input = useRef<HTMLInputElement>(null)
  const listId = useId()
  // 주소창(keyword)이 바뀌면 입력칸도 따라간다 — 뒤로 가기·초기화
  const [lastKeyword, setLastKeyword] = useState(keyword)
  if (keyword !== lastKeyword) { setLastKeyword(keyword); setText(keyword) }

  const hits = find(text, regions, companies)
  const showRecent = open && !norm(text) && recent.length > 0
  const options: Hit[] = open ? hits : []

  function choose(h: Hit) {
    const r: Recent = { kind: h.kind, label: labelOf(h), ...(h.kind === 'region' || h.kind === 'district' ? { region: h.region } : {}), ...(h.kind === 'district' ? { district: h.district } : {}) }
    const next = [r, ...recent.filter(x => x.label !== r.label || x.kind !== r.kind)].slice(0, 8)
    setRecent(next)
    try { localStorage.setItem(RECENT_KEY, JSON.stringify(next)) } catch { /* 저장 공간이 없으면 최근 검색만 남지 않는다 */ }
    setText(h.kind === 'keyword' ? h.text : '')
    setOpen(false)
    input.current?.blur()
    onHit(h)
  }
  /** 최근 검색을 지금 데이터로 되살린다 — 회사가 지금 조건에 없으면 이름으로 공고 검색 */
  function replay(r: Recent) {
    if (r.kind === 'region' && r.region) return choose({ kind: 'region', region: r.region, n: 0 })
    if (r.kind === 'district' && r.region && r.district) return choose({ kind: 'district', region: r.region, district: r.district, n: 0 })
    const c = r.kind === 'company' ? companies.find(x => companyKey(x.company) === companyKey(r.label)) : undefined
    choose(c ? { kind: 'company', company: c } : { kind: 'keyword', text: r.label })
  }
  function forget(r: Recent) {
    const next = recent.filter(x => x !== r)
    setRecent(next)
    try { localStorage.setItem(RECENT_KEY, JSON.stringify(next)) } catch { /* 위와 같다 */ }
  }

  return <div className="nv-search" onBlur={e => { if (!e.currentTarget.contains(e.relatedTarget)) setOpen(false) }}>
    <form role="search" onSubmit={e => { e.preventDefault(); if (options[active]) choose(options[active]); else if (!text.trim()) onClear() }}>
      <span className="nv-search-ic">{Icon.search}</span>
      <input ref={input} value={text} placeholder="회사, 지역, 직무 검색" aria-label="회사, 지역, 직무 검색"
        role="combobox" aria-expanded={options.length > 0 || showRecent} aria-controls={listId} aria-autocomplete="list"
        aria-activedescendant={options[active] ? `${listId}-${active}` : undefined}
        onFocus={() => setOpen(true)}
        onChange={e => { setText(e.target.value); setActive(0); setOpen(true) }}
        onKeyDown={e => {
          if (e.key === 'ArrowDown' && options.length) { e.preventDefault(); setActive(a => (a + 1) % options.length) }
          else if (e.key === 'ArrowUp' && options.length) { e.preventDefault(); setActive(a => (a - 1 + options.length) % options.length) }
          else if (e.key === 'Escape') { setOpen(false); input.current?.blur() }
        }}/>
      {(text || keyword) && <button type="button" className="nv-search-x" aria-label="검색어 지우기"
        onClick={() => { setText(''); setActive(0); if (keyword) onClear(); input.current?.focus() }}>{Icon.close}</button>}
    </form>
    {options.length > 0 && <ul className="nv-search-list" id={listId} role="listbox" aria-label="검색 추천">
      {options.map((h, i) => <li key={h.kind + labelOf(h)} id={`${listId}-${i}`} role="option" aria-selected={i === active}
        onMouseDown={e => e.preventDefault()} onMouseEnter={() => setActive(i)} onClick={() => choose(h)}>
        {h.kind === 'company' ? <>
          <i className="is-co">{Icon.co}</i>
          <span><b><Mark text={h.company.company} q={text}/></b>
            <small>{[h.company.region, h.company.district].filter(known).join(' ') || '지역 미상'} · 공고 {h.company.n}건{h.company.addr ? '' : ' · 상세 주소 없음'}</small></span>
        </> : h.kind === 'keyword' ? <>
          <i>{Icon.search}</i>
          <span><b>'{h.text}' 공고 검색</b><small>회사명·직무·기술에 이 낱말이 든 공고만 지도에 남깁니다</small></span>
        </> : <>
          <i className="is-area">{Icon.pin}</i>
          <span><b><Mark text={h.kind === 'region' ? h.region : h.district} q={text}/></b>
            <small>{h.kind === 'district' ? `${h.region} · ` : ''}채용 {h.n.toLocaleString()}건</small></span>
        </>}
      </li>)}
    </ul>}
    {showRecent && <div className="nv-search-list nv-search-recent">
      <p>최근 검색</p>
      <ul>{recent.map(r => <li key={r.kind + r.label}>
        <button type="button" className="nv-search-recent-go" onMouseDown={e => e.preventDefault()} onClick={() => replay(r)}><i>{r.kind === 'company' ? Icon.co : r.kind === 'keyword' ? Icon.clock : Icon.pin}</i>{r.label}</button>
        <button type="button" className="nv-search-recent-x" aria-label={`${r.label} 최근 검색에서 지우기`} onMouseDown={e => e.preventDefault()} onClick={() => forget(r)}>{Icon.close}</button>
      </li>)}</ul>
    </div>}
  </div>
}
