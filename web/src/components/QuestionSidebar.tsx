import { useEffect, useState, type RefObject } from 'react'
import { FileText, Flame, Search, Star, X } from 'lucide-react'
import type { FilterState, MasteryStatus, Priority, ProgressMap, QuestionRecord } from '../types'

interface QuestionSidebarProps {
  questions: QuestionRecord[]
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

  useEffect(() => {
    setVisibleLimit(PAGE_STEP)
  }, [filters])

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
      {/* Compact Search & Filters */}
      <div className="space-y-2.5 border-b border-slate-200 p-3.5 dark:border-slate-800">
        <div className="flex items-center justify-between lg:hidden">
          <span className="text-sm font-semibold text-slate-800 dark:text-slate-100">题目筛选与列表</span>
          <button
            type="button"
            onClick={onCloseMobile}
            className="rounded p-1.5 text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800"
            aria-label="关闭侧边栏"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Row 1: Full-text search */}
        <div className="relative">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input
            ref={searchInputRef}
            type="text"
            value={filters.search}
            onChange={(e) => onChangeFilters({ search: e.target.value })}
            placeholder="搜索标题 / 标签 / 变体 / 卡片正文 (/)"
            className="w-full rounded-lg border border-slate-200 bg-slate-50 py-2 pl-9 pr-8 text-sm text-slate-900 placeholder:text-slate-400 focus:border-slate-400 focus:bg-white focus:outline-none dark:border-slate-800 dark:bg-slate-900 dark:text-slate-100 dark:focus:border-slate-600"
          />
          {filters.search && (
            <button
              type="button"
              onClick={() => onChangeFilters({ search: '' })}
              className="absolute right-2.5 top-2.5 text-slate-400 hover:text-slate-600 dark:hover:text-slate-200"
              aria-label="清空搜索"
            >
              <X className="h-4 w-4" />
            </button>
          )}
        </div>

        {/* Row 2: Priority + Sort */}
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-1">
            {(['ALL', 'P0', 'P1', 'P2'] as const).map((p) => (
              <button
                key={p}
                type="button"
                onClick={() => onChangeFilters({ priority: p })}
                className={`rounded-md border px-2.5 py-1 text-xs font-medium transition ${
                  filters.priority === p
                    ? 'border-slate-900 bg-slate-900 text-white dark:border-slate-100 dark:bg-slate-100 dark:text-slate-900'
                    : 'border-slate-200 bg-white text-slate-700 hover:bg-slate-50 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-300'
                }`}
              >
                {p === 'ALL' ? '全部' : p}
              </button>
            ))}
          </div>

          <select
            value={filters.sortBy}
            onChange={(e) => onChangeFilters({ sortBy: e.target.value as FilterState['sortBy'] })}
            aria-label="排序方式"
            className="rounded-md border border-slate-200 bg-white px-2 py-1 text-xs font-medium text-slate-700 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-200"
          >
            <option value="priority">按价值与优先级</option>
            <option value="frequency">高频优先</option>
          </select>
        </div>

        {/* Row 3: Quick status / Card / Starred + Result count */}
        <div className="flex flex-wrap items-center gap-1.5 text-xs">
          <button
            type="button"
            onClick={() =>
              onChangeFilters({
                cardFilter: filters.cardFilter === 'has_card' ? 'all' : 'has_card',
              })
            }
            className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 font-medium transition ${
              filters.cardFilter === 'has_card'
                ? 'border-emerald-600 bg-emerald-50 text-emerald-700 dark:border-emerald-500/70 dark:bg-emerald-950/60 dark:text-emerald-300'
                : 'border-slate-200 text-slate-600 hover:bg-slate-50 dark:border-slate-800 dark:text-slate-300'
            }`}
          >
            <FileText className="h-3 w-3" />
            <span>精修卡片</span>
          </button>

          <button
            type="button"
            onClick={() => onChangeFilters({ starredOnly: !filters.starredOnly })}
            className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 font-medium transition ${
              filters.starredOnly
                ? 'border-amber-500 bg-amber-50 text-amber-700 dark:border-amber-500/70 dark:bg-amber-950/60 dark:text-amber-300'
                : 'border-slate-200 text-slate-600 hover:bg-slate-50 dark:border-slate-800 dark:text-slate-300'
            }`}
          >
            <Star className="h-3 w-3" />
            <span>收藏</span>
          </button>

          <select
            value={filters.status}
            onChange={(e) => onChangeFilters({ status: e.target.value as FilterState['status'] })}
            aria-label="掌握状态筛选"
            className="rounded-md border border-slate-200 bg-white px-2 py-0.5 text-xs text-slate-700 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-200"
          >
            <option value="all">全部状态</option>
            <option value="unstarted">未开始</option>
            <option value="learning">复习中</option>
            <option value="mastered">已掌握</option>
          </select>

          <span className="ml-auto font-mono text-xs text-slate-500 dark:text-slate-400">
            {questions.length} 题
          </span>
          {(filters.search ||
            filters.track !== 'ALL' ||
            filters.priority !== 'ALL' ||
            filters.status !== 'all' ||
            filters.cardFilter !== 'all' ||
            filters.starredOnly) && (
            <button
              type="button"
              onClick={onResetFilters}
              className="text-xs text-slate-500 underline-offset-2 hover:text-slate-900 hover:underline dark:hover:text-slate-200"
            >
              重置
            </button>
          )}
        </div>
      </div>

      {/* Scrollable Question List */}
      <div className="flex-1 divide-y divide-slate-100 overflow-y-auto dark:divide-slate-900">
        {questions.length === 0 ? (
          <div className="p-8 text-center text-sm text-slate-400">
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
                  className={`w-full px-4 py-3.5 text-left transition ${
                    isSelected
                      ? 'border-l-4 border-l-slate-900 bg-slate-100/95 dark:border-l-slate-100 dark:bg-slate-900'
                      : 'border-l-4 border-l-transparent hover:bg-slate-50 dark:hover:bg-slate-900/50'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className={`h-2.5 w-2.5 rounded-full ${STATUS_DOT[status]}`} title={status} />
                      <span
                        className={`rounded border px-1.5 py-0.5 font-mono text-[11px] font-semibold leading-none ${PRIORITY_BADGE[q.priority]}`}
                      >
                        {q.priority}
                      </span>
                      <span className="font-mono text-xs text-slate-500 dark:text-slate-400">{q.id}</span>
                    </div>

                    <div className="flex items-center gap-2 text-xs text-slate-500 dark:text-slate-400">
                      {q.hasCard && (
                        <span
                          title="已沉淀五段式知识卡片"
                          className="inline-flex items-center gap-1 rounded bg-emerald-50 px-1.5 py-0.5 text-[11px] font-medium text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300"
                        >
                          <FileText className="h-3 w-3" />
                          卡片
                        </span>
                      )}
                      <span className="inline-flex items-center gap-0.5 font-mono" title="聚合出现频次">
                        <Flame className="h-3.5 w-3.5 text-orange-500" />
                        {q.frequency}
                      </span>
                      {rec?.starred && <Star className="h-3.5 w-3.5 fill-amber-400 text-amber-400" />}
                    </div>
                  </div>

                  <div className="mt-2 line-clamp-2 text-[15px] font-semibold leading-snug text-slate-900 dark:text-slate-100">
                    {q.title}
                  </div>

                  {q.tags.length > 0 && (
                    <div className="mt-2 flex flex-wrap gap-1.5">
                      {q.tags.slice(0, 3).map((tag) => (
                        <span
                          key={tag}
                          className="rounded bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-600 dark:bg-slate-800 dark:text-slate-300"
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
              <div className="p-3.5 text-center">
                <button
                  type="button"
                  onClick={() => setVisibleLimit((prev) => prev + PAGE_STEP)}
                  className="w-full rounded-lg border border-slate-200 bg-slate-50 py-2 text-sm font-medium text-slate-700 transition hover:bg-slate-100 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800"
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
      <aside className="hidden h-full w-[380px] shrink-0 border-r border-slate-200 lg:block xl:w-[420px] dark:border-slate-800">
        {sidebarBody}
      </aside>

      {/* Mobile slide-over drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-40 flex lg:hidden">
          <div className="fixed inset-0 bg-slate-950/50" onClick={onCloseMobile} />
          <aside className="relative z-50 h-full w-[88vw] max-w-[400px] border-r border-slate-200 dark:border-slate-800">
            {sidebarBody}
          </aside>
        </div>
      )}
    </>
  )
}
