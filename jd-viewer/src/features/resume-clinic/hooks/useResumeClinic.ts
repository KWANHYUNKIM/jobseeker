import { useEffect, useState } from 'react'
import { fetchClinicIndex, fetchEdition } from '../api'
import type { ClinicIndex, Edition } from '../utils/resumeClinic'

interface State {
  index: ClinicIndex | null
  edition: Edition | null
  loading: boolean
  error: string | null
}

export function useResumeClinic() {
  const [state, setState] = useState<State>({ index: null, edition: null, loading: true, error: null })
  useEffect(() => {
    const ctl = new AbortController()
    fetchClinicIndex({ signal: ctl.signal })
      .then(async (index) => {
        const edition = await fetchEdition(index.year, { signal: ctl.signal }).catch(() => null)
        setState({ index, edition, loading: false, error: null })
      })
      .catch((e: Error) => e.name !== 'AbortError' && setState({ index: null, edition: null, loading: false, error: String(e) }))
    return () => ctl.abort()
  }, [])
  return state
}
