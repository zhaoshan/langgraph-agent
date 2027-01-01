/** 构建页共享表单组件（参考 parlant-agent-web pages/build/fields：F / TextInput / Select / Switch）。 */
import { useState, type ReactNode } from 'react'

export function F({
  label,
  labelExtra,
  hint,
  tip,
  children,
  full,
}: {
  label: string
  labelExtra?: ReactNode
  hint?: string
  tip?: string
  children: ReactNode
  full?: boolean
}) {
  const [hovered, setHovered] = useState(false)
  const [pinned, setPinned] = useState(false)
  const tips = [hint, tip].filter((v, i, arr): v is string => Boolean(v) && arr.indexOf(v) === i)
  const open = Boolean(tips.length) && (hovered || pinned)

  return (
    <div className={`flex flex-col gap-1.5 ${full ? 'col-span-full' : ''}`}>
      <div className="flex items-center gap-1">
        <label className="flex-none text-[14px] font-medium text-[var(--ink-2)]">{label}</label>
        {labelExtra ? <span className="flex min-w-0 items-center gap-1.5">{labelExtra}</span> : null}
        {tips.length ? (
          <span className="relative inline-flex">
            <button
              type="button"
              aria-label={`${label} 说明`}
              aria-expanded={open}
              data-testid={`field-tip-${label}`}
              className="flex h-[14px] w-[14px] items-center justify-center rounded-full border border-[var(--line-strong)] bg-[var(--surface)] text-[11px] font-semibold leading-none text-[var(--muted)] hover:border-[var(--primary)] hover:text-[var(--primary)] focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--primary-weak)]"
              onMouseEnter={() => setHovered(true)}
              onMouseLeave={() => setHovered(false)}
              onFocus={() => setHovered(true)}
              onBlur={() => { setHovered(false); setPinned(false) }}
              onClick={() => setPinned((v) => !v)}
              onKeyDown={(e) => { if (e.key === 'Escape') { setPinned(false); setHovered(false) } }}
            >
              ?
            </button>
            {open ? (
              <span
                role="tooltip"
                className="pointer-events-none absolute top-[calc(100%+6px)] left-0 z-50 w-60 whitespace-normal rounded-md border border-[var(--line)] bg-[var(--surface)] px-2.5 py-2 text-[12px] font-normal leading-relaxed text-[var(--ink-2)] shadow-lg"
              >
                {tips.map((t) => (
                  <span key={t} className="block text-[var(--muted)]">{t}</span>
                ))}
              </span>
            ) : null}
          </span>
        ) : null}
      </div>
      {children}
    </div>
  )
}

export const inputCls =
  'h-[32px] rounded-md border border-[var(--line-strong)] bg-white px-2.5 text-[14px] text-[var(--ink)] outline-none focus:border-[var(--primary)] focus:shadow-[0_0_0_3px_var(--primary-weak)]'

export function TextInput({
  value = '',
  onChange,
  placeholder,
  mono,
  readOnly,
  rows,
  testId,
  type = 'text',
}: {
  value?: string
  onChange?: (v: string) => void
  placeholder?: string
  mono?: boolean
  readOnly?: boolean
  rows?: number
  testId?: string
  type?: string
}) {
  if (rows) {
    return (
      <textarea
        data-testid={testId}
        className={`w-full resize-y rounded-md border border-[var(--line-strong)] px-2.5 py-2 text-[14px] leading-relaxed text-[var(--ink)] outline-none focus:border-[var(--primary)] focus:shadow-[0_0_0_3px_var(--primary-weak)] ${mono ? 'mono text-[13px]' : ''} ${readOnly ? 'bg-[#F8FAFC] text-[var(--muted)]' : 'bg-white'}`}
        style={{ minHeight: `${rows * 20 + 16}px` }}
        rows={rows}
        value={value}
        placeholder={placeholder}
        readOnly={readOnly}
        onChange={(e) => onChange?.(e.target.value)}
      />
    )
  }
  return (
    <input
      data-testid={testId}
      type={type}
      className={`${inputCls} w-full ${mono ? 'mono text-[13px]' : ''} ${readOnly ? 'bg-[#F8FAFC] text-[var(--muted)]' : ''}`}
      value={value}
      placeholder={placeholder}
      readOnly={readOnly}
      onChange={(e) => onChange?.(e.target.value)}
    />
  )
}

export function Select({
  value,
  onChange,
  options,
  testId,
  disabled,
}: {
  value: string
  onChange: (v: string) => void
  options: Array<{ value: string; label: string; disabled?: boolean }>
  testId?: string
  disabled?: boolean
}) {
  return (
    <select data-testid={testId} className={inputCls} value={value} disabled={disabled} onChange={(e) => onChange(e.target.value)}>
      {options.map((o) => (
        <option key={o.value} value={o.value} disabled={o.disabled}>
          {o.label}
        </option>
      ))}
    </select>
  )
}

export function Switch({ checked, onChange, label }: { checked: boolean; onChange: (v: boolean) => void; label: string }) {
  return (
    <label className="flex cursor-pointer items-center gap-2 text-[14px] text-[var(--ink-2)]">
      <input type="checkbox" checked={checked} onChange={(e) => onChange(e.target.checked)} />
      {label}
    </label>
  )
}
