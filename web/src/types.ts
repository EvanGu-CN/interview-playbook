export type Priority = 'P0' | 'P1' | 'P2'
export type MasteryStatus = 'unstarted' | 'learning' | 'mastered'
export type StudyMode = 'reading' | 'selftest'
export type SortMode = 'priority' | 'frequency'
export type CardFilter = 'all' | 'has_card' | 'no_card'

export interface CardSection {
  index: number
  title: string
  content: string
}

export interface TrackInfo {
  id: string
  name: string
  description: string
}

export interface QuestionRecord {
  id: string
  title: string
  track: string
  priority: Priority
  seniority: string
  valueScore?: number
  tags: string[]
  frequency: number
  sourceIds: string[]
  variants: string[]
  collections: string[]
  focus: string
  keepReason: string
  updatedAt: string
  hasCard: boolean
  cardPath: string | null
  cardBody: string
  sections: CardSection[]
}

export interface StudyDataset {
  generatedAt: string
  positioning: string
  totalQuestions: number
  cardCount: number
  tracks: TrackInfo[]
  questions: QuestionRecord[]
}

export interface QuestionUserRecord {
  status: MasteryStatus
  starred: boolean
  note: string
  updatedAt: string
}

export type ProgressMap = Record<string, QuestionUserRecord>

export interface ProgressBackupPayload {
  version: 1
  exportedAt: string
  records: ProgressMap
}

export interface FilterState {
  search: string
  track: string
  priority: 'ALL' | Priority
  status: 'all' | MasteryStatus
  cardFilter: CardFilter
  starredOnly: boolean
  sortBy: SortMode
}
