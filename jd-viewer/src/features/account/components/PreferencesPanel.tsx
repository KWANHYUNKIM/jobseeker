import { useState, type FormEvent } from 'react'
import { usePreferences } from '../hooks/usePreferences'
import { EMPTY_PREFS, PREF_CAREERS, PREF_REGIONS, PREF_ROLES, PREF_SIZES, prefSummary } from '../utils/preferences'
import { navigate } from '../../../utils/navigation'
import { paths } from '../../../utils/urls'
import type { Preferences } from '../api'

type Draft = Omit<Preferences, 'updated_at'>
type Axis = 'roles' | 'careers' | 'regions' | 'sizes'

const AXES: { key: Axis; label: string; options: readonly string[]; hint: string }[] = [
  { key: 'roles', label: '직군', options: PREF_ROLES, hint: '여러 개 고를 수 있어요' },
  { key: 'careers', label: '경력', options: PREF_CAREERS, hint: '신입이면 신입/무관' },
  { key: 'regions', label: '지역', options: PREF_REGIONS, hint: '비워 두면 전국' },
  { key: 'sizes', label: '회사 규모', options: PREF_SIZES, hint: '비워 두면 전부' },
]

/** 내 정보 › 관심 분야 — 여기 적은 대로 잡 리스트·홈·모집 캘린더의 공고가 처음부터 걸러져 보인다. */
export function PreferencesPanel() {
  const { prefs, loaded, save } = usePreferences()
  const [d, setD] = useState<Draft>(EMPTY_PREFS)
  const [stackText, setStackText] = useState('')
  const [state, setState] = useState<{ busy: boolean; msg: string | null; err: string | null }>({ busy: false, msg: null, err: null })

  // 저장된 값이 (처음 오거나 새로 저장돼) 바뀌면 입력칸을 그 값으로 맞춘다 — 렌더 중 조정 패턴(effect 없이)
  const [syncedFor, setSyncedFor] = useState<string | null | undefined>(undefined)
  if (prefs && syncedFor !== prefs.updated_at) {
    setSyncedFor(prefs.updated_at)
    setD({ roles: prefs.roles, careers: prefs.careers, regions: prefs.regions, sizes: prefs.sizes, stacks: prefs.stacks, apply_default: prefs.apply_default })
    setStackText(prefs.stacks.join(', '))
  }

  const toggle = (k: Axis, v: string) =>
    setD((x) => ({ ...x, [k]: x[k].includes(v) ? x[k].filter((y) => y !== v) : [...x[k], v] }))

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setState({ busy: true, msg: null, err: null })
    try {
      const stacks = stackText.split(/[,\n]/).map((s) => s.trim()).filter(Boolean)
      const saved = await save({ ...d, stacks })
      setState({ busy: false, msg: `저장했어요 — ${prefSummary(saved) || '조건 없음'}`, err: null })
    } catch (err) {
      setState({ busy: false, msg: null, err: (err as Error).message })
    }
  }

  if (!loaded) return <p className="py-8 text-[#666]">불러오는 중…</p>

  return (
    <form onSubmit={onSubmit} className="max-w-[760px] space-y-7 py-6">
      <div>
        <h2 className="text-xl font-bold text-[#272727]">관심 분야</h2>
        <p className="mt-1 text-[15px] text-[#666]">
          적어 두면 잡 리스트·홈 인기 공고·모집 캘린더가 처음부터 이 분야로 보여요. 화면에서 언제든 &lsquo;전체 보기&rsquo;로 풀 수 있어요.
        </p>
      </div>

      {AXES.map((a) => (
        <fieldset key={a.key}>
          <legend className="text-base font-bold text-[#272727]">
            {a.label} <span className="ml-1 text-sm font-normal text-[#666]">{a.hint}</span>
          </legend>
          <div className="mt-2 flex flex-wrap gap-2">
            {a.options.map((o) => {
              const on = d[a.key].includes(o)
              return (
                <button
                  key={o}
                  type="button"
                  aria-pressed={on}
                  onClick={() => toggle(a.key, o)}
                  className={`h-9 rounded-full border px-3.5 text-sm ${on ? 'border-[#272727] font-bold text-[#272727]' : 'border-[#e2e2e2] text-[#444] hover:border-hover-line'}`}
                >
                  {on && <span aria-hidden="true">✓ </span>}
                  {o}
                </button>
              )
            })}
          </div>
        </fieldset>
      ))}

      <div>
        <label htmlFor="pref-stacks" className="text-base font-bold text-[#272727]">
          기술 <span className="ml-1 text-sm font-normal text-[#666]">쉼표로 나눠요 · 최대 20개 · 예: Java, Spring, React</span>
        </label>
        <input
          id="pref-stacks"
          value={stackText}
          onChange={(e) => setStackText(e.target.value)}
          className="mt-2 h-11 w-full rounded-lg border border-[#c4c4c4] px-3 text-[15px] outline-none focus:border-[#272727]"
          placeholder="Java, Spring Boot, AWS"
        />
      </div>

      <label className="flex items-center gap-2 text-[15px] text-[#272727]">
        <input type="checkbox" checked={d.apply_default} onChange={(e) => setD((x) => ({ ...x, apply_default: e.target.checked }))} className="h-4 w-4" />
        공고 화면을 열 때 관심 분야로 걸러서 보기
      </label>

      <div className="flex flex-wrap items-center gap-3">
        <button type="submit" disabled={state.busy} className="h-11 rounded-full bg-[#272727] px-6 text-base font-bold text-white disabled:opacity-60">
          {state.busy ? '저장하는 중…' : '저장'}
        </button>
        <button type="button" onClick={() => navigate(paths.jobs())} className="h-11 rounded-full border border-[#c4c4c4] px-5 text-base text-[#272727]">
          공고 보러 가기
        </button>
        <span role="status" className="text-sm text-[#666]">{state.msg}</span>
        {state.err && <span role="alert" className="text-sm text-[#c93636]">{state.err}</span>}
      </div>
    </form>
  )
}
