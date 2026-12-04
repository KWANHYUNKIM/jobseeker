import { useCallback, useEffect, useId, useState, type MouseEvent, type ReactNode } from 'react'
import { JobList } from '../../features/jobs/components/JobList'
import { CategoryPanel } from '../../features/jobs/components/CategoryPanel'
import { emptyFilter, type FilterState } from '../../features/jobs/utils/filter'
import { ChipStrip } from '../../features/home/components/ChipStrip'
import { MiniCompanyCard } from '../../features/home/components/MiniCompanyCard'
import { PickCard, PICK_ICONS } from '../../features/home/components/CompanyCard'
import { Pager } from '../../components/Pager'
import { loadLabData, type LabData } from './fixtures'

/**
 * ix-lab — 커서 반응(hover·press·focus) 세기를 CEO 가 직접 만져 보고 고르는 개발 전용 화면.
 * 근거: Desktop/IT_Company/_meetings/hover-feedback/10_plan.md §3(토큰·상태표) §6(A/B/C) — 값은 intensity.css.
 *
 * 2026-12-04 CEO 결정: B + 다른 회사 참조 임팩트(12_references I-1~I-11) — 이제 진짜 global.css 의 .ix-* 로 사이트 전체에 들어갔다.
 * 칸마다 '적용'(data-ix=b — 덮어쓰는 것 없이 진짜 컴포넌트 + 진짜 CSS = 배포 모습)과 '이전'(intensity.css 가 바꾸기 전
 * 모습을 되살린 칸)을 같이 그린다. 주소 ?ix=b|today&motion=reduce&w=390 로 상태가 남는다(a·c 는 결정이 끝나 b 로 연다).
 */

type Ix = 'today' | 'b'

const IX_LABEL: Record<Ix, string> = {
  today: '이전(바꾸기 전)',
  b: '적용 · B + 임팩트',
}

/** 적용된 숫자(global.css 토큰) — 회색 설명글에 쓴다. */
const T = {
  b: { fast: 120, base: 160, press: 80, move: 220 },
}

function readQuery() {
  const q = new URLSearchParams(window.location.search)
  const ix = q.get('ix')
  return {
    ix: (ix === 'today' ? 'today' : 'b') as Ix,
    reduce: q.get('motion') === 'reduce',
    narrow: q.get('w') === '390',
    embed: q.get('embed') === '1',
  }
}

export function IxLab() {
  const init = readQuery()
  const [ix, setIx] = useState<Ix>(init.ix)
  const [reduce, setReduce] = useState(init.reduce)
  const [narrow, setNarrow] = useState(init.narrow)
  const embed = init.embed
  const [data, setData] = useState<LabData | null>(null)

  useEffect(() => {
    let alive = true
    loadLabData().then((d) => alive && setData(d))
    return () => {
      alive = false
    }
  }, [])

  // 고른 상태를 주소에 남긴다 — 그대로 복사해 보내면 같은 화면이 열린다.
  useEffect(() => {
    if (embed) return
    const q = new URLSearchParams()
    q.set('ix', ix)
    if (reduce) q.set('motion', 'reduce')
    if (narrow) q.set('w', '390')
    window.history.replaceState(null, '', `${window.location.pathname}?${q}`)
  }, [ix, reduce, narrow, embed])

  const frameSrc = `/ix-lab.html?embed=1&ix=${ix}${reduce ? '&motion=reduce' : ''}`

  return (
    <div className="min-h-full bg-white text-[#272727]">
      {!embed && (
        <Toolbar ix={ix} setIx={setIx} reduce={reduce} setReduce={setReduce} narrow={narrow} setNarrow={setNarrow} source={data?.source} />
      )}
      {!embed && narrow ? (
        <div className="flex justify-center bg-[#f4f4f4] py-6">
          <iframe
            key={frameSrc}
            src={frameSrc}
            title="390px 미리보기"
            className="ixl-frame"
          />
        </div>
      ) : data ? (
        <Sections ix={ix} reduce={reduce} data={data} />
      ) : (
        <p className="jd-container py-20 text-sm text-[#999]">공고·회사 데이터를 받는 중…</p>
      )}
    </div>
  )
}

// ── 맨 위 조작판 ────────────────────────────────────────────────
function Toolbar({
  ix,
  setIx,
  reduce,
  setReduce,
  narrow,
  setNarrow,
  source,
}: {
  ix: Ix
  setIx: (v: Ix) => void
  reduce: boolean
  setReduce: (v: boolean) => void
  narrow: boolean
  setNarrow: (v: boolean) => void
  source?: 'api' | 'fixture'
}) {
  const t = ix === 'today' ? null : T[ix]
  return (
    <div className="sticky top-0 z-40 border-b border-[#dcdcdc] bg-white/95 backdrop-blur shadow-[0_2px_8px_rgba(0,0,0,0.06)]">
      <div className="jd-container py-3 flex flex-col gap-2">
        <div className="flex flex-wrap items-center gap-x-5 gap-y-2">
          <h1 className="text-base font-bold">
            커서 반응 실험실 <span className="ml-1 text-xs font-normal text-[#999]">ix-lab · 개발 전용 · 배포 안 됨</span>
          </h1>
          <Seg
            label="세기"
            value={ix}
            onChange={(v) => setIx(v as Ix)}
            options={(['today', 'b'] as Ix[]).map((k) => [k, IX_LABEL[k]])}
          />
          <label className="inline-flex items-center gap-2 text-sm cursor-pointer select-none">
            <input type="checkbox" checked={reduce} onChange={(e) => setReduce(e.target.checked)} className="w-4 h-4" style={{ accentColor: '#3c377a' }} />
            움직임 줄이기
          </label>
          <Seg label="화면 폭" value={narrow ? '390' : 'full'} onChange={(v) => setNarrow(v === '390')} options={[['full', '넓게(1512)'], ['390', '휴대폰 390']]} />
        </div>
        <p className="text-xs text-[#666]">
          <b className="font-medium text-[#3c377a]">⌨ Tab 으로 이동해 보세요</b> — 키보드 위치가 적용 칸은 남색 2px 링(#3c377a, 모양 그대로), 이전 칸은 코랄 네모 링으로 보입니다.
          <span className="ml-3 text-[#999]">
            {t
              ? `색 ${t.fast}ms · 테두리 ${reduce ? 120 : t.base}ms · 움직임 ${reduce ? 0 : t.move}ms cubic-bezier(.25,1,.5,1) · 누름 ${t.press}ms · hover 배경 #f1f3f5 · 누름 #e9ecef`
              : '지금 사이트 그대로 — 단추 커서 화살표, 변화 0s, hover 회색 #fafafa(1.04:1)'}
            {reduce && ' · 움직임 줄이기: 크기·튀어오름·뜸·화살표 없음, 색 변화 ≤120ms'}
            {source === 'fixture' && ' · ⚠ API(8771) 없음 — 작은 사본 데이터'}
          </span>
        </p>
      </div>
    </div>
  )
}

function Seg({ label, value, onChange, options }: { label: string; value: string; onChange: (v: string) => void; options: [string, string][] }) {
  return (
    <div role="radiogroup" aria-label={label} className="inline-flex rounded-full border border-[#d8d8d8] p-[3px]">
      {options.map(([v, l]) => (
        <button
          key={v}
          type="button"
          role="radio"
          aria-checked={v === value}
          onClick={() => onChange(v)}
          className={
            'h-[28px] px-3 rounded-full text-[13px] cursor-pointer ' +
            (v === value ? 'bg-[#272727] text-white font-medium' : 'text-[#474747] ixl-seg-off')
          }
        >
          {l}
        </button>
      ))}
    </div>
  )
}

// ── 설명글(칸 머리의 작은 회색 글) ─────────────────────────────────
type Key = 'nav' | 'row' | 'pager' | 'chip' | 'card' | 'btn' | 'link' | 'input'

function spec(key: Key, ix: Ix): string {
  if (ix === 'today') return TODAY[key]
  const t = T[ix]
  // 적용판 = B 위에 C 의 움직임(뜸·화살표·별 팝·›)을 얹은 것 — 아래 글의 A(조용함) 갈래는 쓰지 않는다
  const A: boolean = false
  switch (key) {
    case 'nav':
      return `메뉴 글자 → 코랄 #f45757 (${t.fast}ms) · 햄버거 = 아이콘 단추: 원 rgba(39,39,39,.06)${A ? '' : ` · 누름 ×.94 (${t.press}ms)`} · 검색칸 포커스 테두리 #272727 · 모든 단추 커서 손가락`
    case 'row':
      return A
        ? `배경 #f1f3f5 / 분홍 줄 #fcd5d5 · 들어올 때 ${t.fast}ms · 나갈 때 0ms · 막대·밑줄 없음 · 별: 선 #767676→#272727 · 누름 자리 40×40`
        : `배경 #f1f3f5 / 분홍 줄 #fcd5d5 + 왼쪽 2px #272727 막대가 가운데서 자라남(${t.base}ms) + 제목 밑줄이 왼→오로 그어짐(${t.move}ms) + 끝에 › (넓은 화면) · 들어올 때 ${t.fast}ms · 나갈 때 0ms · 누름 #e9ecef · 줄은 안 움직임 · 별: 원 8% + 선 #767676→#272727, 누름 ×.9, 담기 팝 .9→1.18→1 260ms + 코랄 점 4개 · 누름 자리 40×40(휴대폰 44, 휴대폰에도 보임) · Ctrl·가운데 클릭 = 새 탭 · 글자 고르면 이동 안 함`
    case 'pager':
      return `쪽 단추: 원 #f1f3f5 + 글자 #272727 (${t.fast}ms)${A ? '' : ` · 누름 ×.94 (${t.press}ms)`} · 지금 쪽 검은 원 그대로 · 링이 동그랗게`
    case 'chip':
      return `안 고른 칩: 테두리 #d8d8d8→#272727 · 고른 칩: 코랄 #f45757→#e04343 · ${t.fast}ms${A ? '' : ` · 누름 ×.97 (${t.press}ms)`} · 건수 0: 글자 #999 + 테두리 #eee(흐림 없음)`
    case 'card':
      return `테두리 →#272727 (${t.base}ms) · 2px 떠오름 + 옅은 그림자(${t.move}ms, Toss·Notion) · 로고 1.03 확대(Wanted·Notion) · 누름 ×.985 (${t.press}ms) · 포커스: 테두리 #272727 + 남색 링`
    case 'btn':
      return `코랄 #f45757→#e04343 · 흰 단추: 테두리→#272727 + 배경 #f1f3f5 · 검은 단추→남색 #3c377a · ${t.fast}ms · 누름 ×.97 → 놓으면 살짝 되튐(Linear) · → 3px 밀림(Stripe) · 아이콘: 원 8% / 누름 10% ×.94 · 못 누름: #f4f4f4/#999 + 금지 커서`
    case 'link':
      return `밑줄이 왼쪽에서 오른쪽으로 그어짐 ${t.move}ms (Stripe) · 누름 글자 #e04343`
    case 'input':
      return `테두리 #d8d8d8→#999 (${t.fast}ms) · 포커스: 테두리 #272727 + 남색 링 · 못 씀: #f4f4f4/#999`
  }
}

const TODAY: Record<Key, string> = {
  nav: '메뉴 글자 → 코랄(150ms) · 햄버거·검색 단추 커서가 화살표 · hover 변화 없음 · 포커스 코랄 링(모서리 4px 로 바뀜)',
  row: '회색 #fafafa(1.04:1, 거의 안 보임) · 0ms · 제목 밑줄 · 마감 임박(분홍) 줄은 아무 변화 없음 · 별 #c4c4c4, 누름 자리 24×24 · Ctrl·가운데 클릭 → 아무 일 없음 · 글자를 끌어 골라도 이동해 버림',
  pager: '쪽 단추: 글자 #666→#272727 만, 0ms · 커서 화살표 · 포커스 링이 네모(4px)',
  chip: '테두리 #d8d8d8→#272727 (0ms) · 고른 칩 변화 없음 · 작은 칩 #e2e2e2→#999 · 건수 0 칩 흐림 .4 · 커서 화살표',
  card: '테두리→#272727 (150ms) · 누름 ×.985 · 포커스 코랄 링',
  btn: '코랄→#e04343 · 검은 단추→#000(1.41:1, 안 보임) · 0ms · 커서 화살표 · 누름 변화 없음',
  link: '밑줄이 0ms 에 툭 생김',
  input: '변화 없음 · 포커스 코랄 링',
}

// ── 칸 ───────────────────────────────────────────────────────────
function Pane({ ix, reduce, title, note, children, className = '' }: { ix: Ix; reduce: boolean; title: string; note: string; children: ReactNode; className?: string }) {
  const proposed = ix !== 'today'
  return (
    <div
      data-ix={proposed ? 'b' : undefined}
      data-motion={proposed && reduce ? 'reduce' : undefined}
      className={'min-w-0 rounded-xl border p-4 ' + (proposed ? 'ixl-pane-new' : 'ixl-pane-today') + ' ' + className}
    >
      <div className="mb-3">
        <span className={'inline-block rounded px-1.5 text-xs font-bold leading-5 ' + (proposed ? 'bg-[#3c377a] text-white' : 'bg-[#e2e2e2] text-[#474747]')}>
          {proposed ? IX_LABEL.b : '이전'}
        </span>
        <span className="ml-2 text-sm font-medium">{title}</span>
        <p className="mt-1 text-xs leading-[18px] text-[#999]">{note}</p>
      </div>
      {children}
    </div>
  )
}

/** 한 부품 종류 — 제안 칸과 지금 칸. 'today' 를 골랐으면 지금 칸 하나만. stack 이면 위아래로. */
function Section({
  no,
  title,
  kind,
  k,
  ix,
  reduce,
  stack = false,
  render,
}: {
  no: number
  title: string
  kind: string
  k: Key
  ix: Ix
  reduce: boolean
  stack?: boolean
  render: (mode: 'new' | 'today') => ReactNode
}) {
  return (
    <section className="py-6 border-b border-[#eeeeee]" aria-labelledby={`sec-${k}`}>
      <h2 id={`sec-${k}`} className="text-lg font-bold">
        <span className="mr-2 text-[#999] tabular-nums">{no}</span>
        {title}
        <span className="ml-2 text-xs font-normal text-[#999]">{kind}</span>
      </h2>
      <div className={'mt-3 grid gap-4 ' + (stack || ix === 'today' ? 'grid-cols-1' : 'grid-cols-1 lg:grid-cols-2')}>
        {ix !== 'today' && (
          <Pane ix={ix} reduce={reduce} title={title} note={spec(k, ix)}>
            {render('new')}
          </Pane>
        )}
        <Pane ix="today" reduce={false} title={title} note={spec(k, 'today')}>
          {render('today')}
        </Pane>
      </div>
    </section>
  )
}

function Sections({ ix, reduce, data }: { ix: Ix; reduce: boolean; data: LabData }) {
  const [log, setLog] = useState<string[]>([])
  const [live, setLive] = useState('')
  const say = useCallback((s: string) => setLog((l) => [s, ...l].slice(0, 4)), [])

  // 목록 줄은 1256px 이라 칸 테두리·여백(34px)까지 들어가게 jd-container(1288)보다 조금 넓힌다
  return (
    <main className="ixl-main mx-auto w-full px-4 pb-24">
      <div aria-live="polite" className="ixl-sr">
        {live}
      </div>

      <Section no={1} title="머리 메뉴" kind="Header nav · 글자 링크 / 아이콘 단추 / 검색칸" k="nav" ix={ix} reduce={reduce} stack render={(m) => <HeaderReplica mode={m} />} />

      <Section
        no={2}
        title="공고 목록 줄 + 관심 별"
        kind="List row .ix-row · Star .ix-icon[data-ix-nested] — 진짜 JobList, 마감 임박 5 · 마감 2"
        k="row"
        ix={ix}
        reduce={reduce}
        stack
        render={(m) => (
          <>
            <p className="mb-2 text-xs text-[#666]">
              해 보기: 줄 위를 위아래로 훑기 · 별 위에 올리기(제목 밑줄이 꺼짐) · 줄을 <b>Ctrl+클릭</b>·<b>가운데 클릭</b> · 회사 이름을 <b>끌어서 고른 뒤</b> 손 떼기 · 별 누르기
            </p>
            <RowClickDemo mode={m} say={say} announce={setLive}>
              <JobList jobs={data.jobs} />
            </RowClickDemo>
          </>
        )}
      />
      {log.length > 0 && (
        <div className="ixl-log" aria-hidden>
          {log.map((l, i) => (
            <div key={i} className={i ? 'ixl-log-old' : ''}>
              {l}
            </div>
          ))}
        </div>
      )}

      <Section no={3} title="쪽 번호" kind="Pager · .ix-icon 34px — 진짜 Pager" k="pager" ix={ix} reduce={reduce} render={() => <PagerDemo />} />

      <Section
        no={4}
        title="칩·탭"
        kind="Chip .ix-chip 30/36px — 진짜 ChipStrip(메인) · CategoryPanel(/jobs)"
        k="chip"
        ix={ix}
        reduce={reduce}
        stack
        render={() => <ChipsDemo data={data} />}
      />

      <Section no={5} title="회사 카드" kind="Card .ix-card(.home-press) — 진짜 MiniCompanyCard ×6 · PickCard ×3" k="card" ix={ix} reduce={reduce} stack render={() => <CardsDemo data={data} say={say} />} />

      <Section no={6} title="단추" kind="Button .ix-btn — 코랄 / 흰 / 검은(트렌드 Pick) / 못 누름 · 아이콘 단추 .ix-icon" k="btn" ix={ix} reduce={reduce} render={() => <ButtonsDemo />} />

      <Section no={7} title="글자 링크" kind="Text link .ix-link" k="link" ix={ix} reduce={reduce} render={(m) => <LinkDemo mode={m} />} />

      <Section no={8} title="입력·선택" kind="Input / select — /jobs 정렬·경력 선택과 같은 클래스" k="input" ix={ix} reduce={reduce} render={() => <InputsDemo />} />
    </main>
  )
}

// ── 2 목록 줄: 줄 클릭 고침(제안) vs 지금 동작 ───────────────────────
/**
 * 진짜 JobList 를 감싸 클릭을 먼저 받는다(캡처 단계). 실험실이라 실제 이동은 하지 않고 기록만 남긴다.
 * 제안(10_plan §4 onRowClick): 글자를 골랐으면 이동 안 함 · Ctrl/⌘/Shift·가운데 클릭이면 새 탭 · 아니면 이동.
 * 지금: 줄의 Ctrl·가운데 클릭은 아무 일도 없고, 글자를 골라도 이동해 버린다.
 */
function RowClickDemo({ mode, say, announce, children }: { mode: 'new' | 'today'; say: (s: string) => void; announce: (s: string) => void; children: ReactNode }) {
  const tag = mode === 'new' ? '[적용]' : '[이전]'

  const handle = (e: MouseEvent<HTMLDivElement>, middle: boolean) => {
    const t = e.target as HTMLElement
    const btn = t.closest('button')
    if (btn) {
      // 별 — 담을 때(꺼짐→켜짐)만 팝. 알림은 화면 읽기용 한 줄(토스트 없음).
      if (!middle && mode === 'new' && btn.hasAttribute('aria-pressed')) {
        const on = btn.getAttribute('aria-pressed') !== 'true'
        announce(on ? '관심 공고에 담았어요' : '관심 공고에서 뺐어요')
        say(`${tag} 별 → ${on ? '담음(팝 + 점 4개)' : '뺌(조용히)'}`)
      }
      return
    }
    const li = t.closest('li.group')
    if (!li) return
    const to = li.querySelector('a[href]')?.getAttribute('href') ?? ''
    const onTitle = !!t.closest('a[href]')
    const mod = middle || e.ctrlKey || e.metaKey || e.shiftKey
    e.stopPropagation() // JobList 의 onLinkClick(pushState)까지 가지 않게
    if (mod) {
      if (onTitle) {
        say(`${tag} 제목 ${middle ? '가운데' : 'Ctrl+'}클릭 → 브라우저가 새 탭으로 엶`)
        return // 진짜 <a> — 브라우저 기본 동작
      }
      e.preventDefault()
      if (mode === 'new') {
        window.open(to, '_blank', 'noopener')
        say(`${tag} 줄 ${middle ? '가운데' : 'Ctrl+'}클릭 → 새 탭으로 ${to}`)
      } else {
        say(`${tag} 줄 ${middle ? '가운데' : 'Ctrl+'}클릭 → 아무 일도 없음`)
      }
      return
    }
    e.preventDefault()
    const selected = (window.getSelection()?.toString() ?? '').trim()
    if (mode === 'new' && selected) {
      say(`${tag} 글자를 고르는 중 ("${selected.slice(0, 16)}") → 이동하지 않음`)
      return
    }
    say(`${tag} ${selected ? `글자를 골랐는데도 ("${selected.slice(0, 16)}") ` : ''}→ ${to} 로 이동 (실험실이라 실제로는 안 감)`)
  }

  return (
    <div
      className={mode === 'new' ? 'ixl-jobs' : 'ixl-jobs-today'}
      onClickCapture={(e) => handle(e, false)}
      onAuxClickCapture={(e) => {
        if (e.button === 1) handle(e, true)
      }}
    >
      {children}
    </div>
  )
}

// ── 1 머리 메뉴(App.tsx 머리 막대와 같은 클래스 — App 이 따로 내보내지 않아 옮겨 그림) ─────
function HeaderReplica({ mode }: { mode: 'new' | 'today' }) {
  const [q, setQ] = useState('')
  const groups = ['채용공고', '기업정보', '학습', '외주·알바', 'PC 하드웨어']
  return (
    <div className="h-[70px] border border-[#dcdcdc] rounded-md flex items-center gap-5 px-4 overflow-x-auto no-scrollbar">
      <span className="text-lg font-bold select-none shrink-0">devgonggo</span>
      <button
        type="button"
        aria-label="전체 메뉴"
        className={'shrink-0 w-[18px] h-[14px] flex flex-col justify-between ' + (mode === 'new' ? 'ix-icon box-content p-[9px] -m-[9px] rounded-md' : '')}
      >
        <span className="block h-[2px] w-[18px] bg-[#272727]" />
        <span className="block h-[2px] w-[18px] bg-[#272727]" />
        <span className="block h-[2px] w-[13px] bg-[#272727]" />
      </button>
      <div className="flex items-center gap-[28px] shrink-0">
        {groups.map((g, i) => (
          <a
            key={g}
            href="#"
            onClick={(e) => e.preventDefault()}
            aria-current={i === 0 ? 'page' : undefined}
            className={`shrink-0 whitespace-nowrap text-base font-medium leading-6 transition ${i === 0 ? 'text-(--color-accent)' : 'text-[#272727] hover:text-(--color-accent)'}`}
          >
            {g}
          </a>
        ))}
      </div>
      <form
        onSubmit={(e) => e.preventDefault()}
        className={'ml-auto shrink-0 flex items-center w-[190px] h-[30px] rounded-full border border-[#474747] pl-[15px] pr-[10px] ' + (mode === 'new' ? 'ix-input' : '')}
      >
        <input
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="회사·직무·기술 검색"
          aria-label="회사·직무·기술 검색"
          className="flex-1 min-w-0 bg-transparent text-xs text-[#272727] placeholder:text-[#999] outline-none"
        />
        <button type="submit" aria-label="검색" className={'shrink-0 ' + (mode === 'new' ? 'ix-icon box-content p-1 -m-1 rounded-full' : '')}>
          <svg width="18" height="18" viewBox="0 0 18 18" fill="none" stroke="#272727" strokeWidth="2">
            <circle cx="8.5" cy="8.5" r="5.5" />
            <path d="M12.5 12.5 16 16" strokeLinecap="round" />
          </svg>
        </button>
      </form>
    </div>
  )
}

// ── 3 쪽 번호(진짜 Pager) ──────────────────────────────────────────
function PagerDemo() {
  const [page, setPage] = useState(2)
  return (
    <div className="ixl-pager">
      <Pager page={page} totalPages={62} onChange={setPage} />
    </div>
  )
}

// ── 4 칩(진짜 ChipStrip · CategoryPanel) ───────────────────────────
function ChipsDemo({ data }: { data: LabData }) {
  const [size, setSize] = useState('')
  const idBase = `ixl-size${useId().replace(/:/g, '')}`
  const [filter, setFilter] = useState<FilterState>(() => {
    const f = emptyFilter()
    const first = data.facets.roles[0]?.name
    return first ? { ...f, roles: new Set([first]) } : f
  })
  const items = [{ key: '', label: '전체', count: data.sizes.reduce((s, x) => s + x.n, 0).toLocaleString() }].concat(
    data.sizes.map((s) => ({ key: s.name, label: s.name, count: s.n.toLocaleString() })),
  )
  return (
    <div className="flex flex-col gap-4">
      <div className="ixl-chips">
        <p className="mb-2 text-xs text-[#999]">메인 · 회사 유형별 칩(ChipStrip chip, 30px)</p>
        <ChipStrip items={items} value={size} onChange={setSize} label="회사 유형" idBase={idBase} />
      </div>
      <div className="ixl-cat">
        <p className="mb-2 text-xs text-[#999]">/jobs · 전체 카테고리(CategoryPanel — 큰 칩 36px · 작은 칩 30px · 탭)</p>
        <CategoryPanel filter={filter} setFilter={setFilter} facets={data.facets} />
      </div>
    </div>
  )
}

// ── 5 카드(진짜 MiniCompanyCard · PickCard) ────────────────────────
function CardsDemo({ data, say }: { data: LabData; say: (s: string) => void }) {
  const [open, setOpen] = useState<string | null>(null)
  const cos = data.companies.slice(0, 6)
  return (
    <div className="flex flex-col gap-4">
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-[10px]">
        {cos.map((c) => (
          <MiniCompanyCard
            key={c.slug}
            name={c.name}
            logo={c.logo}
            dday={c.soonest_dday}
            title={c.titles[0]?.title ?? ''}
            active={open === c.slug}
            onOpen={() => {
              setOpen((o) => (o === c.slug ? null : c.slug))
              say(`카드 ${c.name} → 펼침/접힘`)
            }}
          />
        ))}
      </div>
      <div className="flex flex-wrap gap-4">
        {cos.slice(0, 3).map((c, i) => (
          <div key={c.slug} className="max-w-full" style={{ width: 308 }}>
            <PickCard
              name={c.name}
              logo={c.logo}
              dday={c.soonest_dday}
              chip={`${PICK_ICONS[i % PICK_ICONS.length]} 이번 주 +${c.new_7d} · ${c.industry}`}
              title={c.titles[0]?.title ?? ''}
              onOpen={() => say(`큰 카드 ${c.name} → 회사 패널 열기`)}
            />
          </div>
        ))}
      </div>
    </div>
  )
}

// ── 6 단추(사이트의 같은 클래스로 옮겨 그림 — 공고 상세 '지원하기'·트렌드 Pick '더보기' 등) ───
function ButtonsDemo() {
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-3">
        <button type="button" className="ix-btn ix-btn-primary inline-flex items-center gap-2 h-11 px-6 rounded-md bg-(--color-accent) text-base font-bold text-white hover:bg-(--color-accent-deep)">
          지원하러 가기 <span className="ix-arrow" aria-hidden>→</span>
        </button>
        <button type="button" className="ix-btn ix-btn-secondary inline-flex items-center h-11 px-5 rounded-md border border-[#d8d8d8] bg-white text-[15px] text-[#272727] hover:border-[#272727]">
          내 지원에 담기
        </button>
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <button type="button" className="ix-btn ix-btn-dark inline-flex items-center justify-center gap-2 h-11 w-[220px] rounded-[30px] bg-[#272727] text-[15px] font-medium text-white hover:bg-black">
          트렌드 Pick 더보기 <span className="ix-arrow" aria-hidden>→</span>
        </button>
        <button type="button" disabled className="ix-btn inline-flex items-center h-11 px-6 rounded-md bg-[#f4f4f4] text-base font-bold text-[#999]">
          마감된 공고
        </button>
      </div>
      <div className="flex items-center gap-4 text-xs text-[#999]">
        아이콘 단추
        <IconBtn label="공유">
          <path d="M12 4v10M7.5 8.5 12 4l4.5 4.5M5 14v5h14v-5" />
        </IconBtn>
        <IconBtn label="닫기">
          <path d="M6 6l12 12M18 6 6 18" />
        </IconBtn>
        <IconBtn label="못 누름" disabled>
          <path d="M6 6l12 12M18 6 6 18" />
        </IconBtn>
      </div>
    </div>
  )
}

function IconBtn({ label, disabled, children }: { label: string; disabled?: boolean; children: ReactNode }) {
  return (
    <button type="button" aria-label={label} disabled={disabled} className="ix-icon grid place-items-center w-8 h-8 rounded-full text-[#272727]">
      <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
        {children}
      </svg>
    </button>
  )
}

// ── 7 글자 링크 ────────────────────────────────────────────────────
function LinkDemo({ mode }: { mode: 'new' | 'today' }) {
  // 적용판은 .ix-link(그어지는 밑줄)만, 이전판은 hover:underline 이 툭
  const cls = 'ix-link text-[#272727] font-medium ' + (mode === 'today' ? 'underline-offset-2 hover:underline' : '')
  return (
    <p className="text-[15px] leading-7 text-[#474747]">
      이 공고는 원본 사이트에서 지원합니다 —{' '}
      <a href="#" onClick={(e) => e.preventDefault()} className={cls}>
        원문 공고 보기
      </a>
      . 회사 정보는{' '}
      <a href="#" onClick={(e) => e.preventDefault()} className={cls}>
        회사 페이지
      </a>
      에 모아 두었습니다.
    </p>
  )
}

// ── 8 입력·선택(JobsPage 의 Select 와 같은 클래스) ─────────────────
function InputsDemo() {
  const [sort, setSort] = useState('new')
  const [career, setCareer] = useState('')
  return (
    <div className="flex flex-wrap items-center gap-3">
      <LabSelect label="정렬" value={sort} onChange={setSort} options={[['new', '최신순'], ['deadline', '마감 임박순'], ['pay', '연봉 추정순']]} />
      <LabSelect label="경력" value={career} onChange={setCareer} options={[['', '경력 전체'], ['entry', '신입'], ['3', '3~4년']]} />
      <LabSelect label="지역(못 고름)" value="" onChange={() => {}} options={[['', '지역 전체']]} disabled />
      <label className="ix-input relative inline-flex items-center h-10 w-[220px] rounded-md border border-[#d8d8d8] bg-white px-3">
        <input placeholder="회사·기술로 거르기" className="w-full bg-transparent text-sm text-[#272727] placeholder:text-[#999] outline-none" />
      </label>
    </div>
  )
}

function LabSelect({ label, value, onChange, options, disabled }: { label: string; value: string; onChange: (v: string) => void; options: [string, string][]; disabled?: boolean }) {
  return (
    <label className={'ix-input relative inline-flex items-center h-10 rounded-md border ' + (disabled ? 'border-[#eeeeee] bg-[#f4f4f4]' : 'border-[#d8d8d8] bg-white')}>
      <select
        aria-label={label}
        value={value}
        disabled={disabled}
        onChange={(e) => onChange(e.target.value)}
        className={'appearance-none h-full bg-transparent pl-[17px] pr-[36px] text-sm font-medium tracking-[-0.16px] outline-none cursor-pointer disabled:cursor-not-allowed ' + (disabled ? 'text-[#999]' : 'text-[#272727]')}
      >
        {options.map(([v, l]) => (
          <option key={v} value={v}>
            {l}
          </option>
        ))}
      </select>
      <span className="pointer-events-none absolute right-[17px]">
        <svg width="10" height="8" viewBox="0 0 10 8" fill="none" stroke={disabled ? '#999' : '#272727'} strokeWidth="1.5" strokeLinecap="round" aria-hidden>
          <path d="M1.5 2.5 5 6l3.5-3.5" />
        </svg>
      </span>
    </label>
  )
}
