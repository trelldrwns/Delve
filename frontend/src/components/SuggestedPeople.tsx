import { useRecPeople } from '../features/people/hooks'
import { PersonRow } from './PersonRow'

/** People recommendations (F6) with their reasons; renders nothing until there are some. */
export function SuggestedPeople({ limit = 3, title = 'People you may know' }) {
  const q = useRecPeople(limit)
  if (!q.data?.length) return null
  return (
    <section className="mt-6">
      <h2 className="mb-1 type-micro text-muted">{title}</h2>
      {q.data.map((p) => (
        <PersonRow key={p.user.id} person={p} />
      ))}
    </section>
  )
}
