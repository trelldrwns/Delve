import { motion } from 'motion/react'
import { useId, type ButtonHTMLAttributes, type InputHTMLAttributes } from 'react'

export function TextField({
  label,
  ...props
}: { label: string } & InputHTMLAttributes<HTMLInputElement>) {
  const id = useId()
  return (
    <div className="space-y-1.5">
      <label htmlFor={id} className="block type-meta font-medium text-muted">
        {label}
      </label>
      <input
        id={id}
        {...props}
        className="h-12 w-full rounded-xl bg-surface-2 px-4 text-[16px] text-text placeholder:text-faint focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-gold"
      />
    </div>
  )
}

type ButtonProps = {
  variant?: 'primary' | 'secondary' | 'ghost'
  loading?: boolean
} & Omit<
  ButtonHTMLAttributes<HTMLButtonElement>,
  'onAnimationStart' | 'onDrag' | 'onDragStart' | 'onDragEnd'
>

const VARIANTS = {
  primary: 'bg-gold text-on-gold font-semibold',
  secondary: 'border border-hairline text-text font-medium',
  ghost: 'text-muted font-medium',
}

/** Primary = gold fill (one per screen). A spinner is allowed only here, during submit. */
export function Button({
  variant = 'primary',
  loading,
  disabled,
  children,
  className = '',
  ...props
}: ButtonProps) {
  return (
    <motion.button
      whileTap={{ scale: 0.97 }}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      {...props}
      className={`inline-flex h-12 items-center justify-center gap-2 rounded-xl px-5 type-body disabled:opacity-60 ${VARIANTS[variant]} ${className}`}
    >
      {loading && (
        <span
          className="size-4 animate-spin rounded-full border-2 border-current border-t-transparent"
          aria-hidden
        />
      )}
      {children}
    </motion.button>
  )
}
