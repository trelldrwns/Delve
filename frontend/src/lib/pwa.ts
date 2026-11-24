// Install prompt and connectivity, as tiny external stores. Imported from main.tsx so the
// `beforeinstallprompt` listener is attached before the browser fires it.
import { useSyncExternalStore } from 'react'

type InstallEvent = Event & { prompt: () => Promise<void>; userChoice: Promise<unknown> }

let deferred: InstallEvent | null = null
const listeners = new Set<() => void>()
const notify = () => listeners.forEach((l) => l())
const subscribe = (l: () => void) => {
  listeners.add(l)
  return () => listeners.delete(l)
}

window.addEventListener('beforeinstallprompt', (e) => {
  e.preventDefault() // keep it for the Settings row instead of the browser's mini-infobar
  deferred = e as InstallEvent
  notify()
})
window.addEventListener('appinstalled', () => {
  deferred = null
  notify()
})
window.addEventListener('online', notify)
window.addEventListener('offline', notify)

/** `install` is null when the browser offers no prompt (already installed, iOS, Firefox). */
export function useInstall(): (() => Promise<void>) | null {
  const ev = useSyncExternalStore(subscribe, () => deferred)
  if (!ev) return null
  return async () => {
    await ev.prompt()
    await ev.userChoice
    deferred = null // a prompt can only be used once
    notify()
  }
}

export function useOnline(): boolean {
  return useSyncExternalStore(subscribe, () => navigator.onLine)
}
