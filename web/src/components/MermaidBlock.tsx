import { useEffect, useId, useState } from 'react'

interface MermaidBlockProps {
  code: string
  isDark: boolean
}

export function MermaidBlock({ code, isDark }: MermaidBlockProps) {
  const rawId = useId()
  const safeId = `mermaid-${rawId.replace(/[^a-zA-Z0-9_-]/g, '')}`
  const [svg, setSvg] = useState<string>('')
  const [error, setError] = useState<string>('')

  useEffect(() => {
    let cancelled = false

    async function renderDiagram() {
      try {
        const mermaidMod = await import('mermaid')
        const mermaid = mermaidMod.default
        mermaid.initialize({
          startOnLoad: false,
          theme: isDark ? 'dark' : 'default',
          securityLevel: 'loose',
          htmlLabels: false,
          fontFamily: 'inherit',
          flowchart: {
            useMaxWidth: true,
            padding: 14,
          },
        })
        const { svg: renderedSvg } = await mermaid.render(`${safeId}-${isDark ? 'd' : 'l'}`, code)
        if (!cancelled) {
          setSvg(renderedSvg)
          setError('')
        }
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : 'Mermaid render failed')
        }
      }
    }

    renderDiagram()
    return () => {
      cancelled = true
    }
  }, [code, isDark, safeId])

  if (error) {
    return (
      <div className="my-4 rounded-lg border border-amber-300 bg-amber-50 p-3 text-xs text-amber-900 dark:border-amber-700/60 dark:bg-amber-950/30 dark:text-amber-200">
        <div className="mb-1.5 font-semibold">Mermaid 图表渲染降级（源码展示）</div>
        <pre className="overflow-x-auto font-mono text-xs">{code}</pre>
      </div>
    )
  }

  return (
    <div className="my-4 overflow-x-auto rounded-lg border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900/70">
      {svg ? (
        <div
          className="flex justify-center [&_svg]:max-w-full"
          dangerouslySetInnerHTML={{ __html: svg }}
        />
      ) : (
        <div className="py-6 text-center text-xs text-slate-400">正在渲染流程图...</div>
      )}
    </div>
  )
}
