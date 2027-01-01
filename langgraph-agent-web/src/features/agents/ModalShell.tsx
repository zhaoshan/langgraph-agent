import { useEffect, type ReactNode } from 'react'

export default function ModalShell({ title, description, onClose, width = 'w-[480px]', testId, children }: {
  title: string
  description?: string
  onClose: () => void
  width?: string
  testId?: string
  children: ReactNode
}) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [onClose])

  return (
    <div className="fixed inset-0 z-50 grid place-items-center bg-[rgba(15,23,42,.45)] p-4" onClick={onClose} data-testid={testId}>
      <div
        role="dialog"
        aria-modal="true"
        aria-label={title}
        className={`max-h-[90vh] ${width} overflow-auto rounded-xl border border-[var(--line)] bg-[var(--surface)] p-5 shadow-xl`}
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <h3 className="text-[17px] font-semibold text-[var(--ink)]">{title}</h3>
            {description ? <p className="mt-1 text-[14px] leading-relaxed text-[var(--muted)]">{description}</p> : null}
          </div>
          <button
            type="button"
            aria-label="关闭"
            data-testid="modal-close"
            className="flex h-[28px] w-[28px] flex-none cursor-pointer items-center justify-center rounded-md text-[var(--muted)] hover:bg-[var(--bg)] hover:text-[var(--ink-2)]"
            onClick={onClose}
          >
            ✕
          </button>
        </div>
        {children}
      </div>
    </div>
  )
}
