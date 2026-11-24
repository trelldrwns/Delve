import { Link, useSearchParams } from 'react-router'
import type { PostOut } from '../../api/types'
import { EmptyState } from '../../components/EmptyState'
import { InfiniteList } from '../../components/InfiniteList'
import { PostItem } from '../../components/PostItem'
import { SuggestedPeople } from '../../components/SuggestedPeople'
import { TabPanel, Tabs } from '../../components/Tabs'
import { useFeed } from './hooks'

const TABS = [
  { value: 'foryou', label: 'For you' },
  { value: 'following', label: 'Following' },
] as const

export function HomePage() {
  const [params, setParams] = useSearchParams()
  const tab = params.get('tab') === 'following' ? 'following' : 'foryou'
  const feed = useFeed(tab)
  return (
    <>
      <h1 className="sr-only">Home</h1>
      <div className="sticky top-[calc(env(safe-area-inset-top)+56px)] z-20 -mx-4 bg-bg px-4 md:-mx-6 md:px-6 lg:-mx-8 lg:px-8">
        <Tabs
          label="Feed"
          value={tab}
          tabs={TABS}
          onChange={(t) => setParams(t === 'foryou' ? {} : { tab: t }, { replace: true })}
        />
      </div>
      <TabPanel value={tab} tabs={TABS}>
        <InfiniteList<PostOut>
          key={tab}
          query={feed}
          rowKey={(p) => p.id}
          render={(p) => <PostItem post={p} />}
          empty={
            <>
              <EmptyState
                action={
                  <Link
                    to="/commons"
                    className="inline-grid h-11 place-items-center rounded-xl bg-gold px-5 type-meta font-semibold text-on-gold"
                  >
                    Browse the Commons
                  </Link>
                }
              >
                {tab === 'following'
                  ? 'Follow a few people to fill this.'
                  : 'Follow a few people or topics to fill this.'}
              </EmptyState>
              <SuggestedPeople limit={5} title="People to follow" />
            </>
          }
        />
      </TabPanel>
    </>
  )
}
