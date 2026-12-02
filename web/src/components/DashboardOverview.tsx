import { X } from 'lucide-react'
import type { Priority, ProgressMap, QuestionRecord, TrackInfo } from '../types'

interface DashboardOverviewProps {
  questions: QuestionRecord[]
  tracks: TrackInfo[]
  progress: ProgressMap
  activeTrack: string
  activePriority: 'ALL' | Priority
  onSelectTrack: (trackId: string) => void
  onSelectPriority: (priority: 'ALL' | Priority) => void
  onClose: () => void
}

const PRIORITY_STYLES: Record<Priority, { badge: string }> = {
  P0: {
    badge: 'bg-rose-50 text-rose-700 border-rose-200 dark:bg-rose-950/50 dark:text-rose-300 dark:border-rose-800/60',
  },
  P1: {
    badge: 'bg-amber-50 text-amber-700 border-amber-200 dark:bg-amber-950/50 dark:text-amber-300 dark:border-amber-800/60',
  },
  P2: {
    badge: 'bg-sky-50 text-sky-700 border-sky-200 dark:bg-sky-950/50 dark:text-sky-300 dark:border-sky-800/60',
  },
}

export function DashboardOverview({
  questions,
  tracks,
  progress,
  activeTrack,
  activePriority,
  onSelectTrack,
  onSelectPriority,
  onClose,
}: DashboardOverviewProps) {
  const total = questions.length
  let mastered = 0
  let learning = 0
  let withCards = 0

  for (const q of questions) {
    const status = progress[q.id]?.status || 'unstarted'
    if (status === 'mastered') mastered++
    else if (status === 'learning') learning++
    if (q.hasCard) withCards++
  }
  const unstarted = total - mastered - learning
  const pendingReview = total - mastered
  const masteredPct = total > 0 ? Math.round((mastered / total) * 100) : 0

  return (
    <section className="shrink-0 border-b border-slate-200 bg-slate-50/90 dark:border-slate-800 dark:bg-slate-900/60">
      <div className="mx-auto max-w-[1680px] space-y-3 px-3 py-4 sm:px-5">
        <div className="flex items-center justify-between">
          <span className="text-sm font-semibold text-slate-800 dark:text-slate-100">
            全局复习统计面板（点击优先级或赛道可联动筛选）
          </span>
          <button
            type="button"
            onClick={onClose}
            className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-600 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300 dark:hover:bg-slate-800"
          >
            <X className="h-3.5 w-3.5" />
            <span>收起统计</span>
          </button>
        </div>

        {/* Top KPI Strip */}
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          <div className="rounded-lg border border-slate-200 bg-white p-3.5 dark:border-slate-800 dark:bg-slate-900">
            <div className="text-sm text-slate-500 dark:text-slate-400">标准母题总数</div>
            <div className="mt-1 flex items-baseline justify-between">
              <span className="font-mono text-2xl font-bold text-slate-900 dark:text-slate-100">
                {total}
              </span>
              <span className="text-sm text-slate-500 dark:text-slate-400">精修卡片 {withCards}</span>
            </div>
          </div>

          <div className="rounded-lg border border-slate-200 bg-white p-3.5 dark:border-slate-800 dark:bg-slate-900">
            <div className="text-sm text-slate-500 dark:text-slate-400">整体掌握比例</div>
            <div className="mt-1 flex items-baseline justify-between">
              <span className="font-mono text-2xl font-bold text-emerald-600 dark:text-emerald-400">
                {masteredPct}%
              </span>
              <span className="text-sm text-slate-500 dark:text-slate-400">已掌握 {mastered} 题</span>
            </div>
            <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
              <div
                className="h-full rounded-full bg-emerald-500 transition-all"
                style={{ width: `${masteredPct}%` }}
              />
            </div>
          </div>

          <div className="rounded-lg border border-slate-200 bg-white p-3.5 dark:border-slate-800 dark:bg-slate-900">
            <div className="text-sm text-slate-500 dark:text-slate-400">待复习数量</div>
            <div className="mt-1 flex items-baseline justify-between">
              <span className="font-mono text-2xl font-bold text-amber-600 dark:text-amber-400">
                {pendingReview}
              </span>
              <span className="text-xs text-slate-500 sm:text-sm dark:text-slate-400">
                复习中 {learning} · 未开始 {unstarted}
              </span>
            </div>
          </div>

          {/* Priority Breakdown */}
          <div className="rounded-lg border border-slate-200 bg-white p-3.5 dark:border-slate-800 dark:bg-slate-900">
            <div className="mb-1.5 text-sm text-slate-500 dark:text-slate-400">按优先级分布</div>
            <div className="space-y-1">
              {(['P0', 'P1', 'P2'] as Priority[]).map((prio) => {
                const list = questions.filter((q) => q.priority === prio)
                const done = list.filter((q) => progress[q.id]?.status === 'mastered').length
                const active = activePriority === prio
                return (
                  <button
                    key={prio}
                    type="button"
                    onClick={() => onSelectPriority(active ? 'ALL' : prio)}
                    className={`flex w-full items-center justify-between rounded px-2 py-0.5 text-xs transition sm:text-sm ${
                      active
                        ? 'bg-slate-100 font-semibold dark:bg-slate-800'
                        : 'hover:bg-slate-50 dark:hover:bg-slate-800/60'
                    }`}
                  >
                    <span className={`rounded border px-1.5 py-0.2 font-mono text-xs ${PRIORITY_STYLES[prio].badge}`}>
                      {prio}
                    </span>
                    <span className="font-mono text-slate-700 dark:text-slate-300">
                      {done}/{list.length} 已掌握
                    </span>
                  </button>
                )
              })}
            </div>
          </div>
        </div>

        {/* Track Breakdown Grid */}
        <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
          {tracks.map((t) => {
            const list = questions.filter((q) => q.track === t.id)
            const done = list.filter((q) => progress[q.id]?.status === 'mastered').length
            const pct = list.length > 0 ? Math.round((done / list.length) * 100) : 0
            const isSelected = activeTrack === t.id
            return (
              <button
                key={t.id}
                type="button"
                onClick={() => onSelectTrack(isSelected ? 'ALL' : t.id)}
                className={`rounded-lg border p-3 text-left transition ${
                  isSelected
                    ? 'border-slate-900 bg-white ring-1 ring-slate-900 dark:border-slate-200 dark:bg-slate-900 dark:ring-slate-200'
                    : 'border-slate-200 bg-white hover:border-slate-300 dark:border-slate-800 dark:bg-slate-900 dark:hover:border-slate-700'
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="truncate text-sm font-semibold text-slate-800 dark:text-slate-100">
                    {t.name}
                  </span>
                  <span className="shrink-0 font-mono text-xs text-slate-500 dark:text-slate-400">
                    {done}/{list.length}
                  </span>
                </div>
                <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
                  <div
                    className="h-full rounded-full bg-slate-800 transition-all dark:bg-slate-300"
                    style={{ width: `${pct}%` }}
                  />
                </div>
              </button>
            )
          })}
        </div>
      </div>
    </section>
  )
}
