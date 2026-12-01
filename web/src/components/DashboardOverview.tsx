import type { Priority, ProgressMap, QuestionRecord, TrackInfo } from '../types'

interface DashboardOverviewProps {
  questions: QuestionRecord[]
  tracks: TrackInfo[]
  progress: ProgressMap
  activeTrack: string
  activePriority: 'ALL' | Priority
  onSelectTrack: (trackId: string) => void
  onSelectPriority: (priority: 'ALL' | Priority) => void
}

const PRIORITY_STYLES: Record<Priority, { badge: string; bar: string; label: string }> = {
  P0: {
    badge: 'bg-rose-50 text-rose-700 border-rose-200 dark:bg-rose-950/50 dark:text-rose-300 dark:border-rose-800/60',
    bar: 'bg-rose-500',
    label: 'P0 核心必会',
  },
  P1: {
    badge: 'bg-amber-50 text-amber-700 border-amber-200 dark:bg-amber-950/50 dark:text-amber-300 dark:border-amber-800/60',
    bar: 'bg-amber-500',
    label: 'P1 重点强化',
  },
  P2: {
    badge: 'bg-sky-50 text-sky-700 border-sky-200 dark:bg-sky-950/50 dark:text-sky-300 dark:border-sky-800/60',
    bar: 'bg-sky-500',
    label: 'P2 保底拓展',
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
    <section className="border-b border-slate-200 bg-slate-50/70 dark:border-slate-800 dark:bg-slate-900/40">
      <div className="mx-auto max-w-[1600px] space-y-4 px-3 py-4 sm:px-5">
        {/* Top KPI Strip */}
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          <div className="rounded-lg border border-slate-200 bg-white p-3.5 dark:border-slate-800 dark:bg-slate-900">
            <div className="text-xs text-slate-500 dark:text-slate-400">标准母题总数</div>
            <div className="mt-1 flex items-baseline justify-between">
              <span className="font-mono text-2xl font-semibold text-slate-900 dark:text-slate-100">
                {total}
              </span>
              <span className="text-xs text-slate-500 dark:text-slate-400">已备卡片 {withCards}</span>
            </div>
          </div>

          <div className="rounded-lg border border-slate-200 bg-white p-3.5 dark:border-slate-800 dark:bg-slate-900">
            <div className="text-xs text-slate-500 dark:text-slate-400">整体掌握比例</div>
            <div className="mt-1 flex items-baseline justify-between">
              <span className="font-mono text-2xl font-semibold text-emerald-600 dark:text-emerald-400">
                {masteredPct}%
              </span>
              <span className="text-xs text-slate-500 dark:text-slate-400">已掌握 {mastered} 题</span>
            </div>
            <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
              <div
                className="h-full rounded-full bg-emerald-500 transition-all"
                style={{ width: `${masteredPct}%` }}
              />
            </div>
          </div>

          <div className="rounded-lg border border-slate-200 bg-white p-3.5 dark:border-slate-800 dark:bg-slate-900">
            <div className="text-xs text-slate-500 dark:text-slate-400">待复习数量</div>
            <div className="mt-1 flex items-baseline justify-between">
              <span className="font-mono text-2xl font-semibold text-amber-600 dark:text-amber-400">
                {pendingReview}
              </span>
              <span className="text-xs text-slate-500 dark:text-slate-400">
                复习中 {learning} · 未开始 {unstarted}
              </span>
            </div>
          </div>

          {/* Priority Breakdown */}
          <div className="rounded-lg border border-slate-200 bg-white p-3.5 dark:border-slate-800 dark:bg-slate-900">
            <div className="mb-1.5 text-xs text-slate-500 dark:text-slate-400">按优先级分布（点击筛选）</div>
            <div className="space-y-1.5">
              {(['P0', 'P1', 'P2'] as Priority[]).map((prio) => {
                const list = questions.filter((q) => q.priority === prio)
                const done = list.filter((q) => progress[q.id]?.status === 'mastered').length
                const active = activePriority === prio
                return (
                  <button
                    key={prio}
                    type="button"
                    onClick={() => onSelectPriority(active ? 'ALL' : prio)}
                    className={`flex w-full items-center justify-between rounded px-1.5 py-0.5 text-xs transition ${
                      active
                        ? 'bg-slate-100 font-semibold dark:bg-slate-800'
                        : 'hover:bg-slate-50 dark:hover:bg-slate-800/60'
                    }`}
                  >
                    <span className={`rounded border px-1.5 py-0.2 font-mono text-[11px] ${PRIORITY_STYLES[prio].badge}`}>
                      {prio}
                    </span>
                    <span className="font-mono text-slate-600 dark:text-slate-300">
                      {done}/{list.length} 已掌握
                    </span>
                  </button>
                )
              })}
            </div>
          </div>
        </div>

        {/* Track Breakdown Grid */}
        <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-5">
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
                  <span className="truncate text-xs font-semibold text-slate-800 dark:text-slate-100">
                    {t.name}
                  </span>
                  <span className="shrink-0 font-mono text-[11px] text-slate-500 dark:text-slate-400">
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
