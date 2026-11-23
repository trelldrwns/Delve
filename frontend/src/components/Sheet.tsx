import { X } from 'lucide-react'
import { AnimatePresence, motion, useReducedMotion, type PanInfo } from 'motion/react'
import { useEffect, useRef, type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import { dur, ease, spring } from '../design/motion'
import { useMediaQuery } from '../lib/useMediaQuery'

type Props = {
  open: boolean
  onClose: () => void
  title: string
  children: ReactNode
  footer?: ReactNode
}

const FOCUSABLE = 'button, [href], input, textarea, select, [tabindex]:not([tabindex="-1"])'

/** Bottom sheet on mobile (drag to dismiss), centred dialog on desktop (DESIGN.md §5). */
export function Sheet({ open, onClose, title, children, footer }: Props) {
  const desktop = useMediaQuery('(min-width: 1024px)')
  const reduced = useReducedMotion()
  const panel = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!open) return
    const before = document.activeElement as HTMLElement | null
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
      if (e.key !== 'Tab' || !panel.current) return
      const els = [...panel.current.querySelectorAll<HTMLElement>(FOCUSABLE)]
      if (!els.length) return
      const [first, last] = [els[0], els[els.length - 1]]
      if (e.shiftKey && document.activeElement === first) {
        e.preventDefault()
        last.focus()
      } else if (!e.shiftKey && document.activeElement === last) {
        e.preventDefault()
        first.focus()
      }
    }
    document.addEventListener('keydown', onKey)
    document.body.style.overflow = 'hidden'
    return () => {
      document.removeEventListener('keydown', onKey)
      document.body.style.overflow = ''
      before?.focus?.()
    }
  }, [open, onClose])

  const onDragEnd = (_: unknown, info: PanInfo) => {
    const h = panel.current?.offsetHeight ?? 600
    if (info.velocity.y > 500 || info.offset.y > h * 0.35) onClose()
  }

  const fade = { duration: reduced ? 0.12 : dur.base, ease: ease.out }
  return createPortal(
    <AnimatePresence>
      {open && (
        <div className="fixed inset-0 z-50 flex items-end justify-center lg:items-center">
          <motion.div
            className="absolute inset-0 bg-scrim"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={fade}
            onClick={onClose}
          />
          <motion.div
            ref={panel}
            role="dialog"
            aria-modal="true"
            aria-label={title}
            className={`relative flex max-h-[92dvh] w-full flex-col bg-surface shadow-float ${
              desktop
                ? 'max-w-[560px] rounded-2xl'
                : 'rounded-t-3xl pb-[env(safe-area-inset-bottom)]'
            }`}
            initial={desktop ? { opacity: 0, scale: 0.97 } : { y: '100%' }}
            animate={desktop ? { opacity: 1, scale: 1 } : { y: 0 }}
            exit={desktop ? { opacity: 0, scale: 0.97 } : { y: '100%' }}
            transition={reduced ? { duration: 0.12 } : desktop ? fade : spring.sheet}
            drag={desktop || reduced ? false : 'y'}
            dragConstraints={{ top: 0, bottom: 0 }}
            dragElastic={{ top: 0.05, bottom: 1 }}
            onDragEnd={onDragEnd}
            onAnimationComplete={() => {
              const first = panel.current?.querySelector<HTMLElement>('[data-autofocus]')
              first?.focus({ preventScroll: true })
            }}
          >
            {!desktop && (
              <div className="flex justify-center pt-2" aria-hidden>
                <span className="h-1 w-9 rounded-full bg-hairline" />
              </div>
            )}
            <div className="flex items-center justify-between px-4 pb-2 pt-2 lg:px-6 lg:pt-4">
              <h2 className="type-title">{title}</h2>
              <button
                type="button"
                aria-label="Close"
                onClick={onClose}
                className="-mr-2 grid size-11 place-items-center rounded-full text-muted"
              >
                <X size={20} strokeWidth={1.75} />
              </button>
            </div>
            <div
              className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-4 pb-4 lg:px-6"
              onPointerDownCapture={(e) => {
                // let inner content scroll without dragging the sheet
                if ((e.currentTarget.scrollTop ?? 0) > 0) e.stopPropagation()
              }}
            >
              {children}
            </div>
            {footer && <div className="border-t border-hairline px-4 py-3 lg:px-6">{footer}</div>}
          </motion.div>
        </div>
      )}
    </AnimatePresence>,
    document.body,
  )
}
