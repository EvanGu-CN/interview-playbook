import { useRef } from 'react'
import { BarChart3, BookOpenCheck, Download, Menu, Moon, Sun, Upload } from 'lucide-react'

interface DashboardHeaderProps {
  totalQuestions: number
  cardCount: number
  masteredCount: number
  showDashboard: boolean
  onToggleDashboard: () => void
  isDark: boolean
  onToggleTheme: () => void
  onExportProgress: () => void
  onImportProgress: (file: File) => void
  onOpenMobileMenu: () => void
}

export function DashboardHeader({
  totalQuestions,
  cardCount,
  masteredCount,
  showDashboard,
  onToggleDashboard,
  isDark,
  onToggleTheme,
  onExportProgress,
  onImportProgress,
  onOpenMobileMenu,
}: DashboardHeaderProps) {
  const fileInputRef = useRef<HTMLInputElement>(null)
  const pct = totalQuestions > 0 ? Math.round((masteredCount / totalQuestions) * 100) : 0

  return (
    <header className="sticky top-0 z-30 shrink-0 border-b border-slate-200 bg-white/95 backdrop-blur dark:border-slate-800 dark:bg-slate-950/95">
      <div className="mx-auto flex h-14 max-w-[1680px] items-center justify-between gap-3 px-3 sm:px-5">
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={onOpenMobileMenu}
            className="inline-flex h-9 w-9 items-center justify-center rounded-md border border-slate-200 text-slate-600 hover:bg-slate-100 lg:hidden dark:border-slate-800 dark:text-slate-300 dark:hover:bg-slate-800"
            aria-label="打开题目列表"
          >
            <Menu className="h-4 w-4" />
          </button>

          <div className="flex items-center gap-2.5">
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900">
              <BookOpenCheck className="h-4 w-4" />
            </span>
            <div>
              <h1 className="text-base font-bold tracking-tight text-slate-900 dark:text-slate-100">
                Interview Playbook
              </h1>
              <p className="hidden text-xs text-slate-500 sm:block dark:text-slate-400">
                全栈 · AI Agent · DevOps 面试母题工作台
              </p>
            </div>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <div className="hidden items-center gap-2.5 rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs md:flex sm:text-sm dark:border-slate-800 dark:bg-slate-900">
            <span className="text-slate-500 dark:text-slate-400">已掌握</span>
            <span className="font-mono font-semibold text-slate-900 dark:text-slate-100">
              {masteredCount}/{totalQuestions} ({pct}%)
            </span>
            <span className="text-slate-300 dark:text-slate-700">|</span>
            <span className="text-slate-500 dark:text-slate-400">精修卡片</span>
            <span className="font-mono font-semibold text-emerald-600 dark:text-emerald-400">{cardCount}</span>
          </div>

          <button
            type="button"
            onClick={onToggleDashboard}
            className={`inline-flex items-center gap-1.5 rounded-md border px-3 py-1.5 text-xs font-medium transition sm:text-sm ${
              showDashboard
                ? 'border-slate-900 bg-slate-900 text-white dark:border-slate-100 dark:bg-slate-100 dark:text-slate-900'
                : 'border-slate-200 bg-white text-slate-700 hover:bg-slate-50 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800'
            }`}
          >
            <BarChart3 className="h-4 w-4" />
            <span className="hidden sm:inline">复习统计</span>
          </button>

          <button
            type="button"
            onClick={onExportProgress}
            title="导出复习进度 JSON"
            className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 sm:text-sm dark:border-slate-800 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800"
          >
            <Download className="h-4 w-4" />
            <span className="hidden md:inline">导出</span>
          </button>

          <button
            type="button"
            onClick={() => fileInputRef.current?.click()}
            title="导入复习进度 JSON"
            className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 sm:text-sm dark:border-slate-800 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800"
          >
            <Upload className="h-4 w-4" />
            <span className="hidden md:inline">导入</span>
          </button>
          <input
            ref={fileInputRef}
            type="file"
            accept="application/json,.json"
            className="hidden"
            onChange={(e) => {
              const file = e.target.files?.[0]
              if (file) onImportProgress(file)
              e.target.value = ''
            }}
          />

          <button
            type="button"
            onClick={onToggleTheme}
            title={isDark ? '切换浅色模式' : '切换深色模式'}
            aria-label="切换浅色/深色主题"
            className="inline-flex h-9 w-9 items-center justify-center rounded-md border border-slate-200 bg-white text-slate-700 hover:bg-slate-50 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800"
          >
            {isDark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
          </button>
        </div>
      </div>
    </header>
  )
}
