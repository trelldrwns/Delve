import { motion } from 'motion/react'
import { useId } from 'react'
import { spring } from '../design/motion'

type Option<T extends string> = { value: T; label: string; accent?: boolean }

type Props<T extends string> = {
  label: string
  value: T
  options: readonly Option<T>[]
  onChange: (value: T) => void
}

/** Pill segmented control; the selected pill slides via layoutId. Never steals input focus. */
export function SegmentedControl<T extends string>({ label, value, options, onChange }: Props<T>) {
  const id = useId()
  return (
    <div
      role="radiogroup"
      aria-label={label}
      className="flex h-9 shrink-0 rounded-full bg-surface-2 p-0.5"
    >
      {options.map((o) => {
        const selected = o.value === value
        return (
          <button
            key={o.value}
            type="button"
            role="radio"
            aria-checked={selected}
            // keep the search input focused (and the mobile keyboard open)
            onMouseDown={(e) => e.preventDefault()}
            onClick={() => onChange(o.value)}
            className="relative isolate rounded-full px-3 type-meta font-medium"
          >
            {selected && (
              <motion.span
                layoutId={`${id}-pill`}
                transition={spring.snappy}
                className={`absolute inset-0 -z-10 rounded-full ${o.accent ? 'bg-gold-soft' : 'bg-surface shadow-sm'}`}
              />
            )}
            <span className={selected ? (o.accent ? 'text-gold-text' : 'text-text') : 'text-muted'}>
              {o.label}
            </span>
          </button>
        )
      })}
    </div>
  )
}
