import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import YAML from 'yaml'

const __filename = fileURLToPath(import.meta.url)
const __dirname = path.dirname(__filename)
const WEB_ROOT = path.resolve(__dirname, '..')
const REPO_ROOT = path.resolve(WEB_ROOT, '..')

const POOL_PATH = path.join(REPO_ROOT, 'index', 'canonical_pool.json')
const PROFILE_PATH = path.join(REPO_ROOT, 'pipeline', 'config', 'profile.yaml')
const KB_DIR = path.join(REPO_ROOT, 'knowledge-base')
const OUTPUT_PATH = path.join(WEB_ROOT, 'public', 'data', 'study-data.json')

const PRIORITY_RANK = { P0: 0, P1: 1, P2: 2 }

function walkMarkdownFiles(dir) {
  if (!fs.existsSync(dir)) return []
  const out = []
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const fullPath = path.join(dir, entry.name)
    if (entry.isDirectory()) {
      out.push(...walkMarkdownFiles(fullPath))
    } else if (
      entry.isFile() &&
      entry.name.endsWith('.md') &&
      entry.name !== 'README.md' &&
      entry.name !== 'TEMPLATE.md'
    ) {
      out.push(fullPath)
    }
  }
  return out.sort()
}

function parseFrontmatterCard(rawText, filePath) {
  const normalized = rawText.replace(/\r\n/g, '\n')
  const match = normalized.match(/^---\n([\s\S]*?)\n---\n([\s\S]*)$/)
  if (!match) {
    throw new Error(`Invalid YAML frontmatter in card: ${filePath}`)
  }
  const meta = YAML.parse(match[1]) || {}
  const body = match[2].trim()
  return { meta, body }
}

/**
 * Fence-aware H2 splitter: tracks ``` and ~~~ code fences so `#` comments
 * inside code snippets are never treated as Markdown section headings.
 */
function splitH2Sections(markdownBody) {
  const lines = markdownBody.split('\n')
  const sections = []
  let currentTitle = null
  let currentLines = []
  let activeFence = null

  for (const line of lines) {
    const fenceMatch = line.match(/^\s*(```+|~~~+)/)
    if (fenceMatch) {
      const marker = fenceMatch[1][0]
      if (!activeFence) {
        activeFence = marker
      } else if (activeFence === marker) {
        activeFence = null
      }
    }

    if (!activeFence) {
      const h2Match = line.match(/^##\s+(.+?)\s*$/)
      if (h2Match) {
        if (currentTitle !== null) {
          sections.push({
            index: sections.length,
            title: currentTitle,
            content: currentLines.join('\n').trim(),
          })
        }
        currentTitle = h2Match[1]
        currentLines = []
        continue
      }
    }

    if (currentTitle !== null) {
      currentLines.push(line)
    }
  }

  if (currentTitle !== null) {
    sections.push({
      index: sections.length,
      title: currentTitle,
      content: currentLines.join('\n').trim(),
    })
  }

  return sections
}

function uniqueStrings(list) {
  const seen = new Set()
  const result = []
  for (const item of list) {
    const s = String(item || '').trim()
    if (s && !seen.has(s)) {
      seen.add(s)
      result.push(s)
    }
  }
  return result
}

function main() {
  const profileRaw = fs.existsSync(PROFILE_PATH)
    ? YAML.parse(fs.readFileSync(PROFILE_PATH, 'utf8'))
    : {}
  const tracksCfg = profileRaw?.tracks || {}
  const tracks = Object.entries(tracksCfg)
    .filter(([id]) => id !== 'skip')
    .map(([id, cfg]) => ({
      id,
      name: cfg?.name || id,
      description: cfg?.description || '',
    }))

  const poolRaw = fs.existsSync(POOL_PATH)
    ? JSON.parse(fs.readFileSync(POOL_PATH, 'utf8'))
    : { meta: {}, items: [] }

  const cardsById = new Map()
  for (const mdPath of walkMarkdownFiles(KB_DIR)) {
    const raw = fs.readFileSync(mdPath, 'utf8')
    const { meta, body } = parseFrontmatterCard(raw, mdPath)
    const id = String(meta.id || path.basename(mdPath, '.md')).trim()
    const relPath = path.relative(REPO_ROOT, mdPath).replace(/\\/g, '/')
    cardsById.set(id, {
      id,
      meta,
      body,
      sections: splitH2Sections(body),
      cardPath: relPath,
    })
  }

  const mergedQuestions = []
  const seenIds = new Set()

  for (const item of poolRaw.items || []) {
    const id = String(item.id)
    seenIds.add(id)
    const card = cardsById.get(id)
    const meta = card?.meta || {}

    const title = String(meta.title || item.canonical_question || id)
    const variants = uniqueStrings([...(meta.variants || []), ...(item.variants || [])]).filter(
      (v) => v !== title,
    )
    const sourceIds = uniqueStrings([...(meta.source_ids || []), ...(item.source_ids || [id])])
    const tags = uniqueStrings([...(meta.tags || []), ...(item.tags || [])])

    mergedQuestions.push({
      id,
      title,
      track: String(meta.track || item.track || '05-coding-system-design'),
      priority: String(meta.priority || item.priority || 'P2'),
      seniority: String(item.seniority || 'senior'),
      valueScore: Number(item.value_score || 0),
      tags,
      frequency: Math.max(Number(meta.frequency || 0), Number(item.frequency || 1)),
      sourceIds,
      variants,
      collections: (item.collections || []).map((c) => c.title || c.id).filter(Boolean),
      focus: String(item.focus || ''),
      keepReason: String(item.keep_reason || ''),
      updatedAt: String(meta.updated_at || item.updated_at || ''),
      hasCard: Boolean(card),
      cardPath: card?.cardPath || null,
      cardBody: card?.body || '',
      sections: card?.sections || [],
    })
  }

  // Include standalone knowledge cards not yet present in canonical_pool.json
  for (const [id, card] of cardsById.entries()) {
    if (seenIds.has(id)) continue
    const meta = card.meta
    const title = String(meta.title || id)
    mergedQuestions.push({
      id,
      title,
      track: String(meta.track || '05-coding-system-design'),
      priority: String(meta.priority || 'P1'),
      seniority: 'senior',
      tags: uniqueStrings(meta.tags || []),
      frequency: Number(meta.frequency || 1),
      sourceIds: uniqueStrings(meta.source_ids || [id]),
      variants: uniqueStrings(meta.variants || []).filter((v) => v !== title),
      collections: [],
      focus: '',
      keepReason: '知识库独立沉淀卡片',
      updatedAt: String(meta.updated_at || ''),
      hasCard: true,
      cardPath: card.cardPath,
      cardBody: card.body,
      sections: card.sections,
    })
  }

  mergedQuestions.sort((a, b) => {
    const pDiff = (PRIORITY_RANK[a.priority] ?? 9) - (PRIORITY_RANK[b.priority] ?? 9)
    if (pDiff !== 0) return pDiff
    const vDiff = (b.valueScore ?? 0) - (a.valueScore ?? 0)
    if (vDiff !== 0) return vDiff
    if (b.frequency !== a.frequency) return b.frequency - a.frequency
    return a.id.localeCompare(b.id)
  })

  const payload = {
    generatedAt: new Date().toISOString(),
    positioning: profileRaw?.profile?.positioning || '',
    totalQuestions: mergedQuestions.length,
    cardCount: mergedQuestions.filter((q) => q.hasCard).length,
    tracks,
    questions: mergedQuestions,
  }

  fs.mkdirSync(path.dirname(OUTPUT_PATH), { recursive: true })
  fs.writeFileSync(OUTPUT_PATH, JSON.stringify(payload, null, 2) + '\n', 'utf8')
  console.log(
    `[sync-data] synced ${payload.totalQuestions} questions (${payload.cardCount} with cards) -> ${path.relative(WEB_ROOT, OUTPUT_PATH)}`,
  )
}

main()
