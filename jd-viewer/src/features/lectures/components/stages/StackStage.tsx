import type { StackState } from '../../utils/gen/stack'

// 스택 그림 — 위: 수열 a 와 답 ans(칸마다), 옆(작은 화면은 아래): 스택 통(바닥 → 위).
// 색: 코랄 = 지금(i · 견주는 맨 위 · 방금 꺼냄), 파랑 = 스택에서 기다림, 초록 = 오큰수 찾음.
const CELL = 'grid h-9 place-items-center rounded-md border-2 font-mono text-[15px] font-semibold'

export function StackStage({ s }: { s: StackState }) {
  const n = s.a.length
  const inSt = new Set(s.st)
  const naive = s.mode === 'naive'
  const cols = { gridTemplateColumns: `40px repeat(${n}, minmax(0, 1fr))` }
  const aTone = (k: number) =>
    k === s.i ? 'border-(--color-accent) bg-(--color-accent) text-white'
      : k === s.j && s.hot ? 'border-(--color-accent) bg-(--color-accent-weak) text-[#272727]'
        : inSt.has(k) ? 'border-[#0a58a8] bg-white text-[#272727]'
          : 'border-[#d4d4d4] bg-white text-[#272727]'
  const ansTone = (k: number) =>
    s.found.includes(k) ? (k === (naive ? s.i : s.j) && s.hot === 'pop' ? 'border-(--color-accent) bg-(--color-accent-weak) text-[#272727]' : 'border-[#1b7a44] bg-[#e8f4ec] text-[#272727]')
      : 'border-dashed border-[#d4d4d4] bg-white text-[#767676]'
  const mark = (k: number) => [k === s.i ? 'i' : '', naive && k === s.j ? 'j' : ''].filter(Boolean).join(' ')

  // 스택 통에 그릴 칸: 배열 스택은 int[] st 의 n칸 전부(top 위는 남은 값), 나머지는 든 것 + 빈 자리 하나
  const slots: { idx: number | null; live: boolean }[] = s.mode === 'array'
    ? s.slots.map((idx, k) => ({ idx, live: k < s.top }))
    : [...s.st.map((idx) => ({ idx, live: true })), { idx: null, live: false }]
  const topIdx = s.st.length ? s.st[s.st.length - 1] : null
  const popped = s.hot === 'pop' && !naive && s.j != null ? s.j : null
  const where = s.mode === 'array' ? `top = ${s.top}` : s.mode === 'deque' ? '맨 위 = 덱의 앞(head)' : '맨 위 = Vector 의 끝'

  return (
    <div className="flex h-full min-w-0 flex-col justify-center gap-2 lg:flex-row lg:items-center lg:gap-6">
      <div className="grid min-w-0 flex-1 content-center gap-1.5">
        <div className="grid items-center gap-1" style={cols}>
          <span className="text-[13px] text-[#666]">a</span>
          {s.a.map((v, k) => <span key={k} className={CELL + ' ' + aTone(k)}>{v}</span>)}
        </div>
        <div className="grid gap-1 font-mono text-[13px]" style={cols}>
          <span className="text-[#767676]">번호</span>
          {s.a.map((_, k) => <span key={k} className="text-center text-[#767676]">{k}</span>)}
        </div>
        <div className="grid h-5 gap-1 font-mono text-[13px] font-semibold text-[#3c377a]" style={cols}>
          <span />
          {s.a.map((_, k) => <span key={k} className="text-center">{mark(k)}</span>)}
        </div>
        <div className="grid items-center gap-1" style={cols}>
          <span className="text-[13px] text-[#666]">ans</span>
          {s.ans.map((v, k) => <span key={k} className={CELL + ' ' + ansTone(k)}>{v}</span>)}
        </div>
        <p className="text-[13px] text-[#666] [word-break:keep-all] lg:mt-1">
          {naive ? `두 수를 견준 횟수 compare = ${s.compare}` : popped != null ? `방금 꺼낸 번호 ${popped} → ans[${popped}] = ${s.ans[popped]}` : '스택에는 오큰수를 아직 못 찾은 칸 번호가 쌓여요.'}
        </p>
      </div>

      <div className="flex min-w-0 shrink-0 flex-col gap-1.5 lg:w-[132px]">
        <p className="text-[13px] text-[#666]">{naive ? '스택 없음' : `스택 st · ${where}`}</p>
        {naive ? (
          <p className="text-[13px] leading-5 text-[#666] [word-break:keep-all]">칸마다 오른쪽을 처음부터 다시 훑어요. 한 번 본 칸을 기억하지 않아서 같은 비교를 되풀이해요.</p>
        ) : (
          <div className="flex min-w-0 items-stretch gap-1 border-l-2 border-[#272727] pl-1 lg:flex-col-reverse lg:border-b-2 lg:border-l-0 lg:pb-1 lg:pl-0">
            {slots.map(({ idx, live }, k) => {
              const isTop = live && idx === topIdx && k === s.st.length - 1
              const hotTop = isTop && (s.hot === 'stop' || s.hot === 'push')
              const tone = live
                ? hotTop ? 'border-(--color-accent) bg-(--color-accent-weak) text-[#272727]' : 'border-[#0a58a8] bg-white text-[#272727]'
                : idx != null ? 'border-dashed border-[#d4d4d4] bg-[#f7f7f7] text-[#767676]' : 'border-dashed border-[#e2e2e2] bg-white text-transparent'
              return (
                <div key={k} className={'flex h-10 min-w-0 flex-1 flex-col items-center justify-center rounded-md border-2 leading-4 lg:h-auto lg:min-h-9 lg:flex-none ' + tone}>
                  <span className="font-mono text-[15px] font-semibold">{idx != null ? s.a[idx] : '·'}</span>
                  {idx != null && <span className="font-mono text-[13px] text-[#666]">#{idx}</span>}
                </div>
              )
            })}
          </div>
        )}
        {!naive && <p className="text-[13px] text-[#767676]">{s.mode === 'array' && s.slots.some((x, k) => x != null && k >= s.top) ? '흐린 칸 = top 위에 남은 옛 값' : s.st.length ? `맨 위 ${s.a[topIdx!]}` : '비었어요'}</p>}
      </div>
    </div>
  )
}
