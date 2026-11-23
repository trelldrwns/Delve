import ReactMarkdown from 'react-markdown'

/** Member Markdown. react-markdown never renders raw HTML (it is escaped), so this is safe
 * without a sanitiser; links open in a new tab without an opener. */
export function Markdown({ children, clamp }: { children: string; clamp?: boolean }) {
  return (
    <div className={`md type-body ${clamp ? 'line-clamp-8' : ''}`}>
      <ReactMarkdown
        skipHtml
        components={{
          a: ({ href, children }) => (
            <a
              href={href}
              target="_blank"
              rel="noopener noreferrer nofollow"
              className="text-gold-text underline"
            >
              {children}
            </a>
          ),
          img: ({ alt }) => <span className="text-muted">[image: {alt}]</span>,
        }}
      >
        {children}
      </ReactMarkdown>
    </div>
  )
}
