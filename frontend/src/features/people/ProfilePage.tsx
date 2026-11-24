import { Link as LinkIcon, Lock, Settings } from 'lucide-react'
import { useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router'
import type { PostOut, ProfileOut, ReplyOut } from '../../api/types'
import { Avatar, RoleBadge } from '../../components/Avatar'
import { Button, TextField } from '../../components/Field'
import { EmptyState, ErrorState, Skeletons } from '../../components/EmptyState'
import { InfiniteList } from '../../components/InfiniteList'
import { Markdown } from '../../components/Markdown'
import { FollowButton } from '../../components/PersonRow'
import { SuggestedPeople } from '../../components/SuggestedPeople'
import { PostItem } from '../../components/PostItem'
import { Sheet } from '../../components/Sheet'
import { TabPanel, Tabs } from '../../components/Tabs'
import { compact, plural, relTime } from '../../lib/format'
import {
  useProfile,
  useUpdateProfile,
  useUserCollections,
  useUserPosts,
  useUserReplies,
} from './hooks'
import { SCHOOLS } from './schools'

const TABS = [
  { value: 'posts', label: 'Posts' },
  { value: 'replies', label: 'Replies' },
  { value: 'library', label: 'Library' },
  { value: 'about', label: 'About' },
] as const
type Tab = (typeof TABS)[number]['value']

export function ProfilePage() {
  const { handle = '' } = useParams()
  const q = useProfile(handle)
  const [params, setParams] = useSearchParams()
  const tab = (params.get('tab') as Tab) || 'posts'
  const [editing, setEditing] = useState(false)

  if (q.isPending)
    return (
      <div className="pt-6">
        <div className="skeleton size-16 rounded-full" />
        <Skeletons n={3} />
      </div>
    )
  if (q.isError) return <ErrorState message={q.error.message} onRetry={() => q.refetch()} />
  const p = q.data
  const u = p.user

  return (
    <>
      <header className="pt-6">
        <div className="flex items-start justify-between gap-4">
          <div className="min-w-0">
            <h1 className="flex flex-wrap items-center gap-2 type-display">
              {u.name} <RoleBadge role={u.role} />
            </h1>
            <p className="type-body text-muted">@{u.handle}</p>
            {u.school && <p className="mt-1 type-meta text-muted">{u.school}</p>}
          </div>
          <Avatar name={u.name} url={u.avatar_url} size="lg" />
        </div>
        {p.bio && <p className="mt-3 type-body">{p.bio}</p>}
        <p className="mt-3 type-meta text-muted tabular">
          <b className="font-semibold text-text">{compact(p.followers)}</b> followers ·{' '}
          <b className="font-semibold text-text">{compact(p.following)}</b> following
        </p>
        <div className="mt-4 flex gap-2">
          {p.is_me ? (
            <>
              <Button variant="secondary" className="!h-10 flex-1" onClick={() => setEditing(true)}>
                Edit profile
              </Button>
              <Link
                to="/settings"
                aria-label="Settings"
                className="grid h-10 w-12 place-items-center rounded-xl border border-hairline text-muted"
              >
                <Settings size={18} strokeWidth={1.75} />
              </Link>
            </>
          ) : (
            <FollowButton kind="user" id={u.handle} following={p.is_following} label={u.name} />
          )}
        </div>
      </header>
      {p.is_me && <SuggestedPeople />}
      <div className="mt-4">
        <Tabs
          label="Profile"
          value={tab}
          tabs={TABS}
          onChange={(t) => setParams(t === 'posts' ? {} : { tab: t }, { replace: true })}
        />
      </div>
      <TabPanel value={tab} tabs={TABS}>
        {tab === 'posts' && <ProfilePosts handle={u.handle} />}
        {tab === 'replies' && <ProfileReplies handle={u.handle} />}
        {tab === 'library' && <ProfileLibrary handle={u.handle} isMe={p.is_me} />}
        {tab === 'about' && <About p={p} />}
      </TabPanel>
      {p.is_me && <EditProfile p={p} open={editing} onClose={() => setEditing(false)} />}
    </>
  )
}

function ProfilePosts({ handle }: { handle: string }) {
  const q = useUserPosts(handle)
  return (
    <InfiniteList<PostOut>
      query={q}
      rowKey={(p) => p.id}
      render={(p) => <PostItem post={p} />}
      empty={<EmptyState>No posts yet.</EmptyState>}
    />
  )
}

function ProfileReplies({ handle }: { handle: string }) {
  const q = useUserReplies(handle)
  return (
    <InfiniteList<ReplyOut>
      query={q}
      rowKey={(r) => r.id}
      render={(r) => (
        <Link to={`/post/${r.post_id}`} className="block border-b border-hairline py-4">
          <p className="truncate type-meta text-muted">
            Replying to <span className="text-text">{r.post_title}</span> · {relTime(r.created_at)}
          </p>
          <div className="mt-1">
            <Markdown clamp>{r.body}</Markdown>
          </div>
        </Link>
      )}
      empty={<EmptyState>No replies yet.</EmptyState>}
    />
  )
}

function ProfileLibrary({ handle, isMe }: { handle: string; isMe: boolean }) {
  const q = useUserCollections(handle)
  if (q.isPending) return <Skeletons n={3} kind="person" />
  if (q.isError) return <ErrorState message={q.error.message} onRetry={() => q.refetch()} />
  if (!q.data.length)
    return (
      <EmptyState>
        {isMe ? 'Your collections show here. Private ones only to you.' : 'No public collections.'}
      </EmptyState>
    )
  return (
    <ul>
      {q.data.map((c) => (
        <li key={c.id}>
          <Link
            to={`/library/c/${c.id}`}
            className="flex items-center justify-between border-b border-hairline py-4"
          >
            <div className="min-w-0">
              <p className="truncate type-body font-medium">{c.name}</p>
              <p className="type-meta text-muted">{plural(c.item_count, 'paper')}</p>
            </div>
            {c.is_private && <Lock size={16} className="text-muted" aria-label="Private" />}
          </Link>
        </li>
      ))}
    </ul>
  )
}

function About({ p }: { p: ProfileOut }) {
  return (
    <div className="space-y-6 py-4">
      {p.interests_text && (
        <section>
          <h2 className="type-micro text-muted">Interests</h2>
          <p className="mt-1 type-body">{p.interests_text}</p>
        </section>
      )}
      {p.topics.length > 0 && (
        <section>
          <h2 className="type-micro text-muted">Topics</h2>
          <div className="mt-2 flex flex-wrap gap-2">
            {p.topics.map((t) => (
              <Link
                key={t.id}
                to={`/topic/${t.slug}`}
                className="rounded-lg border border-hairline px-3 py-1.5 type-meta"
              >
                {t.name}
              </Link>
            ))}
          </div>
        </section>
      )}
      {p.links.length > 0 && (
        <section>
          <h2 className="type-micro text-muted">Links</h2>
          <ul className="mt-1">
            {p.links.map((l) => (
              <li key={l}>
                <a
                  href={l}
                  target="_blank"
                  rel="noopener noreferrer nofollow me"
                  className="inline-flex h-10 items-center gap-1.5 type-body text-gold-text underline"
                >
                  <LinkIcon size={14} aria-hidden /> {l.replace(/^https?:\/\//, '')}
                </a>
              </li>
            ))}
          </ul>
        </section>
      )}
      {!p.interests_text && !p.topics.length && !p.links.length && (
        <EmptyState>Nothing here yet.</EmptyState>
      )}
    </div>
  )
}

function EditProfile({ p, open, onClose }: { p: ProfileOut; open: boolean; onClose: () => void }) {
  const [name, setName] = useState(p.user.name)
  const [bio, setBio] = useState(p.bio ?? '')
  const [interests, setInterests] = useState(p.interests_text ?? '')
  const [links, setLinks] = useState(p.links.join('\n'))
  const [school, setSchool] = useState(p.school_slug ?? '')
  const update = useUpdateProfile()
  return (
    <Sheet
      open={open}
      onClose={onClose}
      title="Edit profile"
      footer={
        <div className="flex items-center justify-between gap-3">
          <p className="min-w-0 truncate type-meta text-danger">{update.error?.message}</p>
          <Button
            loading={update.isPending}
            onClick={() =>
              update.mutate(
                {
                  name: name.trim(),
                  bio: bio.trim() || null,
                  interests_text: interests.trim() || null,
                  links: links
                    .split('\n')
                    .map((l) => l.trim())
                    .filter(Boolean)
                    .slice(0, 5),
                  school_slug: school || null,
                },
                { onSuccess: onClose },
              )
            }
          >
            Save
          </Button>
        </div>
      }
    >
      <div className="space-y-4">
        <TextField
          label="Name"
          value={name}
          maxLength={80}
          onChange={(e) => setName(e.target.value)}
          data-autofocus
        />
        <label className="block space-y-1.5">
          <span className="block type-meta font-medium text-muted">School</span>
          <select
            value={school}
            onChange={(e) => setSchool(e.target.value)}
            className="h-12 w-full rounded-xl bg-surface-2 px-3 text-[16px]"
          >
            {SCHOOLS.map((s) => (
              <option key={s.slug} value={s.slug}>
                {s.name}
              </option>
            ))}
          </select>
        </label>
        {(
          [
            ['Bio', bio, setBio, 500],
            ['Interests', interests, setInterests, 500],
            ['Links (one per line, up to 5)', links, setLinks, 1200],
          ] as const
        ).map(([label, value, set, max]) => (
          <label key={label} className="block space-y-1.5">
            <span className="block type-meta font-medium text-muted">{label}</span>
            <textarea
              value={value}
              maxLength={max}
              rows={3}
              onChange={(e) => set(e.target.value)}
              className="w-full resize-none rounded-xl bg-surface-2 px-4 py-3 text-[16px]"
            />
          </label>
        ))}
      </div>
    </Sheet>
  )
}
