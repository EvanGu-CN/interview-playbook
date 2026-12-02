import { useEffect, useState, type RefObject } from 'react'
import { FileText, Flame, Search, Star, X } from 'lucide-react'
import type { FilterState, MasteryStatus, Priority, ProgressMap, QuestionRecord, TrackInfo } from '../types'

interface QuestionSidebarProps {
  questions: QuestionRecord[]
  tracks: TrackInfo[]
  filters: FilterState
  progress: ProgressMap
  selectedId: string | null
  searchInputRef: RefObject<HTMLInputElement>
  onChangeFilters: (next: Partial<FilterState>) => void
  onResetFilters: () => void
  onSelectQuestion: (id: string) => void
  mobileOpen: boolean
  onCloseMobile: () => void
}

const PRIORITY_BADGE: Record<Priority, string> = {
  P0: 'border-rose-200 bg-rose-50 text-rose-700 dark:border-rose-800/70 dark:bg-rose-950/60 dark:text-rose-300',
  P1: 'border-amber-200 bg-amber-50 text-amber-700 dark:border-amber-800/70 dark:bg-amber-950/60 dark:text-amber-300',
  P2: 'border-sky-200 bg-sky-50 text-sky-700 dark:border-sky-800/70 dark:bg-sky-950/60 dark:text-sky-300',
}

const STATUS_DOT: Record<MasteryStatus, string> = {
  unstarted: 'bg-slate-300 dark:bg-slate-600',
  learning: 'bg-amber-500',
  mastered: 'bg-emerald-500',
}

const PAGE_STEP = 80

export function QuestionSidebar({
  questions,
  tracks,
  filters,
  progress,
  selectedId,
  searchInputRef,
  onChangeFilters,
  onResetFilters,
  onSelectQuestion,
  mobileOpen,
  onCloseMobile,
}: QuestionSidebarProps) {
  const [visibleLimit, setVisibleLimit] = useState(PAGE_STEP)

  // Reset pagination window when filters change
  useEffect(() => {
    setVisibleLimit(PAGE_STEP)
  }, [filters])

  // Ensure selected question (e.g. via J/K navigation) is always within visible slice
  useEffect(() => {
    if (!selectedId) return
    const idx = questions.findIndex((q) => q.id === selectedId)
    if (idx >= visibleLimit) {
      setVisibleLimit(idx + PAGE_STEP)
    }
  }, [selectedId, questions, visibleLimit])

  const visibleQuestions = questions.slice(0, visibleLimit)
  const remainingCount = Math.max(0, questions.length - visibleQuestions.length)

  const sidebarBody = (
    <div className="flex h-full flex-col bg-white dark:bg-slate-950">
      {/* Search & Multi-dimensional Filters */}
      <div className="space-y-2.5 border-b border-slate-200 p-3 dark:border-slate-800">
        <div className="flex items-center justify-between lg:hidden">
          <span className="text-xs font-semibold text-slate-700 dark:text-slate-200">题目筛选与列表</span>
          <button
            type="button"
            onClick={onCloseMobile}
            className="rounded p-1 text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800"
            aria-label="关闭侧边栏"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Full-text search */}
        <div className="relative">
          <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-slate-400" />
          <input
            ref={searchInputRef}
            type="text"
            value={filters.search}
            onChange={(e) => onChangeFilters({ search: e.target.value })}
            placeholder="全文检索标题 / 标签 / 变体 / 卡片正文 (/)"
            className="w-full rounded-md border border-slate-200 bg-slate-50 py-1.5 pl-8 pr-7 text-xs text-slate-900 placeholder:text-slate-400 focus:border-slate-400 focus:bg-white focus:outline-none dark:border-slate-800 dark:bg-slate-900 dark:text-slate-100 dark:focus:border-slate-600"
          />
          {filters.search && (
            <button
              type="button"
              onClick={() => onChangeFilters({ search: '' })}
              className="absolute right-2 top-2 text-slate-400 hover:text-slate-600 dark:hover:text-slate-200"
              aria-label="清空搜索"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          )}
        </div>

        {/* Track Select */}
        <select
          value={filters.track}
          onChange={(e) => onChangeFilters({ track: e.target.value })}
          aria-label="按赛道筛选"
          className="w-full rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700 focus:border-slate-400 focus:outline-none dark:border-slate-800 dark:bg-slate-900 dark:text-slate-200"
        >
          <option value="ALL">全部赛道模块</option>
          {tracks.map((t) => (
            <option key={t.id} value={t.id}>
              {t.name}
            </option>
          ))}
        </select>

        {/* Priority & Mastery Status */}
        <div className="flex flex-wrap items-center gap-1">
          {(['ALL', 'P0', 'P1', 'P2'] as const).map((p) => (
            <button
              key={p}
              type="button"
              onClick={() => onChangeFilters({ priority: p })}
              className={`rounded border px-2 py-0.5 text-[11px] font-medium transition ${
                filters.priority === p
                  ? 'border-slate-900 bg-slate-900 text-white dark:border-slate-100 dark:bg-slate-100 dark:text-slate-900'
                  : 'border-slate-200 bg-white text-slate-600 hover:bg-slate-50 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-300'
              }`}
            >
              {p === 'ALL' ? '全部优先级' : p}
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-1">
          {(
            [
              ['all', '全部状态'],
              ['unstarted', '未开始'],
              ['learning', '复习中'],
              ['mastered', '已掌握'],
            ] as const
          ).map(([val, label]) => (
            <button
              key={val}
              type="button"
              onClick={() => onChangeFilters({ status: val })}
              className={`rounded border px-2 py-0.5 text-[11px] font-medium transition ${
                filters.status === val
                  ? 'border-slate-900 bg-slate-900 text-white dark:border-slate-100 dark:bg-slate-100 dark:text-slate-900'
                  : 'border-slate-200 bg-white text-slate-600 hover:bg-slate-50 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-300'
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        {/* Card Filter + Starred + Sort */}
        <div className="flex flex-wrap items-center justify-between gap-1.5 pt-0.5 text-[11px]">
          <div className="flex items-center gap-1">
            {(
              [
                ['all', '全部'],
                ['has_card', '已有卡片'],
                ['no_card', '待补卡片'],
              ] as const
            ).map(([val, label]) => (
              <button
                key={val}
                type="button"
                onClick={() => onChangeFilters({ cardFilter: val })}
                className={`rounded border px-1.5 py-0.5 transition ${
                  filters.cardFilter === val
                    ? 'border-emerald-600 bg-emerald-50 font-medium text-emerald-700 dark:border-emerald-500/70 dark:bg-emerald-950/60 dark:text-emerald-300'
                    : 'border-slate-200 text-slate-600 hover:bg-slate-50 dark:border-slate-800 dark:text-slate-400'
                }`}
              >
                {label}
              </button>
            ))}

            <button
              type="button"
              onClick={() => onChangeFilters({ starredOnly: !filters.starredOnly })}
              title="仅看收藏星标"
              className={`inline-flex items-center gap-0.5 rounded border px-1.5 py-0.5 transition ${
                filters.starredOnly
                  ? 'border-amber-500 bg-amber-50 text-amber-700 dark:border-amber-500/70 dark:bg-amber-950/60 dark:text-amber-300'
                  : 'border-slate-200 text-slate-600 hover:bg-slate-50 dark:border-slate-800 dark:text-slate-400'
              }`}
            >
              <Star className="h-3 w-3" />
              <span>收藏</span>
            </button>
          </div>

          <select
            value={filters.sortBy}
            onChange={(e) => onChangeFilters({ sortBy: e.target.value as FilterState['sortBy'] })}
            aria-label="排序方式"
            className="rounded border border-slate-200 bg-white px-1.5 py-0.5 text-[11px] text-slate-600 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-300"
          >
            <option value="priority">按优先级</option>
            <option value="frequency">高频优先</option>
          </select>
        </div>

        <div className="flex items-center justify-between text-[11px] text-slate-500 dark:text-slate-400">
          <span>匹配结果：{questions.length} 题</span>
          <button
            type="button"
            onClick={onResetFilters}
            className="text-slate-500 underline-offset-2 hover:text-slate-900 hover:underline dark:hover:text-slate-200"
          >
            重置筛选
          </button>
        </div>
      </div>

      {/* Scrollable Question List */}
      <div className="flex-1 overflow-y-auto divide-y divide-slate-100 dark:divide-slate-900">
        {questions.length === 0 ? (
          <div className="p-6 text-center text-xs text-slate-400">
            没有符合当前筛选条件的题目，请调整搜索词或重置筛选。
          </div>
        ) : (
          <>
            {visibleQuestions.map((q) => {
              const rec = progress[q.id]
              const status: MasteryStatus = rec?.status || 'unstarted'
              const isSelected = q.id === selectedId
              return (
                <button
                  key={q.id}
                  type="button"
                  onClick={() => {
                    onSelectQuestion(q.id)
                    onCloseMobile()
                  }}
                  className={`w-full px-3.5 py-3 text-left transition ${
                    isSelected
                      ? 'border-l-2 border-l-slate-900 bg-slate-100/90 dark:border-l-slate-100 dark:bg-slate-900'
                      : 'border-l-2 border-l-transparent hover:bg-slate-50 dark:hover:bg-slate-900/50'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-1.5">
                      <span className={`h-2 w-2 rounded-full ${STATUS_DOT[status]}`} title={status} />
                      <span className={`rounded border px-1.5 py-0.2 font-mono text-[10px] font-semibold ${PRIORITY_BADGE[q.priority]}`}>
                        {q.priority}
                      </span>
                      <span className="font-mono text-[11px] text-slate-500 dark:text-slate-400">{q.id}</span>
                    </div>

                    <div className="flex items-center gap-1.5 text-[11px] text-slate-500 dark:text-slate-400">
                      {q.hasCard && (
                        <span
                          title="已沉淀五段式知识卡片"
                          className="inline-flex items-center gap-0.5 rounded bg-emerald-50 px-1 py-0.2 text-[10px] font-medium text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300"
                        >
                          <FileText className="h-2.5 w-2.5" />
                          卡片
                        </span>
                      )}
                      <span className="inline-flex items-center gap-0.5 font-mono" title="聚合出现频次">
                        <Flame className="h-3 w-3 text-orange-500" />
                        {q.frequency}
                      </span>
                      {rec?.starred && <Star className="h-3 w-3 fill-amber-400 text-amber-400" />}
                    </div>
                  </div>

                  <div className="mt-1.5 line-clamp-2 text-[13px] font-medium leading-snug text-slate-800 dark:text-slate-100">
                    {q.title}
                  </div>

                  {q.tags.length > 0 && (
                    <div className="mt-1.5 flex flex-wrap gap-1">
                      {q.tags.slice(0, 3).map((tag) => (
                        <span
                          key={tag}
                          className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] text-slate-600 dark:bg-slate-800 dark:text-slate-400"
                        >
                          {tag}
                        </span>
                      ))}
                    </div>
                  )}
                </button>
              )
            })}

            {remainingCount > 0 && (
              <div className="p-3 text-center">
                <button
                  type="button"
                  onClick={() => setVisibleLimit((prev) => prev + PAGE_STEP)}
                  className="w-full rounded-md border border-slate-200 bg-slate-50 py-1.5 text-xs font-medium text-slate-700 transition hover:bg-slate-100 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800"
                >
                  加载更多（剩余 {remainingCount} 题）
                </button>
              </div>
            )}
          </>
        )}
      </div>
    </div>
  )

  return (
    <>
      {/* Desktop fixed left column */}
      <aside className="hidden h-[calc(100vh-3.5rem)] w-[340px] shrink-0 border-r border-slate-200 lg:block xl:w-[370px] dark:border-slate-800">
        {sidebarBody}
      </aside>

      {/* Mobile slide-over drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-40 flex lg:hidden">
          <div className="fixed inset-0 bg-slate-950/50" onClick={onCloseMobile} />
          <aside className="relative z-50 h-full w-80 max-w-[85vw] border-r border-slate-200 dark:border-slate-800">
            {sidebarBody}
          </aside>
        </div>
      )}
    </>
  )
}
