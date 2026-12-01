import { useCallback, useEffect, useState } from 'react'
import type { MasteryStatus, ProgressBackupPayload, ProgressMap, QuestionUserRecord } from '../types'

const STORAGE_KEY = 'interview-playbook:progress:v1'

const DEFAULT_RECORD: QuestionUserRecord = {
  status: 'unstarted',
  starred: false,
  note: '',
  updatedAt: '',
}

function loadFromStorage(): ProgressMap {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    if (!raw) return {}
    const parsed = JSON.parse(raw)
    if (parsed && typeof parsed === 'object' && !Array.isArray(parsed)) {
      return parsed as ProgressMap
    }
  } catch {
    // Ignore malformed localStorage data
  }
  return {}
}

export function useProgress() {
  const [progress, setProgress] = useState<ProgressMap>(loadFromStorage)

  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(progress))
    } catch {
      // Ignore quota exceeded errors
    }
  }, [progress])

  const getRecord = useCallback(
    (id: string): QuestionUserRecord => progress[id] || DEFAULT_RECORD,
    [progress],
  )

  const setStatus = useCallback((id: string, status: MasteryStatus) => {
    setProgress((prev) => {
      const curr = prev[id] || DEFAULT_RECORD
      return {
        ...prev,
        [id]: {
          ...curr,
          status,
          updatedAt: new Date().toISOString(),
        },
      }
    })
  }, [])

  const toggleStar = useCallback((id: string) => {
    setProgress((prev) => {
      const curr = prev[id] || DEFAULT_RECORD
      return {
        ...prev,
        [id]: {
          ...curr,
          starred: !curr.starred,
          updatedAt: new Date().toISOString(),
        },
      }
    })
  }, [])

  const setNote = useCallback((id: string, note: string) => {
    setProgress((prev) => {
      const curr = prev[id] || DEFAULT_RECORD
      return {
        ...prev,
        [id]: {
          ...curr,
          note,
          updatedAt: new Date().toISOString(),
        },
      }
    })
  }, [])

  const exportProgressJson = useCallback(() => {
    const payload: ProgressBackupPayload = {
      version: 1,
      exportedAt: new Date().toISOString(),
      records: progress,
    }
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    const anchor = document.createElement('a')
    anchor.href = url
    anchor.download = `interview-playbook-progress-${new Date().toISOString().slice(0, 10)}.json`
    document.body.appendChild(anchor)
    anchor.click()
    document.body.removeChild(anchor)
    URL.revokeObjectURL(url)
  }, [progress])

  const importProgressJson = useCallback(async (file: File): Promise<{ ok: boolean; message: string }> => {
    try {
      const text = await file.text()
      const parsed = JSON.parse(text)
      const records: ProgressMap =
        parsed && typeof parsed === 'object' && parsed.records && typeof parsed.records === 'object'
          ? parsed.records
          : parsed

      if (!records || typeof records !== 'object' || Array.isArray(records)) {
        return { ok: false, message: 'JSON 格式无效：缺少 records 对象' }
      }

      const sanitized: ProgressMap = {}
      let count = 0
      for (const [id, rec] of Object.entries(records)) {
        if (!rec || typeof rec !== 'object') continue
        const r = rec as Partial<QuestionUserRecord>
        const status: MasteryStatus =
          r.status === 'learning' || r.status === 'mastered' || r.status === 'unstarted'
            ? r.status
            : 'unstarted'
        sanitized[id] = {
          status,
          starred: Boolean(r.starred),
          note: typeof r.note === 'string' ? r.note : '',
          updatedAt: typeof r.updatedAt === 'string' ? r.updatedAt : new Date().toISOString(),
        }
        count++
      }

      setProgress((prev) => ({ ...prev, ...sanitized }))
      return { ok: true, message: `已成功导入 ${count} 条复习进度记录` }
    } catch (err) {
      return {
        ok: false,
        message: `导入失败：${err instanceof Error ? err.message : '无法解析 JSON 文件'}`,
      }
    }
  }, [])

  return {
    progress,
    getRecord,
    setStatus,
    toggleStar,
    setNote,
    exportProgressJson,
    importProgressJson,
  }
}
