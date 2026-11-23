import type { Transition } from 'motion/react'

/** Motion tokens (DESIGN.md §5). Durations in seconds. */
export const dur = { instant: 0.1, fast: 0.16, base: 0.24, slow: 0.36 } as const

type Bezier = [number, number, number, number]
export const ease: { out: Bezier; in: Bezier } = { out: [0.2, 0, 0, 1], in: [0.4, 0, 1, 1] }

export const spring = {
  snappy: { type: 'spring', stiffness: 520, damping: 38, mass: 1 },
  gentle: { type: 'spring', stiffness: 300, damping: 32 },
  sheet: { type: 'spring', stiffness: 380, damping: 40 },
  pop: { type: 'spring', stiffness: 600, damping: 18 },
} satisfies Record<string, Transition>

export const press = { scale: 0.97, transition: { duration: dur.instant } }
