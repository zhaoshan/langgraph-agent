import { useEffect, useState } from 'react'

/** JSON 文本域：本地保留输入文本；合法时回调解析对象，非法时标红且不覆盖 store。 */
export function JsonTextarea({
  value,
  onChange,
  rows = 6,
  testId,
}: {
  value: unknown
  onChange: (next: unknown) => void
  rows?: number
  testId?: string
}) {
  const [text, setText] = useState(() => JSON.stringify(value ?? {}, null, 2))
  const [invalid, setInvalid] = useState(false)

  useEffect(() => {
    setText(JSON.stringify(value ?? {}, null, 2))
    setInvalid(false)
  }, [value])

  return (
    <div className="flex flex-col gap-1">
      <textarea
        data-testid={testId}
        className={`w-full rounded-md border px-2 py-1 font-mono text-[13px] ${invalid ? 'border-rose-400 bg-rose-50' : 'border-[var(--line)] bg-white'}`}
        rows={rows}
        value={text}
        onChange={(e) => {
          const next = e.target.value
          setText(next)
          try {
            onChange(next.trim() ? JSON.parse(next) : {})
            setInvalid(false)
          } catch {
            setInvalid(true)
          }
        }}
      />
      {invalid ? <span className="text-[12px] text-rose-600">JSON 格式无效</span> : null}
    </div>
  )
}
