import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import type { Job } from '../../types'
import { paths, jobKey } from '../../utils/urls'
import { onLinkClick, useRoute, useSetQueries } from '../../utils/navigation'
import { useJob, useJobPage } from '../../features/jobs/hooks/useJobsApi'
import { useCompanyFacts, type CompanyFacts } from '../../features/jobs/hooks/useRoleReading'
import { emptyFilter } from '../../features/jobs/utils/filter'
import { toParams } from '../../features/jobs/api'
import { JobsMap, type MapFocus, type FlyTo } from './JobsMap'
import { companyKey, useCompanyJobs, useMapCompanies, type MapCompany } from './mapData'
import { MapSearch, type Hit } from './MapSearch'
import { geocode, loadMaps, REGION_CENTER } from './naverMaps'
import type { Complex3DTarget } from './Complex3D'
import { HomePanel, NeighborhoodPanel } from './LivingPanel'
import { SIZE_BAND, useLiving, usePlaces, useSettings, type Deal, type MapKind, type Size } from './living'
import './jobMap.css'

// 단지 3D(three.js)는 누를 때만 불러온다 — 지도를 여는 데는 필요 없다
const Complex3D = lazy(() => import('./Complex3D').then(m => ({ default: m.Complex3D })))

const REGIONS = ['서울','경기','인천','부산','대구','광주','대전','울산','세종','강원','충북','충남','전북','전남','경북','경남','제주']
const road = /(?:로|길|대로)\s*\d+(?:-\d+)?(?:\s|,|$)/
/** 사이트 화면의 버튼 글자가 근무지 칸에 같이 긁힌다 — '… 5층 지도보기· 주소복사' */
const UI_JUNK = /\s*(?:지도\s?보기|주소\s?복사)[·\s]*/g
/** '인천연수구' → '인천 연수구' */
const spaced = (s: string) => s.replace(new RegExp(`^(${REGIONS.join('|')})(?=\\S)`), '$1 ')
const naverSearch = (query: string) => 'https://map.naver.com/p/search/' + encodeURIComponent(query)

/** 공고 한 건의 위치 — 공고에 도로명 주소가 있으면 그것, 없으면 공고 본문에 적힌 근무지(지도 API 가 뽑아 준 posted),
 *  그것도 없으면 (공고 지역과 맞는) 기업정보 주소, 그것도 없으면 시·군·구 */
function officeOf(job: Job, facts: CompanyFacts | null, posted = '') {
  const info = facts?.location
  const location = job.location?.split('|')[0].replace(UI_JUNK, ' ').trim()
  const remote = /remote|재택|원격/i.test(location || '') || job.place?.region === '해외·원격' || job.overseas
  const exact = remote ? '' : road.test(location || '') ? location : road.test(posted) ? posted : ''
  const ref = info?.address?.split(',')[0].trim()
  const district = job.place?.district
  const province = job.place?.region
  const names: Record<string,string> = {경남:'경상남',경북:'경상북',충북:'충청북',충남:'충청남',전남:'전라남',전북:'전라북'}
  const wrongProvince = !!province && REGIONS.includes(province) && !!ref && !ref.startsWith(province) && !ref.startsWith(names[province] || province)
  const mismatch = wrongProvince || (!!ref && !!district && !ref.includes(district))
  const reference = !remote && !mismatch && ref && road.test(ref) ? ref : ''
  const area = !remote && province && REGIONS.includes(province) ? [province,district].filter(Boolean).join(' ') : ''
  const search = exact || (!remote && location && location !== '—' ? location + ' ' : '') + job.company
  return { info, location, remote, exact, ref, mismatch, reference, area, search }
}
const Icon = {
  back: <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15 18l-6-6 6-6"/></svg>,
  out: <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/></svg>,
}

type Hood = Omit<Parameters<typeof NeighborhoodPanel>[0], 'basis' | 'salary' | 'at'>
function Office({job, posted, at, onBack, hood}: {job:Job; posted:string; at:[number,number]|null; onBack:()=>void; hood:Hood}) {
  const facts = useCompanyFacts(job.company)
  const { info, location, remote, exact, ref, mismatch, reference, search } = officeOf(job, facts, posted)
  const pay = facts?.pay?.rows.filter(r => !r.peer) ?? []
  const salary = pay.find(r => r.amount)?.amount
  const basis = exact ? 'exact' : reference ? 'company' : 'area'
  return <div className="jm-office">
    <button className="jm-back" onClick={onBack}>{Icon.back}뒤로</button>
    <p className="jm-company">{job.company}</p>
    <h2>{job.title}</h2>
    <p className="jm-meta">{job.career || '경력 미기재'}{pay[0] ? ` · ${pay[0].label.replace(/\s*\(.*\)$/, '')} ${pay[0].value}` : ''}</p>
    <p className={'jm-where' + (basis === 'area' ? ' is-rough' : '')}>
      <b>{basis === 'exact' ? '근무지' : basis === 'company' ? '본사 주소 기준' : '구 단위만 확인'}</b>
      {basis === 'exact' ? exact : basis === 'company' ? reference : (location || '근무지 미기재') + ' — 공고에 상세 주소가 없습니다'}
      {mismatch && info ? <small>기업정보 주소({info.address})는 공고 지역과 달라 쓰지 않았습니다.</small> : null}
    </p>
    <div className="jm-actions">
      <a className="jm-primary" href={paths.job(job)} onClick={onLinkClick(paths.job(job))}>공고 보기</a>
      <a className="jm-secondary" href={naverSearch(search)} target="_blank" rel="noopener noreferrer">네이버 지도{Icon.out}</a>
    </div>
    {remote ? <p className="jm-note jm-block">해외·원격 공고입니다. 출근 장소는 공고에서 확인하세요.</p>
      : at ? <NeighborhoodPanel {...hood} at={at} basis={basis} salary={salary}/>
      : <p className="jm-note jm-block">근무지 위치를 찾고 있습니다.</p>}
    {pay.length > 1 && <section className="jm-block"><div className="jm-block-head"><h3>연봉 자료</h3></div>
      <dl className="jm-pay">{pay.slice(0, 3).map(r => <div key={r.label}><dt>{r.label}</dt><dd>{r.value}<small>{r.basis}</small></dd></div>)}</dl></section>}
    {ref && ref !== exact && <a className="jm-link jm-block" href={naverSearch(ref)} target="_blank" rel="noopener noreferrer">기업정보 주소 검색{Icon.out}</a>}
  </div>
}

function CompanyJobs({ c, baseQs, onPick }: { c: MapCompany; baseQs: string; onPick: (key: string) => void }) {
  const jobs = useCompanyJobs(c.company, baseQs)
  return <section className="nv-co-sheet">
    <header>
      <h2>{c.company}</h2>
      <p>{[c.region, c.district].filter(Boolean).join(' ')}{c.pay ? ` · 직원 평균 연봉 약 ${c.pay.toLocaleString()}만원` : ''}</p>
      {c.addr ? <p className="nv-co-addr">{c.basis === 'job' ? '공고 근무지' : '회사 주소'} {c.addr}</p> : <p className="nv-co-addr is-rough">상세 주소 없음</p>}
    </header>
    <div className="jm-head"><h3>채용 중 {c.n}건</h3></div>
    {jobs === null ? <p className="jm-note jm-pad">공고를 불러오는 중입니다.</p>
      : !jobs.length ? <ul className="jm-list">{c.jobs.map(([k, t]) => <li key={k}><button className="jm-item" onClick={() => onPick(k)}><span className="jm-item-title">{t}</span></button></li>)}</ul>
      : <ul className="jm-list">{jobs.map(j => <li key={jobKey(j)}><button className="jm-item" onClick={() => onPick(jobKey(j))}>
          <span className="jm-item-title">{j.title}</span>
          <span className="jm-item-meta">{j.career || '경력 미기재'}{j.location ? ' · ' + spaced(j.location.split('|')[0]) : ''}</span>
        </button></li>)}</ul>}
  </section>
}

type Sheet = 'peek' | 'half' | 'full'
const ORDER: Sheet[] = ['peek', 'half', 'full']

export function JobMapPage(){
  const {query}=useRoute()
  const update=useSetQueries()
  const region=query.get('region') || ''
  const district=query.get('district') || ''
  const q=query.get('keyword') || ''
  const key=query.get('job')
  const filter=emptyFilter()
  filter.unverified='hide'
  filter.query=q
  if(region) filter.regions.add(region)
  if(district) filter.districts.add(district)
  const career=query.get('career') || ''
  const size=query.get('size') || ''
  if(career) filter.careers.add(career)
  if(size) filter.sizes.add(size as never)
  // 목록 창은 없다 — 첫 쪽은 지역·규모 등 거르기 알약의 개수와 고른 공고를 찾는 데만 쓴다
  const list=useJobPage(filter,false,0,true)
  const mapQs=(()=>{const p=toParams(filter,false,0);p.delete('page');p.delete('limit');return p.toString()})()
  const map=useMapCompanies(mapQs)
  const chosen=list.items.find(j=>jobKey(j)===key)
  const single=useJob(key,!!key && !chosen)
  const selected=chosen || single.job
  const selectedFacts=useCompanyFacts(selected?.company)
  const [loc,setLoc]=useState<{sig:string;at:[number,number]|null}>({sig:'',at:null})
  const [folded,setFolded]=useState(false)
  const [view3d,setView3d]=useState<Complex3DTarget|null>(null)
  const [picked,setPicked]=useState<{qs:string;list:MapCompany[]}|null>(null)
  const [settings,setSettings]=useSettings()
  const [fly,setFly]=useState<FlyTo|null>(null)
  const [pickId,setPickId]=useState<{job:string|null;id:string}|null>(null)
  const [sheet,setSheet]=useState<Sheet>('half')
  const [onlyAddr,setOnlyAddr]=useState(false)
  const scroller=useRef<HTMLDivElement>(null)
  const drag=useRef<{y:number;moved:boolean}|null>(null)

  // 지도 API 가 공고(근무지 칸·본문)에서 찾은 회사 주소 — 지도 핀과 상세가 같은 자리를 가리킨다
  const selCo=selected?map.data?.companies.find(c=>companyKey(c.company)===companyKey(selected.company)):undefined
  const posted=selCo?.basis==='job'&&selCo.addr?selCo.addr:''
  const office=selected?officeOf(selected,selectedFacts,posted):null
  const exactish=!!(office&&(office.exact||office.reference))
  const focus:MapFocus|null=selected&&office&&!office.remote?{key:jobKey(selected),company:selected.company,address:office.exact||office.reference||office.area,exact:exactish}:null
  const focusSig=focus?focus.key+focus.address:''
  const at=loc.sig===focusSig?loc.at:null
  // 공고를 고르면 근무지, 아니면 확대한 화면 가운데 주변을 바로 불러온다 — 둘러볼 때는 화면을 덮도록 1 km
  const [view,setView]=useState<[number,number]|null>(null)
  const hubAt=key?at:view
  const living=useLiving(hubAt,key?settings.radius:1000,!key)
  // 상세 주소가 없는 공고도 구 중심 주변의 단지·상권을 지도에 그린다(지도 표시가 '구 중심'이라고 밝힌다)
  const places=usePlaces(living.data?.housing?.complexes,living.at,!key)
  const chosenId=pickId&&pickId.job===key?pickId.id:null
  const hood={living:living.data,loading:living.loading,error:living.error,retry:living.retry,places,settings,set:setSettings,selected:chosenId,
    on3d:(t:Complex3DTarget)=>setView3d(t),
    onFly:(p:[number,number],zoom:number,id:string)=>{setFly(f=>({at:p,zoom,n:(f?.n??0)+1}));setPickId({job:key,id});setSheet(s=>s==='full'?'half':s)}}
  useEffect(()=>{scroller.current?.scrollTo({top:0})},[key,region,district,q])

  function filterBy(params:Record<string,string|null>){update({job:null,page:null,...params},{push:true})}
  function pick(k:string){update({job:k},{push:true});setSheet(s=>s==='peek'?'half':s)}
  /** 회사 하나를 창에 펼치고 지도를 그 자리로 — 저장된 좌표 → 주소 → 구 가운데 → 시·도 가운데 순으로 찾는다 */
  async function showCompany(c:MapCompany){
    setPicked({qs:mapQs,list:[c]});setPickId(null);setFolded(false);setSheet(s=>s==='peek'?'half':s);scroller.current?.scrollTo({top:0})
    const m=await loadMaps().catch(()=>null)
    const look=async(a:string)=>{if(!m||!a)return null;const g=await geocode(m,a);return g&&g!=='denied'?g:null}
    const exact=c.at??await look(c.addr)
    const rc=c.region?REGION_CENTER[c.region]:undefined
    const near=exact??(c.region&&c.district?await look(`${c.region} ${c.district}`):null)
    const target=near??(rc?[rc[0],rc[1]] as [number,number]:null)
    if(target)setFly(f=>({at:target,zoom:exact?16:near?13:rc![2],n:(f?.n??0)+1}))
  }
  /** 지역은 거르기 알약을 바꾸지 않고 지도만 그리로 옮긴다 — 시·도는 그 크기, 구는 회사 묶음이 보이는 13 */
  async function showArea(region:string,district?:string){
    const rc=REGION_CENTER[region]
    const m=district?await loadMaps().catch(()=>null):null
    const g=m&&district?await geocode(m,`${region} ${district}`):null
    const target:[number,number]|null=g&&g!=='denied'?g:rc?[rc[0],rc[1]]:null
    if(target)setFly(f=>({at:target,zoom:g&&g!=='denied'?13:rc![2],n:(f?.n??0)+1}))
  }
  function onHit(h:Hit){
    if(h.kind==='region')void showArea(h.region)
    else if(h.kind==='district')void showArea(h.region,h.district)
    else if(h.kind==='company')void showCompany(h.company)
    else{setPicked(null);filterBy({keyword:h.text||null})}
  }
  const companies=map.data?(onlyAddr?map.data.companies.filter(c=>c.addr):map.data.companies).filter(c=>c.region!=='해외·원격'):null
  const addrN=map.data?.companies.filter(c=>c.addr).length??0
  const detail=!!(key&&at)
  const shown=picked&&picked.qs===mapQs&&!key?picked.list:null
  // 공고 없이 둘러보다가 지도에서 누른 단지(집값)
  const homeSel=!key&&chosenId?.startsWith('h:')?places?.find(p=>'h:'+p.address===chosenId):undefined
  // 창은 공고·회사·단지를 골랐을 때만 열린다 — 처음에는 지도와 검색창만
  const panel=!!key||!!shown||!!homeSel
  const step=(d:1|-1)=>setSheet(s=>ORDER[Math.min(2,Math.max(0,ORDER.indexOf(s)+d))])

  const pill=(label:string,value:string,options:[string,string][],onChange:(v:string)=>void,disabled=false)=>
    <label className={'nv-pill'+(value?' is-on':'')}><span className="sr-only">{label}</span>
      <select aria-label={label} value={value} disabled={disabled} onChange={e=>onChange(e.target.value)}>{options.map(([v,t])=><option key={v} value={v}>{t}</option>)}</select></label>
  const seg=<T extends string>(label:string,value:T,options:[T,string][],onChange:(v:T)=>void)=>
    <div className="nv-seg" role="radiogroup" aria-label={label}>{options.map(([v,t])=><button key={v} role="radio" aria-checked={value===v} onClick={()=>onChange(v)}>{t}</button>)}</div>
  const hood2=living.data
  return <main className="jm" data-sheet={panel?sheet:undefined} data-folded={(panel&&folded)||undefined}>
    <JobsMap region={region&&REGIONS.includes(region)?region:''} district={region&&REGIONS.includes(region)?district:''} companies={key?null:companies} regionCounts={list.facets.regions} focus={focus}
      living={living.data} places={places} around={key?null:view} settings={settings} set={setSettings} flyTo={fly} selected={chosenId}
      onPick={pick} onCompanies={list=>{setPicked({qs:mapQs,list});setPickId(null);setSheet(s=>s==='peek'?'half':s);scroller.current?.scrollTo({top:0})}} onView={c=>setView(v=>{
        // 500 m 격자로 반올림 — 조금 끌어도 다시 묻지 않는다
        if(!c)return null
        const r:[number,number]=[Math.round(c[0]*200)/200,Math.round(c[1]*200)/200]
        return v&&v[0]===r[0]&&v[1]===r[1]?v:r
      })} onLocate={a=>setLoc({sig:focusSig,at:a})}
      onSelect={id=>{setPickId({job:key,id});setSheet(s=>s==='peek'?'half':s)}}/>
    <div className="nv-filters" role="toolbar" aria-label="지도 필터">
      {detail ? <>
        {seg<MapKind>('단지 종류',settings.mapKind,[['all','전체'],['apt','아파트'],['offi','오피스텔'],['villa','빌라']],v=>setSettings(v==='apt'||v==='offi'?{mapKind:v,home:v}:{mapKind:v}))}
        {seg<Deal>('거래 유형',settings.deal,[['monthly','월세'],['jeonse','전세'],['trade','매매']],v=>setSettings({deal:v}))}
        {pill('전용면적',settings.size==='all'?'':settings.size,(Object.keys(SIZE_BAND) as Size[]).map(k=>[k==='all'?'':k,k==='all'?'면적 전체':SIZE_BAND[k][2]]),v=>setSettings({size:(v||'all') as Size}))}
      </> : !key && <>
        {pill('시도',region,[['','전국'],...REGIONS.map(n=>[n,n] as [string,string])],v=>filterBy({region:v||null,district:null}))}
        {pill('시군구',district,[['','시·군·구'],...list.facets.districts.map(x=>[x.name,`${x.name} ${x.count}`] as [string,string])],v=>filterBy({district:v||null}),!region||!list.facets.districts.length)}
        {pill('경력',career,[['','경력 전체'],...[...list.facets.careerCount.keys()].map(k=>[k,k] as [string,string])],v=>filterBy({career:v||null}))}
        {pill('회사 규모',size,[['','규모 전체'],...list.facets.sizes.map(x=>[x.name,`${x.name} ${x.count}`] as [string,string])],v=>filterBy({size:v||null}))}
        <button className={'nv-pill nv-toggle'+(onlyAddr?' is-on':'')} aria-pressed={onlyAddr} onClick={()=>setOnlyAddr(o=>!o)}>주소 확인만</button>
        {(region||district||career||size||q||onlyAddr)&&<button className="nv-reset" onClick={()=>{setOnlyAddr(false);filterBy({keyword:null,region:null,district:null,career:null,size:null})}}>초기화</button>}
      </>}
    </div>
    <p className="nv-count" role="status">{key ? (detail&&hood2 ? <>단지 <b>{(places??[]).length}</b><i/>먹자골목 <b>{hood2.alleys.length}</b><i/>역 <b>{hood2.stations?.length??0}</b></> : null)
      : map.loading ? '공고를 지도에 올리는 중' : map.data ? <>공고 <b>{map.data.total.toLocaleString()}</b><i/>회사 <b>{map.data.companies.length.toLocaleString()}</b><i/>주소 확인 <b>{addrN.toLocaleString()}</b></> : '지도 정보를 불러오지 못했습니다'}</p>
    {view3d && <Suspense fallback={null}><Complex3D key={view3d.jibun} target={view3d} onClose={()=>setView3d(null)}/></Suspense>}
    <MapSearch keyword={q} regions={list.facets.regions} companies={map.data?.companies??[]} onHit={onHit} onClear={()=>filterBy({keyword:null})}/>
    {panel && <button className="nv-fold" onClick={()=>setFolded(f=>!f)} aria-label={folded?'창 펼치기':'창 접기'} aria-expanded={!folded}>{folded?'›':'‹'}</button>}
    {panel && <aside className="jm-side" data-sheet={sheet} aria-label={key?'회사 주변 정보':'채용 중인 공고'}>
      <button className="jm-handle" aria-label={sheet==='full'?'시트 줄이기':'시트 펼치기'}
        onPointerDown={e=>{drag.current={y:e.clientY,moved:false};if(e.isPrimary&&e.pointerId>0)e.currentTarget.setPointerCapture(e.pointerId)}}
        onPointerMove={e=>{if(drag.current&&Math.abs(e.clientY-drag.current.y)>8)drag.current.moved=true}}
        onPointerUp={e=>{const d=drag.current;drag.current=null;if(!d)return
          if(!d.moved){setSheet(s=>s==='full'?'peek':ORDER[ORDER.indexOf(s)+1]);return}
          step(e.clientY<d.y?1:-1)}}
        onKeyDown={e=>{if(e.key==='ArrowUp'){e.preventDefault();step(1)}else if(e.key==='ArrowDown'){e.preventDefault();step(-1)}}}><span/></button>
      <div className="jm-scroll" ref={scroller}>
        {key ? (single.loading ? <p className="jm-note jm-pad">공고를 불러오는 중입니다.</p>
          : selected?.status==='active' && selected.status_source!=='unknown' ? <Office key={key} job={selected} posted={posted} at={at} hood={hood} onBack={()=>update({job:null})}/>
          : <div className="jm-pad"><button className="jm-back" onClick={()=>update({job:null})}>{Icon.back}뒤로</button><p className="jm-note">현재 모집 여부를 확인할 수 없는 공고입니다.</p></div>)
        : homeSel ? <div className="jm-pad-top">
          <button className="jm-back" onClick={()=>setPickId(null)}>{Icon.back}닫기</button>
          <HomePanel key={homeSel.address} place={homeSel} on3d={t=>setView3d(t)}/>
        </div>
        : shown && <div className="jm-pad-top">
          <button className="jm-back" onClick={()=>setPicked(null)}>{Icon.back}닫기</button>
          {shown.map(c=><CompanyJobs key={c.company} c={c} baseQs={mapQs} onPick={pick}/>)}
        </div>}
      </div>
    </aside>}
  </main>
}
