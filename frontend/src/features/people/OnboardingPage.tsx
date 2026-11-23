import { Check } from 'lucide-react'
import { AnimatePresence, motion } from 'motion/react'
import { useMemo, useState } from 'react'
import { Navigate, useNavigate } from 'react-router'
import { Avatar } from '../../components/Avatar'
import { Button } from '../../components/Field'
import { ErrorState, Skeletons } from '../../components/EmptyState'
import { Wordmark } from '../../components/Header'
import { TopicChip } from '../../components/TopicChip'
import { dur, ease } from '../../design/motion'
import { useMe } from '../auth/useAuth'
import { useTopics } from '../posts/hooks'
import { useOnboard, useSuggestions } from './hooks'
import { SCHOOLS } from './schools'

type Role = 'student' | 'faculty' | 'researcher'
const ROLES: { value: Role; label: string; hint: string }[] = [
  { value: 'student', label: 'Student', hint: 'Undergraduate or postgraduate' },
  { value: 'faculty', label: 'Faculty', hint: 'Teaching and supervising' },
  { value: 'researcher', label: 'Researcher', hint: 'Research staff or PhD' },
]

function Row({
  on,
  onClick,
  title,
  hint,
}: {
  on: boolean
  onClick: () => void
  title: string
  hint?: string
}) {
  return (
    <motion.button
      type="button"
      whileTap={{ scale: 0.98 }}
      aria-pressed={on}
      onClick={onClick}
      className={`flex min-h-16 w-full items-center justify-between gap-3 rounded-2xl border px-4 py-3 text-left ${
        on ? 'border-gold bg-gold-soft' : 'border-hairline'
      }`}
    >
      <span>
        <span className="block type-body font-medium">{title}</span>
        {hint && <span className="block type-meta text-muted">{hint}</span>}
      </span>
      {on && <Check size={20} className="shrink-0 text-gold-text" aria-hidden />}
    </motion.button>
  )
}

/** Role -> School -> Interests -> Follow suggestions. Skippable after the school step; what it
 * collects seeds cold-start recommendations. */
export function OnboardingPage() {
  const { data: me } = useMe()
  const navigate = useNavigate()
  const topics = useTopics()
  const onboard = useOnboard()
  const [step, setStep] = useState(0)
  const [role, setRole] = useState<Role>((me?.role as Role) ?? 'student')
  const [school, setSchool] = useState<string | null>(null)
  const [picked, setPicked] = useState<string[]>([])
  const [text, setText] = useState('')
  const [search, setSearch] = useState('')
  const [people, setPeople] = useState<Set<string>>(new Set())
  const [followTopics, setFollowTopics] = useState<Set<string> | null>(null)
  const suggestions = useSuggestions(picked, step === 3)

  const grouped = useMemo(() => {
    const q = search.trim().toLowerCase()
    const all = (topics.data ?? []).filter((t) => !q || t.name.toLowerCase().includes(q))
    // the member's own school first
    return [...SCHOOLS]
      .sort((a, b) => Number(b.slug === school) - Number(a.slug === school))
      .map((s) => ({ school: s, topics: all.filter((t) => t.school_slug === s.slug) }))
      .filter((g) => g.topics.length)
  }, [topics.data, search, school])

  if (me?.onboarded_at && !onboard.isPending && !onboard.isSuccess)
    return <Navigate to="/" replace />

  const finish = () =>
    onboard.mutate(
      {
        role,
        school_slug: school,
        topic_ids: picked,
        interests_text: text.trim() || null,
        follow_user_ids: [...people],
        follow_topic_ids: [...(followTopics ?? new Set(picked))],
      },
      { onSuccess: () => navigate('/', { replace: true }) },
    )
  const toggle = <T,>(set: Set<T>, v: T) => {
    const next = new Set(set)
    if (next.has(v)) next.delete(v)
    else next.add(v)
    return next
  }

  const steps = [
    {
      title: 'What do you do at Chanakya?',
      body: (
        <div className="space-y-2">
          {ROLES.map((r) => (
            <Row
              key={r.value}
              on={role === r.value}
              onClick={() => setRole(r.value)}
              title={r.label}
              hint={r.hint}
            />
          ))}
        </div>
      ),
      next: true,
    },
    {
      title: 'Which school are you in?',
      body: (
        <div className="space-y-2">
          {SCHOOLS.map((s) => (
            <Row
              key={s.slug}
              on={school === s.slug}
              onClick={() => setSchool(s.slug)}
              title={s.name}
            />
          ))}
        </div>
      ),
      next: !!school,
    },
    {
      title: 'What are you interested in?',
      body: topics.isPending ? (
        <Skeletons n={3} kind="person" />
      ) : topics.isError ? (
        <ErrorState onRetry={() => topics.refetch()} />
      ) : (
        <div className="space-y-5">
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search topics"
            aria-label="Search topics"
            className="h-11 w-full rounded-xl bg-surface-2 px-4 text-[16px] placeholder:text-faint"
          />
          {grouped.map((g) => (
            <section key={g.school.slug}>
              <h2 className="mb-2 type-micro text-muted">{g.school.short}</h2>
              <div className="flex flex-wrap gap-2">
                {g.topics.map((t) => (
                  <TopicChip
                    key={t.id}
                    selected={picked.includes(t.id)}
                    onClick={() =>
                      setPicked(
                        picked.includes(t.id)
                          ? picked.filter((x) => x !== t.id)
                          : [...picked, t.id],
                      )
                    }
                  >
                    {t.name}
                  </TopicChip>
                ))}
              </div>
            </section>
          ))}
          <label className="block space-y-1.5">
            <span className="block type-meta font-medium text-muted">
              Anything else, in your words
            </span>
            <textarea
              value={text}
              maxLength={500}
              rows={2}
              onChange={(e) => setText(e.target.value)}
              placeholder="e.g. low-resource speech recognition, Kannada NLP"
              className="w-full resize-none rounded-xl bg-surface-2 px-4 py-3 text-[16px] placeholder:text-faint"
            />
          </label>
        </div>
      ),
      next: true,
    },
    {
      title: 'Follow a few people and topics',
      body: suggestions.isPending ? (
        <Skeletons n={5} kind="person" />
      ) : suggestions.isError ? (
        <ErrorState onRetry={() => suggestions.refetch()} />
      ) : (
        <div className="space-y-6">
          <section>
            <div className="mb-1 flex items-center justify-between">
              <h2 className="type-micro text-muted">People</h2>
              <button
                type="button"
                className="h-9 type-meta font-medium text-gold-text"
                onClick={() => setPeople(new Set(suggestions.data.people.map((p) => p.user.id)))}
              >
                Follow all
              </button>
            </div>
            {suggestions.data.people.map((p) => {
              const on = people.has(p.user.id)
              return (
                <div key={p.user.id} className="flex items-center gap-3 py-2.5">
                  <Avatar name={p.user.name} />
                  <div className="min-w-0 flex-1">
                    <p className="truncate type-body font-medium">{p.user.name}</p>
                    <p className="truncate type-meta text-muted">{p.reason}</p>
                  </div>
                  <button
                    type="button"
                    aria-pressed={on}
                    onClick={() => setPeople(toggle(people, p.user.id))}
                    className={`h-9 rounded-xl px-4 type-meta font-semibold ${on ? 'border border-hairline text-muted' : 'bg-text text-bg'}`}
                  >
                    {on ? 'Following' : 'Follow'}
                  </button>
                </div>
              )
            })}
          </section>
          {suggestions.data.topics.length > 0 && (
            <section>
              <h2 className="mb-2 type-micro text-muted">Topics</h2>
              <div className="flex flex-wrap gap-2">
                {suggestions.data.topics.map((t) => {
                  const set = followTopics ?? new Set(picked)
                  return (
                    <TopicChip
                      key={t.id}
                      selected={set.has(t.id)}
                      onClick={() => setFollowTopics(toggle(set, t.id))}
                    >
                      {t.name}
                    </TopicChip>
                  )
                })}
              </div>
            </section>
          )}
        </div>
      ),
      next: true,
    },
  ]
  const s = steps[step]
  const last = step === steps.length - 1

  return (
    <div className="mx-auto flex min-h-dvh max-w-[560px] flex-col px-4 pb-[env(safe-area-inset-bottom)] pt-[env(safe-area-inset-top)]">
      <div className="flex h-14 items-center justify-between">
        <Wordmark />
        <div className="flex gap-1.5" aria-label={`Step ${step + 1} of 4`}>
          {steps.map((_, i) => (
            <span
              key={i}
              className={`h-1.5 rounded-full transition-all ${i <= step ? 'w-5 bg-gold' : 'w-1.5 bg-hairline'}`}
            />
          ))}
        </div>
      </div>
      <AnimatePresence mode="wait" initial={false}>
        <motion.div
          key={step}
          initial={{ opacity: 0, x: 24 }}
          animate={{ opacity: 1, x: 0 }}
          exit={{ opacity: 0, x: -8 }}
          transition={{ duration: dur.base, ease: ease.out }}
          className="flex-1 py-4"
        >
          <h1 className="mb-5 type-display">{s.title}</h1>
          {s.body}
        </motion.div>
      </AnimatePresence>
      <div className="sticky bottom-0 flex items-center gap-3 bg-bg py-3">
        {step > 0 && (
          <Button variant="ghost" onClick={() => setStep(step - 1)}>
            Back
          </Button>
        )}
        <div className="flex-1" />
        {step >= 2 && !last && (
          <Button variant="ghost" onClick={finish} disabled={onboard.isPending}>
            Skip
          </Button>
        )}
        <Button
          disabled={!s.next}
          loading={onboard.isPending}
          onClick={() => (last ? finish() : setStep(step + 1))}
        >
          {last ? 'Done' : 'Continue'}
        </Button>
      </div>
      {onboard.isError && <p className="pb-3 type-meta text-danger">{onboard.error.message}</p>}
    </div>
  )
}
