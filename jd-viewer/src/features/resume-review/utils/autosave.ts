/**
 * 자동 저장(서버 초안, 027)의 순서 — 화면과 떼어 둔 작은 상태 기계라 테스트가 시계를 돌려 볼 수 있다.
 *
 * · 고치면(touch) 2초 뒤 한 번 보낸다. 그 사이 또 고치면 다시 2초. 칸을 떠날 때·탭이 가려질 때는 바로(flush).
 * · 한 번에 하나만 보낸다 — 보내는 중에 고친 것은 끝난 뒤 이어서 보낸다(순서가 뒤집히지 않게).
 * · rev 는 서버가 준 번호. 다른 창이 먼저 썼으면 409 → 'conflict' 에 멈추고 회원이 고르기 전까지 덮어쓰지 않는다.
 * · 실패해도 저절로 되풀이하지 않는다 — 다음에 고칠 때나 '다시 시도'를 누를 때 보낸다.
 * · 판을 저장하기 직전엔 stop() — 예약을 지우고 보내는 중인 것을 기다린 뒤 더 보내지 않는다(서버가 초안을 지운다).
 *
 * 글은 여기 없다 — put 이 그때그때 화면의 폼을 읽어 보낸다. console 에 아무것도 찍지 않는다.
 */
export type AutosaveStatus = 'idle' | 'pending' | 'saving' | 'saved' | 'failed' | 'conflict'
export type AutosaveState = { status: AutosaveStatus; savedAt: Date | null; reason: string | null }
export type PutError = { status: number; code: string; currentRev: number | null }

export const AUTOSAVE_DELAY_MS = 2000
export const AUTOSAVE_IDLE: AutosaveState = { status: 'idle', savedAt: null, reason: null }

export class Autosaver {
  state: AutosaveState = AUTOSAVE_IDLE
  private rev = 0
  private timer: ReturnType<typeof setTimeout> | null = null
  private inflight: Promise<void> | null = null
  private dirty = false
  private stopped = false
  private conflictRev: number | null = null
  private readonly put: (rev: number, payload: unknown) => Promise<number>
  private read: () => unknown = () => null
  private readonly onChange: (s: AutosaveState) => void
  private readonly delayMs: number

  constructor(put: (rev: number, payload: unknown) => Promise<number>, onChange: (s: AutosaveState) => void, delayMs = AUTOSAVE_DELAY_MS) {
    this.put = put
    this.onChange = onChange
    this.delayMs = delayMs
  }

  private set(patch: Partial<AutosaveState>) {
    this.state = { ...this.state, ...patch }
    this.onChange(this.state)
  }
  private clear() {
    if (this.timer != null) clearTimeout(this.timer)
    this.timer = null
  }
  private schedule() {
    this.clear()
    this.timer = setTimeout(() => {
      this.timer = null
      void this.flush()
    }, this.delayMs)
  }

  /** 보낼 때 읽을 지금 폼(렌더마다 바꿔 끼운다). */
  setRead(read: () => unknown) {
    this.read = read
  }

  /** 서버에 있던 초안을 이어 쓸 때(그 rev), 버렸거나 없을 때(0). */
  setRev(rev: number) {
    this.rev = rev
  }

  /** 회원이 글을 고쳤다. */
  touch() {
    if (this.stopped) return
    this.dirty = true
    if (this.state.status === 'conflict') return
    if (!this.inflight) this.set({ status: 'pending' })
    this.schedule()
  }

  /** 지금 보낸다(예약이 있거나 못 보낸 것이 있을 때만). */
  async flush(): Promise<void> {
    this.clear()
    if (this.inflight) {
      await this.inflight
      if (this.timer == null && this.dirty && !this.stopped && this.state.status !== 'conflict') return this.flush()
      return
    }
    if (this.stopped || !this.dirty || this.state.status === 'conflict') return
    this.dirty = false
    this.set({ status: 'saving' })
    this.inflight = this.put(this.rev, this.read()).then(
      (rev) => {
        this.rev = rev
        this.set({ status: this.dirty ? 'pending' : 'saved', savedAt: new Date(), reason: null })
      },
      (e: unknown) => {
        const err = e as Partial<PutError>
        this.dirty = true
        if (err?.status === 409) {
          this.conflictRev = err.currentRev ?? 0
          this.set({ status: 'conflict', reason: 'conflict' })
        } else this.set({ status: 'failed', reason: err?.code || (err?.status === 401 ? 'login' : 'network') })
      },
    )
    try {
      await this.inflight
    } finally {
      this.inflight = null
    }
    if (this.dirty && !this.stopped && this.state.status === 'pending') this.schedule()
  }

  /** '다시 시도'. */
  retry(): Promise<void> {
    this.dirty = true
    if (this.state.status === 'conflict') return Promise.resolve()
    return this.flush()
  }

  /** 409 뒤 '이 창의 글로 덮어쓰기' — 서버가 알려 준 rev 로 다시 보낸다. */
  overwrite(): Promise<void> {
    if (this.conflictRev == null) return Promise.resolve()
    this.rev = this.conflictRev
    this.conflictRev = null
    this.dirty = true
    this.set({ status: 'pending', reason: null })
    return this.flush()
  }

  /** 판 저장 직전 — 더 보내지 않고, 보내는 중인 것은 끝날 때까지 기다린다. */
  async stop(): Promise<void> {
    this.stopped = true
    this.clear()
    if (this.inflight) await this.inflight
  }

  /** 판 저장이 실패했을 때 — 다시 자동 저장을 켠다. */
  resume() {
    this.stopped = false
    if (this.dirty && this.state.status !== 'conflict') this.schedule()
  }

  /** 창을 닫으면 잃을 것이 있나(예약·보내는 중·실패·충돌). */
  get unsafe(): boolean {
    if (this.stopped) return false
    return this.timer != null || this.inflight != null || (this.dirty && (this.state.status === 'failed' || this.state.status === 'conflict' || this.state.status === 'pending'))
  }

  /** 화면이 사라질 때 — 예약된 것이 있으면 바로 보낸다(기다리지 않는다). */
  dispose() {
    if (this.timer != null && !this.stopped) void this.flush()
    this.clear()
  }
}

const REASON_TEXT: Record<string, string> = {
  rrn: '주민등록번호처럼 보이는 숫자가 있어요',
  too_long: '글이 너무 길어요 — 저장 버튼으로 저장해 주세요',
  login: '로그인이 풀렸어요',
  not_found: '이 이력서를 찾을 수 없어요',
  bad_request: '저장할 수 없는 글자가 있어요',
  network: '연결이 끊겼어요',
}

const hhmm = (d: Date) => `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`

/** 상태 줄의 글 — aria-live 로 읽힌다. */
export function autosaveText(s: AutosaveState): string {
  switch (s.status) {
    case 'idle':
      return ''
    case 'pending':
    case 'saving':
      return '저장 중…'
    case 'saved':
      return s.savedAt ? `자동 저장됨 ${hhmm(s.savedAt)}` : '자동 저장됨'
    case 'failed':
      return `자동 저장 못 함 — ${REASON_TEXT[s.reason ?? ''] ?? REASON_TEXT.network}`
    case 'conflict':
      return '자동 저장 못 함 — 다른 창에서 이 글을 먼저 고쳤어요'
  }
}
