import { useEffect, useState } from 'react'
import { errorMessage, refreshSession, sessionId } from '../../api/client'

export type Passage = {
  n: number
  chunk_id: string
  paper_id: string
  title: string
  year: number | null
  authors: string[]
  venue: string | null
  text: string
  sim: number
  rrf: number
}

export type Citation = { n: number; paper_id: string; title: string }

export type Done = {
  answer: string
  citations: Citation[]
  invalid: number[]
  provider: 'gemini' | 'ollama' | 'extractive' | null
  model: string | null
  latency_ms: number
  cached: boolean
  abstained: boolean
  log_id: string
}

export type AskState = {
  status: 'idle' | 'retrieving' | 'streaming' | 'done' | 'error'
  passages: Passage[]
  abstained: boolean
  text: string
  /** provider being tried now, and the one that just failed (for the status line) */
  trying: { provider: string; previous: string | null } | null
  done: Done | null
  error: string | null
}

const IDLE: AskState = {
  status: 'idle',
  passages: [],
  abstained: false,
  text: '',
  trying: null,
  done: null,
  error: null,
}

// POST + streamed body, so EventSource (GET only) can't be used; SSE frames are parsed here
async function post(question: string, local: boolean, signal: AbortSignal): Promise<Response> {
  const send = () =>
    fetch('/api/assistant/ask', {
      method: 'POST',
      credentials: 'include',
      headers: { 'content-type': 'application/json', 'x-delve-session': sessionId() },
      body: JSON.stringify({ question, local }),
      signal,
    })
  const r = await send()
  return r.status === 401 && (await refreshSession()) ? send() : r
}

async function run(
  question: string,
  local: boolean,
  signal: AbortSignal,
  set: (f: (s: AskState) => AskState) => void,
) {
  const r = await post(question, local, signal)
  if (!r.ok || !r.body) {
    const body: unknown = await r.json().catch(() => undefined)
    throw new Error(errorMessage(body, 'Ask Delve is unavailable right now.'))
  }
  const reader = r.body.pipeThrough(new TextDecoderStream()).getReader()
  let buf = ''
  for (;;) {
    const { value, done } = await reader.read()
    if (done) break
    buf += value
    let i
    while ((i = buf.indexOf('\n\n')) >= 0) {
      const frame = buf.slice(0, i)
      buf = buf.slice(i + 2)
      const event = /^event: (.*)$/m.exec(frame)?.[1]
      const data = /^data: (.*)$/m.exec(frame)?.[1]
      if (!event || !data) continue
      const d = JSON.parse(data)
      set((s) => {
        switch (event) {
          case 'passages':
            return { ...s, status: 'streaming', passages: d.passages, abstained: d.abstained }
          case 'provider':
            return { ...s, trying: d }
          case 'token':
            return { ...s, text: s.text + d.text }
          case 'reset': // a provider failed mid-answer; the next one starts over
            return { ...s, text: '' }
          case 'done':
            return { ...s, status: 'done', text: d.answer, done: d }
          case 'error':
            return { ...s, status: 'error', error: d.message }
          default:
            return s
        }
      })
    }
  }
}

const RETRIEVING: AskState = { ...IDLE, status: 'retrieving' }

/** Streams one Ask Delve answer; `regenerateLocal` re-asks without hosted models.
 *  Mount it keyed by the question (a new question = a fresh component). */
export function useAsk(question: string) {
  const [state, setState] = useState<AskState>(RETRIEVING)
  const [local, setLocal] = useState(false)
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const ctrl = new AbortController()
    run(question, local, ctrl.signal, setState).catch((e: unknown) => {
      if (ctrl.signal.aborted) return
      setState((s) => ({
        ...s,
        status: 'error',
        error: e instanceof Error ? e.message : 'Ask Delve is unavailable right now.',
      }))
    })
    return () => ctrl.abort()
  }, [question, local, attempt])

  return {
    ...state,
    local,
    regenerateLocal: () => {
      setState(RETRIEVING)
      setLocal(true)
    },
    retry: () => {
      setState(RETRIEVING)
      setAttempt((a) => a + 1)
    },
  }
}
