import { useMemo, useState } from 'react'
import { absUrl, useSeo } from '../../../utils/seo'
import { paths, TAB_SEO } from '../../../utils/urls'
import { useResumeClinic } from '../hooks/useResumeClinic'
import {
  BASIS_LABEL, COMMON, GROUPS, STATUS_LABEL, TOPIC_LABEL, durationLabel, filterItems, groupCounts,
  type ClinicItem, type Edition, type Statement, type Topic,
} from '../utils/resumeClinic'
import './resumeClinic.css'

/**
 * 학습 › 이력서 첨삭 — IT_Company 시안 A(연도판 보고서 먼저) + 시안 B 의 근거 3칸.
 * 위: "그해 회사가 찾은 개발자"(직군 지도 → 고른 직군의 문장 → 근거 영상). 아래: 직군·주제로 고르는 링크 카드.
 * 처음엔 noindex(IT_Company 회의 D-1).
 */
export function ResumeClinicView() {
  const t = TAB_SEO.resumeClinic
  useSeo({ title: t.title, description: t.desc, robots: 'noindex, follow', canonical: absUrl(paths.resumeClinic()) })
  const { index, edition, loading, error } = useResumeClinic()
  const q = new URLSearchParams(window.location.search)
  const [group, setGroup] = useState<string>(q.get('group') || COMMON)
  const [topic, setTopic] = useState<Topic | null>((q.get('topic') as Topic) || null)
  const [listGroup, setListGroup] = useState<string | null>(q.get('group'))

  const items = useMemo(() => index?.items ?? [], [index])
  const byId = useMemo(() => new Map(items.map((i) => [i.id, i])), [items])
  const counts = useMemo(() => groupCounts(items), [items])

  const sync = (g: string | null, tp: Topic | null) => {
    const p = new URLSearchParams()
    if (g) p.set('group', g)
    if (tp) p.set('topic', tp)
    window.history.replaceState(null, '', paths.resumeClinic() + (p.toString() ? `?${p}` : ''))
  }
  const pickGroup = (g: string) => {
    setGroup(g)
    setListGroup(g)
    sync(g, topic)
  }
  const pickList = (g: string | null, tp: Topic | null) => {
    setListGroup(g)
    setTopic(tp)
    if (g) setGroup(g)
    sync(g, tp)
  }

  if (loading) return <div className="jd-container py-10 text-[#666]">불러오는 중…</div>
  if (error || !index) return <div className="jd-container py-10 text-[#666]">이력서 첨삭 모음을 아직 만들지 못했어요.</div>

  const year = edition?.year ?? index.year
  return (
    <main className="rc jd-container pb-16">
      <EditionHeader year={year} generatedAt={index.generated_at} total={items.length} hasEdition={!!edition} />
      {edition && <GroupMap edition={edition} counts={counts} picked={group} onPick={pickGroup} />}
      {edition && <Report edition={edition} group={group} byId={byId} onCommon={() => pickGroup(COMMON)} />}
      <CardList
        items={items}
        counts={counts}
        group={listGroup}
        topic={topic}
        onPick={pickList}
      />
      <HowCollected />
    </main>
  )
}

function EditionHeader({ year, generatedAt, total, hasEdition }: { year: number; generatedAt: string; total: number; hasEdition: boolean }) {
  return (
    <section className="rc-ed">
      <p className="rc-kicker">이력서 첨삭 · {year}년판</p>
      <div className="rc-ed-top">
        <h1><span className="jd-head jd-head-lg">{year}년 회사가 찾은 개발자</span></h1>
        <p className="rc-stamp num">
          기준 {generatedAt.slice(0, 10)} · 첨삭 영상·게시물 {total}편 · <a href="#how">수집·삭제 안내 ↓</a>
        </p>
      </div>
      <p className="rc-lede">
        합격 후기·첨삭 영상·채용공고, 세 가지 근거에서 {year}년에 되풀이된 말을 직군별로 모았어요. 두 가지 이상에서 보일 때만 싣습니다.
      </p>
      <div className="rc-diff">
        <b>{year - 1}년판 대비</b>
        {hasEdition ? (
          <span>첫 판이라 비교할 지난 판이 없어요. 다음 판부터 문장마다</span>
        ) : (
          <span>연도판은 첫 수집 회차가 끝나면 만들어져요. 다음 판부터 문장마다</span>
        )}
        <span className="rc-badge rc-b-new">새로</span><span className="rc-badge rc-b-kept">유지</span>
        <span className="rc-badge rc-b-dropped">빠짐</span><span>과 그 이유를 붙여요.</span>
      </div>
    </section>
  )
}

function GroupMap({ edition, counts, picked, onPick }: {
  edition: Edition; counts: Record<string, number>; picked: string; onPick: (g: string) => void
}) {
  return (
    <div className="rc-map" role="group" aria-label="직군 고르기">
      {[COMMON, ...GROUPS].map((g) => {
        const n = (edition.groups[g] ?? []).filter((s) => s.status !== 'dropped').length
        const cards = edition.counts?.[g]?.cards ?? counts[g]
        return (
          <button key={g} type="button" className="rc-tile" aria-pressed={picked === g} onClick={() => onPick(g)}>
            <span className="t">{g}</span>
            <span className={`s${n ? '' : ' dim'}`}>{n ? `문장 ${n}개` : `${edition.year} 근거 부족`}</span>
            <span className="v num">첨삭 영상 {cards}편</span>
          </button>
        )
      })}
    </div>
  )
}

function Report({ edition, group, byId, onCommon }: {
  edition: Edition; group: string; byId: Map<string, ClinicItem>; onCommon: () => void
}) {
  const all = edition.groups[group] ?? []
  const live = all.filter((s) => s.status !== 'dropped')
  const dropped = all.filter((s) => s.status === 'dropped')
  const c = edition.counts?.[group]
  return (
    <section className="rc-report" aria-live="polite">
      <div className="rc-head">
        <h2>{group === COMMON ? '공통 — 모든 직군' : group}</h2>
        <span className="num">문장 {live.length}개 · 첨삭 영상 {c?.cards ?? 0}편 · 공고 {c?.postings ?? 0}건</span>
      </div>
      {live.length === 0 ? (
        <ThinEvidence edition={edition} group={group} onCommon={onCommon} />
      ) : (
        <ol className="list-none p-0 m-0">
          {live.map((s, i) => <StatementRow key={s.key} s={s} no={i + 1} byId={byId} minShare={edition.rules?.min_share ?? 0.15} />)}
        </ol>
      )}
      {dropped.length > 0 && (
        <details className="rc-retired">
          <summary>이번 판에서 뺀 것 {dropped.length}개</summary>
          <ul>{dropped.map((s) => <li key={s.key}>{s.statement} — {s.reason}</li>)}</ul>
        </details>
      )}
    </section>
  )
}

function StatementRow({ s, no, byId, minShare }: { s: Statement; no: number; byId: Map<string, ClinicItem>; minShare: number }) {
  const cards = s.card_ids.map((id) => byId.get(id)).filter((x): x is ClinicItem => !!x)
  return (
    <li className="rc-stmt">
      <span className="rc-no num">{String(no).padStart(2, '0')}</span>
      <div>
        <p className={`rc-text${s.status === 'dropped' ? ' dropped' : ''}`}>
          {s.statement} <span className={`rc-badge rc-b-${s.status}`}>{STATUS_LABEL[s.status]}</span>
        </p>
        <EvidenceMeter e={s.evidence} minShare={minShare} />
        <p className="rc-why">근거 이유 · {s.reason}</p>
        {cards.length > 0 && (
          <details className="rc-vids">
            <summary>이 말을 한 영상·게시물 {cards.length}편</summary>
            <ul className="rc-mini">
              {cards.map((c) => (
                <li key={c.id}>
                  <a href={c.url} target="_blank" rel="noopener noreferrer nofollow" data-id={c.id}>{c.title || 'Instagram 게시물'} ↗</a>
                  <span> · {c.channel ?? (c.source === 'youtube' ? 'YouTube' : 'Instagram')}</span>
                </li>
              ))}
            </ul>
          </details>
        )}
      </div>
    </li>
  )
}

/** 시안 B 의 근거 3칸 — 색만이 아니라 ✓ 와 글자로 무엇이 비었는지 알린다. 세 근거는 더하지 않는다.
 *  ✓ 는 '근거로 셌다'는 뜻 — 공고는 그 직군 공고의 minShare 이상에서 나왔을 때만 ✓. */
function EvidenceMeter({ e, minShare }: { e: Statement['evidence']; minShare: number }) {
  const segs = [
    { k: '후기', on: e.stories != null, t: e.stories != null ? `${e.stories}건` : '10건 미만' },
    { k: '영상', on: e.cards > 0, t: `${e.cards}편` },
    {
      k: '공고',
      on: e.postings_share >= minShare,
      t: e.postings_total ? `${Math.round(e.postings_share * 100)}%${e.postings_share < minShare ? ` (기준 ${Math.round(minShare * 100)}%)` : ''}` : '준비 중',
    },
  ]
  return (
    <div className="rc-meter num" aria-label="근거 세 가지">
      {segs.map((s) => (
        <div key={s.k} className={`rc-seg ${s.on ? 'on' : 'off'}`}>
          <b>{s.on ? '✓ ' : ''}{s.k}</b>{s.t}
        </div>
      ))}
    </div>
  )
}

function ThinEvidence({ edition, group, onCommon }: { edition: Edition; group: string; onCommon: () => void }) {
  const c = edition.counts?.[group]
  const themes = c?.posting_themes ?? []
  return (
    <div className="rc-thin">
      <b>{edition.year} 근거 부족</b>
      <p className="mt-1">
        근거 세 가지 중 두 가지 이상에서 보일 때만 문장을 실어요. 지금 이 직군의 첨삭 영상은 {c?.cards ?? 0}편이라 문장을 만들지 못했어요.
        매일 새로 모으고 있어요.
      </p>
      {themes.length > 0 && (
        <>
          <p className="mt-2">공고(자격요건·우대사항) 하나만 보면 이렇게 보였어요 — 근거 한 가지라 문장으로 싣지는 않았어요.</p>
          <ul className="num">
            {themes.map((t) => <li key={t.key}>{t.statement} · 공고 {Math.round(t.share * 100)}%</li>)}
          </ul>
        </>
      )}
      {group !== COMMON && (
        <p className="mt-2">
          모든 직군에 해당하는 문장은 <button type="button" onClick={onCommon}>공통</button>에서 볼 수 있어요.
        </p>
      )}
    </div>
  )
}

function CardList({ items, counts, group, topic, onPick }: {
  items: ClinicItem[]; counts: Record<string, number>; group: string | null; topic: Topic | null
  onPick: (g: string | null, t: Topic | null) => void
}) {
  const specific = group && group !== COMMON
  const own = filterItems(items, group, topic).filter((i) => !specific || i.groups.includes(group))
  const common = specific ? filterItems(items, COMMON, topic) : []
  return (
    <section className="rc-list" aria-label="첨삭 영상·게시물">
      <div className="rc-l-head">
        <h2>첨삭 영상·게시물</h2>
        <span className="num">{items.length}편 · 최신순</span>
      </div>
      <div className="rc-frow">
        <span className="rc-axis">직군</span>
        <div className="rc-chips scroll">
          <button type="button" className="rc-chip" aria-pressed={!group} onClick={() => onPick(null, topic)}>
            전체 <span className="n">{items.length}</span>
          </button>
          {[COMMON, ...GROUPS].map((g) => (
            <button key={g} type="button" className="rc-chip" aria-pressed={group === g} onClick={() => onPick(g, topic)}>
              {g} <span className="n">{counts[g]}</span>
            </button>
          ))}
        </div>
      </div>
      <div className="rc-frow">
        <span className="rc-axis">주제</span>
        <div className="rc-chips scroll">
          <button type="button" className="rc-chip" aria-pressed={!topic} onClick={() => onPick(group, null)}>전체</button>
          {(Object.keys(TOPIC_LABEL) as Topic[]).map((tp) => (
            <button key={tp} type="button" className="rc-chip" aria-pressed={topic === tp} onClick={() => onPick(group, tp)}>
              {TOPIC_LABEL[tp]}
            </button>
          ))}
        </div>
      </div>

      {specific && own.length === 0 ? (
        <p className="rc-empty">
          2026년 한국어 {group} 이력서 분석 콘텐츠를 아직 찾지 못했어요. 매일 다시 찾고 있어요.{' '}
          <button type="button" onClick={() => onPick(COMMON, topic)}>공통 {common.length}편 보기</button>
        </p>
      ) : (
        <ul className="rc-rows">{own.map((it) => <CardRow key={it.id} it={it} />)}</ul>
      )}
      {specific && common.length > 0 && (
        <>
          <p className="rc-subhead">공통 — 모든 직군에 해당 <span className="num">{common.length}편</span></p>
          <ul className="rc-rows">{common.map((it) => <CardRow key={it.id} it={it} />)}</ul>
        </>
      )}
      {!specific && own.length === 0 && <p className="rc-empty">고른 조건에 맞는 카드가 없어요.</p>}
    </section>
  )
}

function CardRow({ it }: { it: ClinicItem }) {
  const dur = durationLabel(it.duration_s)
  return (
    <li className="rc-row">
      <p className="meta num m-0">{it.source === 'youtube' ? 'YouTube' : 'Instagram'} · {it.published_on}{dur ? ` · ${dur}` : ''}</p>
      <h3>
        <a className="ttl" href={it.url} target="_blank" rel="noopener noreferrer nofollow" data-id={it.id}>
          {it.title || 'Instagram 게시물'}<span className="sr-only"> (새 창)</span>
        </a>
      </h3>
      {it.takeaway && it.takeaway_basis && (
        <p className="take"><span className="basis">{BASIS_LABEL[it.takeaway_basis]} ·</span>{it.takeaway}</p>
      )}
      <div className="foot">
        {it.channel && <span className="ch">{it.channel}</span>}
        {it.groups.map((g) => <span key={g} className="rc-tag">{g}</span>)}
        <span className="rc-tag">{TOPIC_LABEL[it.topic]}</span>
      </div>
      <a className="go" href={it.url} target="_blank" rel="noopener noreferrer nofollow" data-id={it.id} aria-hidden="true" tabIndex={-1}>
        원문 보기 ↗
      </a>
    </li>
  )
}

function HowCollected() {
  return (
    <section id="how" className="rc-how">
      <h2>수집 방식</h2>
      <div>
        <p>
          유튜브·인스타그램에서 매일 자동으로 모으고, 규칙과 로컬 AI 판정이 둘 다 맞다고 본 것만 실어요. 광고·학원 모집·개인정보가 보이는 글,
          개인 계정의 이름은 싣지 않아요. 원문의 이미지와 글은 옮기지 않고 링크로만 연결해요.
        </p>
        <p>요약은 제목·캡션만 보고 쓴 것이라 본문과 다를 수 있어요. 연도판의 취업후기 숫자는 10건 이상 모인 칸만 보여 줘요.</p>
        <p>내 글이 실려 있어 내리고 싶다면 삭제 요청을 보내 주세요 — 받은 날 내려요.</p>
      </div>
    </section>
  )
}
