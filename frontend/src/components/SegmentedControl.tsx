import { motion } from 'motion/react'
import { useId } from 'react'
import type { LucideIcon } from 'lucide-react'
import { spring } from '../design/motion'

type Option<T extends string> = { value: T; label: string; accent?: boolean; icon?: LucideIcon }

type Props<T extends string> = {
  label: string
  value: T
  options: readonly Option<T>[]
  onChange: (value: T) => void
  /** icon-only pills (label kept as the accessible name), for tight rows such as mobile search */
  iconOnly?: boolean
}

/** Pill segmented control; the selected pill slides via layoutId. Never steals input focus. */
export function SegmentedControl<T extends string>({
  label,
  value,
  options,
  onChange,
  iconOnly = false,
}: Props<T>) {
  const id = useId()
  return (
    <div
      role="radiogroup"
      aria-label={label}
      className="flex h-9 shrink-0 rounded-full bg-surface-2 p-0.5"
    >
      {options.map((o) => {
        const selected = o.value === value
        const Icon = iconOnly ? o.icon : undefined
        return (
          <button
            key={o.value}
            type="button"
            role="radio"
            aria-checked={selected}
            // keep the search input focused (and the mobile keyboard open)
            onMouseDown={(e) => e.preventDefault()}
            onClick={() => onChange(o.value)}
            aria-label={Icon ? o.label : undefined}
            title={Icon ? o.label : undefined}
            className={`relative isolate rounded-full type-meta font-medium ${Icon ? 'grid w-9 place-items-center' : 'px-3'}`}
          >
            {selected && (
              <motion.span
                layoutId={`${id}-pill`}
                transition={spring.snappy}
                className={`absolute inset-0 -z-10 rounded-full ${o.accent ? 'bg-gold-soft' : 'bg-surface shadow-sm'}`}
              />
            )}
            <span className={selected ? (o.accent ? 'text-gold-text' : 'text-text') : 'text-muted'}>
              {Icon ? <Icon size={16} strokeWidth={1.75} aria-hidden /> : o.label}
            </span>
          </button>
        )
      })}
    </div>
  )
}
