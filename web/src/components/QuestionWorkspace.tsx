import { useEffect, useRef, useState } from 'react'
import {
  BookOpen,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  ChevronUp,
  Circle,
  Clock,
  Copy,
  ExternalLink,
  Eye,
  EyeOff,
  FileText,
  Layers,
  MessageSquare,
  RotateCcw,
  Sparkles,
  Star,
} from 'lucide-react'
import type { MasteryStatus, Priority, QuestionRecord, QuestionUserRecord, StudyMode, TrackInfo } from '../types'
import { MarkdownView } from './MarkdownView'

interface QuestionWorkspaceProps {
  question: QuestionRecord | null
  trackInfo?: TrackInfo
  userRecord: QuestionUserRecord
  mode: StudyMode
  isDark: boolean
  hasPrev: boolean
  hasNext: boolean
  onChangeMode: (mode: StudyMode) => void
  onChangeStatus: (status: MasteryStatus) => void
  onToggleStar: () => void
  onChangeNote: (note: string) => void
  onPrev: () => void
  onNext: () => void
}

const PRIORITY_BADGE: Record<Priority, string> = {
  P0: 'border-rose-200 bg-rose-50 text-rose-700 dark:border-rose-800/70 dark:bg-rose-950/60 dark:text-rose-300',
  P1: 'border-amber-200 bg-amber-50 text-amber-700 dark:border-amber-800/70 dark:bg-amber-950/60 dark:text-amber-300',
  P2: 'border-sky-200 bg-sky-50 text-sky-700 dark:border-sky-800/70 dark:bg-sky-950/60 dark:text-sky-300',
}

const STATUS_BUTTONS: { value: MasteryStatus; label: string; icon: typeof Circle }[] = [
  { value: 'unstarted', label: '未开始', icon: Circle },
  { value: 'learning', label: '复习中', icon: Clock },
  { value: 'mastered', label: '已掌握', icon: CheckCircle2 },
]

const CONTEXT_SECTION_TITLE = '背景铺垫与直觉'

export function QuestionWorkspace({
  question,
  trackInfo,
  userRecord,
  mode,
  isDark,
  hasPrev,
  hasNext,
  onChangeMode,
  onChangeStatus,
  onToggleStar,
  onChangeNote,
  onPrev,
  onNext,
}: QuestionWorkspaceProps) {
  const [revealedIndexes, setRevealedIndexes] = useState<Set<number>>(new Set())
  const [promptCopied, setPromptCopied] = useState(false)
  const scrollContainerRef = useRef<HTMLElement>(null)

  useEffect(() => {
    const initialRevealed = new Set<number>()
    if (mode === 'selftest') {
      const contextSection = question?.sections.find((s) => s.title === CONTEXT_SECTION_TITLE)
      if (contextSection) initialRevealed.add(contextSection.index)
    }
    setRevealedIndexes(initialRevealed)
    setPromptCopied(false)
    scrollContainerRef.current?.scrollTo({ top: 0 })
  }, [question?.id, mode])

  useEffect(() => {
    if (!question || !question.hasCard || mode !== 'selftest') return

    const handler = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null
      if (target && (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA' || target.tagName === 'SELECT')) {
        return
      }
      if (e.key >= '1' && e.key <= '9') {
        const idx = Number(e.key) - 1
        if (idx < question.sections.length) {
          e.preventDefault()
          setRevealedIndexes((prev) => {
            const next = new Set(prev)
            if (next.has(idx)) next.delete(idx)
            else next.add(idx)
            return next
          })
        }
      } else if (e.key === ' ') {
        e.preventDefault()
        setRevealedIndexes((prev) => {
          const next = new Set(prev)
          const firstHidden = question.sections.find((s) => !next.has(s.index))
          if (firstHidden) next.add(firstHidden.index)
          return next
        })
      } else if (e.key.toLowerCase() === 'r') {
        e.preventDefault()
        setRevealedIndexes(new Set())
      }
    }

    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [question, mode])

  if (!question) {
    return (
      <main className="flex flex-1 items-center justify-center p-8 text-base text-slate-500 dark:text-slate-400">
        请从左侧选择一道面试母题开始复习或自测。
      </main>
    )
  }

  const toggleSection = (idx: number) => {
    setRevealedIndexes((prev) => {
      const next = new Set(prev)
      if (next.has(idx)) next.delete(idx)
      else next.add(idx)
      return next
    })
  }

  const revealAll = () => {
    setRevealedIndexes(new Set(question.sections.map((s) => s.index)))
  }

  const collapseAll = () => {
    setRevealedIndexes(new Set())
  }

  const askPrompt = `请用中文回答下面这道面试题，说明思路并给出适合面试表达的参考回答。题目：${question.title}`
  const encodedPrompt = encodeURIComponent(askPrompt)

  const llmLinks = [
    {
      name: 'DeepSeek',
      url: `https://chat.deepseek.com/?q=${encodedPrompt}`,
      cls: 'border-blue-200 bg-blue-50/80 text-blue-700 hover:bg-blue-100 dark:border-blue-800/70 dark:bg-blue-950/50 dark:text-blue-300 dark:hover:bg-blue-900/60',
    },
    {
      name: '千问',
      url: `https://www.qianwen.com/?pre=${encodedPrompt}`,
      cls: 'border-violet-200 bg-violet-50/80 text-violet-700 hover:bg-violet-100 dark:border-violet-800/70 dark:bg-violet-950/50 dark:text-violet-300 dark:hover:bg-violet-900/60',
    },
    {
      name: 'ChatGPT',
      url: `https://chatgpt.com/?q=${encodedPrompt}`,
      cls: 'border-emerald-200 bg-emerald-50/80 text-emerald-700 hover:bg-emerald-100 dark:border-emerald-800/70 dark:bg-emerald-950/50 dark:text-emerald-300 dark:hover:bg-emerald-900/60',
    },
    {
      name: 'Gemini',
      url: `https://www.google.com/search?udm=50&q=${encodedPrompt}`,
      cls: 'border-sky-200 bg-sky-50/80 text-sky-700 hover:bg-sky-100 dark:border-sky-800/70 dark:bg-sky-950/50 dark:text-sky-300 dark:hover:bg-sky-900/60',
    },
  ]

  const copyAskPrompt = async () => {
    try {
      await navigator.clipboard.writeText(askPrompt)
      setPromptCopied(true)
      setTimeout(() => setPromptCopied(false), 2500)
    } catch {
      // Clipboard API may be blocked in restricted browser contexts
    }
  }

  return (
    <main ref={scrollContainerRef} className="flex-1 overflow-y-auto">
      {/* Top Sticky Action Bar */}
      <div className="sticky top-0 z-20 border-b border-slate-200 bg-white/95 px-4 py-2.5 backdrop-blur sm:px-8 dark:border-slate-800 dark:bg-slate-950/95">
        <div className="mx-auto flex max-w-4xl flex-wrap items-center justify-between gap-2.5">
          {/* Reading vs Self-Test Switch */}
          <div className="inline-flex rounded-lg border border-slate-200 bg-slate-100 p-0.5 dark:border-slate-800 dark:bg-slate-900">
            <button
              type="button"
              onClick={() => onChangeMode('reading')}
              className={`inline-flex items-center gap-1.5 rounded-md px-3.5 py-1.5 text-xs font-medium transition sm:text-sm ${
                mode === 'reading'
                  ? 'bg-white text-slate-900 shadow-sm dark:bg-slate-800 dark:text-slate-100'
                  : 'text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-200'
              }`}
            >
              <BookOpen className="h-4 w-4" />
              <span>阅读模式</span>
            </button>
            <button
              type="button"
              onClick={() => onChangeMode('selftest')}
              className={`inline-flex items-center gap-1.5 rounded-md px-3.5 py-1.5 text-xs font-medium transition sm:text-sm ${
                mode === 'selftest'
                  ? 'bg-slate-900 text-white shadow-sm dark:bg-emerald-600 dark:text-white'
                  : 'text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-200'
              }`}
            >
              <EyeOff className="h-4 w-4" />
              <span>自测模式</span>
            </button>
          </div>

          {/* Mastery Status + Star + Prev/Next */}
          <div className="flex flex-wrap items-center gap-2">
            <div className="inline-flex rounded-lg border border-slate-200 bg-slate-50 p-0.5 dark:border-slate-800 dark:bg-slate-900">
              {STATUS_BUTTONS.map(({ value, label, icon: Icon }) => {
                const active = userRecord.status === value
                const activeStyle =
                  value === 'mastered'
                    ? 'bg-emerald-600 text-white'
                    : value === 'learning'
                      ? 'bg-amber-500 text-white'
                      : 'bg-white text-slate-900 shadow-sm dark:bg-slate-800 dark:text-slate-100'
                return (
                  <button
                    key={value}
                    type="button"
                    onClick={() => onChangeStatus(value)}
                    className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition sm:text-sm ${
                      active
                        ? activeStyle
                        : 'text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-200'
                    }`}
                  >
                    <Icon className="h-3.5 w-3.5" />
                    <span>{label}</span>
                  </button>
                )
              })}
            </div>

            <button
              type="button"
              onClick={onToggleStar}
              title={userRecord.starred ? '取消收藏' : '加入重点收藏'}
              className={`inline-flex items-center gap-1.5 rounded-md border px-3 py-1.5 text-xs font-medium transition sm:text-sm ${
                userRecord.starred
                  ? 'border-amber-300 bg-amber-50 text-amber-700 dark:border-amber-700 dark:bg-amber-950/60 dark:text-amber-300'
                  : 'border-slate-200 bg-white text-slate-600 hover:bg-slate-50 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-300'
              }`}
            >
              <Star className={`h-4 w-4 ${userRecord.starred ? 'fill-amber-400 text-amber-400' : ''}`} />
              <span className="hidden sm:inline">{userRecord.starred ? '已收藏' : '收藏'}</span>
            </button>

            <div className="inline-flex items-center gap-1">
              <button
                type="button"
                onClick={onPrev}
                disabled={!hasPrev}
                title="上一题 (K)"
                className="inline-flex h-8 w-8 items-center justify-center rounded-md border border-slate-200 bg-white text-slate-600 hover:bg-slate-50 disabled:opacity-40 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-300"
              >
                <ChevronLeft className="h-4 w-4" />
              </button>
              <button
                type="button"
                onClick={onNext}
                disabled={!hasNext}
                title="下一题 (J)"
                className="inline-flex h-8 w-8 items-center justify-center rounded-md border border-slate-200 bg-white text-slate-600 hover:bg-slate-50 disabled:opacity-40 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-300"
              >
                <ChevronRight className="h-4 w-4" />
              </button>
            </div>
          </div>
        </div>
      </div>

      {/* Main Content Container */}
      <div className="mx-auto max-w-4xl space-y-6 px-4 py-6 sm:px-8">
        {/* Question Header + Variants + Source IDs + Quick Ask Links */}
        <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <div className="flex flex-wrap items-center gap-2 text-xs sm:text-sm">
            <span className="rounded-md border border-slate-200 bg-slate-50 px-2.5 py-0.5 font-mono font-semibold text-slate-700 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200">
              {question.id}
            </span>
            <span
              className={`rounded-md border px-2.5 py-0.5 font-mono font-semibold ${PRIORITY_BADGE[question.priority]}`}
            >
              {question.priority}
            </span>
            <span className="rounded-md bg-slate-100 px-2.5 py-0.5 font-medium text-slate-700 dark:bg-slate-800 dark:text-slate-300">
              {trackInfo?.name || question.track}
            </span>
            {question.valueScore !== undefined && question.valueScore > 0 && (
              <span className="rounded-md bg-indigo-50 px-2.5 py-0.5 font-mono font-medium text-indigo-700 dark:bg-indigo-950/60 dark:text-indigo-300">
                价值 {question.valueScore}
              </span>
            )}
            <span className="rounded-md bg-orange-50 px-2.5 py-0.5 font-mono text-orange-700 dark:bg-orange-950/50 dark:text-orange-300">
              频次 ×{question.frequency}
            </span>
            {question.hasCard && (
              <span className="inline-flex items-center gap-1 rounded-md bg-emerald-50 px-2.5 py-0.5 font-medium text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300">
                <FileText className="h-3.5 w-3.5" />
                {question.sections.length >= 6 ? '六段式精修卡' : '五段式精修卡'}
              </span>
            )}
            {question.updatedAt && (
              <span className="ml-auto font-mono text-xs text-slate-400">
                更新于 {question.updatedAt}
              </span>
            )}
          </div>

          <h2 className="mt-4 text-2xl font-bold leading-snug tracking-tight text-slate-900 sm:text-[26px] dark:text-slate-100">
            {question.title}
          </h2>

          {question.tags.length > 0 && (
            <div className="mt-3.5 flex flex-wrap gap-2">
              {question.tags.map((tag) => (
                <span
                  key={tag}
                  className="rounded-md border border-slate-200 bg-slate-50 px-2.5 py-0.5 text-xs font-medium text-slate-700 sm:text-sm dark:border-slate-800 dark:bg-slate-800/70 dark:text-slate-300"
                >
                  #{tag}
                </span>
              ))}
            </div>
          )}

          {/* Variants & Upstream Traceability */}
          <div className="mt-5 space-y-3 border-t border-slate-100 pt-4 text-sm dark:border-slate-800">
            <div>
              <span className="font-semibold text-slate-800 dark:text-slate-200">常见变体问法：</span>
              {question.variants.length > 0 ? (
                <ul className="mt-2 list-disc space-y-1.5 pl-5 leading-6 text-slate-700 dark:text-slate-300">
                  {question.variants.map((v, i) => (
                    <li key={i}>{v}</li>
                  ))}
                </ul>
              ) : (
                <span className="text-slate-400">暂无额外合并变体问法</span>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-1.5">
              <span className="font-semibold text-slate-800 dark:text-slate-200">原始题号溯源：</span>
              {question.sourceIds.map((sid) => (
                <span
                  key={sid}
                  className="rounded border border-slate-200 bg-slate-50 px-2 py-0.5 font-mono text-xs text-slate-600 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300"
                >
                  {sid}
                </span>
              ))}
            </div>
          </div>

          {/* Direct LLM Ask Links */}
          <div className="mt-5 flex flex-wrap items-center gap-2 border-t border-slate-100 pt-4 dark:border-slate-800">
            <span className="inline-flex items-center gap-1.5 text-sm font-semibold text-slate-800 dark:text-slate-200">
              <MessageSquare className="h-4 w-4 text-slate-500" />
              向大模型提问：
            </span>

            {llmLinks.map((item) => (
              <a
                key={item.name}
                href={item.url}
                target="_blank"
                rel="noopener noreferrer"
                onClick={copyAskPrompt}
                className={`inline-flex items-center gap-1 rounded-lg border px-3 py-1.5 text-xs font-semibold transition sm:text-sm ${item.cls}`}
              >
                <span>{item.name}</span>
                <ExternalLink className="h-3.5 w-3.5 opacity-80" />
              </a>
            ))}

            <button
              type="button"
              onClick={copyAskPrompt}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-medium text-slate-700 transition hover:bg-slate-100 sm:text-sm dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
            >
              {promptCopied ? (
                <>
                  <Check className="h-3.5 w-3.5 text-emerald-600 dark:text-emerald-400" />
                  <span className="text-emerald-700 dark:text-emerald-300">已复制提问词（未自动填入时可直接 Ctrl+V）</span>
                </>
              ) : (
                <>
                  <Copy className="h-3.5 w-3.5" />
                  <span>复制提问词</span>
                </>
              )}
            </button>
          </div>
        </section>

        {/* Answer Content / Self-Test Accordions */}
        {question.hasCard && question.sections.length > 0 ? (
          <section className="space-y-4">
            {mode === 'selftest' && (
              <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-emerald-200 bg-emerald-50/70 px-4 py-3 text-sm text-emerald-900 dark:border-emerald-800/60 dark:bg-emerald-950/30 dark:text-emerald-200">
                <div className="flex items-center gap-2">
                  <Layers className="h-4 w-4 shrink-0" />
                  <span>
                    <strong>自测模式已开启</strong>：请先口述核心思路，再按数字键{' '}
                    <kbd className="rounded border border-emerald-300 bg-white px-1.5 py-0.5 font-mono text-xs dark:border-emerald-700 dark:bg-slate-900">
                      1-{question.sections.length}
                    </kbd>{' '}
                    或{' '}
                    <kbd className="rounded border border-emerald-300 bg-white px-1.5 py-0.5 font-mono text-xs dark:border-emerald-700 dark:bg-slate-900">
                      Space
                    </kbd>{' '}
                    逐段核对。
                  </span>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={revealAll}
                    className="inline-flex items-center gap-1.5 rounded-md border border-emerald-300 bg-white px-3 py-1 text-xs font-medium text-emerald-800 hover:bg-emerald-100 sm:text-sm dark:border-emerald-700 dark:bg-slate-900 dark:text-emerald-200"
                  >
                    <Eye className="h-3.5 w-3.5" />
                    全部展开
                  </button>
                  <button
                    type="button"
                    onClick={collapseAll}
                    className="inline-flex items-center gap-1.5 rounded-md border border-emerald-300 bg-white px-3 py-1 text-xs font-medium text-emerald-800 hover:bg-emerald-100 sm:text-sm dark:border-emerald-700 dark:bg-slate-900 dark:text-emerald-200"
                  >
                    <RotateCcw className="h-3.5 w-3.5" />
                    重置折叠 (R)
                  </button>
                </div>
              </div>
            )}

            {question.sections.map((section) => {
              const isOpen = mode === 'reading' || revealedIndexes.has(section.index)
              return (
                <article
                  key={section.index}
                  className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900"
                >
                  {mode === 'selftest' ? (
                    <button
                      type="button"
                      onClick={() => toggleSection(section.index)}
                      aria-expanded={isOpen}
                      className="flex w-full items-center justify-between px-6 py-4 text-left transition hover:bg-slate-50 dark:hover:bg-slate-800/60"
                    >
                      <div className="flex items-center gap-3">
                        <span className="flex h-6 w-6 items-center justify-center rounded-md bg-slate-100 font-mono text-xs font-semibold text-slate-700 dark:bg-slate-800 dark:text-slate-300">
                          {section.index + 1}
                        </span>
                        <span className="text-base font-semibold text-slate-900 sm:text-[17px] dark:text-slate-100">
                          {section.title}
                        </span>
                      </div>
                      <span className="inline-flex items-center gap-1.5 text-sm text-slate-500 dark:text-slate-400">
                        <span>{isOpen ? '收起' : '点击展开核对'}</span>
                        {isOpen ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
                      </span>
                    </button>
                  ) : (
                    <div className="flex items-center gap-3 border-b border-slate-100 bg-slate-50/80 px-6 py-3.5 dark:border-slate-800 dark:bg-slate-800/40">
                      <span className="flex h-6 w-6 items-center justify-center rounded-md bg-slate-900 font-mono text-xs font-semibold text-white dark:bg-slate-100 dark:text-slate-900">
                        {section.index + 1}
                      </span>
                      <h3 className="text-base font-semibold text-slate-900 sm:text-[17px] dark:text-slate-100">
                        {section.title}
                      </h3>
                    </div>
                  )}

                  {isOpen && (
                    <div className="border-t border-slate-100 px-6 py-5 dark:border-slate-800">
                      <MarkdownView content={section.content} isDark={isDark} />
                    </div>
                  )}
                </article>
              )
            })}
          </section>
        ) : (
          <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
            <div className="flex items-start gap-3.5">
              <Sparkles className="mt-0.5 h-5 w-5 shrink-0 text-amber-500" />
              <div className="flex-1 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-base font-semibold text-slate-900 dark:text-slate-100">
                    考察要点（暂未沉淀本地答案）
                  </h3>
                  <span className="text-xs text-slate-500 sm:text-sm dark:text-slate-400">
                    可点击上方 DeepSeek / 千问 / ChatGPT / Gemini 一键获取参考解析
                  </span>
                </div>

                {question.focus ? (
                  <div className="rounded-lg border border-slate-100 bg-slate-50/80 p-4 text-[15px] leading-7 text-slate-700 dark:border-slate-800 dark:bg-slate-950/60 dark:text-slate-200">
                    <span className="font-semibold text-slate-900 dark:text-slate-100">考查焦点：</span>
                    {question.focus}
                  </div>
                ) : (
                  <p className="text-sm leading-6 text-slate-600 dark:text-slate-300">
                    当前题目尚未附加五段式本地答案卡片，建议先口述核心思路，再点击上方大模型快捷入口核对细节。
                  </p>
                )}
              </div>
            </div>
          </section>
        )}

        {/* Personal Quick Notes */}
        <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <div className="mb-2.5 flex items-center justify-between">
            <label
              htmlFor="personal-note"
              className="text-sm font-semibold text-slate-800 dark:text-slate-200"
            >
              个人速记备注 & 项目实战指标备忘（自动保存至浏览器 localStorage）
            </label>
            {userRecord.updatedAt && (
              <span className="font-mono text-xs text-slate-400">
                最近记录：{userRecord.updatedAt.slice(0, 10)}
              </span>
            )}
          </div>
          <textarea
            id="personal-note"
            rows={4}
            value={userRecord.note}
            onChange={(e) => onChangeNote(e.target.value)}
            placeholder="记录自测卡壳点、自己真实项目的改造指标、线上排障命令或追问应对要点..."
            className="w-full rounded-lg border border-slate-200 bg-slate-50 p-3.5 text-sm leading-6 text-slate-800 placeholder:text-slate-400 focus:border-slate-400 focus:bg-white focus:outline-none dark:border-slate-800 dark:bg-slate-950 dark:text-slate-100 dark:focus:border-slate-600"
          />
        </section>
      </div>
    </main>
  )
}
