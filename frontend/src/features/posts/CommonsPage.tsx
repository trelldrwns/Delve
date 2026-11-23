import { ChevronDown } from 'lucide-react'
import { useState } from 'react'
import { useSearchParams } from 'react-router'
import type { PostOut } from '../../api/types'
import { Button } from '../../components/Field'
import { EmptyState } from '../../components/EmptyState'
import { InfiniteList } from '../../components/InfiniteList'
import { PostItem } from '../../components/PostItem'
import { Sheet } from '../../components/Sheet'
import { Pills, Tabs } from '../../components/Tabs'
import { SCHOOLS } from '../people/schools'
import { useCommons, useTopics, type CommonsParams } from './hooks'

const SORTS = [
  { value: 'hot', label: 'Hot' },
  { value: 'new', label: 'New' },
  { value: 'top', label: 'Top' },
  { value: 'unanswered', label: 'Unanswered' },
] as const
const WINDOWS = [
  { value: '7d', label: 'This week' },
  { value: '30d', label: 'This month' },
  { value: 'all', label: 'All time' },
] as const
const TYPES = [
  { value: 'discussion', label: 'Discussions' },
  { value: 'question', label: 'Questions' },
  { value: 'paper_share', label: 'Paper shares' },
] as const

type Sort = (typeof SORTS)[number]['value']
type Window = (typeof WINDOWS)[number]['value']
type PType = (typeof TYPES)[number]['value']
type Picker = 'school' | 'topic' | 'type' | null

/** The forum of every post: Hot / New / Top / Unanswered, filtered by school, topic, type.
 * `fixedTopic` turns it into a topic page's Discussions tab. State lives in the URL. */
export function CommonsFeed({ fixedTopic }: { fixedTopic?: string }) {
  const [params, setParams] = useSearchParams()
  const [picker, setPicker] = useState<Picker>(null)
  const topics = useTopics()
  const sort = (params.get('sort') as Sort) || 'hot'
  const window = (params.get('window') as Window) || '7d'
  const school = params.get('school') || undefined
  const topic = fixedTopic ?? (params.get('topic') || undefined)
  const type = (params.get('type') as PType) || undefined
  const query: Omit<CommonsParams, 'cursor'> = { sort, window, school, topic, type }
  const feed = useCommons(query)

  const set = (k: string, v?: string) => {
    const next = new URLSearchParams(params)
    if (v) next.set(k, v)
    else next.delete(k)
    setParams(next, { replace: true })
    setPicker(null)
  }
  const reset = () => {
    const next = new URLSearchParams(params)
    for (const k of ['school', 'topic', 'type']) next.delete(k)
    setParams(next, { replace: true })
  }

  const schoolName = SCHOOLS.find((s) => s.slug === school)?.short
  const topicName = topics.data?.find((t) => t.slug === topic)?.name
  const typeName = TYPES.find((t) => t.value === type)?.label
  const chip = (label: string, active: string | undefined, p: Picker) => (
    <button
      type="button"
      onClick={() => setPicker(p)}
      className={`inline-flex h-9 shrink-0 items-center gap-1 rounded-lg px-3 type-meta font-medium ${
        active ? 'bg-gold-soft text-gold-text' : 'border border-hairline text-muted'
      }`}
    >
      {active ?? label} <ChevronDown size={14} aria-hidden />
    </button>
  )

  const options =
    picker === 'school'
      ? SCHOOLS.map((s) => ({ value: s.slug, label: s.name }))
      : picker === 'topic'
        ? (topics.data ?? []).map((t) => ({ value: t.slug, label: t.name }))
        : TYPES.map((t) => ({ value: t.value, label: t.label }))
  const current = picker === 'school' ? school : picker === 'topic' ? topic : type

  return (
    <>
      <Tabs
        label="Sort"
        value={sort}
        tabs={SORTS}
        onChange={(v) => set('sort', v === 'hot' ? undefined : v)}
      />
      <div className="flex gap-2 overflow-x-auto py-3">
        {chip('School', schoolName, 'school')}
        {!fixedTopic && chip('Topic', topicName, 'topic')}
        {chip('Type', typeName, 'type')}
      </div>
      {sort === 'top' && (
        <div className="-mt-3">
          <Pills
            label="Time window"
            value={window}
            tabs={WINDOWS}
            onChange={(v) => set('window', v === '7d' ? undefined : v)}
          />
        </div>
      )}
      <InfiniteList<PostOut>
        key={JSON.stringify(query)}
        query={feed}
        rowKey={(p) => p.id}
        render={(p) => <PostItem post={p} />}
        empty={
          <EmptyState
            action={
              (school || type || (!fixedTopic && topic)) && (
                <Button onClick={reset}>Reset filters</Button>
              )
            }
          >
            {sort === 'unanswered'
              ? 'Every question here has an answer.'
              : 'No posts match these filters.'}
          </EmptyState>
        }
      />
      <Sheet
        open={picker !== null}
        onClose={() => setPicker(null)}
        title={picker === 'school' ? 'School' : picker === 'topic' ? 'Topic' : 'Type'}
      >
        <ul>
          <li>
            <button
              type="button"
              onClick={() => picker && set(picker, undefined)}
              className={`h-12 w-full text-left type-body ${!current ? 'font-semibold' : 'text-muted'}`}
            >
              Any
            </button>
          </li>
          {options.map((o) => (
            <li key={o.value}>
              <button
                type="button"
                onClick={() => picker && set(picker, o.value)}
                aria-pressed={current === o.value}
                className={`h-12 w-full text-left type-body ${current === o.value ? 'font-semibold text-gold-text' : ''}`}
              >
                {o.label}
              </button>
            </li>
          ))}
        </ul>
      </Sheet>
    </>
  )
}

export function CommonsPage() {
  return (
    <>
      <h1 className="pb-1 pt-4 type-title">Commons</h1>
      <CommonsFeed />
    </>
  )
}
