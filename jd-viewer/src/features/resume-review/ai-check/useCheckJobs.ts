import { useEffect, useState } from 'react'
import type { Job } from '../../../types'
import { fetchJob, fetchJobPage } from '../../jobs/api'

export const SIZE = 6
export const jobKey = (j: Job) => j.site + '-' + j.pid
export type Summary = { key: string; total: number; met: number; ev?: number; label?: string; band?: string; reason?: string; stale?: boolean }
export type Result = { key: string; job: Job | null }
type Page = { rows: Result[]; total: number }
export function useCheckJobs(keys: string[] | null, query: string, page: number) {
  const [current, set] = useState<{ id: string; data?: Page } | null>(null)
  const [attempt, retry] = useState(0)
  const first = (page - 1) * SIZE
  const id = JSON.stringify({ query, page, attempt, batch: keys?.slice(first,first + SIZE), count: keys?.length })
  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    const request: { batch?: string[]; count?: number } = JSON.parse(id)
    async function run(): Promise<Page> {
      if (request.batch) {
        const rows = await Promise.all(request.batch.map(async key => ({ key, job: await fetchJob(key,signal) })))
        return { rows, total: request.count ?? 0 }
      }
      const params = new URLSearchParams({ q: query, page: String(page), limit: String(SIZE) })
      const result = await fetchJobPage(params.toString(), signal)
      return { rows: result.items.map(job => ({ key: jobKey(job), job })), total: result.total }
    }
    const timer = setTimeout(() => {
      run().then(data => { if (!signal.aborted) set({ id, data }) },
        () => { if (!signal.aborted) set({ id }) })
    }, query ? 300 : 0)
    return () => { clearTimeout(timer); controller.abort() }
  }, [id, query, page])
  return { loading: current?.id !== id, data: current?.id === id ? current.data : undefined, retry: () => retry(x => x + 1) }
}
