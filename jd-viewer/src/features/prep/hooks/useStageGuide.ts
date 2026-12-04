import { useEffect, useState } from 'react'
import { fetchStageGuide, type StageGuideFile } from '../api'

/** 전형별 준비 원고. 한 번 받으면 모듈 캐시를 같이 쓴다. 못 받으면 null(팁 없이 그린다). */
export function useStageGuide(): StageGuideFile | null {
  const [guide, setGuide] = useState<StageGuideFile | null>(null)
  useEffect(() => {
    let live = true
    fetchStageGuide()
      .then((g) => live && setGuide(g))
      .catch(() => live && setGuide(null))
    return () => {
      live = false
    }
  }, [])
  return guide
}
