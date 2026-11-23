import { Sparkles } from 'lucide-react'
import { motion } from 'motion/react'
import type { ReactNode } from 'react'

/** Selectable topic chip; the trending variant carries a gold spark. */
export function TopicChip({
  selected,
  trending,
  onClick,
  children,
}: {
  selected?: boolean
  trending?: boolean
  onClick?: () => void
  children: ReactNode
}) {
  return (
    <motion.button
      type="button"
      whileTap={{ scale: 0.97 }}
      aria-pressed={selected}
      onClick={onClick}
      className={`inline-flex h-9 items-center gap-1 rounded-lg px-3 type-meta font-medium ${
        selected
          ? 'bg-gold-soft text-gold-text ring-1 ring-gold'
          : 'border border-hairline text-text'
      }`}
    >
      {trending && <Sparkles size={14} className="text-gold" aria-label="Trending" />}
      {children}
    </motion.button>
  )
}
