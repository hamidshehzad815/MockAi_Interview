// The app's mark: a speech bubble with rising bars (practice → progress).
export function Logo({ className = 'logo', title }: { className?: string; title?: string }) {
  return (
    <svg
      className={className}
      viewBox="0 0 32 32"
      role={title ? 'img' : undefined}
      aria-hidden={title ? undefined : true}
    >
      {title && <title>{title}</title>}
      <rect x="2" y="3" width="28" height="21" rx="7" fill="currentColor" />
      <path d="M8 23v6.5l7-6.5z" fill="currentColor" />
      <rect x="8.5" y="13.5" width="3.6" height="5" rx="1.2" style={{ fill: 'var(--surface)' }} />
      <rect x="14.2" y="10.5" width="3.6" height="8" rx="1.2" style={{ fill: 'var(--surface)' }} />
      <rect x="19.9" y="7.5" width="3.6" height="11" rx="1.2" style={{ fill: 'var(--band-strong)' }} />
    </svg>
  )
}
