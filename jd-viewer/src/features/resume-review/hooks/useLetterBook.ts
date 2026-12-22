import { useEffect, useState } from 'react'
import { blankLetter, type Letter, type LetterJob } from '../utils/letters'

export type Sheet = { id: string; job?: LetterJob; letter: Letter; dirty: boolean }

export function useLetterBook() {
  const [sheets, setSheets] = useState<Sheet[]>([{ id: 'free', letter: blankLetter(), dirty: false }])
  const [id, select] = useState('free')
  const sheet = sheets.find(s => s.id === id)!
  const dirty = sheets.some(s => s.dirty)
  useEffect(() => {
    if (!dirty) return
    const warn = (e: BeforeUnloadEvent) => { e.preventDefault(); e.returnValue = true }
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [dirty])
  const update = (letter: Letter, dirty = true) => setSheets(old => old.map(s => s.id === id ? { ...s, letter, dirty } : s))
  const open = (job?: LetterJob, file?: Letter) => {
    const next = job?.id ?? crypto.randomUUID()
    if (!sheets.some(s => s.id === next)) {
      setSheets(old => [...old, { id: next, job, letter: file ?? blankLetter(job ? job.company + ' · ' + job.title : ''), dirty: false }])
    }
    select(next)
  }
  return { sheets, sheet, update, select, open, dirty }
}

export type Book = ReturnType<typeof useLetterBook>
