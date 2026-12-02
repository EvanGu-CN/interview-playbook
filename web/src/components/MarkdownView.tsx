import { useState, type ReactNode } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import hljs from 'highlight.js/lib/core'
import java from 'highlight.js/lib/languages/java'
import python from 'highlight.js/lib/languages/python'
import typescript from 'highlight.js/lib/languages/typescript'
import javascript from 'highlight.js/lib/languages/javascript'
import json from 'highlight.js/lib/languages/json'
import yaml from 'highlight.js/lib/languages/yaml'
import sql from 'highlight.js/lib/languages/sql'
import bash from 'highlight.js/lib/languages/bash'
import xml from 'highlight.js/lib/languages/xml'
import lua from 'highlight.js/lib/languages/lua'
import { Check, Copy } from 'lucide-react'
import { MermaidBlock } from './MermaidBlock'

hljs.registerLanguage('java', java)
hljs.registerLanguage('python', python)
hljs.registerLanguage('py', python)
hljs.registerLanguage('typescript', typescript)
hljs.registerLanguage('ts', typescript)
hljs.registerLanguage('javascript', javascript)
hljs.registerLanguage('js', javascript)
hljs.registerLanguage('json', json)
hljs.registerLanguage('yaml', yaml)
hljs.registerLanguage('yml', yaml)
hljs.registerLanguage('sql', sql)
hljs.registerLanguage('bash', bash)
hljs.registerLanguage('sh', bash)
hljs.registerLanguage('xml', xml)
hljs.registerLanguage('html', xml)
hljs.registerLanguage('lua', lua)

function CodeBlock({
  language,
  code,
  isDark,
}: {
  language: string
  code: string
  isDark: boolean
}) {
  const [copied, setCopied] = useState(false)

  if (language === 'mermaid') {
    return <MermaidBlock code={code} isDark={isDark} />
  }

  let highlightedHtml = ''
  if (language && hljs.getLanguage(language)) {
    highlightedHtml = hljs.highlight(code, { language }).value
  } else {
    highlightedHtml = hljs.highlightAuto(code).value
  }

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(code)
      setCopied(true)
      setTimeout(() => setCopied(false), 1500)
    } catch {
      // Clipboard may be blocked in restricted contexts
    }
  }

  return (
    <div className="my-3 overflow-hidden rounded-lg border border-slate-200 bg-slate-50 dark:border-slate-800 dark:bg-slate-900">
      <div className="flex items-center justify-between border-b border-slate-200 bg-slate-100/80 px-3 py-1.5 text-xs text-slate-500 dark:border-slate-800 dark:bg-slate-800/70 dark:text-slate-400">
        <span className="font-mono uppercase">{language || 'code'}</span>
        <button
          type="button"
          onClick={handleCopy}
          className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-slate-600 hover:bg-slate-200 dark:text-slate-300 dark:hover:bg-slate-700"
        >
          {copied ? <Check className="h-3.5 w-3.5 text-emerald-500" /> : <Copy className="h-3.5 w-3.5" />}
          <span>{copied ? '已复制' : '复制'}</span>
        </button>
      </div>
      <pre className="overflow-x-auto p-4 text-sm leading-6">
        <code
          className="hljs font-mono"
          dangerouslySetInnerHTML={{ __html: highlightedHtml }}
        />
      </pre>
    </div>
  )
}

function highlightTodoText(children: ReactNode): ReactNode {
  if (typeof children === 'string') {
    const parts = children.split(/(\[TODO:[^\]]+\])/g)
    if (parts.length === 1) return children
    return parts.map((part, idx) =>
      part.startsWith('[TODO:') ? (
        <span
          key={idx}
          className="inline-flex items-center rounded border border-amber-300 bg-amber-50 px-2 py-0.5 font-mono text-xs font-medium text-amber-800 sm:text-[13px] dark:border-amber-700/70 dark:bg-amber-950/50 dark:text-amber-200"
        >
          {part}
        </span>
      ) : (
        part
      ),
    )
  }
  if (Array.isArray(children)) {
    return children.map((child, idx) => <span key={idx}>{highlightTodoText(child)}</span>)
  }
  return children
}

interface MarkdownViewProps {
  content: string
  isDark: boolean
}

export function MarkdownView({ content, isDark }: MarkdownViewProps) {
  return (
    <div className="space-y-3.5 text-[15.5px] leading-8 text-slate-700 sm:text-base dark:text-slate-300">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          h3: ({ children }) => (
            <h3 className="mt-5 text-base font-bold text-slate-900 sm:text-[17px] dark:text-slate-100">
              {children}
            </h3>
          ),
          p: ({ children }) => <p className="leading-8">{highlightTodoText(children)}</p>,
          ul: ({ children }) => <ul className="list-disc space-y-2 pl-5">{children}</ul>,
          ol: ({ children }) => <ol className="list-decimal space-y-2 pl-5">{children}</ol>,
          li: ({ children }) => <li className="leading-8">{highlightTodoText(children)}</li>,
          strong: ({ children }) => (
            <strong className="font-semibold text-slate-900 dark:text-slate-100">{children}</strong>
          ),
          blockquote: ({ children }) => (
            <blockquote className="border-l-2 border-slate-300 pl-3.5 text-slate-600 dark:border-slate-700 dark:text-slate-400">
              {children}
            </blockquote>
          ),
          table: ({ children }) => (
            <div className="my-3.5 overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-800">
              <table className="w-full border-collapse text-left text-sm leading-6">{children}</table>
            </div>
          ),
          thead: ({ children }) => (
            <thead className="bg-slate-100 text-slate-700 dark:bg-slate-800/80 dark:text-slate-200">
              {children}
            </thead>
          ),
          th: ({ children }) => (
            <th className="border-b border-slate-200 px-3.5 py-2.5 font-semibold dark:border-slate-700">
              {children}
            </th>
          ),
          td: ({ children }) => (
            <td className="border-b border-slate-100 px-3.5 py-2.5 align-top dark:border-slate-800/80">
              {highlightTodoText(children)}
            </td>
          ),
          code: ({ className, children }) => {
            const match = /language-([a-zA-Z0-9_-]+)/.exec(className || '')
            const raw = String(children).replace(/\n$/, '')
            const isBlock = Boolean(match) || raw.includes('\n')
            if (isBlock) {
              return <CodeBlock language={(match?.[1] || '').toLowerCase()} code={raw} isDark={isDark} />
            }
            if (raw.startsWith('[TODO:')) {
              return (
                <span className="inline-flex items-center rounded border border-amber-300 bg-amber-50 px-2 py-0.5 font-mono text-xs font-medium text-amber-800 sm:text-[13px] dark:border-amber-700/70 dark:bg-amber-950/50 dark:text-amber-200">
                  {raw}
                </span>
              )
            }
            return (
              <code className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[13.5px] text-slate-800 dark:bg-slate-800 dark:text-slate-200">
                {children}
              </code>
            )
          },
        }}
      >
        {content}
      </ReactMarkdown>
    </div>
  )
}
