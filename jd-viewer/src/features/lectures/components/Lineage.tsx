// 어떻게 나왔나 — 같은 갈래의 알고리즘을 '앞 방법의 불편 → 떠올린 생각 → 남은 불편' 으로 잇는다(2026-12-03 CEO: "어떻게 나왔냐가 굉장히 중요하다").
// 데이터: public/lectures/algo/lineage.json (algo-engine 이 갈래에 주제를 더할 때 같이 채운다). 사실(누가·언제)은 src 가 말하는 것만.
import { useAlgoReel } from '../hooks/useLectures'
import { onLinkClick } from '../../../utils/navigation'
import { algoPath } from '../utils/algo'

interface Item { key: string; name: string; year: number | null; who: string; problem: string; idea: string; limit: string; src: { label: string; url: string }[] }
interface LineageDoc { groups: Record<string, { title: string; lead: string; items: Item[] }> }
interface Idx { items: { key: string; group: string }[] }

const P = 'text-[15px] leading-6 text-[#272727] [word-break:keep-all]'

export function Lineage({ algo, id, className }: { algo: string; id: string; className: string }) {
  const { data } = useAlgoReel<LineageDoc>('lineage')
  const { data: idx } = useAlgoReel<Idx>('index')
  const group = idx?.items.find((x) => x.key === algo)?.group
  const g = group ? data?.groups[group] : undefined
  if (!g || !g.items.some((x) => x.key === algo)) return null
  const ready = new Set(idx!.items.map((x) => x.key))
  const years = g.items.map((x) => x.year).filter((y): y is number => y != null)
  const y0 = Math.min(...years) - 3, y1 = Math.max(...years) + 3
  const at = (y: number) => ((y - y0) / (y1 - y0)) * 100
  const dated = g.items.filter((x) => x.year != null).sort((a, b) => a.year! - b.year!)
  // 이웃과 줄 길이의 18% 안쪽이면 다음 층으로(위 → 아래 → 더 아래)
  const tiers = dated.map((_, i) => i)
  dated.forEach((x, i) => { tiers[i] = i && at(x.year!) - at(dated[i - 1].year!) < 18 ? (tiers[i - 1] + 1) % 3 : 0 })
  return (
    <>
      <h3 id={id} className={className}>{g.title}</h3>
      <p className={'mt-2 ' + P}>{g.lead}</p>

      {/* 연도 줄 — 처음 기록된 해. 해가 분명하지 않은 것은 줄 밖에 따로 */}
      {years.length > 1 && (
        <figure className="mt-4">
          <figcaption className="text-[13px] text-[#666]">처음 기록된 해</figcaption>
          {/* 큰 화면: 줄 위·아래에 이름 — 가까운 해끼리는 층을 바꿔 겹치지 않게 */}
          <div className="relative mx-3 mt-8 mb-14 hidden h-0 border-t-2 border-[#d4d4d4] sm:block">
            {dated.map((x, i) => {
              const now = x.key === algo
              const tier = ['-top-6', 'top-4', 'top-9'][tiers[i]]
              return (
                <div key={x.key} className="absolute -translate-x-1/2" style={{ left: `${at(x.year!)}%`, top: -7 }} title={`${x.name} · ${x.year}`}>
                  <span className={'block h-3 w-3 rounded-full border-2 border-white ' + (now ? 'bg-(--color-accent)' : 'bg-[#3c377a]')} />
                  <span className={'absolute left-1/2 -translate-x-1/2 text-[13px] whitespace-nowrap ' + tier + (now ? ' font-semibold text-[#272727]' : ' text-[#666]')}>{x.name} {x.year}</span>
                </div>
              )
            })}
          </div>
          {/* 폰: 점 줄 + 해 순서 목록 */}
          <div className="sm:hidden">
            <div className="relative mx-2 mt-3 mb-2 h-0 border-t-2 border-[#d4d4d4]">
              {dated.map((x) => <span key={x.key} className={'absolute block h-3 w-3 -translate-x-1/2 rounded-full border-2 border-white ' + (x.key === algo ? 'bg-(--color-accent)' : 'bg-[#3c377a]')} style={{ left: `${at(x.year!)}%`, top: -7 }} />)}
            </div>
            <ol className="mt-3 grid gap-1">{dated.map((x) => <li key={x.key} className={'text-[13px] ' + (x.key === algo ? 'font-semibold text-[#272727]' : 'text-[#666]')}><span className="mr-2 font-mono tabular-nums">{x.year}</span>{x.name}</li>)}</ol>
          </div>
          {g.items.some((x) => x.year == null) && (
            <p className="text-[13px] text-[#767676]">해가 분명하지 않음: {g.items.filter((x) => x.year == null).map((x) => x.name).join(' · ')}</p>
          )}
        </figure>
      )}

      {/* 생각의 흐름 — 위 칸의 '남은 불편' 이 아래 칸의 '불편' 이 된다 */}
      <ol className="mt-5 grid gap-0">
        {g.items.map((x, i) => {
          const now = x.key === algo
          return (
            <li key={x.key} className="grid grid-cols-[28px_minmax(0,1fr)] gap-x-3">
              <div className="flex flex-col items-center">
                <span className={'grid h-7 w-7 place-items-center rounded-full font-mono text-[13px] font-semibold ' + (now ? 'bg-(--color-accent) text-white' : 'border border-[#3c377a] text-[#3c377a]')}>{i + 1}</span>
                {i < g.items.length - 1 && <span className="w-0 flex-1 border-l-2 border-[#d4d4d4]" />}
              </div>
              <div className={'mb-4 min-w-0 rounded-lg px-4 py-3 ' + (now ? 'border-2 border-(--color-accent) bg-white' : 'border border-[#e5e5e5]')}>
                <p className="flex flex-wrap items-baseline gap-x-2">
                  {ready.has(x.key) && !now
                    ? <a href={algoPath(x.key)} onClick={onLinkClick(algoPath(x.key))} className="text-[15px] font-semibold text-[#3c377a] underline underline-offset-2">{x.name}</a>
                    : <span className="text-[15px] font-semibold text-[#272727]">{x.name}</span>}
                  <span className="text-[13px] text-[#666]">{x.year ?? '해 기록 없음'}{now ? ' · 지금 보는 것' : ''}</span>
                </p>
                <dl className="mt-2 grid gap-x-3 gap-y-1.5 sm:grid-cols-[88px_minmax(0,1fr)]">
                  <dt className="text-[13px] text-[#666]">불편했던 것</dt><dd className={P}>{x.problem}</dd>
                  <dt className="text-[13px] font-semibold text-[#3c377a]">떠올린 생각</dt><dd className={P + ' font-semibold'}>{x.idea}</dd>
                  <dt className="text-[13px] text-[#666]">남은 불편</dt><dd className={P}>{x.limit}{i < g.items.length - 1 && <span className="text-[#666]"> → {g.items[i + 1].name}</span>}</dd>
                  {now && <><dt className="text-[13px] text-[#666]">누가·언제</dt><dd className={P}>{x.who}</dd></>}
                </dl>
                {now && <p className="mt-2 text-[13px] text-[#666]">출처: {x.src.map((s, k) => <a key={k} href={s.url} target="_blank" rel="noreferrer" className="mr-2 text-[#3c377a] underline underline-offset-2">{s.label}</a>)}</p>}
              </div>
            </li>
          )
        })}
      </ol>
    </>
  )
}
