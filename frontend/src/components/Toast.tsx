import { AnimatePresence, motion } from 'motion/react'
import { createContext, useCallback, useContext, useRef, useState, type ReactNode } from 'react'
import { dur, ease, spring } from '../design/motion'

type Toast = { id: number; text: string }
const ToastCtx = createContext<(text: string) => void>(() => undefined)

/** Toasts rise from just above the dock, auto-dismiss after 3 s, swipe sideways to dismiss. */
export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([])
  const next = useRef(0)
  const dismiss = useCallback((id: number) => setToasts((t) => t.filter((x) => x.id !== id)), [])
  const show = useCallback(
    (text: string) => {
      const id = ++next.current
      setToasts((t) => [...t.slice(-2), { id, text }])
      setTimeout(() => dismiss(id), 3000)
    },
    [dismiss],
  )
  return (
    <ToastCtx.Provider value={show}>
      {children}
      <div
        aria-live="polite"
        className="pointer-events-none fixed inset-x-0 bottom-[calc(env(safe-area-inset-bottom)+92px)] z-[60] flex flex-col items-center gap-2 px-4"
      >
        <AnimatePresence initial={false}>
          {toasts.map((t) => (
            <motion.div
              key={t.id}
              layout
              initial={{ opacity: 0, y: 16 }}
              animate={{ opacity: 1, y: 0, transition: { duration: dur.base, ease: ease.out } }}
              exit={{ opacity: 0, transition: { duration: dur.fast, ease: ease.in } }}
              transition={spring.gentle}
              drag="x"
              dragSnapToOrigin
              onDragEnd={(_, info) => Math.abs(info.offset.x) > 80 && dismiss(t.id)}
              className="pointer-events-auto max-w-sm rounded-xl bg-text px-4 py-3 type-meta text-bg shadow-float"
            >
              {t.text}
            </motion.div>
          ))}
        </AnimatePresence>
      </div>
    </ToastCtx.Provider>
  )
}

export const useToast = () => useContext(ToastCtx)
