import { useEffect, useMemo, useRef, useState } from 'react'
import { DashboardHeader } from './components/DashboardHeader'
import { DashboardOverview } from './components/DashboardOverview'
import { QuestionSidebar } from './components/QuestionSidebar'
import { QuestionWorkspace } from './components/QuestionWorkspace'
import { useProgress } from './hooks/useProgress'
import { useTheme } from './hooks/useTheme'
import type { FilterState, StudyDataset, StudyMode } from './types'

const PRIORITY_RANK: Record<string, number> = { P0: 0, P1: 1, P2: 2 }

const INITIAL_FILTERS: FilterState = {
  search: '',
  track: 'ALL',
  priority: 'ALL',
  status: 'all',
  cardFilter: 'all',
  starredOnly: false,
  sortBy: 'priority',
}

export function App() {
  const [dataset, setDataset] = useState<StudyDataset | null>(null)
  const [loadError, setLoadError] = useState<string>('')
  const [filters, setFilters] = useState<FilterState>(INITIAL_FILTERS)
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [mode, setMode] = useState<StudyMode>('reading')
  const [showDashboard, setShowDashboard] = useState<boolean>(false)
  const [mobileMenuOpen, setMobileMenuOpen] = useState<boolean>(false)
  const [toast, setToast] = useState<{ ok: boolean; text: string } | null>(null)

  const searchInputRef = useRef<HTMLInputElement>(null)
  const { isDark, toggleTheme } = useTheme()
  const { progress, getRecord, setStatus, toggleStar, setNote, exportProgressJson, importProgressJson } =
    useProgress()

  useEffect(() => {
    fetch(`${import.meta.env.BASE_URL}data/study-data.json?v=${__BUILD_ID__}`, { cache: 'no-cache' })
      .then((resp) => {
        if (!resp.ok) throw new Error(`HTTP ${resp.status}`)
        return resp.json() as Promise<StudyDataset>
      })
      .then((data) => {
        setDataset(data)
        const firstCard = data.questions.find((q) => q.hasCard) || data.questions[0]
        if (firstCard) setSelectedId(firstCard.id)
      })
      .catch((err) => {
        setLoadError(err instanceof Error ? err.message : '无法加载题库数据')
      })
  }, [])

  const trackCounts = useMemo(() => {
    const counts: Record<string, number> = {}
    if (!dataset) return counts
    for (const q of dataset.questions) {
      counts[q.track] = (counts[q.track] || 0) + 1
    }
    return counts
  }, [dataset])

  const filteredQuestions = useMemo(() => {
    if (!dataset) return []
    const needle = filters.search.trim().toLowerCase()

    const matches = dataset.questions.filter((q) => {
      if (filters.track !== 'ALL' && q.track !== filters.track) return false
      if (filters.priority !== 'ALL' && q.priority !== filters.priority) return false

      const userStatus = progress[q.id]?.status || 'unstarted'
      if (filters.status !== 'all' && userStatus !== filters.status) return false

      if (filters.cardFilter === 'has_card' && !q.hasCard) return false
      if (filters.cardFilter === 'no_card' && q.hasCard) return false
      if (filters.starredOnly && !progress[q.id]?.starred) return false

      if (needle) {
        const haystack = [
          q.id,
          q.title,
          ...q.tags,
          ...q.variants,
          ...q.sourceIds,
          q.focus,
          q.cardBody,
        ]
          .join('\n')
          .toLowerCase()
        if (!haystack.includes(needle)) return false
      }
      return true
    })

    return [...matches].sort((a, b) => {
      if (filters.sortBy === 'frequency') {
        if (b.frequency !== a.frequency) return b.frequency - a.frequency
        const vDiff = (b.valueScore ?? 0) - (a.valueScore ?? 0)
        if (vDiff !== 0) return vDiff
        return (PRIORITY_RANK[a.priority] ?? 9) - (PRIORITY_RANK[b.priority] ?? 9)
      }
      const pDiff = (PRIORITY_RANK[a.priority] ?? 9) - (PRIORITY_RANK[b.priority] ?? 9)
      if (pDiff !== 0) return pDiff
      const vDiff = (b.valueScore ?? 0) - (a.valueScore ?? 0)
      if (vDiff !== 0) return vDiff
      if (b.frequency !== a.frequency) return b.frequency - a.frequency
      return a.id.localeCompare(b.id)
    })
  }, [dataset, filters, progress])

  // Keep selectedId synchronized when filters narrow down list
  useEffect(() => {
    if (filteredQuestions.length === 0) {
      setSelectedId(null)
      return
    }
    if (!selectedId || !filteredQuestions.some((q) => q.id === selectedId)) {
      setSelectedId(filteredQuestions[0].id)
    }
  }, [filteredQuestions, selectedId])

  const selectedIndex = filteredQuestions.findIndex((q) => q.id === selectedId)
  const selectedQuestion = selectedIndex >= 0 ? filteredQuestions[selectedIndex] : null

  // Global keyboard shortcuts: / focus search, M toggle reading/selftest, J/K next/prev
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null
      const inEditable =
        target && (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA' || target.tagName === 'SELECT')

      if (e.key === '/' && !inEditable) {
        e.preventDefault()
        searchInputRef.current?.focus()
        return
      }
      if (inEditable) return

      if (e.key.toLowerCase() === 'm') {
        e.preventDefault()
        setMode((prev) => (prev === 'reading' ? 'selftest' : 'reading'))
      } else if (e.key.toLowerCase() === 'j' && selectedIndex >= 0 && selectedIndex < filteredQuestions.length - 1) {
        e.preventDefault()
        setSelectedId(filteredQuestions[selectedIndex + 1].id)
      } else if (e.key.toLowerCase() === 'k' && selectedIndex > 0) {
        e.preventDefault()
        setSelectedId(filteredQuestions[selectedIndex - 1].id)
      }
    }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [filteredQuestions, selectedIndex])

  const masteredCount = useMemo(() => {
    if (!dataset) return 0
    return dataset.questions.filter((q) => progress[q.id]?.status === 'mastered').length
  }, [dataset, progress])

  const handleImport = async (file: File) => {
    const res = await importProgressJson(file)
    setToast({ ok: res.ok, text: res.message })
    setTimeout(() => setToast(null), 3500)
  }

  if (loadError) {
    return (
      <div className="flex min-h-screen items-center justify-center p-6 text-base text-rose-600 dark:text-rose-400">
        题库数据加载失败：{loadError}（请确认已运行 npm run sync-data）
      </div>
    )
  }

  if (!dataset) {
    return (
      <div className="flex min-h-screen items-center justify-center p-6 text-base text-slate-500">
        正在加载面试母题工作台...
      </div>
    )
  }

  const trackMap = new Map(dataset.tracks.map((t) => [t.id, t]))

  return (
    <div className="flex min-h-screen flex-col bg-slate-50 text-slate-900 lg:h-screen lg:overflow-hidden dark:bg-slate-950 dark:text-slate-100">
      <DashboardHeader
        totalQuestions={dataset.totalQuestions}
        cardCount={dataset.cardCount}
        masteredCount={masteredCount}
        showDashboard={showDashboard}
        onToggleDashboard={() => setShowDashboard((v) => !v)}
        isDark={isDark}
        onToggleTheme={toggleTheme}
        onExportProgress={exportProgressJson}
        onImportProgress={handleImport}
        onOpenMobileMenu={() => setMobileMenuOpen(true)}
      />

      {/* Compact Track Pill Navigation Bar */}
      <nav
        aria-label="赛道快速切换"
        className="shrink-0 border-b border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-950"
      >
        <div className="mx-auto flex max-w-[1680px] items-center gap-1.5 overflow-x-auto px-3 py-2 sm:px-5">
          <button
            type="button"
            onClick={() => setFilters((f) => ({ ...f, track: 'ALL' }))}
            className={`inline-flex shrink-0 items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-medium transition sm:text-[13px] ${
              filters.track === 'ALL'
                ? 'border-slate-900 bg-slate-900 text-white dark:border-slate-100 dark:bg-slate-100 dark:text-slate-900'
                : 'border-slate-200 bg-slate-50 text-slate-700 hover:bg-slate-100 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-300 dark:hover:bg-slate-800'
            }`}
          >
            <span>全部赛道</span>
            <span
              className={`font-mono text-xs ${
                filters.track === 'ALL' ? 'text-slate-300 dark:text-slate-600' : 'text-slate-400'
              }`}
            >
              {dataset.totalQuestions}
            </span>
          </button>

          {dataset.tracks.map((t) => {
            const active = filters.track === t.id
            const count = trackCounts[t.id] || 0
            return (
              <button
                key={t.id}
                type="button"
                onClick={() => setFilters((f) => ({ ...f, track: active ? 'ALL' : t.id }))}
                title={t.description}
                className={`inline-flex shrink-0 items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-medium transition sm:text-[13px] ${
                  active
                    ? 'border-slate-900 bg-slate-900 text-white dark:border-slate-100 dark:bg-slate-100 dark:text-slate-900'
                    : 'border-slate-200 bg-white text-slate-700 hover:bg-slate-100 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-300 dark:hover:bg-slate-800'
                }`}
              >
                <span>{t.name}</span>
                <span
                  className={`font-mono text-xs ${
                    active ? 'text-slate-300 dark:text-slate-600' : 'text-slate-400'
                  }`}
                >
                  {count}
                </span>
              </button>
            )
          })}
        </div>
      </nav>

      {toast && (
        <div
          className={`fixed bottom-5 right-5 z-50 rounded-lg border px-4 py-3 text-sm font-medium shadow-lg ${
            toast.ok
              ? 'border-emerald-200 bg-emerald-50 text-emerald-800 dark:border-emerald-800 dark:bg-emerald-950 dark:text-emerald-200'
              : 'border-rose-200 bg-rose-50 text-rose-800 dark:border-rose-800 dark:bg-rose-950 dark:text-rose-200'
          }`}
        >
          {toast.text}
        </div>
      )}

      {showDashboard && (
        <DashboardOverview
          questions={dataset.questions}
          tracks={dataset.tracks}
          progress={progress}
          activeTrack={filters.track}
          activePriority={filters.priority}
          onSelectTrack={(track) => setFilters((f) => ({ ...f, track }))}
          onSelectPriority={(priority) => setFilters((f) => ({ ...f, priority }))}
          onClose={() => setShowDashboard(false)}
        />
      )}

      <div className="mx-auto flex min-h-0 w-full max-w-[1680px] flex-1">
        <QuestionSidebar
          questions={filteredQuestions}
          filters={filters}
          progress={progress}
          selectedId={selectedId}
          searchInputRef={searchInputRef}
          onChangeFilters={(patch) => setFilters((prev) => ({ ...prev, ...patch }))}
          onResetFilters={() => setFilters(INITIAL_FILTERS)}
          onSelectQuestion={(id) => setSelectedId(id)}
          mobileOpen={mobileMenuOpen}
          onCloseMobile={() => setMobileMenuOpen(false)}
        />

        <QuestionWorkspace
          question={selectedQuestion}
          trackInfo={selectedQuestion ? trackMap.get(selectedQuestion.track) : undefined}
          userRecord={selectedQuestion ? getRecord(selectedQuestion.id) : getRecord('')}
          mode={mode}
          isDark={isDark}
          hasPrev={selectedIndex > 0}
          hasNext={selectedIndex >= 0 && selectedIndex < filteredQuestions.length - 1}
          onChangeMode={setMode}
          onChangeStatus={(status) => selectedQuestion && setStatus(selectedQuestion.id, status)}
          onToggleStar={() => selectedQuestion && toggleStar(selectedQuestion.id)}
          onChangeNote={(note) => selectedQuestion && setNote(selectedQuestion.id, note)}
          onPrev={() => selectedIndex > 0 && setSelectedId(filteredQuestions[selectedIndex - 1].id)}
          onNext={() =>
            selectedIndex >= 0 &&
            selectedIndex < filteredQuestions.length - 1 &&
            setSelectedId(filteredQuestions[selectedIndex + 1].id)
          }
        />
      </div>
    </div>
  )
}

export default App
