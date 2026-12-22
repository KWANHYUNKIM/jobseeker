import { useCallback, useEffect, useRef, useState } from 'react'
import { reviewApi, ReviewError, type Consents, type Quota, type ResumeDetail, type ResumeRow, type ReviewJob } from '../api'
import { requestUi, type RequestUi } from '../utils/reviewState'

const NO_JOBS: ReviewJob[] = []

function toUi(e: unknown): RequestUi {
  return e instanceof ReviewError ? requestUi(e) : { name: 'error' }
}

export type ResumeListRow = ResumeRow & {
  /** 글 본문과 버전 목록. 받지 못했으면 null. */
  detail: ResumeDetail | null
  /** 이 이력서의 가장 최근 점검(진행 중 배지·'점검 12-08' 표시용). */
  job: ReviewJob | null
}

async function fetchList(): Promise<{ rows: ResumeListRow[]; consents: Consents }> {
  const consents = await reviewApi.getConsents()
  const list = await reviewApi.listResumes()
  const rows = await Promise.all(
    list.map(async (r): Promise<ResumeListRow> => {
      const detail = await reviewApi.getResume(r.id)
      // 점검 목록은 없어도 목록은 그린다(배지만 빠진다). 404(기능 꺼짐)는 위 getConsents 가 먼저 알려 준다.
      const jobs = await reviewApi.listReviews(r.id).then(
        (x) => x.jobs,
        () => [] as ReviewJob[],
      )
      return { ...r, detail, job: jobs[0] ?? null }
    }),
  )
  return { rows, consents }
}

/**
 * 이력서 탭의 목록 — `GET /my` 의 이름 목록에 이력서마다 버전 정보와 최근 점검을 붙인다(최대 10개).
 * 먼저 `GET /consents` 를 묻는다 — 이 계정에 기능이 켜지지 않았으면 서버가 404 를 준다 → `gate='not_enabled'`
 * (이력서가 하나도 없을 때도 켜졌는지 알 수 있다). 같은 답에 안내·동의 문구와 상태가 들어 있다.
 */
export function useResumes() {
  const [rows, setRows] = useState<ResumeListRow[] | null>(null)
  const [gate, setGate] = useState<RequestUi | null>(null)
  const [consents, setConsents] = useState<Consents>({})
  const seq = useRef(0)

  const reload = useCallback(() => {
    const mine = ++seq.current
    return fetchList().then(
      ({ rows: full, consents: cs }) => {
        if (mine !== seq.current) return
        setRows(full)
        setConsents(cs)
        setGate(null)
      },
      (e: unknown) => {
        if (mine === seq.current) setGate(toUi(e))
      },
    )
  }, [])

  useEffect(() => {
    void reload()
  }, [reload])

  return { rows, gate, consents, reload }
}

/** 이력서 하나 — 최신 버전의 글 + 버전 목록 + 그 이력서의 점검들. */
export function useResume(rid: number) {
  const [detail, setDetail] = useState<ResumeDetail | null>(null)
  const [jobs, setJobs] = useState<ReviewJob[]>([])
  const [quota, setQuota] = useState<Quota | null>(null)
  const [serverReady, setServerReady] = useState(true)
  const [error, setError] = useState<RequestUi | null>(null)
  // 기능은 켜져 있는데 이 이력서만 없다(지웠거나 남의 번호) — 서버는 둘 다 404 라 동의 상태를 한 번 더 물어 가른다.
  const [missing, setMissing] = useState(false)
  const [loadedFor, setLoadedFor] = useState<number | null>(null)
  const seq = useRef(0)

  const reload = useCallback(() => {
    const mine = ++seq.current
    return Promise.all([reviewApi.getResume(rid), reviewApi.listReviews(rid)]).then(
      ([d, js]) => {
        if (mine !== seq.current) return
        setDetail(d)
        setJobs(js.jobs)
        setQuota(js.quota)
        setServerReady(js.ready)
        setError(null)
        setMissing(false)
        setLoadedFor(rid)
      },
      (e: unknown) => {
        if (mine !== seq.current) return
        const ui = toUi(e)
        if (ui.name !== 'not_enabled') {
          setError(ui)
          setLoadedFor(rid)
          return
        }
        return reviewApi.getConsents().then(
          () => {
            if (mine !== seq.current) return
            setMissing(true)
            setError(null)
            setLoadedFor(rid)
          },
          () => {
            if (mine !== seq.current) return
            setError(ui)
            setLoadedFor(rid)
          },
        )
      },
    )
  }, [rid])

  useEffect(() => {
    void reload()
  }, [reload])

  const ready = loadedFor === rid
  return { detail: ready ? detail : null, jobs: ready ? jobs : NO_JOBS, quota: ready ? quota : null, serverReady, error: ready ? error : null, missing: ready && missing, loading: !ready, reload }
}
