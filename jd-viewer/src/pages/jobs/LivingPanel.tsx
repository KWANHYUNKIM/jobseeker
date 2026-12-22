import type { Complex3DTarget } from './Complex3D'
import { useEffect, useRef, useState, type CSSProperties } from 'react'
import { distance } from './naverMaps'
import { bearing, DEAL_NAME, dealPrice, fmtDist, inBand, kindColor, OFFICE_KINDS, PARK_TIERS, parkColor, parkFee, parkHour, pick, priceOf, shopZones, SIZE_BAND, walk, won, type Deal, type Home, type Living, type Place, type Settings, type Stat, type Deal1 } from './living'

function Seg<T extends string | number>({ label, value, options, onChange }: { label: string; value: T; options: [T, string][]; onChange: (v: T) => void }) {
  return <div className="jm-seg" role="radiogroup" aria-label={label}>
    {options.map(([v, t]) => <button key={String(v)} role="radio" aria-checked={value === v} onClick={() => onChange(v)}>{t}</button>)}
  </div>
}

const DEAL_LABEL: Record<Deal, string> = { monthly: '월세(보증금/월)', jeonse: '전세', trade: '매매' }
type Basis = 'exact' | 'company' | 'area'

/** 단지 실거래 전부 — 최근 계약부터. 거래 종류로 거를 수 있다 */
function Deals({ deals, onPick }: { deals: Deal1[]; onPick?: (d: Deal1 | null) => void }) {
  const [t, setT] = useState<Deal1['t'] | ''>('')
  const shown = t ? deals.filter(d => d.t === t) : deals
  return <div className="nv-deals">
    {onPick && <button className="c3d-open" onClick={() => onPick(null)}>단지 3D로 보기</button>}
    <div className="nv-chips">{(['', 'monthly', 'jeonse', 'trade'] as const).map(k => {
      const n = k ? deals.filter(d => d.t === k).length : deals.length
      return n ? <button key={k} aria-pressed={t === k} onClick={() => setT(k)}>{k ? DEAL_NAME[k] : '전체'} <b>{n}</b></button> : null
    })}</div>
    <table><thead><tr><th>계약일</th><th>거래</th><th>전용</th><th>층</th><th>가격</th></tr></thead>
      <tbody>{shown.map((d, i) => <tr key={i} onClick={onPick ? () => onPick(d) : undefined} className={onPick ? 'is-link' : undefined} title={onPick ? '3D에서 이 층 보기' : undefined}><td>{d.date.slice(2)}</td><td>{DEAL_NAME[d.t]}</td><td>{d.area ? Math.round(d.area) + '㎡' : '—'}</td><td>{d.floor || '—'}</td><td>{dealPrice(d)}</td></tr>)}</tbody></table>
  </div>
}

/** 업종 아이콘(24 단위 흰 선) — 상권 업종 타일에 쓴다. 없는 업종은 가게 모양 */
const KIND_ICON: Record<string, string> = {
  음식: 'M7 3v8M5 3v5a2 2 0 0 0 4 0V3M7 11v10M16 3c-2 1-3 4-3 7h3v11',
  소매: 'M5 8h14l-1 12H6zM9 8a3 3 0 0 1 6 0',
  '수리·개인': 'M14.5 5.5a4 4 0 0 0-5 5L4 16l4 4 5.5-5.5a4 4 0 0 0 5-5l-2.5 2.5-3-3z',
  교육: 'M3 9l9-4 9 4-9 4zM7 11v5c3 2 7 2 10 0v-5',
  보건의료: 'M10 4h4v6h6v4h-6v6h-4v-6H4v-4h6z',
  '예술·스포츠': 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18',
  숙박: 'M3 18V7M3 14h18v4M21 14v-2a3 3 0 0 0-3-3h-7v5M7 11h.01',
}
const STORE_ICON = 'M4 9l1.5-5h13L20 9M4 9h16v11H4zM9 20v-6h6v6'
/** 음식 종류 이모지 — 배달 메뉴 칩 */
const MENU_EMOJI: Record<string, string> = {
  한식: '🍚', 카페: '☕', 술집: '🍺', 호프: '🍻', 주점: '🍶', 고기: '🥩', 분식: '🍢', 국: '🍲', 양식: '🍝', 중식: '🥟',
  치킨: '🍗', 닭요리: '🍗', 베이커리: '🥐', 베트남: '🍜', 국수: '🍜', 초밥: '🍣', 횟집: '🐟', '해산물 구이': '🦐', 곱창: '🥘',
  간이식: '🥪', 피자: '🍕', 족발: '🐷', 버거: '🍔', 구내식당: '🍱',
}

const KIND_NAME: Record<Place['kind'], string> = { apt: '아파트', offi: '오피스텔', villa: '연립·다세대' }

/** 지도에서 누른 단지 — 종류·주소·준공, 거래별 대표값, 실거래 전부(줄을 누르면 그 층을 3D 로) */
export function HomePanel({ place: p, on3d }: { place: Place; on3d?: (t: Complex3DTarget) => void }) {
  return <div className="jm-office">
    <p className="jm-company">{KIND_NAME[p.kind]}</p>
    <h2>{p.name}</h2>
    <p className="jm-meta">{p.address}{p.year ? ` · ${p.year}년 준공` : ''}{p.area ? ` · 전용 ${p.area}㎡` : ''}</p>
    <ul className="jm-summary" aria-label="거래별 대표값">
      <li><span>매매</span><b>{won(p.trade)}</b></li>
      <li><span>전세</span><b>{won(p.jeonse)}</b></li>
      <li><span>월세(보증금/월)</span><b>{p.rent ? `${won(p.deposit)} / ${p.rent}만` : '—'}</b></li>
    </ul>
    <section className="jm-block">
      <div className="jm-block-head"><h3>실거래</h3><small>최근 3개월 · {p.n}건</small></div>
      {p.deals?.length ? <Deals deals={p.deals} onPick={p.sgg && p.bjd && p.jibun && on3d ? d => on3d({ name: p.name, sgg: p.sgg!, bjd: p.bjd!, jibun: p.jibun!, floor: d ? Number(d.floor) || undefined : undefined, area: d?.area ?? undefined, deals: p.deals }) : undefined} />
        : <p className="jm-note">거래 내역이 없습니다.</p>}
    </section>
    <small className="jm-hint jm-source">국토교통부 실거래 신고</small>
  </div>
}

function homeStats(living: Living, home: Home, pickStat: (s: Stat) => number | null) {
  const h = living.housing!
  return home === 'offi'
    ? { monthly: [pickStat(h.offi_monthly_deposit), pickStat(h.offi_monthly_rent)] as const, jeonse: pickStat(h.offi_jeonse), trade: pickStat(h.offi_trade) }
    : { monthly: [pickStat(h.apt_monthly_deposit), pickStat(h.apt_monthly_rent)] as const, jeonse: pickStat(h.apt_jeonse), trade: pickStat(h.apt_trade_84) }
}

/** 회사 주변 동네 — 요약 세 줄, 그다음 집값 · 먹자골목 · 상권 · 배달. 지도에 그린 것과 같은 숫자다 */
export function NeighborhoodPanel({ living, loading, error, retry, places, settings, set, basis, salary, at, selected, onFly, on3d }: {
  living: Living | null; loading: boolean; error: string; retry: () => void; places: Place[] | null
  settings: Settings; set: (p: Partial<Settings>) => void; basis: Basis; salary?: number; at: [number, number]
  selected: string | null; onFly: (at: [number, number], zoom: number, id: string) => void
  on3d?: (t: Complex3DTarget) => void
}) {
  const root = useRef<HTMLDivElement>(null)
  const [more, setMore] = useState(false)
  const [cuisine, setCuisine] = useState('')
  useEffect(() => {
    if (selected) root.current?.querySelector<HTMLElement>(`[data-id="${CSS.escape(selected)}"]`)?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
  }, [selected])

  if (error) return <div className="jm-block"><p className="jm-note">{error}</p><button className="jm-retry" onClick={retry}>다시 시도</button></div>
  if (!living) return <div className="jm-block jm-skeleton" aria-busy="true" aria-label="주변 정보를 불러오는 중"><span /><span /><span /></div>
  const h = living.housing
  const deal = settings.deal

  if (basis === 'area') {
    const s = h && homeStats(living, settings.home, x => x.sgg)
    return <div className="jm-hood">
      <section className="jm-block">
        <div className="jm-block-head"><h3>{living.place?.sgg} 전체 시세</h3><small>최근 3개월 실거래</small></div>
        <p className="jm-note">공고에 상세 주소가 없어 근무지 주변 분석(걸어서 몇 분 등)은 하지 않습니다. 시세는 구 전체 중간값이고, 지도에는 구 중심 주변의 상권·단지를 보여 줍니다.</p>
        {s && <><div className="jm-setting-row">
          <Seg<Home> label="주거 유형" value={settings.home} options={[['offi', '오피스텔'], ['apt', '아파트']]} onChange={v => set({ home: v })} />
          <Seg<Deal> label="거래 유형" value={deal} options={[['monthly', '월세'], ['jeonse', '전세'], ['trade', '매매']]} onChange={v => set({ deal: v })} />
        </div>
        <p className="jm-big">{deal === 'monthly' ? `${won(s.monthly[0])} / ${won(s.monthly[1])}` : won(deal === 'jeonse' ? s.jeonse : s.trade)}
          <small>{living.place?.sgg} 중간값 · {DEAL_LABEL[deal]}</small></p></>}
      </section>
    </div>
  }

  const s = h && homeStats(living, settings.home, pick)
  const offiBand = settings.size !== 'all' && places ? (places.filter(p => p.kind === 'offi' && inBand(p.area, settings.size) && p.rent)) : null
  const rent = offiBand?.length ? [...offiBand.map(p => p.rent!)].sort((a, b) => a - b)[Math.floor(offiBand.length / 2)] : h ? homeStats(living, 'offi', pick).monthly[1] : null
  const share = salary && rent ? Math.round(rent / (salary / 12) * 100) : null
  const dup = new Set(living.alleys.map(a => a.name).filter((n, i, all) => all.indexOf(n) !== i))
  const alleys = living.alleys.map((a, i) => {
    const place = a.name.split(' ').slice(1).join(' ') || a.name
    return { ...a, id: `a:${i}:${a.name}`, dist: distance(at, a.center), label: dup.has(a.name) ? `${place} · 근무지 ${bearing(at, a.center)}` : place }
  }).sort((a, b) => a.dist - b.dist)
  const nearest = alleys[0]
  const life = living.stores.by_kind.filter(k => !OFFICE_KINDS.has(k.kind))
  const office = living.stores.by_kind.filter(k => OFFICE_KINDS.has(k.kind)).reduce((n, k) => n + k.n, 0)
  const lifeN = life.reduce((n, k) => n + k.n, 0)
  const all = (places ?? []).filter(p => p.kind === settings.home && inBand(p.area, settings.size) && priceOf(p, deal))
  const open = more || all.slice(6, 12).some(p => 'h:' + p.address === selected)  // 지도에서 목록 밖 단지를 누르면 펼친다
  const list = all.slice(0, open ? 12 : 6)
  // 면적대를 고르면 큰 숫자도 그 면적대 단지들(2km 안)의 중간값으로 — 단지별 값의 중간값이다
  const med = (v: (number | null)[]) => { const x = v.filter((n): n is number => n != null).sort((a, b) => a - b); return x.length ? x[Math.floor(x.length / 2)] : null }
  const banded = settings.size !== 'all' && all.length > 0
  const bandStat = banded ? { monthly: [med(all.map(p => p.deposit)), med(all.map(p => p.rent))] as const, jeonse: med(all.map(p => p.jeonse)), trade: med(all.map(p => p.trade)) } : null
  const food = life.find(k => k.kind === '음식')?.n ?? 0, retail = life.find(k => k.kind === '소매')?.n ?? 0
  const hidden = new Set(settings.hidden)
  const zones = shopZones(living, hidden).slice(0, 8)
  const radiusLabel = living.radius >= 1000 ? '1km' : living.radius + 'm'
  const foods = (living.food ?? []).map(([lat, lng, name, kind, group]) => ({ name, kind, group, at: [lat, lng] as [number, number], dist: distance(at, [lat, lng]) }))
    .filter(f => f.name).sort((a, b) => a.dist - b.dist)
  const cuisines = [...foods.reduce((m, f) => m.set(f.kind, (m.get(f.kind) ?? 0) + 1), new Map<string, number>())].sort((a, b) => b[1] - a[1]).slice(0, 12)

  return <div className="jm-hood" ref={root}>
    <ul className="jm-summary" aria-label="요약">
      <li><span>근처 오피스텔 월세 · {offiBand?.length ? `${SIZE_BAND[settings.size][2]} 단지 ${offiBand.length}곳` : `${living.place?.dong} 중간값`}</span><b>{rent ? `월 ${rent}만` : '거래 없음'}</b>{share != null && <em>월급의 {share}%<small>세전·평균 연봉 기준</small></em>}</li>
      <li><span>가까운 지하철역</span>{living.stations?.length ? <><b>{living.stations[0].name}<small className="jm-line"> {living.stations[0].lines}</small></b><em>걸어서 {walk(living.stations[0].dist)}분<small>직선 {fmtDist(living.stations[0].dist)}</small></em></> : <b>1.5km 안에 없음</b>}</li>
      <li><span>가장 가까운 먹자골목</span>{nearest ? <><b>{nearest.label}</b><em>걸어서 {walk(nearest.dist)}분<small>직선 {fmtDist(nearest.dist)}</small></em></> : <b>1km 안에 없음</b>}</li>
      <li><span>반경 {radiusLabel} 가게</span><b>음식점 {food.toLocaleString()} · 소매 {retail.toLocaleString()}</b><em>{lifeN.toLocaleString()}곳<small>사무실 제외</small></em></li>
    </ul>

    {s && <section className="jm-block">
      <div className="jm-block-head"><h3>집값</h3><small>2km 안 · 최근 3개월 실거래</small></div>
      <p className="jm-hint jm-filter-note">{settings.home==='offi'?'오피스텔':'아파트'} · {DEAL_LABEL[deal]} · {SIZE_BAND[settings.size][2]} — 지도 위 필터에서 바꿉니다</p>
      <p className="jm-big">{(b => deal === 'monthly' ? `${won(b.monthly[0])} / ${won(b.monthly[1])}` : won(deal === 'jeonse' ? b.jeonse : b.trade))(bandStat ?? s)}
        <small>{bandStat ? `${SIZE_BAND[settings.size][2]} 단지 ${all.length}곳 중간값` : `${living.place?.dong} 중간값(면적 전체)`} · {DEAL_LABEL[deal]}{settings.home === 'apt' && deal === 'trade' ? ' · 84㎡ 환산' : ''}</small></p>
      {places === null ? <p className="jm-note">단지 위치를 찾고 있습니다.</p>
        : list.length ? <ul className="jm-rows">{list.map(p => {
            const id = 'h:' + p.address
            const on = selected === id
            return <li key={p.address}><button data-id={id} aria-current={on || undefined} aria-expanded={on} onClick={() => onFly(p.at, 17, id)}>
              <span className="jm-row-main"><b>{p.name}</b><small>{fmtDist(p.dist)} · 전용 {p.area ?? '—'}㎡ · {p.year ? p.year + '년 준공' : ''} · 거래 {p.n}건</small></span>
              <span className="jm-row-side">{priceOf(p, deal)}</span></button>
              {on && p.deals && <Deals deals={p.deals} onPick={p.sgg && p.bjd && p.jibun && on3d ? d => on3d({ name: p.name, sgg: p.sgg!, bjd: p.bjd!, jibun: p.jibun!, floor: d ? Number(d.floor) || undefined : undefined, area: d?.area ?? undefined, deals: p.deals }) : undefined} />}</li>
          })}</ul>
        : <p className="jm-note">2km 안에 이 조건의 거래가 없습니다.</p>}
      {all.length > 6 && <button className="jm-more" onClick={() => setMore(!open)}>{open ? '접기' : `단지 ${Math.min(all.length, 12) - 6}곳 더 보기`}</button>}
    </section>}

    <section className="jm-block">
      <div className="jm-block-head"><h3>먹자골목</h3><small>1km 안 · 음식점이 몰린 곳</small></div>
      {alleys.length ? <ul className="jm-rows">
        {alleys.map(a => {
          const id = a.id
          return <li key={id}><button data-id={id} aria-current={selected === id || undefined} onClick={() => onFly(a.center, 17, id)}>
            <span className="jm-row-main"><b>{a.label}</b><small>직선 {fmtDist(a.dist)} · 걸어서 {walk(a.dist)}분 · {a.kinds.slice(0, 2).map(k => `${k.kind} ${k.n}`).join(' · ')}</small></span>
            <span className="jm-row-side">{a.n}곳</span></button></li>
        })}
      </ul> : <p className="jm-note">1km 안에 음식점이 몰린 곳이 없습니다.</p>}
    </section>

    {foods.length > 0 && <section className="jm-block">
      <div className="jm-block-head"><h3>주변 음식점</h3><small>반경 {radiusLabel} · {foods.length}곳</small></div>
      <div className="nv-chips">{cuisines.map(([k, n]) => <button key={k} aria-pressed={cuisine === k} onClick={() => setCuisine(c => c === k ? '' : k)}>{k} <b>{n}</b></button>)}</div>
      <ul className="jm-rows">{foods.filter(f => !cuisine || f.kind === cuisine).slice(0, cuisine ? 30 : 8).map((f, i) => <li key={i + f.name + f.at.join()}>
        <a className="nv-food" href={`https://map.naver.com/p/search/${encodeURIComponent(f.name + ' ' + (living.place?.dong ?? ''))}`} target="_blank" rel="noopener noreferrer">
          <i className={'nv-food-' + f.group}>{f.kind}</i><span className="jm-row-main"><b>{f.name}</b><small>{f.dist < 20 ? '같은 건물' : `직선 ${fmtDist(f.dist)} · 걸어서 ${walk(f.dist)}분`}</small></span></a></li>)}</ul>
      <small className="jm-hint">이름을 누르면 네이버 지도에서 엽니다. 별점·후기는 네이버 검색 API가 켜지면 붙입니다.</small>
    </section>}

    <section className="jm-block">
      <div className="jm-block-head"><h3>상권{loading && <small className="jm-busy"> · 갱신 중</small>}</h3><Seg label="상권 범위" value={settings.radius} options={[[300, '300m'], [500, '500m'], [1000, '1km']]} onChange={v => set({ radius: v, shops: true })} /></div>
      {/* 지도에 그린 것과 같은 상권 구역 — 누르면 그 구역으로 간다 */}
      {zones.length ? <ul className="jm-rows nv-zone-rows">{zones.map(z => {
        const id = 'z:' + z.name
        return <li key={id}><button data-id={id} aria-current={selected === id || undefined} onClick={() => onFly(z.at, 16, id)}>
          <i className="nv-zone-sw" style={{ background: z.color }} aria-hidden="true" />
          <span className="jm-row-main"><b>{z.name}</b><small>{z.note}</small></span>
          <span className="jm-row-side">{fmtDist(distance(at, z.at))}</span></button></li>
      })}</ul> : <p className="jm-note">반경 {radiusLabel} 안에 가게가 몰린 구역이 없습니다.</p>}
      <div className="nv-kinds" role="group" aria-label="업종 — 누르면 구역 계산에서 빼거나 넣기">
        {life.map(k => <button key={k.kind} aria-pressed={settings.shops && !hidden.has(k.kind)} style={{ '--c': kindColor(k.kind) } as CSSProperties}
          onClick={() => set(!settings.shops
            ? { shops: true, hidden: living.stores.kinds.filter(x => x !== k.kind) }
            : { hidden: hidden.has(k.kind) ? settings.hidden.filter(x => x !== k.kind) : [...settings.hidden, k.kind] })}>
          <i aria-hidden="true"><svg viewBox="0 0 24 24"><path d={KIND_ICON[k.kind] ?? STORE_ICON} /></svg></i>
          <span>{k.kind}</span><b>{k.n.toLocaleString()}</b>
        </button>)}
      </div>
      {settings.shops && settings.hidden.length > 0 && <button className="jm-link" onClick={() => set({ hidden: [] })}>업종 전체 보기</button>}
      <small className="jm-hint">반경 {radiusLabel} 업소 {lifeN.toLocaleString()}곳{office ? ` · 사무실·관리·중개 ${office.toLocaleString()}곳 제외` : ''}. 업종을 누르면 그 업종을 구역 계산에서 빼거나 다시 넣습니다. 음식점이 몰린 곳은 먹자골목으로 따로 보여 줍니다.</small>
    </section>

    {living.parking && living.parking.length > 0 && <section className="jm-block">
      <div className="jm-block-head"><h3>🅿️ 주차</h3>
        <small>1km 안 {living.parking.length}곳 · 공영 {living.parking.filter(p => p.kind === '공영').length} · 무료 {living.parking.filter(p => parkFee(p) === '무료').length}</small></div>
      <div className="nv-park-key">{PARK_TIERS.map(t => <span key={t.label}><i style={{ background: t.color }} />{t.label}</span>)}</div>
      <ul className="jm-rows">{living.parking.slice(0, 6).map(p => {
        const id = 'p:' + p.name + p.at.join()
        return <li key={id}><button data-id={id} aria-current={selected === id || undefined} onClick={() => onFly(p.at, 17, id)}>
          <span className="jm-row-main"><b>{p.name}</b><small>{p.kind} {p.type} · {p.slots ?? '—'}면 · {fmtDist(p.dist)}{p.open && p.close ? ` · 평일 ${p.open}~${p.close}` : ''}</small></span>
          <span className="jm-row-side nv-park-fee" style={{ color: parkColor(p) }}>{parkFee(p)}{(parkHour(p) ?? 0) > 0 && <small>시간당 약 {parkHour(p)!.toLocaleString()}원</small>}</span></button></li>
      })}</ul>
      <small className="jm-hint">공공데이터포털 전국주차장정보표준데이터. 요금은 기본 시간 기준이며 지금과 다를 수 있습니다.</small>
    </section>}

    <section className="jm-block jm-delivery">
      <div className="jm-block-head"><h3>🛵 배달 (추정)</h3><small>근무지에서 직선거리</small></div>
      {/* 반경 셋을 나란히 — 누르면 지도에 그 원이 진해진다. 서울처럼 수천 곳이면 숫자 하나보다 거리별로 늘어나는 모양이 더 잘 읽힌다 */}
      <div className="nv-rings" role="radiogroup" aria-label="배달 반경">
        {living.delivery.map(d => <button key={d.radius} role="radio" aria-checked={settings.delivery && settings.deliveryRadius === d.radius}
          onClick={() => set({ deliveryRadius: d.radius as Settings['deliveryRadius'], delivery: true })}>
          <small>{d.radius / 1000}km 안</small><b>{d.food.toLocaleString()}</b><span>음식점</span>
        </button>)}
      </div>
      {cuisines.length > 0 && <>
        <p className="jm-hint">가까운 음식점 메뉴(반경 1km 안 {foods.length.toLocaleString()}곳)</p>
        <div className="nv-menu">{cuisines.slice(0, 10).map(([k, n]) => <span key={k}><i aria-hidden="true">{MENU_EMOJI[k] ?? '🍽️'}</i>{k}<b>{n}</b></span>)}</div>
      </>}
      <small className="jm-hint">배달앱 공개 자료가 없어 직선거리로 센 음식점 수입니다. 실제로 배달되는지는 가게마다 다릅니다.</small>
    </section>
    <small className="jm-hint jm-source">국토교통부 실거래 신고 · 소상공인시장진흥공단 상가정보. {living.place?.dong} 거래가 3건 미만이면 {living.place?.sgg} 값입니다.</small>
  </div>
}
