import { STAGE_LABEL, type MyPage } from '../api'
import { isDone } from '../utils/my'
import { quietDays, type ListFilter } from '../utils/myFormat'

/** 요약 한 줄 — 숫자를 누르면 목록이 그 조건으로 걸린다. 박스 없음. */
export function MySummaryLine({ data, filter, onFilter }: { data: MyPage; filter: ListFilter; onFilter: (f: ListFilter['status']) => void }) {
  const apps = data.applications
  const active = apps.filter((a) => !isDone(a)).length
  const quiet = apps.filter((a) => quietDays(a) != null).length
  const cells: { key: ListFilter['status'] | null; label: string; value: string }[] = [
    { key: 'active', label: '진행 중', value: String(active) },
    { key: 'done', label: '종료', value: String(apps.length - active) },
    { key: null, label: '최고 단계', value: data.summary.furthest ? STAGE_LABEL[data.summary.furthest] : '없음' },
    { key: 'quiet', label: '2주 넘게 변화 없음', value: String(quiet) },
  ]
  return (
    <div className="grid grid-cols-2 border-y border-[#eee] sm:grid-cols-4">
      {cells.map((c, i) => {
        const pressed = c.key != null && filter.status === c.key
        const body = (
          <>
            <span className="block text-sm text-[#666]">{c.label}</span>
            <span className={`mt-1 block font-bold text-[#272727] ${c.key ? 'text-2xl' : 'text-base leading-8'}`}>{c.value}</span>
          </>
        )
        const cls = `px-4 py-3 text-left ${i % 2 ? 'border-l border-[#eee]' : ''} ${i >= 2 ? 'border-t border-[#eee] sm:border-t-0' : ''} ${i === 2 ? 'sm:border-l' : ''}`
        return c.key ? (
          <button
            key={c.label}
            type="button"
            aria-pressed={pressed}
            onClick={() => onFilter(pressed ? 'all' : c.key!)}
            className={`${cls} hover:bg-[#f7f7f7] ${pressed ? 'shadow-[inset_0_-2px_0_var(--color-navy)]' : ''}`}
          >
            {body}
          </button>
        ) : (
          <div key={c.label} className={cls}>
            {body}
          </div>
        )
      })}
    </div>
  )
}

/** 이력서별 결과 — 이력서마다 2줄. 누르면 그 이력서로 낸 지원만 본다. */
export function ResumeResults({
  data,
  resume,
  onResume,
  onAddResume,
}: {
  data: MyPage
  resume: ListFilter['resume']
  onResume: (r: ListFilter['resume']) => void
  onAddResume: () => void
}) {
  const rows = data.summary.by_resume
  return (
    <section>
      <h2 className="text-base font-bold text-[#272727]">이력서별 결과</h2>
      {!data.resumes.length ? (
        <p className="mt-3 text-sm text-[#666]">
          이력서를 추가하면 이력서별 결과를 볼 수 있어요.{' '}
          <button type="button" onClick={onAddResume} className="text-(--color-navy) underline underline-offset-2">
            + 이력서 추가
          </button>
        </p>
      ) : (
        <ul className="mt-2 divide-y divide-[#eee]">
          {rows.map((r) => {
            const key = r.resume_id ?? 'none'
            const pressed = resume === key
            const flow = `지원 ${r.sent} → 서류 합격 ${r.doc_pass} → 면접 ${r.interview} → 최종 합격 ${r.offer}`
            return (
              <li key={String(key)}>
                <button
                  type="button"
                  aria-pressed={pressed}
                  onClick={() => onResume(pressed ? 'all' : key)}
                  className={`block w-full py-3 text-left hover:bg-[#f7f7f7] ${pressed ? 'border-l-2 border-(--color-navy) pl-3' : 'pl-0'}`}
                >
                  <span className="block text-base font-medium text-[#272727] break-keep">
                    {r.title}
                    {r.resume_id == null && ` ${r.sent}`}
                  </span>
                  {r.resume_id != null && (
                    <span className="mt-0.5 block text-sm text-[#666] break-keep">
                      {flow}
                      {r.sent >= 5 && ` · 서류 ${Math.round(r.doc_rate * 100)}%`}
                    </span>
                  )}
                </button>
              </li>
            )
          })}
        </ul>
      )}
    </section>
  )
}

/** 단계별 도달 — 한 줄. 불합격·포기한 건도 그 전 단계까지 센다(서버 집계). */
export function FunnelLine({ data }: { data: MyPage }) {
  const s = data.summary
  if (!s.total) return null
  return (
    <section>
      <h2 className="text-base font-bold text-[#272727]">단계별 도달</h2>
      <p className="mt-3 flex flex-wrap items-baseline gap-x-2 gap-y-1 text-sm text-[#666]">
        {s.funnel.map((f, i) => (
          <span key={f.stage} className="whitespace-nowrap">
            {i > 0 && <span aria-hidden>→ </span>}
            {STAGE_LABEL[f.stage]} <b className="text-base font-bold text-[#272727]">{f.count}</b>
            {i > 0 && s.total >= 5 && ` · ${Math.round(f.rate * 100)}%`}
          </span>
        ))}
      </p>
      <p className="mt-2 text-sm text-[#666]">불합격·포기한 지원도 그 전까지 간 단계에 포함돼요.</p>
    </section>
  )
}
