import { useQuery } from '@tanstack/react-query'
import { PenSquare, Sparkles } from 'lucide-react'
import { useParams, useSearchParams } from 'react-router'
import { api, must } from '../../api/client'
import { Button } from '../../components/Field'
import { EmptyState, ErrorState, Skeletons } from '../../components/EmptyState'
import { PaperCard } from '../../components/PaperCard'
import { FollowButton, PersonRow } from '../../components/PersonRow'
import { TabPanel, Tabs } from '../../components/Tabs'
import { plural } from '../../lib/format'
import { CommonsFeed } from '../posts/CommonsPage'
import { useCompose } from '../posts/Compose'
import { BackButton } from '../posts/PostPage'

const TABS = [
  { value: 'discussions', label: 'Discussions' },
  { value: 'papers', label: 'Papers' },
  { value: 'people', label: 'People' },
] as const
type Tab = (typeof TABS)[number]['value']

/** Commons pre-filtered to one topic, with Follow, trending state, related papers and people. */
export function TopicPage() {
  const { slug = '' } = useParams()
  const [params, setParams] = useSearchParams()
  const tab = (params.get('tab') as Tab) || 'discussions'
  const compose = useCompose()
  const topic = useQuery({
    queryKey: ['topic', slug],
    queryFn: () => must(api.GET('/api/topics/{slug}', { params: { path: { slug } } })),
  })
  if (topic.isPending)
    return (
      <>
        <BackButton />
        <Skeletons n={4} />
      </>
    )
  if (topic.isError)
    return (
      <>
        <BackButton />
        <ErrorState message={topic.error.message} onRetry={() => topic.refetch()} />
      </>
    )
  const t = topic.data
  return (
    <>
      <BackButton />
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h1 className="type-display">{t.name}</h1>
          <p className="mt-1 flex flex-wrap items-center gap-2 type-meta text-muted">
            {t.school}
            <span>· {plural(t.followers, 'follower')}</span>
            {t.trending && (
              <span
                className="inline-flex items-center gap-1 rounded-md bg-gold-soft px-1.5 py-0.5 type-micro text-gold-text"
                title="Activity this week compared with the four weeks before"
              >
                <Sparkles size={12} aria-hidden /> Trending
                {t.trend_score != null && ` · ${t.trend_score.toFixed(1)}× usual`}
              </span>
            )}
          </p>
        </div>
        <FollowButton kind="topic" id={t.slug} following={t.followed} label={t.name} />
      </div>
      <div className="mt-4">
        <Tabs
          label="Topic"
          value={tab}
          tabs={TABS}
          onChange={(v) => setParams(v === 'discussions' ? {} : { tab: v }, { replace: true })}
        />
      </div>
      <TabPanel value={tab} tabs={TABS}>
        {tab === 'discussions' && (
          <>
            <div className="pt-3">
              <Button
                variant="secondary"
                className="!h-10"
                onClick={() => compose({ topic: { id: t.id, slug: t.slug, name: t.name } })}
              >
                <PenSquare size={18} strokeWidth={1.75} /> Post in {t.name}
              </Button>
            </div>
            <CommonsFeed fixedTopic={t.slug} />
          </>
        )}
        {tab === 'papers' && <TopicPapers slug={t.slug} />}
        {tab === 'people' && <TopicPeople slug={t.slug} />}
      </TabPanel>
    </>
  )
}

function TopicPapers({ slug }: { slug: string }) {
  const q = useQuery({
    queryKey: ['topic', slug, 'papers'],
    queryFn: () => must(api.GET('/api/topics/{slug}/papers', { params: { path: { slug } } })),
  })
  if (q.isPending) return <Skeletons kind="paper" />
  if (q.isError) return <ErrorState message={q.error.message} onRetry={() => q.refetch()} />
  if (!q.data.length) return <EmptyState>No papers on this topic yet.</EmptyState>
  return (
    <>
      {q.data.map((p) => (
        <PaperCard key={p.id} paper={p} />
      ))}
    </>
  )
}

function TopicPeople({ slug }: { slug: string }) {
  const q = useQuery({
    queryKey: ['people', 'topic', slug],
    queryFn: () => must(api.GET('/api/topics/{slug}/people', { params: { path: { slug } } })),
  })
  if (q.isPending) return <Skeletons kind="person" />
  if (q.isError) return <ErrorState message={q.error.message} onRetry={() => q.refetch()} />
  if (!q.data.length) return <EmptyState>No members list this topic yet.</EmptyState>
  return (
    <>
      {q.data.map((p) => (
        <PersonRow key={p.user.id} person={p} />
      ))}
    </>
  )
}
