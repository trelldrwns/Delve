import { motion } from 'motion/react'
import { useId } from 'react'
import { spring } from '../design/motion'

type Props<T extends string> = {
  label: string
  value: T
  tabs: readonly { value: T; label: string }[]
  onChange: (value: T) => void
}

/** Underline tabs; the indicator slides between tabs via layoutId (DESIGN.md §5). */
export function Tabs<T extends string>({ label, value, tabs, onChange }: Props<T>) {
  const id = useId()
  return (
    <div role="tablist" aria-label={label} className="flex border-b border-hairline">
      {tabs.map((t) => {
        const on = t.value === value
        return (
          <button
            key={t.value}
            type="button"
            role="tab"
            aria-selected={on}
            onClick={() => onChange(t.value)}
            className={`relative h-11 flex-1 whitespace-nowrap px-2 type-body ${on ? 'font-semibold text-text' : 'text-muted'}`}
          >
            {t.label}
            {on && (
              <motion.span
                layoutId={`${id}-tab`}
                transition={spring.snappy}
                className="absolute inset-x-6 -bottom-px h-0.5 rounded-full bg-text"
              />
            )}
          </button>
        )
      })}
    </div>
  )
}

/** Small pill choices (sort orders, filters). */
export function Pills<T extends string>({ label, value, tabs, onChange }: Props<T>) {
  return (
    <div role="radiogroup" aria-label={label} className="flex gap-2 overflow-x-auto py-3">
      {tabs.map((t) => {
        const on = t.value === value
        return (
          <motion.button
            key={t.value}
            type="button"
            role="radio"
            aria-checked={on}
            whileTap={{ scale: 0.97 }}
            onClick={() => onChange(t.value)}
            className={`h-9 shrink-0 rounded-lg px-3 type-meta font-medium ${
              on ? 'bg-text text-bg' : 'border border-hairline text-muted'
            }`}
          >
            {t.label}
          </motion.button>
        )
      })}
    </div>
  )
}
